"""Binance Spot adapter (public market data, no credentials).

Endpoints used (all public, no key):
  REST klines : GET  https://data-api.binance.vision/api/v3/klines
  REST ticker : GET  https://data-api.binance.vision/api/v3/ticker/24hr
  Streams     : wss://stream.binance.com:9443/stream?streams=...

Message formats handled (``normalize_event``):
  raw trade            ``{"e":"trade","E","s","t","p","q","T"}``
  aggregate trade      ``{"e":"aggTrade", ...}``
  kline                ``{"e":"kline","k":{"t","T","o","h","l","c","v","x",...}}``
  combined wrapper      ``{"stream": "...", "data": {...}}``

Operational facts encoded here:
* The server pings every 20 s and drops a socket that has been silent for 60 s;
  ``websockets`` replies to pings automatically, and the ingestion loop treats a
  silent socket as stale.
* A single connection is valid for at most 24 h, so the runner reconnects on a
  timer even when the socket looks healthy.
* ``BTCUSDT`` here is Binance spot — a single venue, not a global composite.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx

from app.smdi.base import (
    BaseMarketDataProvider,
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

REST_BASE = "https://data-api.binance.vision"
WS_BASE = "wss://stream.binance.com:9443/stream"

#: canonical timeframe → Binance interval
INTERVALS: dict[Timeframe, str] = {
    Timeframe.M1: "1m",
    Timeframe.M5: "5m",
    Timeframe.M15: "15m",
    Timeframe.M30: "30m",
    Timeframe.H1: "1h",
    Timeframe.H4: "4h",
    Timeframe.D1: "1d",
    Timeframe.W1: "1w",
    Timeframe.MO1: "1M",
}

INTERVAL_TIMEFRAMES = {v: k for k, v in INTERVALS.items()}

MAX_KLINES = 1000


def _price(value: Any, field: str) -> Decimal:
    """A required price: missing input is a provider fault, not a zero."""
    parsed = to_decimal(value, field=field)
    if parsed is None:
        raise ProviderUnavailable(f"{field} is missing from the provider payload")
    return parsed


class BinanceProvider(BaseMarketDataProvider):
    capabilities = ProviderCapabilities(
        provider_id="binance",
        display_name="Binance Spot (public market data)",
        docs_url="https://developers.binance.com/docs/binance-spot-api-docs/web-socket-streams",
        asset_classes=(AssetClass.CRYPTO,),
        event_types=(EventType.TICK, EventType.CANDLE_UPDATE, EventType.CANDLE_CLOSED),
        timeframes=(
            Timeframe.M1,
            Timeframe.M5,
            Timeframe.M15,
            Timeframe.M30,
            Timeframe.H1,
            Timeframe.H4,
            Timeframe.D1,
            Timeframe.W1,
            Timeframe.MO1,
        ),
        auth_required=False,
        credential_env=(),
        subscription_limit=200,
        historical_max_bars=MAX_KLINES,
        historical_limit_note="Klines endpoint returns at most 1000 bars per request; paginate with startTime.",
        realtime_notes=(
            "Public spot streams. A socket is force-closed after 24h and after 60s "
            "of silence; the runner reconnects on both conditions."
        ),
        entitlement_default=DataStatus.LIVE,
        entitlement_note="Single-venue Binance spot price. Not a consolidated market price.",
    )

    def __init__(
        self,
        catalog: InstrumentCatalog,
        *,
        client: httpx.AsyncClient | None = None,
        ws_connect: Any | None = None,
    ) -> None:
        super().__init__(catalog)
        self._client = client
        self._owns_client = client is None
        self._ws_connect = ws_connect
        self._ws: Any | None = None

    # -- http ----------------------------------------------------------
    async def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0))
        return self._client

    # -- lifecycle -----------------------------------------------------
    async def connect(self) -> None:
        if not self._subscriptions:
            self.set_status(DataStatus.OFFLINE, "no subscriptions")
            self._connected = False
            return
        self._connected = True
        self.set_status(DataStatus.LIVE, "streaming")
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
        client = await self._http()
        try:
            response = await client.get(f"{REST_BASE}/api/v3/ping")
        except httpx.HTTPError as exc:
            self.set_status(DataStatus.OFFLINE, f"ping failed: {exc.__class__.__name__}")
            return self.get_provider_status()
        if response.status_code == 429:
            self.set_status(DataStatus.PARTIAL, "rate limited by Binance")
        elif response.status_code >= 400:
            self.set_status(DataStatus.OFFLINE, f"ping HTTP {response.status_code}")
        else:
            self.set_status(DataStatus.LIVE if self._connected else DataStatus.OFFLINE, "reachable")
        return self.get_provider_status()

    # -- symbols -------------------------------------------------------
    async def get_available_symbols(self) -> list[str]:
        """Only symbols this adapter is configured for *and* Binance lists."""
        client = await self._http()
        try:
            response = await client.get(f"{REST_BASE}/api/v3/exchangeInfo")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"Binance exchangeInfo failed: {exc}") from exc
        listed = {
            item.get("symbol", "").upper()
            for item in response.json().get("symbols", [])
            if item.get("status") == "TRADING"
        }
        available: list[str] = []
        for instrument in self.catalog.by_asset_class(AssetClass.CRYPTO):
            mapping = instrument.mapping(self.provider_id)
            if mapping and mapping.source_symbol.upper() in listed:
                available.append(instrument.symbol)
        return available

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
        if timeframe not in self.capabilities.timeframes:
            raise ProviderUnavailable(f"binance does not serve {timeframe.value} candles")
        mapping = self.catalog.mapping_for(symbol, self.provider_id)
        client = await self._http()
        params: dict[str, Any] = {
            "symbol": mapping.source_symbol,
            "interval": INTERVALS[timeframe],
            "limit": min(max(limit, 1), MAX_KLINES),
        }
        if start is not None:
            params["startTime"] = int(start.timestamp() * 1000)
        if end is not None:
            params["endTime"] = int(end.timestamp() * 1000)
        response = await client.get(f"{REST_BASE}/api/v3/klines", params=params)
        if response.status_code == 429:
            retry = response.headers.get("retry-after")
            raise ProviderRateLimited("binance klines rate limited", float(retry) if retry else None)
        response.raise_for_status()
        rows = response.json()
        if not isinstance(rows, list):
            raise ProviderUnavailable("binance returned an unexpected klines payload")

        out: list[Candle] = []
        now_ms = datetime.now(tz=UTC).timestamp() * 1000
        for row in rows:
            # [openTime, open, high, low, close, volume, closeTime, ...]
            open_ms, close_ms = int(row[0]), int(row[6])
            out.append(
                Candle(
                    provider=self.provider_id,
                    symbol=symbol,
                    asset_class=AssetClass.CRYPTO,
                    timeframe=timeframe,
                    open_time=from_epoch_ms(open_ms),
                    close_time=from_epoch_ms(close_ms + 1),
                    open=_price(row[1], "open"),
                    high=_price(row[2], "high"),
                    low=_price(row[3], "low"),
                    close=_price(row[4], "close"),
                    volume=to_decimal(row[5], field="volume"),
                    volume_type=VolumeType.TRADE,
                    is_closed=close_ms < now_ms,
                    data_status=DataStatus.LIVE,
                    source_metadata={"provider": "binance", "venue": "spot", "interval": INTERVALS[timeframe]},
                )
            )
        return out

    # -- normalization -------------------------------------------------
    def normalize_event(self, raw: Any) -> list[Tick]:
        payload = raw
        if isinstance(raw, (str, bytes)):
            payload = json.loads(raw)
        if isinstance(payload, dict) and "data" in payload and "stream" in payload:
            payload = payload["data"]
        if not isinstance(payload, dict):
            raise ProviderUnavailable("binance payload is not an object")

        kind = payload.get("e")
        received = datetime.now(tz=UTC)

        if kind in {"trade", "aggTrade"}:
            source = str(payload["s"])
            instrument = self.catalog.resolve(self.provider_id, source)
            event_id = f"binance:{kind}:{payload.get('t') or payload.get('a')}"
            price = to_decimal(payload["p"], field="price")
            qty = to_decimal(payload["q"], field="qty")
            self.mark_event()
            return [
                Tick(
                    event_id=event_id,
                    provider=self.provider_id,
                    symbol=instrument.symbol,
                    source_symbol=source,
                    asset_class=instrument.asset_class,
                    exchange_or_broker="Binance spot",
                    event_timestamp=from_epoch_ms(int(payload["T"])),
                    received_timestamp=received,
                    last_price=price,
                    volume=qty,
                    volume_type=VolumeType.TRADE,
                    data_status=DataStatus.LIVE,
                    metadata={"trade_id": payload.get("t"), "is_buyer_maker": payload.get("m")},
                )
            ]

        if kind == "bookTicker":
            source = str(payload["s"])
            instrument = self.catalog.resolve(self.provider_id, source)
            self.mark_event()
            return [
                Tick(
                    event_id=f"binance:book:{source}:{payload.get('u')}",
                    provider=self.provider_id,
                    symbol=instrument.symbol,
                    source_symbol=source,
                    asset_class=instrument.asset_class,
                    exchange_or_broker="Binance spot",
                    event_timestamp=received,
                    received_timestamp=received,
                    bid=to_decimal(payload["b"], field="bid"),
                    ask=to_decimal(payload["a"], field="ask"),
                    volume_type=VolumeType.NONE,
                    data_status=DataStatus.LIVE,
                    metadata={"update_id": payload.get("u")},
                )
            ]

        if kind == "24hrTicker":
            source = str(payload["s"])
            instrument = self.catalog.resolve(self.provider_id, source)
            self.mark_event()
            return [
                Tick(
                    event_id=f"binance:ticker:{source}:{payload.get('E')}",
                    provider=self.provider_id,
                    symbol=instrument.symbol,
                    source_symbol=source,
                    asset_class=instrument.asset_class,
                    exchange_or_broker="Binance spot",
                    event_timestamp=from_epoch_ms(int(payload["E"])),
                    received_timestamp=received,
                    last_price=to_decimal(payload["c"], field="close"),
                    volume=to_decimal(payload["v"], field="volume"),
                    volume_type=VolumeType.TRADE,
                    data_status=DataStatus.LIVE,
                    metadata={"window": "24h"},
                )
            ]

        raise ProviderUnavailable(f"binance payload kind {kind!r} is not handled")

    def normalize_candle(self, raw: Any) -> Candle | None:
        payload = raw
        if isinstance(raw, (str, bytes)):
            payload = json.loads(raw)
        if isinstance(payload, dict) and "data" in payload and "stream" in payload:
            payload = payload["data"]
        if not isinstance(payload, dict) or payload.get("e") != "kline":
            return None
        k = payload["k"]
        instrument = self.catalog.resolve(self.provider_id, str(k["s"]))
        timeframe = INTERVAL_TIMEFRAMES.get(str(k["i"]))
        if timeframe is None:
            return None
        open_ms, close_ms = int(k["t"]), int(k["T"])
        closed = bool(k.get("x"))
        return Candle(
            provider=self.provider_id,
            symbol=instrument.symbol,
            asset_class=instrument.asset_class,
            timeframe=timeframe,
            open_time=from_epoch_ms(open_ms),
            close_time=from_epoch_ms(close_ms + 1),
            open=_price(k["o"], "open"),
            high=_price(k["h"], "high"),
            low=_price(k["l"], "low"),
            close=_price(k["c"], "close"),
            volume=to_decimal(k["v"], field="volume"),
            volume_type=VolumeType.TRADE,
            is_closed=closed,
            data_status=DataStatus.LIVE,
            source_metadata={"provider": "binance", "stream": "kline"},
        )

    # -- streaming -----------------------------------------------------
    def _stream_names(self) -> list[str]:
        names: list[str] = []
        for symbol in self._subscriptions:
            mapping = self.catalog.mapping_for(symbol, self.provider_id)
            base = mapping.source_symbol.lower()
            names.append(f"{base}@trade")
            names.append(f"{base}@bookTicker")
        return names

    async def stream(self) -> AsyncIterator[Any]:
        connect = self._ws_connect
        if connect is None:  # pragma: no cover - exercised against the real socket
            import websockets

            connect = websockets.connect
        names = self._stream_names()
        if not names:
            raise ProviderUnavailable("binance: nothing subscribed")
        url = f"{WS_BASE}?streams={'/'.join(names)}"
        async for message in self._iter_socket(connect, url):
            yield message

    async def _iter_socket(self, connect: Any, url: str) -> AsyncIterator[Any]:
        async with connect(url) as socket:
            self._ws = socket
            self.set_status(DataStatus.LIVE, "socket open")
            self.mark_heartbeat()
            async for message in socket:
                if isinstance(message, bytes):
                    message = message.decode("utf-8")
                if message == "ping":
                    await socket.pong()
                    self.mark_heartbeat()
                    continue
                self.mark_heartbeat()
                if isinstance(message, str) and message.startswith('{"result":null,"id":'):
                    continue  # subscription acknowledgement
                yield message
