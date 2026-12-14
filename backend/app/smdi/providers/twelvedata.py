"""Twelve Data adapter — supplementary history and permitted trial symbols.

Plan reality this adapter encodes:

* Basic is credit-limited (8 credits/minute, 800/day). Every call is treated as
  a credit and the adapter refuses to spend them faster than the budget allows.
* Real-time WebSocket access is **not** assumed. It is only used when
  ``SPT_TWELVEDATA_WS=1`` is set explicitly *and* the plan provides it; without
  that flag ``stream()`` raises ``ProviderUnavailable`` instead of silently
  falling back to polling.
* Trial symbols only: an unentitled symbol returns a provider error, which is
  surfaced as ``ProviderUnavailable`` — never replaced with another symbol's data.

Endpoints:
  GET https://api.twelvedata.com/time_series
      ?symbol=AAPL&interval=5min&outputsize=500&apikey=...
  GET https://api.twelvedata.com/price?symbol=AAPL&apikey=...
  WS  wss://ws.twelvedata.com/v1/quotes/price?apikey=...
      {"action":"subscribe","params":{"symbols":"AAPL"}}
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx

from app.smdi.base import (
    BaseMarketDataProvider,
    ProviderAuthError,
    ProviderCapabilities,
    ProviderRateLimited,
    ProviderUnavailable,
)
from app.smdi.catalog import InstrumentCatalog
from app.smdi.schemas import (
    AssetClass,
    Candle,
    DataStatus,
    EventType,
    Tick,
    Timeframe,
    VolumeType,
    from_epoch_ms,
    to_decimal,
)

REST_BASE = "https://api.twelvedata.com"
WS_URL = "wss://ws.twelvedata.com/v1/quotes/price"

INTERVALS: dict[Timeframe, str] = {
    Timeframe.M1: "1min",
    Timeframe.M5: "5min",
    Timeframe.M15: "15min",
    Timeframe.M30: "30min",
    Timeframe.H1: "1h",
    Timeframe.H4: "4h",
    Timeframe.D1: "1day",
    Timeframe.W1: "1week",
    Timeframe.MO1: "1month",
}

#: Basic plan budget. Conservative on purpose: the adapter is a supplement, not
#: the primary feed, so it should never be the reason the key is throttled.
CREDITS_PER_MINUTE = 8


def _price(value: Any, field: str) -> Decimal:
    """A required price: missing input is a provider fault, not a zero."""
    parsed = to_decimal(value, field=field)
    if parsed is None:
        raise ProviderUnavailable(f"{field} is missing from the provider payload")
    return parsed


class TwelveDataProvider(BaseMarketDataProvider):
    capabilities = ProviderCapabilities(
        provider_id="twelvedata",
        display_name="Twelve Data (Basic plan, supplementary)",
        docs_url="https://twelvedata.com/docs/",
        asset_classes=(AssetClass.EQUITY, AssetClass.ETF, AssetClass.FX, AssetClass.CRYPTO),
        event_types=(EventType.TICK, EventType.CANDLE_CLOSED),
        timeframes=tuple(INTERVALS),
        auth_required=True,
        credential_env=("SPT_TWELVEDATA_API_KEY",),
        subscription_limit=10,
        historical_max_bars=5000,
        historical_limit_note="Basic plan caps outputsize and credits per minute; paginate with end_date.",
        realtime_notes=(
            "WebSocket requires an explicitly enabled key (SPT_TWELVEDATA_WS=1) "
            "and plan support. Basic trial symbols only."
        ),
        entitlement_default=DataStatus.PARTIAL,
        entitlement_note="Supplementary source. Trial symbols only; not a consolidated feed.",
    )

    def __init__(
        self,
        catalog: InstrumentCatalog,
        *,
        client: httpx.AsyncClient | None = None,
        ws_connect: Any | None = None,
        api_key: str | None = None,
        ws_enabled: bool | None = None,
        clock: Any | None = None,
    ) -> None:
        super().__init__(catalog)
        self._client = client
        self._ws_connect = ws_connect
        self._key = api_key if api_key is not None else os.getenv("SPT_TWELVEDATA_API_KEY", "")
        env_ws = os.getenv("SPT_TWELVEDATA_WS", "0") in {"1", "true", "yes"}
        self._ws_enabled = env_ws if ws_enabled is None else ws_enabled
        self._clock = clock or time.monotonic
        self._spent: list[float] = []
        self._ws: Any | None = None

    # -- credentials / budget -----------------------------------------
    def credentials_present(self) -> bool:
        return bool(self._key)

    def _require_key(self) -> None:
        if not self.credentials_present():
            raise ProviderAuthError("twelvedata: SPT_TWELVEDATA_API_KEY is not set")

    def _spend_credit(self) -> None:
        now = self._clock()
        cutoff = now - 60.0
        self._spent = [t for t in self._spent if t >= cutoff]
        if len(self._spent) >= CREDITS_PER_MINUTE:
            wait = max(0.0, 60.0 - (now - self._spent[0]))
            raise ProviderRateLimited(
                "twelvedata: local credit budget exhausted", retry_after_seconds=wait
            )
        self._spent.append(now)

    async def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0))
        return self._client

    # -- lifecycle -----------------------------------------------------
    async def connect(self) -> None:
        self._require_key()
        if not self._ws_enabled:
            self.set_status(DataStatus.UNAVAILABLE, "websocket disabled (SPT_TWELVEDATA_WS=0)")
            self._connected = False
            return
        self._connected = True
        self.set_status(DataStatus.PARTIAL, "trial stream armed")
        self.mark_heartbeat()

    async def disconnect(self) -> None:
        if self._ws is not None:
            try:
                await self._ws.close()
            finally:
                self._ws = None
        self._connected = False
        self.set_status(DataStatus.OFFLINE, "disconnected")

    async def health_check(self) -> Any:
        if not self.credentials_present():
            self.set_status(DataStatus.UNAVAILABLE, "credentials missing")
            return self.get_provider_status()
        client = await self._http()
        self._spend_credit()
        try:
            response = await client.get(f"{REST_BASE}/api_usage", params={"apikey": self._key})
        except httpx.HTTPError as exc:
            self.set_status(DataStatus.OFFLINE, f"usage failed: {exc.__class__.__name__}")
            return self.get_provider_status()
        if response.status_code in (401, 403):
            self.set_status(DataStatus.UNAVAILABLE, "credentials rejected")
        elif response.status_code == 429:
            self.set_status(DataStatus.PARTIAL, "plan limit reached")
        elif response.status_code >= 400:
            self.set_status(DataStatus.OFFLINE, f"usage HTTP {response.status_code}")
        else:
            self.set_status(DataStatus.PARTIAL, "reachable (trial)")
        return self.get_provider_status()

    # -- symbols -------------------------------------------------------
    async def get_available_symbols(self) -> list[str]:
        """Only symbols the account is actually entitled to quote.

        One cheap ``/price`` probe per mapped symbol; a rejection means "not on
        this plan", which is reported by omission rather than substituted.
        """
        self._require_key()
        client = await self._http()
        out: list[str] = []
        for instrument in self.catalog.all():
            mapping = instrument.mapping(self.provider_id)
            if mapping is None:
                continue
            try:
                self._spend_credit()
            except ProviderRateLimited:
                break
            response = await client.get(
                f"{REST_BASE}/price",
                params={"symbol": mapping.source_symbol, "apikey": self._key},
            )
            if response.status_code in (401, 403, 429):
                continue
            body = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
            if body.get("status") == "error" or "price" not in body:
                continue
            out.append(instrument.symbol)
        return out

    # -- history -------------------------------------------------------
    async def get_historical_candles(
        self,
        symbol: str,
        timeframe: Timeframe,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 500,
    ) -> list[Candle]:
        self._require_key()
        if timeframe not in self.capabilities.timeframes:
            raise ProviderUnavailable(f"twelvedata does not serve {timeframe.value}")
        mapping = self.catalog.mapping_for(symbol, self.provider_id)
        client = await self._http()
        self._spend_credit()
        params: dict[str, Any] = {
            "symbol": mapping.source_symbol,
            "interval": INTERVALS[timeframe],
            "outputsize": min(limit, self.capabilities.historical_max_bars),
            "apikey": self._key,
            "order": "ASC",
        }
        if start is not None:
            params["start_date"] = start.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")
        if end is not None:
            params["end_date"] = end.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")
        response = await client.get(f"{REST_BASE}/time_series", params=params)
        if response.status_code == 429:
            raise ProviderRateLimited("twelvedata rate limited")
        if response.status_code in (401, 403):
            raise ProviderAuthError("twelvedata: credentials rejected")
        response.raise_for_status()
        body = response.json()
        if body.get("status") == "error" or "values" not in body:
            raise ProviderUnavailable(
                f"twelvedata: {body.get('message', 'symbol not available on this plan')}"
            )
        # Twelve Data answers newest-first; the contract is oldest-first.
        rows = sorted(body["values"], key=lambda row: str(row.get("datetime", "")))
        if params.get("order") != "ASC":
            rows = list(reversed(rows))
        out: list[Candle] = []
        for row in rows:
            open_time = _parse_dt(row["datetime"])
            out.append(
                Candle(
                    provider=self.provider_id,
                    symbol=symbol,
                    asset_class=self.catalog.require(symbol).asset_class,
                    timeframe=timeframe,
                    open_time=open_time,
                    close_time=timeframe.bucket_end(open_time),
                    open=_price(row["open"], "open"),
                    high=_price(row["high"], "high"),
                    low=_price(row["low"], "low"),
                    close=_price(row["close"], "close"),
                    volume=to_decimal(row.get("volume"), field="volume"),
                    volume_type=VolumeType.TRADE if row.get("volume") else VolumeType.NONE,
                    is_closed=True,
                    data_status=DataStatus.PARTIAL,
                    source_metadata={
                        "provider": "twelvedata",
                        "plan": "basic",
                        "exchange": body.get("meta", {}).get("exchange"),
                    },
                )
            )
        return out

    # -- normalization -------------------------------------------------
    def normalize_event(self, raw: Any) -> list[Tick]:
        payload = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
        if not isinstance(payload, dict):
            raise ProviderUnavailable("twelvedata payload is not an object")
        if payload.get("event") == "price" or "price" in payload:
            source = str(payload.get("symbol", ""))
            instrument = self.catalog.resolve(self.provider_id, source)
            received = datetime.now(tz=UTC)
            ts = payload.get("timestamp")
            self.mark_event()
            return [
                Tick(
                    event_id=f"twelvedata:price:{source}:{ts}",
                    provider=self.provider_id,
                    symbol=instrument.symbol,
                    source_symbol=source,
                    asset_class=instrument.asset_class,
                    exchange_or_broker="Twelve Data (trial)",
                    event_timestamp=from_epoch_ms(int(ts) * 1000) if ts else received,
                    received_timestamp=received,
                    last_price=to_decimal(payload["price"], field="price"),
                    volume_type=VolumeType.NONE,
                    data_status=DataStatus.PARTIAL,
                    metadata={"plan": "basic"},
                )
            ]
        if payload.get("status") == "error":
            raise ProviderUnavailable(f"twelvedata: {payload.get('message')}")
        raise ProviderUnavailable("twelvedata payload kind is not handled")

    # -- streaming -----------------------------------------------------
    async def stream(self) -> AsyncIterator[Any]:
        if not self._ws_enabled:
            raise ProviderUnavailable(
                "twelvedata: websocket is disabled by configuration (SPT_TWELVEDATA_WS=0)"
            )
        self._require_key()
        connect = self._ws_connect
        if connect is None:  # pragma: no cover - real socket
            import websockets

            connect = websockets.connect
        symbols = [
            self.catalog.mapping_for(s, self.provider_id).source_symbol
            for s in self._subscriptions
        ]
        if not symbols:
            raise ProviderUnavailable("twelvedata: nothing subscribed")
        async with connect(f"{WS_URL}?apikey={self._key}") as socket:
            self._ws = socket
            await socket.send(json.dumps({"action": "subscribe", "params": {"symbols": ",".join(symbols)}}))
            self.set_status(DataStatus.PARTIAL, "trial stream open")
            async for message in socket:
                self.mark_heartbeat()
                yield message


def _parse_dt(value: str) -> datetime:
    text = value.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    parsed = datetime.fromisoformat(text)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _dec(value: Any) -> Decimal | None:
    return to_decimal(value)
