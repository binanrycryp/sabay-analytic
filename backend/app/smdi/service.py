"""The internal market data service.

This is the only object the rest of the backend talks to. Chart endpoints, the
indicator engines, the risk layer, the AI agent and the backtester all receive
the same normalized records from here, so there is exactly one definition of a
candle in the system.

It does not broadcast all instruments to everyone: subscriptions are reference
counted per (provider, symbol) and the provider is only told to stream a symbol
while at least one consumer wants it.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast

from app.smdi.base import BaseMarketDataProvider, ProviderError, SubscriptionBook
from app.smdi.candles import CandleBuilder, CandleSeries
from app.smdi.catalog import DEFAULT_CATALOG, InstrumentCatalog
from app.smdi.history import HistoryResult, HistoryService
from app.smdi.ingest import EventBus, IngestConfig, IngestionSupervisor
from app.smdi.quality import FreshnessPolicy, detect_gaps
from app.smdi.registry import ProviderRegistry
from app.smdi.schemas import (
    Candle,
    MarketSnapshot,
    Tick,
    Timeframe,
)

log = logging.getLogger("smdi")

#: Every canonical timeframe a builder keeps warm per streamed symbol.
ALL_TIMEFRAMES: tuple[Timeframe, ...] = tuple(Timeframe)


@dataclass(slots=True)
class ServiceStatus:
    started: bool
    providers: list[dict[str, Any]]
    bus: dict[str, int]
    subscriptions: dict[str, int]
    builders: int

    def to_wire(self) -> dict[str, Any]:
        return {
            "started": self.started,
            "providers": self.providers,
            "bus": self.bus,
            "subscriptions": self.subscriptions,
            "builders": self.builders,
        }


@dataclass(slots=True)
class MarketDataService:
    catalog: InstrumentCatalog = field(default_factory=lambda: DEFAULT_CATALOG)
    registry: ProviderRegistry | None = None
    bus: EventBus = field(default_factory=EventBus)
    freshness: FreshnessPolicy = field(default_factory=FreshnessPolicy)
    history: HistoryService | None = None
    supervisor: IngestionSupervisor | None = None
    persist_closed: bool = True

    _builders: dict[tuple[str, str, Timeframe], CandleBuilder] = field(default_factory=dict)
    _series: dict[tuple[str, str, Timeframe], CandleSeries] = field(default_factory=dict)
    _book: SubscriptionBook = field(default_factory=SubscriptionBook)
    _started: bool = False
    _schema_ready: bool = False

    # -- construction ---------------------------------------------------
    def __post_init__(self) -> None:
        if self.registry is None:
            self.registry = ProviderRegistry(catalog=self.catalog)
        if self.history is None:
            self.history = HistoryService(self.registry)
        if self.supervisor is None:
            self.supervisor = IngestionSupervisor(
                bus=self.bus, config=IngestConfig(queue_size=self.bus._maxsize)
            )

    # -- lifecycle ------------------------------------------------------
    def install(self, provider: BaseMarketDataProvider) -> None:
        """Register a provider and wire its callbacks into the builders."""
        self.registry.register(provider)  # type: ignore[union-attr]
        self.supervisor.add(  # type: ignore[union-attr]
            provider, on_tick=self.consume_tick, on_candle=self.consume_candle
        )

    def start(self) -> None:
        if self._started:
            return
        self._ensure_schema()
        self.supervisor.start_all()  # type: ignore[union-attr]
        self._started = True

    async def stop(self) -> None:
        if not self._started:
            return
        await self.supervisor.stop_all()  # type: ignore[union-attr]
        self._started = False

    def _ensure_schema(self) -> None:
        if self._schema_ready:
            return
        try:
            from sqlalchemy import Table

            from app.core.db import engine
            from app.smdi.store import MdCandleRow, MdProviderStateRow

            for model in (MdCandleRow, MdProviderStateRow):
                table = cast(Table, model.__table__)
                table.create(bind=engine, checkfirst=True)
            self._schema_ready = True
        except Exception as exc:  # pragma: no cover - a missing DB must not stop streaming
            log.warning("smdi: schema not created (%s); running without persistence", exc)

    # -- subscriptions --------------------------------------------------
    async def subscribe(
        self,
        symbol: str,
        *,
        timeframes: tuple[Timeframe, ...] = (Timeframe.M1,),
        provider_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Ensure data is flowing for ``symbol``, priming history on first use."""
        provider = self._select(symbol, provider_id, timeframes[0])
        first = self._book.add(symbol)
        if first:
            provider.subscribe([symbol])
            for tf in timeframes:
                self.series(symbol, tf, provider.provider_id)
            await self._prime(symbol, provider, timeframes)
            if any(entry.enabled for entry in self.registry.enabled()):  # type: ignore[union-attr]
                self.supervisor.get(provider.provider_id).start()  # type: ignore[union-attr]
        return self._series_payload(symbol, provider.provider_id, timeframes)

    def unsubscribe(self, symbol: str) -> bool:
        last = self._book.remove(symbol)
        if not last:
            return False
        for entry in self.registry.all():  # type: ignore[union-attr]
            try:
                entry.provider.unsubscribe([symbol])
            except Exception:  # pragma: no cover - unsubscribe is best effort
                continue
        return True

    async def _prime(
        self,
        symbol: str,
        provider: BaseMarketDataProvider,
        timeframes: tuple[Timeframe, ...],
    ) -> None:
        """Load recent history so a chart never opens on an empty canvas."""
        for tf in timeframes:
            if not provider.supports_timeframe(tf):
                continue
            try:
                result = await self.history.candles(  # type: ignore[union-attr]
                    symbol, tf, limit=300, provider_id=provider.provider_id
                )
            except Exception as exc:
                log.info("smdi: no history for %s %s (%s)", symbol, tf.value, exc)
                continue
            series = self.series(symbol, tf, provider.provider_id)
            series.builder.seed_closed(result.candles)
            series.history_loaded = bool(result.candles)
            series.history_source = provider.provider_id
            series.notes = list(result.notes)

    # -- builders -------------------------------------------------------
    def series(self, symbol: str, timeframe: Timeframe, provider_id: str) -> CandleSeries:
        key = (provider_id, symbol, timeframe)
        existing = self._series.get(key)
        if existing is not None:
            return existing
        instrument = self.catalog.require(symbol)
        provider = self.registry.provider(provider_id)  # type: ignore[union-attr]
        builder = CandleBuilder(
            provider=provider_id,
            symbol=symbol,
            asset_class=instrument.asset_class,
            timeframe=timeframe,
            data_status=provider._entitlement_for(symbol),
        )
        series = CandleSeries(builder=builder)
        self._builders[key] = builder
        self._series[key] = series
        return series

    def builder(self, symbol: str, timeframe: Timeframe, provider_id: str) -> CandleBuilder | None:
        return self._builders.get((provider_id, symbol, timeframe))

    # -- ingestion hooks ------------------------------------------------
    def consume_tick(self, tick: Tick) -> None:
        """Fan one normalized tick out to every timeframe's builder."""
        for tf in ALL_TIMEFRAMES:
            series = self._series.get((tick.provider, tick.symbol, tf))
            if series is None:
                continue
            if not self.registry.provider(tick.provider).supports_timeframe(tf):  # type: ignore[union-attr]
                continue
            try:
                emitted = series.builder.process_tick(tick)
            except ValueError:  # pragma: no cover - malformed tick, already validated upstream
                continue
            self._publish(emitted)
        self.bus.publish(tick.to_wire())

    def consume_candle(self, candle: Candle) -> None:
        """A provider closed a bar itself (Binance kline, Alpaca bar)."""
        series = self._series.get((candle.provider, candle.symbol, candle.timeframe))
        if series is not None and candle.is_closed:
            try:
                seeded = series.builder.seed_closed([candle])
                if not seeded:
                    series.builder.apply_correction(candle)
            except (KeyError, ValueError):
                pass
        self._publish([candle])
        self.bus.publish(candle.to_wire())

    def _publish(self, candles: list[Candle]) -> None:
        closed: list[Candle] = []
        for candle in candles:
            self.bus.publish(candle.to_wire())
            if candle.is_closed:
                closed.append(candle)
        if closed and self.persist_closed:
            self._persist(closed)

    def _persist(self, candles: list[Candle]) -> None:  # pragma: no cover - DB side effect
        try:
            from app.core.db import SessionLocal
            from app.smdi.store import save_candles

            with SessionLocal() as session:
                save_candles(session, candles)
                session.commit()
        except Exception as exc:
            log.warning("smdi: candle persistence failed (%s)", exc)

    # -- reads ----------------------------------------------------------
    async def candles(
        self,
        symbol: str,
        timeframe: Timeframe | str,
        *,
        limit: int = 500,
        provider_id: str | None = None,
    ) -> HistoryResult:
        tf = timeframe if isinstance(timeframe, Timeframe) else Timeframe(timeframe)
        return await self.history.candles(  # type: ignore[union-attr]
            symbol, tf, limit=limit, provider_id=provider_id
        )

    def recent_closed(
        self, symbol: str, timeframe: Timeframe, *, provider_id: str | None = None, limit: int = 300
    ) -> list[Candle]:
        provider = self._select(symbol, provider_id, timeframe)
        series = self._series.get((provider.provider_id, symbol, timeframe))
        if series is not None:
            rows = series.builder.closed(limit)
            if rows:
                return rows
        if not self._schema_ready:
            return []
        try:
            from app.core.db import SessionLocal
            from app.smdi.store import load_candles

            with SessionLocal() as session:
                return load_candles(
                    session,
                    symbol=symbol,
                    timeframe=timeframe,
                    provider=provider.provider_id,
                    limit=limit,
                )
        except Exception as exc:  # pragma: no cover
            log.warning("smdi: candle read failed (%s)", exc)
            return []

    def snapshot(
        self, symbols: list[str], *, timeframe: Timeframe = Timeframe.M1
    ) -> list[MarketSnapshot]:
        """One row per (symbol, provider): never merged, never substituted."""
        out: list[MarketSnapshot] = []
        now = datetime.now(tz=UTC)
        for symbol in symbols:
            instrument = self.catalog.require(symbol)
            for provider in self.registry.providers_for(symbol):  # type: ignore[union-attr]
                key = (provider.provider_id, symbol, timeframe)
                series = self._series.get(key)
                entitlement = provider._entitlement_for(symbol)
                status = self.freshness.evaluate(
                    last_event_at=provider.get_provider_status().last_event_at,
                    now=now,
                    connected=provider.get_provider_status().connected,
                    entitlement=entitlement,
                )
                last_tick = None
                if series is not None and series.builder.forming is not None:
                    last_tick = series.builder.forming
                out.append(
                    MarketSnapshot(
                        symbol=symbol,
                        provider=provider.provider_id,
                        asset_class=instrument.asset_class,
                        last=None,
                        candle=last_tick,
                        status=status,
                        entitlement=entitlement,
                    )
                )
        return out

    def status(self) -> ServiceStatus:
        providers = [entry.describe() for entry in self.registry.all()]  # type: ignore[union-attr]
        return ServiceStatus(
            started=self._started,
            providers=providers,
            bus=self.bus.stats.as_dict(),
            subscriptions=dict.fromkeys(self._book.symbols, 1),
            builders=len(self._builders),
        )

    # -- helpers --------------------------------------------------------
    def _select(
        self, symbol: str, provider_id: str | None, timeframe: Timeframe
    ) -> BaseMarketDataProvider:
        try:
            return self.registry.select(symbol, provider_id=provider_id, timeframe=timeframe)  # type: ignore[union-attr]
        except ProviderError as exc:
            raise ProviderError(f"{symbol}: {exc}") from exc

    def _series_payload(
        self, symbol: str, provider_id: str, timeframes: tuple[Timeframe, ...]
    ) -> list[dict[str, Any]]:
        payload: list[dict[str, Any]] = []
        for tf in timeframes:
            series = self._series.get((provider_id, symbol, tf))
            if series is None:
                continue
            payload.append(
                {
                    **series.describe(),
                    "forming": series.builder.forming.to_chart() if series.builder.forming else None,
                    "closed": [c.to_chart() for c in series.builder.closed(60)],
                }
            )
        return payload

    def gaps(self, symbol: str, timeframe: Timeframe, provider_id: str | None = None) -> int:
        provider = self._select(symbol, provider_id, timeframe)
        rows = self.recent_closed(symbol, timeframe, provider_id=provider.provider_id, limit=500)
        return len(detect_gaps(rows, timeframe))


__all__ = ["ALL_TIMEFRAMES", "MarketDataService", "ServiceStatus"]


def build_default_service(*, install_providers: bool = True) -> MarketDataService:
    """Wire the shipped providers. Missing credentials disable a provider rather
    than making it look live."""
    from app.smdi.providers import (
        AlpacaProvider,
        BinanceProvider,
        BiQuoteProvider,
        TwelveDataProvider,
        YahooProvider,
    )

    service = MarketDataService(catalog=DEFAULT_CATALOG)
    if install_providers:
        for provider in (
            BinanceProvider(service.catalog),
            BiQuoteProvider(service.catalog),
            AlpacaProvider(service.catalog),
            TwelveDataProvider(service.catalog),
            YahooProvider(service.catalog),
        ):
            service.install(provider)
    return service
