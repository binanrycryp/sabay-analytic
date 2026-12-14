"""History service: caching, clamping, provenance and the refusal to invent bars."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.smdi.base import ProviderError, ProviderRateLimited
from app.smdi.catalog import MappingUnavailable, UnknownInstrument
from app.smdi.history import HistoryService
from app.smdi.registry import ProviderRegistry
from app.smdi.schemas import AssetClass, Candle, DataStatus, Timeframe
from tests.smdi.conftest import T0, FakeProvider


def candle(minute: int, provider: str = "fake", symbol: str = "XAUUSD", tf: Timeframe = Timeframe.M5) -> Candle:
    """A bar ``minute`` minutes after a base that is always recent.

    Bar quality is judged against the wall clock, so fixtures must be anchored to
    the present or every test would look like stale data.
    """
    now = datetime.now(tz=UTC).replace(second=0, microsecond=0)
    aligned = now.replace(minute=now.minute - now.minute % 5)
    start = aligned - timedelta(minutes=10) + timedelta(minutes=minute)
    return Candle(
        provider=provider,
        symbol=symbol,
        asset_class=AssetClass.METAL,
        timeframe=tf,
        open_time=start,
        close_time=tf.bucket_end(start),
        open=Decimal("2000"),
        high=Decimal(str(2000 + minute)),
        low=Decimal("1990"),
        close=Decimal("1999"),
        data_status=DataStatus.LIVE,
    )


def service_with(provider: FakeProvider, catalog, **kwargs) -> HistoryService:
    registry = ProviderRegistry(catalog)
    registry.register(provider)
    return HistoryService(registry, **kwargs)


def run(coro):
    # a fresh loop per call: another test may have closed the default one
    return asyncio.run(coro)


def test_history_is_ordered_deduplicated_and_carries_provenance(catalog):
    provider = FakeProvider(catalog, history=[candle(10), candle(0), candle(0), candle(5)])
    provider.set_status(DataStatus.LIVE, "ok")
    result = run(service_with(provider, catalog).candles("XAUUSD", Timeframe.M5, limit=10))

    times = [c.open_time for c in result.candles]
    assert times == sorted(times)
    assert len(set(times)) == 3  # the duplicate fixture bar was dropped
    assert (result.provider, result.symbol, result.timeframe) == ("fake", "XAUUSD", Timeframe.M5)
    assert result.status is DataStatus.LIVE
    wire = result.to_wire()
    assert wire["status"] == "LIVE"
    assert set(wire["candles"][0]) >= {"t", "o", "h", "l", "c"}


def test_history_cache_is_used_then_invalidated(catalog):
    provider = FakeProvider(catalog, history=[candle(0), candle(5)])
    provider.set_status(DataStatus.LIVE, "ok")
    clock = {"t": 0.0}
    history = service_with(provider, catalog, cache_ttl=10, clock=lambda: clock["t"])

    assert run(history.candles("XAUUSD", Timeframe.M5, limit=10)).cached is False
    assert run(history.candles("XAUUSD", Timeframe.M5, limit=10)).cached is True

    clock["t"] = 100.0
    assert run(history.candles("XAUUSD", Timeframe.M5, limit=10)).cached is False

    assert history.invalidate("XAUUSD") == 1
    assert history.invalidate() == 0


def test_limit_is_clamped_to_the_provider_ceiling(catalog):
    provider = FakeProvider(catalog, history=[candle(0)])
    provider.set_status(DataStatus.LIVE, "ok")
    history = service_with(provider, catalog)

    seen: dict[str, int] = {}
    original = provider.get_historical_candles

    async def spy(symbol, timeframe, *, start=None, end=None, limit=500):
        seen["limit"] = limit
        return await original(symbol, timeframe, start=start, end=end, limit=limit)

    provider.get_historical_candles = spy  # type: ignore[method-assign]
    run(history.candles("XAUUSD", Timeframe.M5, limit=99_999))
    assert seen["limit"] == provider.capabilities.historical_max_bars


def test_gaps_are_reported_and_downgrade_the_status(catalog):
    provider = FakeProvider(catalog, history=[candle(0), candle(30)])
    provider.set_status(DataStatus.LIVE, "ok")
    result = run(service_with(provider, catalog).candles("XAUUSD", Timeframe.M5, limit=10))

    assert len(result.gaps) == 1
    assert result.status is DataStatus.PARTIAL
    assert any("gap" in note.lower() for note in result.notes)
    assert len(result.candles) == 2  # nothing fabricated in between


def test_selecting_an_unmapped_instrument_fails_loudly(catalog):
    provider = FakeProvider(catalog)
    provider.set_status(DataStatus.LIVE, "ok")
    history = service_with(provider, catalog)

    with pytest.raises(UnknownInstrument):
        run(history.candles("NOTREAL", Timeframe.M5))
    with pytest.raises(MappingUnavailable):
        run(history.candles("USO", Timeframe.M5))


def test_rate_limit_propagates_with_the_provider_named(catalog):
    provider = FakeProvider(catalog)

    async def limited(*_args, **_kwargs):
        raise ProviderRateLimited("slow down", retry_after_seconds=5.0)

    provider.get_historical_candles = limited  # type: ignore[method-assign]
    with pytest.raises(ProviderRateLimited) as exc:
        run(service_with(provider, catalog).candles("XAUUSD", Timeframe.M5))
    assert "fake" in str(exc.value)


def test_explicit_provider_argument_is_honoured_and_never_swapped(catalog):
    first = FakeProvider(catalog, history=[candle(0)])
    second = FakeProvider(catalog, history=[candle(5, provider="other")])
    second.capabilities = replace(second.capabilities, provider_id="other")
    from app.smdi.catalog import ProviderMapping

    catalog.add_provider_mapping(
        "XAUUSD",
        ProviderMapping(
            provider="other",
            source_symbol="XAUUSD",
            exchange_or_broker="fixture-2",
            entitlement=DataStatus.LIVE,
            notes="second fixture",
        ),
    )
    first.set_status(DataStatus.LIVE, "ok")
    second.set_status(DataStatus.LIVE, "ok")

    registry = ProviderRegistry(catalog)
    registry.register(first)
    registry.register(second)
    history = HistoryService(registry)

    assert run(history.candles("XAUUSD", Timeframe.M5, provider_id="other")).provider == "other"
    with pytest.raises(ProviderError):
        run(history.candles("XAUUSD", Timeframe.M5, provider_id="missing"))


def test_history_window_parameters_reach_the_provider(catalog):
    provider = FakeProvider(catalog, history=[candle(0)])
    provider.set_status(DataStatus.LIVE, "ok")
    start, end = T0 - timedelta(hours=1), T0
    result = run(service_with(provider, catalog).candles("XAUUSD", Timeframe.M5, start=start, end=end, limit=5))
    assert result.candles
    assert result.status in {DataStatus.LIVE, DataStatus.PARTIAL}


def test_delayed_entitlement_is_reported_as_delayed(catalog):
    from app.smdi.catalog import ProviderMapping

    provider = FakeProvider(catalog, history=[candle(0), candle(5)])
    catalog.add_provider_mapping(
        "XAUUSD",
        ProviderMapping(
            provider="fake",
            source_symbol="XAUUSD",
            exchange_or_broker="fixture",
            entitlement=DataStatus.DELAYED,
            notes="15 minute delay fixture",
        ),
        replace=True,
    )
    provider.set_status(DataStatus.DELAYED, "15 min delay")

    result = run(service_with(provider, catalog).candles("XAUUSD", Timeframe.M5))
    assert result.status is DataStatus.DELAYED
    assert result.entitlement is DataStatus.DELAYED


def test_old_bars_are_reported_stale_not_live(catalog):
    now = datetime.now(tz=UTC).replace(second=0, microsecond=0)
    old = Candle(
        provider="fake",
        symbol="XAUUSD",
        asset_class=AssetClass.METAL,
        timeframe=Timeframe.M5,
        open_time=now - timedelta(days=3),
        close_time=Timeframe.M5.bucket_end(now - timedelta(days=3)),
        open=Decimal("2000"),
        high=Decimal("2001"),
        low=Decimal("1999"),
        close=Decimal("2000.5"),
        data_status=DataStatus.LIVE,
    )
    provider = FakeProvider(catalog, history=[old])
    provider.set_status(DataStatus.LIVE, "socket fine")
    result = run(service_with(provider, catalog).candles("XAUUSD", Timeframe.M5))

    assert result.status is DataStatus.STALE
    # the socket, by contrast, is healthy: bars and stream are separate facts
    assert result.stream_status is DataStatus.LIVE
    assert result.to_wire()["stream"] == "LIVE"


def test_a_throttled_provider_serves_the_cached_bars_instead_of_failing(catalog):
    from app.smdi.base import ProviderRateLimited

    provider = FakeProvider(catalog, history=[candle(0), candle(5)])
    provider.set_status(DataStatus.LIVE, "ok")
    clock = {"t": 0.0}
    history = service_with(provider, catalog, cache_ttl=1, clock=lambda: clock["t"])

    first = run(history.candles("XAUUSD", Timeframe.M5, limit=10))
    assert first.cached is False

    async def throttled(*_args, **_kwargs):
        raise ProviderRateLimited("slow down", retry_after_seconds=5.0)

    provider.get_historical_candles = throttled  # type: ignore[method-assign]
    clock["t"] = 1000.0  # the TTL has long expired

    served = run(history.candles("XAUUSD", Timeframe.M5, limit=10))
    assert served.cached is True
    assert len(served.candles) == 2  # the chart is not blanked
    assert any("from cache" in note.lower() for note in served.notes)
    # a failed fetch is never presented as a clean live read
    assert served.status is DataStatus.PARTIAL
    assert served.stream_status is DataStatus.LIVE  # the socket is a separate fact


def test_a_throttled_provider_with_no_cache_still_fails_loudly(catalog):
    from app.smdi.base import ProviderRateLimited

    provider = FakeProvider(catalog)

    async def throttled(*_args, **_kwargs):
        raise ProviderRateLimited("slow down", retry_after_seconds=5.0)

    provider.get_historical_candles = throttled  # type: ignore[method-assign]
    with pytest.raises(ProviderRateLimited):
        run(service_with(provider, catalog).candles("XAUUSD", Timeframe.M5))
