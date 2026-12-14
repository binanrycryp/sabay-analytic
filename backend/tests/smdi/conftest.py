"""Deterministic fixtures for the market data tests.

No test in this package touches a live provider. Prices, timestamps and provider
payloads are all fixtures; sockets are replaced by scripted fakes.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterable
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.smdi.base import BaseMarketDataProvider, ProviderCapabilities
from app.smdi.catalog import DEFAULT_CATALOG, InstrumentCatalog, ProviderMapping
from app.smdi.ingest import EventBus, IngestionRunner
from app.smdi.schemas import (
    AssetClass,
    DataStatus,
    EventType,
    Tick,
    Timeframe,
    VolumeType,
)
from app.smdi.service import MarketDataService

T0 = datetime(2024, 5, 6, 12, 0, tzinfo=UTC)  # a Monday


FIXTURE_SYMBOLS = ("XAUUSD", "BTCUSDT", "ETHUSDT", "AAPL")


@pytest.fixture()
def catalog() -> InstrumentCatalog:
    """A private copy of the real catalog plus a ``fake`` provider mapping.

    The copy matters: an "unverified" broker mapping is upgraded at runtime and
    that must never leak into another test.
    """
    cat = DEFAULT_CATALOG.clone()
    for symbol in FIXTURE_SYMBOLS:
        instrument = cat.require(symbol)
        entitlement = DataStatus.PARTIAL if instrument.symbol == "AAPL" else DataStatus.LIVE
        cat.add_provider_mapping(
            symbol,
            ProviderMapping(
                provider="fake",
                source_symbol=instrument.symbol,
                exchange_or_broker="fixture",
                entitlement=entitlement,
                notes="Test fixture; not a real venue.",
            ),
        )
    return cat


def make_tick(
    *,
    symbol: str = "XAUUSD",
    price: str | None = "2000.00",
    ts: datetime | None = None,
    provider: str = "fake",
    volume: str | None = None,
    volume_type: VolumeType = VolumeType.NONE,
    bid: str | None = None,
    ask: str | None = None,
    event_id: str | None = None,
    asset_class: AssetClass = AssetClass.METAL,
) -> Tick:
    moment = ts or T0
    return Tick(
        event_id=event_id or f"{provider}:{symbol}:{int(moment.timestamp())}:{price}",
        provider=provider,
        symbol=symbol,
        source_symbol=symbol,
        asset_class=asset_class,
        exchange_or_broker="test",
        event_timestamp=moment,
        received_timestamp=moment,
        bid=Decimal(bid) if bid is not None else None,
        ask=Decimal(ask) if ask is not None else None,
        last_price=Decimal(price) if price is not None else None,
        volume=Decimal(volume) if volume is not None else None,
        volume_type=volume_type,
        data_status=DataStatus.LIVE,
    )


class FakeProvider(BaseMarketDataProvider):
    """Scripted provider: replays canned payloads, then stops or raises."""

    capabilities = ProviderCapabilities(
        provider_id="fake",
        display_name="Fake provider",
        docs_url="https://example.invalid",
        asset_classes=(AssetClass.METAL, AssetClass.CRYPTO),
        event_types=(EventType.TICK, EventType.CANDLE_CLOSED),
        timeframes=tuple(Timeframe),
        auth_required=False,
        credential_env=(),
        subscription_limit=4,
        historical_max_bars=500,
        historical_limit_note="fixture",
        realtime_notes="fixture",
        entitlement_default=DataStatus.LIVE,
        entitlement_note="fixture feed, not real",
    )

    def __init__(
        self,
        catalog: InstrumentCatalog,
        *,
        payloads: Iterable = (),
        history: list | None = None,
        fail_times: int = 0,
        raise_auth: bool = False,
    ) -> None:
        super().__init__(catalog)
        self.payloads = list(payloads)
        self.history = history or []
        self.fail_times = fail_times
        self.raise_auth = raise_auth
        self.connect_calls = 0
        self.disconnect_calls = 0

    async def connect(self) -> None:
        self.connect_calls += 1
        if self.raise_auth:
            from app.smdi.base import ProviderAuthError

            raise ProviderAuthError("bad key")
        if self.fail_times > 0:
            self.fail_times -= 1
            raise RuntimeError("socket refused")
        self._connected = True
        self.set_status(DataStatus.LIVE, "fixture connected")

    async def disconnect(self) -> None:
        self.disconnect_calls += 1
        self._connected = False
        self.set_status(DataStatus.OFFLINE, "fixture disconnected")

    async def health_check(self):
        return self.get_provider_status()

    async def get_available_symbols(self) -> list[str]:
        return ["XAUUSD", "BTCUSDT"]

    async def get_historical_candles(self, symbol, timeframe, *, start=None, end=None, limit=500):
        return [c for c in self.history if c.symbol == symbol and c.timeframe is timeframe][:limit]

    def normalize_event(self, raw):
        if isinstance(raw, Tick):
            self.mark_event()
            return [raw]
        raise ValueError("unsupported fixture payload")

    async def stream(self) -> AsyncIterator[object]:
        for payload in self.payloads:
            await asyncio.sleep(0)
            yield payload


@pytest.fixture()
def fake_provider(catalog: InstrumentCatalog) -> FakeProvider:
    return FakeProvider(catalog)


@pytest.fixture()
def service(fake_provider: FakeProvider, catalog: InstrumentCatalog) -> MarketDataService:
    svc = MarketDataService(catalog=catalog, persist_closed=False)
    svc.install(fake_provider)
    return svc


@pytest.fixture()
def runner_factory(catalog: InstrumentCatalog):
    def build(provider: FakeProvider, **kwargs) -> IngestionRunner:
        bus = EventBus(maxsize=8)
        return IngestionRunner(provider=provider, bus=bus, sleep=_no_sleep, **kwargs)

    return build


async def _no_sleep(_seconds: float) -> None:
    await asyncio.sleep(0)
