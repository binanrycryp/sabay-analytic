"""Yahoo Finance adapter — the key-free fallback for FX, metals and indices.

Why this exists: the streaming providers cover crypto (Binance), US equities
(Alpaca), CFDs (BiQuote) and history (Twelve Data), but the desk's own symbols
XAUUSD / EURUSD / GBPUSD / NAS100 / USO live on Yahoo's chart endpoint. Without
this adapter those instruments could only be served by the legacy feed, outside
the canonical contract.

What it honestly is:

* **REST only.** There is no public Yahoo stream, so `stream()` refuses instead of
  pretending. `stream_supported=False` tells the gateway and the UI the truth.
* **Delayed.** The entitlement is `DELAYED` for every symbol, because Yahoo does
  not guarantee a delay bound per venue. `GC=F` is also the COMEX front month,
  not spot XAU/USD, and `^NDX` is the cash index — the catalog notes say so.
* **No volume guarantees.** Yahoo reports a volume field for many instruments and
  nothing for others; a missing value stays `None` instead of becoming zero.

No API key, no login, no scraping of a browser page: it is the documented
`/v8/finance/chart` JSON endpoint used by the public chart widget.
"""

from __future__ import annotations

import contextlib
import time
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
    Timeframe,
    VolumeType,
    from_epoch_ms,
)

# Yahoo's own interval names, and the span we ask for to fill `limit` bars.
INTERVALS: dict[Timeframe, str] = {
    Timeframe.M1: "1m",
    Timeframe.M5: "5m",
    Timeframe.M15: "15m",
    Timeframe.M30: "30m",
    Timeframe.H1: "60m",
    Timeframe.H4: "60m",  # aggregated below from hourly bars
    Timeframe.D1: "1d",
    Timeframe.W1: "1wk",
    Timeframe.MO1: "1mo",
}

# How far back to ask, per timeframe. Yahoo caps intraday history window lengths.
# Yahoo rejects (HTTP 422) intraday requests that reach too far back.
RANGES: dict[Timeframe, str] = {
    Timeframe.M1: "5d",
    Timeframe.M5: "1mo",
    Timeframe.M15: "1mo",
    Timeframe.M30: "1mo",
    Timeframe.H1: "1y",
    Timeframe.H4: "2y",
    Timeframe.D1: "5y",
    Timeframe.W1: "10y",
    Timeframe.MO1: "20y",
}

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class YahooProvider(BaseMarketDataProvider):
    capabilities = ProviderCapabilities(
        provider_id="yahoo",
        display_name="Yahoo Finance (chart feed)",
        docs_url="https://query1.finance.yahoo.com/v8/finance/chart/",
        asset_classes=(
            AssetClass.METAL,
            AssetClass.FX,
            AssetClass.INDEX,
            AssetClass.ENERGY,
            AssetClass.EQUITY,
            AssetClass.CRYPTO,
        ),
        event_types=(EventType.CANDLE_CLOSED,),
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
        subscription_limit=0,
        historical_max_bars=1000,
        historical_limit_note="Yahoo returns a fixed window per range; older bars need a longer range.",
        realtime_notes="No public stream: history is polled. Expect a delay, and futures/index symbols are not spot.",
        entitlement_default=DataStatus.DELAYED,
        entitlement_note=(
            "Yahoo Finance chart feed. Delay is not guaranteed and differs by venue; "
            "GC=F is the COMEX front month, not spot XAU/USD, and ^NDX is the cash index."
        ),
        stream_supported=False,
    )

    def __init__(
        self,
        catalog: InstrumentCatalog,
        *,
        client: httpx.AsyncClient | None = None,
        clock: Any = None,
    ) -> None:
        super().__init__(catalog)
        self._client = client
        self._owned = client is None
        # Yahoo throttles by IP. Without a local cooldown, a 5-second chart poll
        # turns one 429 into a permanent 429 for every symbol on the machine.
        self._clock: Any = clock or time.monotonic
        self._blocked_until: float = 0.0
        self._blocked_reason: str = ""

    # -- lifecycle ------------------------------------------------------
    def credentials_present(self) -> bool:
        return True  # key-free by design

    async def connect(self) -> None:
        self._connected = True
        self.set_status(DataStatus.DELAYED, "polled chart feed (no stream)")

    async def disconnect(self) -> None:
        self._connected = False
        self.set_status(DataStatus.OFFLINE, "disconnected")

    async def health_check(self):
        return self.get_provider_status()

    async def get_available_symbols(self) -> list[str]:
        return self.catalog.symbols_for(self.provider_id)

    # -- transport ------------------------------------------------------
    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(12.0, connect=6.0),
                headers={"User-Agent": DEFAULT_UA, "Accept": "application/json"},
                follow_redirects=True,
            )
        return self._client

    def _cooldown_left(self) -> float:
        return max(0.0, self._blocked_until - float(self._clock()))

    async def _get_chart(self, source_symbol: str, timeframe: Timeframe) -> dict[str, Any]:
        remaining = self._cooldown_left()
        if remaining > 0:
            raise ProviderRateLimited(
                f"yahoo cooling down for {remaining:.0f}s after {self._blocked_reason or 'throttling'}",
                retry_after_seconds=remaining,
            )
        params = {
            "interval": INTERVALS[timeframe],
            "range": RANGES[timeframe],
            "includePrePost": "false",
            "events": "div,splits",
        }
        last_error: Exception | None = None
        # query1 throttles aggressively; query2 is the same data behind another host.
        for host in ("https://query2.finance.yahoo.com", "https://query1.finance.yahoo.com"):
            try:
                response = await self._http().get(
                    f"{host}/v8/finance/chart/{source_symbol}", params=params
                )
            except httpx.HTTPError as exc:  # network-level
                last_error = exc
                continue
            if response.status_code == 429:
                retry_after = 30.0
                header = response.headers.get("retry-after")
                if header:
                    with contextlib.suppress(ValueError):
                        retry_after = max(5.0, float(header))
                self._blocked_until = float(self._clock()) + retry_after
                self._blocked_reason = "HTTP 429"
                self.set_status(DataStatus.STALE, f"throttled by Yahoo; retrying in {retry_after:.0f}s")
                raise ProviderRateLimited("yahoo throttled the request", retry_after_seconds=retry_after)
            if response.status_code >= 500:
                last_error = ProviderUnavailable(f"yahoo returned {response.status_code}")
                continue
            if response.status_code != 200:
                raise ProviderUnavailable(f"yahoo returned {response.status_code} for {source_symbol}")
            try:
                return response.json()
            except ValueError as exc:
                raise ProviderUnavailable("yahoo returned a non-JSON body") from exc
        raise ProviderUnavailable(f"yahoo unreachable: {last_error}")

    # -- history --------------------------------------------------------
    async def get_historical_candles(
        self,
        symbol: str,
        timeframe: Timeframe,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 500,
    ) -> list[Candle]:
        mapping = self.catalog.mapping_for(symbol, self.provider_id)
        body = await self._get_chart(mapping.source_symbol, timeframe)
        result = (body.get("chart") or {}).get("result") or []
        if not result:
            error = (body.get("chart") or {}).get("error") or {}
            raise ProviderUnavailable(
                f"yahoo has no data for {mapping.source_symbol}: {error.get('description', 'empty result')}"
            )

        payload = result[0]
        stamps = payload.get("timestamp") or []
        quotes = ((payload.get("indicators") or {}).get("quote") or [{}])[0]
        opens, highs, lows, closes = (
            quotes.get("open") or [],
            quotes.get("high") or [],
            quotes.get("low") or [],
            quotes.get("close") or [],
        )
        volumes = quotes.get("volume") or []

        raw: list[tuple[datetime, Decimal, Decimal, Decimal, Decimal, Decimal | None]] = []
        for index, stamp in enumerate(stamps):
            try:
                o = opens[index]
                h = highs[index]
                low = lows[index]
                c = closes[index]
            except IndexError:
                continue
            if None in (o, h, low, c):
                continue  # Yahoo writes nulls for missing bars; never interpolate
            volume = volumes[index] if index < len(volumes) else None
            raw.append(
                (
                    # Yahoo stamps the last trade inside the bucket, not its start;
                    # floor it so buckets line up with every other provider.
                    timeframe.bucket_start(from_epoch_ms(stamp * 1000)),
                    Decimal(str(o)),
                    Decimal(str(h)),
                    Decimal(str(low)),
                    Decimal(str(c)),
                    Decimal(str(volume)) if volume is not None else None,
                )
            )

        if timeframe is Timeframe.H4:
            raw = _aggregate(raw, 4)
        raw.sort(key=lambda row: row[0])
        # Several source stamps can floor onto the same bucket; keep the last one.
        deduped: list[tuple[datetime, Decimal, Decimal, Decimal, Decimal, Decimal | None]] = []
        for row in raw:
            if deduped and deduped[-1][0] == row[0]:
                deduped[-1] = row
            else:
                deduped.append(row)
        raw = deduped

        now = datetime.now(tz=UTC)
        candles: list[Candle] = []
        for open_time, o, h, low, c, volume in raw:
            close_time = timeframe.bucket_end(open_time)
            closed = close_time <= now
            if not closed:
                continue  # a forming bar is not history
            if start is not None and open_time < start:
                continue
            if end is not None and open_time > end:
                continue
            candles.append(
                Candle(
                    provider=self.provider_id,
                    symbol=symbol,
                    asset_class=self.catalog.require(symbol).asset_class,
                    timeframe=timeframe,
                    open_time=open_time,
                    close_time=close_time,
                    open=o,
                    high=h,
                    low=low,
                    close=c,
                    volume=volume,
                    volume_type=VolumeType.TRADE if volume is not None else VolumeType.NONE,
                    # Every bar that survived the `if not closed: continue` guard above
                    # is a finished bar. Leaving this at the schema default (False) made
                    # the engine bridge refuse the whole series as "no closed bars".
                    is_closed=True,
                    data_status=DataStatus.DELAYED,
                    source_metadata={
                        "via": "yahoo chart",
                        "source_symbol": mapping.source_symbol,
                        "exchange": payload.get("meta", {}).get("fullExchangeName"),
                        "instrument_type": payload.get("meta", {}).get("instrumentType"),
                    },
                )
            )

        self.mark_event()
        self._blocked_until = 0.0
        self.set_status(DataStatus.DELAYED, "polled chart feed (no stream)")
        # The caller asked for the newest N bars, not the first N of the window.
        return candles[-max(1, limit) :]

    # -- realtime -------------------------------------------------------
    def normalize_event(self, raw: Any) -> list:
        raise ProviderUnavailable(
            "yahoo has no streaming endpoint; use the candle endpoint or another provider"
        )

    async def stream(self):  # pragma: no cover - documented refusal
        raise ProviderUnavailable("yahoo is a polled source, not a stream")
        yield  # keeps this an async generator for type checkers


def _aggregate(
    rows: list[tuple[datetime, Decimal, Decimal, Decimal, Decimal, Decimal | None]], factor: int
) -> list[tuple[datetime, Decimal, Decimal, Decimal, Decimal, Decimal | None]]:
    """Fold 1h bars into 4h buckets aligned to UTC midnight."""
    buckets: dict[datetime, list[tuple[Decimal, Decimal, Decimal, Decimal, Decimal | None]]] = {}
    folds: list[tuple[datetime, Decimal, Decimal, Decimal, Decimal, Decimal | None]] = []
    for open_time, o, h, low, c, v in rows:
        key = open_time.replace(hour=(open_time.hour // factor) * factor, minute=0, second=0, microsecond=0)
        buckets.setdefault(key, []).append((o, h, low, c, v))

    folded = folds
    for key in sorted(buckets):
        group = buckets[key]
        volumes = [row[4] for row in group if row[4] is not None]
        folded.append(
            (
                key,
                group[0][0],
                max(row[1] for row in group),
                min(row[2] for row in group),
                group[-1][3],
                Decimal(sum(volumes)) if volumes else None,
            )
        )
    return folded


__all__ = ["INTERVALS", "RANGES", "YahooProvider"]
