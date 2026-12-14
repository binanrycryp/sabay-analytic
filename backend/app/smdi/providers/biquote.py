"""BiQuote adapter — initial free prototype feed for FX, metals and indices.

BiQuote publishes a REST API and a SignalR hub (https://api.biquote.io,
https://biquote.io/docs/). Because the exact route and hub-method names depend on
the account tier and are versioned by the provider, this adapter takes them from
configuration instead of hardcoding guesses:

    SPT_BIQUOTE_API_KEY       required
    SPT_BIQUOTE_BASE_URL      default https://api.biquote.io
    SPT_BIQUOTE_SYMBOLS_PATH  default /symbols
    SPT_BIQUOTE_QUOTES_PATH   default /quotes
    SPT_BIQUOTE_CANDLES_PATH  default /candles
    SPT_BIQUOTE_HUB_PATH      default /hub/market
    SPT_BIQUOTE_HUB_METHOD    default SubscribeSymbols
    SPT_BIQUOTE_AUTH_STYLE    header | query   (default header → Authorization: Bearer)

Thre is no invented data here: if the payload shape is not recognised the adapter
raises ``ProviderUnavailable`` and the symbol stays UNAVAILABLE. Symbol mappings
from the catalog are marked ``unverified`` and only become usable after
``get_available_symbols()`` confirms the provider really lists them.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from urllib.parse import urlparse

import httpx

from app.smdi.base import (
    BaseMarketDataProvider,
    ProviderAuthError,
    ProviderCapabilities,
    ProviderRateLimited,
    ProviderUnavailable,
)
from app.smdi.catalog import InstrumentCatalog, ProviderMapping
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

HANDSHAKE = {"protocol": "json", "version": 1}
HUB_TIMEFRAMES: dict[Timeframe, str] = {
    Timeframe.M1: "1m",
    Timeframe.M5: "5m",
    Timeframe.M15: "15m",
    Timeframe.M30: "30m",
    Timeframe.H1: "1h",
    Timeframe.H4: "4h",
    Timeframe.D1: "1d",
    Timeframe.W1: "1w",
    Timeframe.MO1: "1mo",
}


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


def _price(value: Any, field: str) -> Decimal:
    """A required price: missing input is a provider fault, not a zero."""
    parsed = to_decimal(value, field=field)
    if parsed is None:
        raise ProviderUnavailable(f"{field} is missing from the provider payload")
    return parsed


class BiQuoteProvider(BaseMarketDataProvider):
    capabilities = ProviderCapabilities(
        provider_id="biquote",
        display_name="BiQuote (prototype broker feed)",
        docs_url="https://biquote.io/docs/",
        asset_classes=(AssetClass.FX, AssetClass.METAL, AssetClass.ENERGY, AssetClass.INDEX),
        event_types=(EventType.TICK, EventType.CANDLE_UPDATE, EventType.CANDLE_CLOSED),
        timeframes=tuple(HUB_TIMEFRAMES),
        auth_required=True,
        credential_env=("SPT_BIQUOTE_API_KEY",),
        subscription_limit=50,
        historical_max_bars=1000,
        historical_limit_note="Broker history is typically shallow; gaps are reported, never filled.",
        realtime_notes=(
            "SignalR hub. Advertised symbols are not guaranteed to be active; "
            "availability is confirmed per session by discovery."
        ),
        entitlement_default=DataStatus.LIVE,
        entitlement_note="Broker-specific quotes. Not a consolidated multi-venue price.",
    )

    def __init__(
        self,
        catalog: InstrumentCatalog,
        *,
        client: httpx.AsyncClient | None = None,
        ws_connect: Any | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
    ) -> None:
        super().__init__(catalog)
        self._client = client
        self._ws_connect = ws_connect
        self._key = api_key if api_key is not None else os.getenv("SPT_BIQUOTE_API_KEY", "")
        self._base = (base_url or _env("SPT_BIQUOTE_BASE_URL", "https://api.biquote.io")).rstrip("/")
        self._auth_style = _env("SPT_BIQUOTE_AUTH_STYLE", "header").lower()
        self._verified: set[str] = set()
        self._ws: Any | None = None

    # -- config --------------------------------------------------------
    @property
    def symbols_path(self) -> str:
        return _env("SPT_BIQUOTE_SYMBOLS_PATH", "/symbols")

    @property
    def quotes_path(self) -> str:
        return _env("SPT_BIQUOTE_QUOTES_PATH", "/quotes")

    @property
    def candles_path(self) -> str:
        return _env("SPT_BIQUOTE_CANDLES_PATH", "/candles")

    @property
    def hub_path(self) -> str:
        return _env("SPT_BIQUOTE_HUB_PATH", "/hub/market")

    def credentials_present(self) -> bool:
        return bool(self._key)

    def _require_key(self) -> None:
        if not self.credentials_present():
            raise ProviderAuthError("biquote: SPT_BIQUOTE_API_KEY is not set")

    def _request_kwargs(self, params: dict[str, Any] | None = None) -> dict[str, Any]:
        query = dict(params or {})
        headers = {"accept": "application/json"}
        if self._auth_style == "query":
            query["apiKey"] = self._key
        else:
            headers["Authorization"] = f"Bearer {self._key}"
        return {"params": query, "headers": headers}

    async def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=5.0))
        return self._client

    # -- lifecycle -----------------------------------------------------
    async def connect(self) -> None:
        self._require_key()
        if not self._subscriptions:
            self.set_status(DataStatus.OFFLINE, "no subscriptions")
            self._connected = False
            return
        self._connected = True
        self.set_status(DataStatus.LIVE, "hub armed")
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
            response = await client.get(f"{self._base}{self.symbols_path}", **self._request_kwargs())
        except httpx.HTTPError as exc:
            self.set_status(DataStatus.OFFLINE, f"discovery failed: {exc.__class__.__name__}")
            return self.get_provider_status()
        if response.status_code in (401, 403):
            self.set_status(DataStatus.UNAVAILABLE, "credentials rejected")
        elif response.status_code == 429:
            self.set_status(DataStatus.PARTIAL, "rate limited")
        elif response.status_code >= 400:
            self.set_status(DataStatus.OFFLINE, f"discovery HTTP {response.status_code}")
        else:
            self.set_status(DataStatus.LIVE if self._connected else DataStatus.OFFLINE, "reachable")
        return self.get_provider_status()

    # -- discovery -----------------------------------------------------
    async def get_available_symbols(self) -> list[str]:
        """Provider-advertised symbols, mapped back to canonical ones.

        Unmapped provider symbols are ignored (they cannot be shown without a
        canonical identity). Mapped-but-unlisted ones stay unavailable.
        """
        self._require_key()
        client = await self._http()
        response = await client.get(f"{self._base}{self.symbols_path}", **self._request_kwargs())
        if response.status_code in (401, 403):
            raise ProviderAuthError("biquote: credentials rejected")
        if response.status_code == 429:
            raise ProviderRateLimited("biquote: rate limited")
        response.raise_for_status()
        payload = response.json()
        rows = payload.get("data") if isinstance(payload, dict) else payload
        if not isinstance(rows, list):
            raise ProviderUnavailable("biquote: unrecognised symbol payload")

        listed: set[str] = set()
        for row in rows:
            if isinstance(row, str):
                listed.add(row.upper())
            elif isinstance(row, dict):
                for key in ("symbol", "ticker", "code", "name"):
                    value = row.get(key)
                    if isinstance(value, str):
                        listed.add(value.upper())
                        break

        available: list[str] = []
        for symbol in self.catalog.symbols_for(self.provider_id):
            mapping = self.catalog.mapping_for(symbol, self.provider_id)
            if mapping.source_symbol.upper() in listed:
                self._verified.add(symbol)
                available.append(symbol)
        return available

    def is_verified(self, symbol: str) -> bool:
        return symbol in self._verified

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
            raise ProviderUnavailable(f"biquote does not serve {timeframe.value}")
        mapping = self.catalog.mapping_for(symbol, self.provider_id)
        client = await self._http()
        params: dict[str, Any] = {
            "symbol": mapping.source_symbol,
            "interval": HUB_TIMEFRAMES[timeframe],
            "limit": min(limit, self.capabilities.historical_max_bars),
        }
        if start is not None:
            params["from"] = int(start.timestamp() * 1000)
        if end is not None:
            params["to"] = int(end.timestamp() * 1000)
        response = await client.get(
            f"{self._base}{self.candles_path}", **self._request_kwargs(params)
        )
        if response.status_code == 429:
            raise ProviderRateLimited("biquote: rate limited")
        if response.status_code in (401, 403):
            raise ProviderAuthError("biquote: credentials rejected")
        response.raise_for_status()
        payload = response.json()
        rows = payload.get("data") if isinstance(payload, dict) else payload
        if not isinstance(rows, list):
            raise ProviderUnavailable("biquote: unrecognised candle payload")
        out: list[Candle] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            raw_time = row.get("time") or row.get("t") or row.get("openTime")
            if raw_time is None:
                continue
            open_time = _to_datetime(raw_time)
            out.append(
                Candle(
                    provider=self.provider_id,
                    symbol=symbol,
                    asset_class=self.catalog.require(symbol).asset_class,
                    timeframe=timeframe,
                    open_time=open_time,
                    close_time=timeframe.bucket_end(open_time),
                    open=_price(row.get("open", row.get("o")), "open"),
                    high=_price(row.get("high", row.get("h")), "high"),
                    low=_price(row.get("low", row.get("l")), "low"),
                    close=_price(row.get("close", row.get("c")), "close"),
                    volume=to_decimal(row.get("volume", row.get("v")), field="volume"),
                    volume_type=VolumeType.TRADE if row.get("volume", row.get("v")) is not None else VolumeType.NONE,
                    is_closed=True,
                    data_status=DataStatus.LIVE,
                    source_metadata={"provider": "biquote", "broker": mapping.exchange_or_broker},
                )
            )
        out.sort(key=lambda c: c.open_time)
        return out

    # -- normalization -------------------------------------------------
    def normalize_event(self, raw: Any) -> list[Tick]:
        payload = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
        if isinstance(payload, dict) and "arguments" in payload:
            args = payload["arguments"]
            payload = args[0] if isinstance(args, list) and args else payload
        items = payload if isinstance(payload, list) else [payload]
        received = datetime.now(tz=UTC)
        out: list[Tick] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            source = str(item.get("symbol") or item.get("s") or "")
            if not source:
                continue
            instrument = self.catalog.resolve(self.provider_id, source)
            mapping = instrument.mapping(self.provider_id)
            broker: str | None = mapping.exchange_or_broker if mapping else None
            bid = to_decimal(item.get("bid", item.get("b")), field="bid")
            ask = to_decimal(item.get("ask", item.get("a")), field="ask")
            last = to_decimal(item.get("last", item.get("price", item.get("l"))), field="last")
            if bid is None and ask is None and last is None:
                raise ProviderUnavailable("biquote: quote payload carries no price")
            raw_ts = item.get("timestamp") or item.get("time") or item.get("t")
            out.append(
                Tick(
                    event_id=f"biquote:{source}:{raw_ts}",
                    provider=self.provider_id,
                    symbol=instrument.symbol,
                    source_symbol=source,
                    asset_class=instrument.asset_class,
                    exchange_or_broker="BiQuote",
                    event_timestamp=_to_datetime(raw_ts) if raw_ts else received,
                    received_timestamp=received,
                    bid=bid,
                    ask=ask,
                    last_price=last,
                    volume_type=VolumeType.NONE,
                    data_status=DataStatus.LIVE,
                    metadata={"broker": broker},
                )
            )
        if out:
            self.mark_event()
        return out

    # -- streaming (SignalR over websocket) ----------------------------
    def _negotiate_url(self) -> str:
        parsed = urlparse(self._base)
        scheme = "wss" if parsed.scheme == "https" else "ws"
        return f"{scheme}://{parsed.netloc}{self.hub_path}"

    async def stream(self) -> AsyncIterator[Any]:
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
            raise ProviderUnavailable("biquote: nothing subscribed")
        url = f"{self._negotiate_url()}?access_token={self._key}"
        async with connect(url) as socket:
            self._ws = socket
            await socket.send(json.dumps(HANDSHAKE) + "\x1e")
            handshake = await socket.recv()
            if isinstance(handshake, (bytes, bytearray)):
                handshake = handshake.decode("utf-8", "replace")
            payload = str(handshake).strip().strip("\x1e")
            if payload not in ("{}", "null", ""):
                try:
                    body = json.loads(payload)
                except json.JSONDecodeError as exc:  # pragma: no cover - defensive
                    raise ProviderUnavailable("biquote: malformed hub handshake") from exc
                if body.get("error"):
                    raise ProviderAuthError(f"biquote: hub refused handshake ({body['error']})")
            method = _env("SPT_BIQUOTE_HUB_METHOD", "SubscribeSymbols")
            await socket.send(
                json.dumps({"type": 1, "target": method, "arguments": [symbols]}) + "\x1e"
            )
            self.set_status(DataStatus.LIVE, "hub stream open")
            self.mark_heartbeat()
            async for message in socket:
                self.mark_heartbeat()
                text = message.decode("utf-8") if isinstance(message, bytes) else message
                for frame in text.split("\x1e"):
                    if frame.strip():
                        yield frame


def _to_datetime(value: Any) -> datetime:
    """Accept epoch seconds, epoch ms, or ISO text — the three shapes brokers use."""
    if isinstance(value, (int, float)):
        number = float(value)
        if number > 1e11:  # milliseconds
            return from_epoch_ms(number)
        return datetime.fromtimestamp(number, tz=UTC)
    text = str(value).strip()
    if text.isdigit():
        return _to_datetime(int(text))
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def register_verified_mappings(catalog: InstrumentCatalog, symbols: list[str]) -> list[str]:
    """Replace ``unverified`` BiQuote mappings with verified ones after discovery.

    Returns the canonical symbols whose mapping changed.
    """
    changed: list[str] = []
    for symbol in symbols:
        instrument = catalog.get(symbol)
        if instrument is None:
            continue
        mapping = instrument.mapping("biquote")
        if mapping is None or not mapping.unverified:
            continue
        catalog.add_provider_mapping(
            symbol,
            ProviderMapping(
                provider=mapping.provider,
                source_symbol=mapping.source_symbol,
                exchange_or_broker=mapping.exchange_or_broker,
                entitlement=mapping.entitlement,
                notes=f"{mapping.notes} Verified by discovery.".strip(),
                unverified=False,
                lot_size=mapping.lot_size,
            ),
            replace=True,
        )
        changed.append(symbol)
    return changed
