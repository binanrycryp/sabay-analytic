"""Alpaca Markets adapter — US equities and ETFs.

Free "Basic" plan, ``feed=iex`` only. That is a **single venue**, not the
consolidated US tape: quotes can be missing, slower and narrower than SIP, and
the adapter labels every record ``PARTIAL`` so nothing downstream can mistake it
for consolidated coverage.

Endpoints:
  Bars  : GET  https://data.alpaca.markets/v2/stocks/bars
          (page_token pagination, at most 10 000 bars per page)
  WS    : wss://stream.data.alpaca.markets/v2/iex
          auth → {"action":"auth","key":...,"secret":...}
          then → {"action":"subscribe","trades":[...],"quotes":[...],"bars":[...]}
          server → JSON array of objects with "T": t (trade) | q (quote) | b (bar)
"""

from __future__ import annotations

import json
import os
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
    to_decimal,
)

REST_BASE = "https://data.alpaca.markets"
WS_URL = "wss://stream.data.alpaca.markets/v2/iex"
FEED = "iex"

#: canonical timeframe → Alpaca bar timeframe
BAR_TIMEFRAMES: dict[Timeframe, str] = {
    Timeframe.M1: "1Min",
    Timeframe.M5: "5Min",
    Timeframe.M15: "15Min",
    Timeframe.M30: "30Min",
    Timeframe.H1: "1Hour",
    Timeframe.H4: "4Hour",
    Timeframe.D1: "1Day",
    Timeframe.W1: "1Week",
    Timeframe.MO1: "1Month",
}

MAX_BARS_PER_PAGE = 10_000


def _price(value: Any, field: str) -> Decimal:
    """A required price: missing input is a provider fault, not a zero."""
    parsed = to_decimal(value, field=field)
    if parsed is None:
        raise ProviderUnavailable(f"{field} is missing from the provider payload")
    return parsed


class AlpacaProvider(BaseMarketDataProvider):
    capabilities = ProviderCapabilities(
        provider_id="alpaca",
        display_name="Alpaca Markets (IEX feed, free tier)",
        docs_url="https://docs.alpaca.markets/",
        asset_classes=(AssetClass.EQUITY, AssetClass.ETF),
        event_types=(EventType.TICK, EventType.CANDLE_UPDATE),
        timeframes=tuple(BAR_TIMEFRAMES),
        auth_required=True,
        credential_env=("SPT_ALPACA_KEY_ID", "SPT_ALPACA_SECRET_KEY"),
        subscription_limit=30,
        historical_max_bars=MAX_BARS_PER_PAGE,
        historical_limit_note="Paginate with next_page_token; free plan is IEX-only and may have gaps.",
        realtime_notes=(
            "IEX single venue. Not consolidated, no SIP. Quotes can be absent "
            "for illiquid symbols even during regular hours."
        ),
        entitlement_default=DataStatus.PARTIAL,
        entitlement_note="IEX-only coverage. Never present as a consolidated US market quote.",
    )

    def __init__(
        self,
        catalog: InstrumentCatalog,
        *,
        client: httpx.AsyncClient | None = None,
        ws_connect: Any | None = None,
        key_id: str | None = None,
        secret_key: str | None = None,
    ) -> None:
        super().__init__(catalog)
        self._client = client
        self._ws_connect = ws_connect
        self._key_id = key_id if key_id is not None else os.getenv("SPT_ALPACA_KEY_ID", "")
        self._secret = secret_key if secret_key is not None else os.getenv("SPT_ALPACA_SECRET_KEY", "")
        self._ws: Any | None = None

    # -- credentials ---------------------------------------------------
    def credentials_present(self) -> bool:
        return bool(self._key_id and self._secret)

    def _require_credentials(self) -> None:
        if not self.credentials_present():
            raise ProviderAuthError(
                "alpaca: SPT_ALPACA_KEY_ID / SPT_ALPACA_SECRET_KEY are not set"
            )

    def _headers(self) -> dict[str, str]:
        return {
            "APCA-API-KEY-ID": self._key_id,
            "APCA-API-SECRET-KEY": self._secret,
            "accept": "application/json",
        }

    async def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0))
        return self._client

    # -- lifecycle -----------------------------------------------------
    async def connect(self) -> None:
        if not self.credentials_present():
            self.set_status(DataStatus.UNAVAILABLE, "credentials missing")
            raise ProviderAuthError("alpaca: credentials missing")
        if not self._subscriptions:
            self.set_status(DataStatus.OFFLINE, "no subscriptions")
            self._connected = False
            return
        self._connected = True
        self.set_status(DataStatus.PARTIAL, "IEX stream armed")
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
        try:
            response = await client.get(f"{REST_BASE}/v2/clock", headers=self._headers())
        except httpx.HTTPError as exc:
            self.set_status(DataStatus.OFFLINE, f"clock failed: {exc.__class__.__name__}")
            return self.get_provider_status()
        if response.status_code in (401, 403):
            self.set_status(DataStatus.UNAVAILABLE, "credentials rejected")
        elif response.status_code == 429:
            self.set_status(DataStatus.PARTIAL, "rate limited")
        elif response.status_code >= 400:
            self.set_status(DataStatus.OFFLINE, f"clock HTTP {response.status_code}")
        else:
            self.set_status(DataStatus.PARTIAL if self._connected else DataStatus.OFFLINE, "reachable")
        return self.get_provider_status()

    # -- symbols -------------------------------------------------------
    async def get_available_symbols(self) -> list[str]:
        if not self.credentials_present():
            return []
        client = await self._http()
        response = await client.get(
            f"{REST_BASE}/v2/assets",
            params={"status": "active", "asset_class": "us_equity"},
            headers=self._headers(),
        )
        if response.status_code in (401, 403):
            raise ProviderAuthError("alpaca: credentials rejected")
        response.raise_for_status()
        active = {item.get("symbol", "").upper() for item in response.json()}
        out: list[str] = []
        for instrument in self.catalog.all():
            mapping = instrument.mapping(self.provider_id)
            if mapping and mapping.source_symbol.upper() in active:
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
        self._require_credentials()
        if timeframe not in self.capabilities.timeframes:
            raise ProviderUnavailable(f"alpaca does not serve {timeframe.value} bars")
        mapping = self.catalog.mapping_for(symbol, self.provider_id)
        client = await self._http()
        collected: list[Candle] = []
        page_token: str | None = None
        while len(collected) < limit:
            params: dict[str, Any] = {
                "symbols": mapping.source_symbol,
                "timeframe": BAR_TIMEFRAMES[timeframe],
                "limit": min(limit - len(collected), MAX_BARS_PER_PAGE),
                "feed": FEED,
                "adjustment": "raw",
            }
            if start is not None:
                params["start"] = start.astimezone(UTC).isoformat().replace("+00:00", "Z")
            if end is not None:
                params["end"] = end.astimezone(UTC).isoformat().replace("+00:00", "Z")
            if page_token:
                params["page_token"] = page_token
            response = await client.get(
                f"{REST_BASE}/v2/stocks/bars", params=params, headers=self._headers()
            )
            if response.status_code == 429:
                retry = response.headers.get("retry-after")
                raise ProviderRateLimited("alpaca bars rate limited", float(retry) if retry else None)
            if response.status_code in (401, 403):
                raise ProviderAuthError("alpaca: credentials rejected")
            response.raise_for_status()
            body = response.json()
            for bar in body.get("bars", {}).get(mapping.source_symbol, []):
                open_time = _parse_iso(bar["t"])
                collected.append(
                    Candle(
                        provider=self.provider_id,
                        symbol=symbol,
                        asset_class=self.catalog.require(symbol).asset_class,
                        timeframe=timeframe,
                        open_time=open_time,
                        close_time=timeframe.bucket_end(open_time),
                        open=_price(bar["o"], "open"),
                        high=_price(bar["h"], "high"),
                        low=_price(bar["l"], "low"),
                        close=_price(bar["c"], "close"),
                        volume=to_decimal(bar.get("v"), field="volume"),
                        volume_type=VolumeType.TRADE,
                        is_closed=True,
                        data_status=DataStatus.PARTIAL,
                        source_metadata={"provider": "alpaca", "feed": FEED, "venue": "IEX"},
                    )
                )
            page_token = body.get("next_page_token")
            if not page_token:
                break
        return collected[:limit]

    # -- normalization -------------------------------------------------
    def normalize_event(self, raw: Any) -> list[Tick]:
        payload = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
        items = payload if isinstance(payload, list) else [payload]
        received = datetime.now(tz=UTC)
        out: list[Tick] = []
        for item in items:
            if not isinstance(item, dict):
                raise ProviderUnavailable("alpaca payload is not an object")
            kind = item.get("T")
            if kind == "error":
                raise ProviderUnavailable(f"alpaca stream error: {item.get('msg')}")
            source = str(item.get("S", ""))
            if not source or kind == "success" or kind == "subscription":
                continue
            instrument = self.catalog.resolve(self.provider_id, source)
            if kind == "t":
                out.append(
                    Tick(
                        event_id=f"alpaca:t:{item.get('i')}",
                        provider=self.provider_id,
                        symbol=instrument.symbol,
                        source_symbol=source,
                        asset_class=instrument.asset_class,
                        exchange_or_broker=str(item.get("x", "IEX")),
                        event_timestamp=_parse_iso(item["t"]),
                        received_timestamp=received,
                        last_price=to_decimal(item["p"], field="price"),
                        volume=to_decimal(item.get("s"), field="size"),
                        volume_type=VolumeType.TRADE,
                        data_status=DataStatus.PARTIAL,
                        metadata={"conditions": item.get("c"), "feed": FEED},
                    )
                )
            elif kind == "q":
                out.append(
                    Tick(
                        event_id=f"alpaca:q:{item.get('S')}:{item.get('t')}:{item.get('bx')}",
                        provider=self.provider_id,
                        symbol=instrument.symbol,
                        source_symbol=source,
                        asset_class=instrument.asset_class,
                        exchange_or_broker=str(item.get("bx", "IEX")),
                        event_timestamp=_parse_iso(item["t"]),
                        received_timestamp=received,
                        bid=to_decimal(item.get("bp"), field="bid"),
                        ask=to_decimal(item.get("ap"), field="ask"),
                        volume_type=VolumeType.NONE,
                        data_status=DataStatus.PARTIAL,
                        metadata={"bid_size": item.get("bs"), "ask_size": item.get("as"), "feed": FEED},
                    )
                )
            elif kind == "b":
                # A bar arrives pre-aggregated; it is not a tick, so it is not
                # turned into one. ``normalize_candle`` handles it instead.
                continue
            else:
                raise ProviderUnavailable(f"alpaca payload kind {kind!r} is not handled")
        if out:
            self.mark_event()
        return out

    def normalize_candle(self, raw: Any) -> Candle | None:
        payload = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
        items = payload if isinstance(payload, list) else [payload]
        for item in items:
            if isinstance(item, dict) and item.get("T") == "b":
                instrument = self.catalog.resolve(self.provider_id, str(item["S"]))
                return Candle(
                    provider=self.provider_id,
                    symbol=instrument.symbol,
                    asset_class=instrument.asset_class,
                    timeframe=Timeframe.M1,  # stream bars are 1-minute
                    open_time=_parse_iso(item["t"]),
                    close_time=Timeframe.M1.bucket_end(_parse_iso(item["t"])),
                    open=_price(item["o"], "open"),
                    high=_price(item["h"], "high"),
                    low=_price(item["l"], "low"),
                    close=_price(item["c"], "close"),
                    volume=to_decimal(item.get("v"), field="volume"),
                    volume_type=VolumeType.TRADE,
                    is_closed=True,
                    data_status=DataStatus.PARTIAL,
                    source_metadata={"provider": "alpaca", "feed": FEED},
                )
        return None

    # -- streaming -----------------------------------------------------
    async def stream(self) -> AsyncIterator[Any]:
        self._require_credentials()
        connect = self._ws_connect
        if connect is None:  # pragma: no cover - real socket
            import websockets

            connect = websockets.connect
        trades = [
            self.catalog.mapping_for(sym, self.provider_id).source_symbol
            for sym in self._subscriptions
        ]
        if not trades:
            raise ProviderUnavailable("alpaca: nothing subscribed")
        async with connect(WS_URL) as socket:
            self._ws = socket
            first = json.loads(await socket.recv())
            if any(item.get("T") == "error" for item in first):
                raise ProviderAuthError(str(first))
            await socket.send(
                json.dumps(
                    {
                        "action": "auth",
                        "key": self._key_id,
                        "secret": self._secret,
                    }
                )
            )
            auth = json.loads(await socket.recv())
            if any(item.get("T") == "error" for item in auth):
                raise ProviderAuthError(str(auth))
            await socket.send(json.dumps({"action": "subscribe", "trades": trades, "quotes": trades}))
            self.set_status(DataStatus.PARTIAL, "IEX stream open")
            self.mark_heartbeat()
            async for message in socket:
                self.mark_heartbeat()
                yield message


def _parse_iso(value: str) -> datetime:
    """RFC3339 with nanosecond precision, as Alpaca sends it."""
    text = value.replace("Z", "+00:00")
    if "." in text:
        head, _, tail = text.partition(".")
        digits = "".join(ch for ch in tail if ch.isdigit())[:6]
        offset = tail[len(digits) :] if len(tail) > len(digits) else ""
        text = f"{head}.{digits}{offset}" if digits else head + (offset or "")
        if not any(ch in text[19:] for ch in "+-"):
            text += "+00:00"
    parsed = datetime.fromisoformat(text)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
