"""Service: fan-out, reference-counted subscriptions, snapshots, provenance."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.smdi.catalog import ProviderMapping
from app.smdi.schemas import AssetClass, DataStatus, Timeframe, VolumeType
from tests.smdi.conftest import T0, FakeProvider, make_tick


def run(coro):
    # a fresh loop per call: another test may have closed the default one
    return asyncio.run(coro)


def test_a_tick_feeds_every_subscribed_timeframe_once(catalog):
    from app.smdi.service import MarketDataService

    service = MarketDataService(catalog=catalog, persist_closed=False)
    provider = FakeProvider(catalog)
    service.install(provider)

    for tf in (Timeframe.M1, Timeframe.M5, Timeframe.H1):
        service.series("XAUUSD", tf, "fake")
    tick = make_tick(price="2000", ts=T0)
    service.consume_tick(tick)

    forms = {tf: service.series("XAUUSD", tf, "fake").builder.forming for tf in (Timeframe.M1, Timeframe.M5, Timeframe.H1)}
    assert all(c is not None for c in forms.values())
    assert all(c.close == Decimal("2000") for c in forms.values())
    assert forms[Timeframe.M1].open_time == T0
    assert forms[Timeframe.H1].open_time == datetime(2024, 5, 6, 12, 0, tzinfo=UTC)


def test_a_tick_for_an_unsubscribed_symbol_is_ignored(catalog):
    from app.smdi.service import MarketDataService

    service = MarketDataService(catalog=catalog, persist_closed=False)
    service.install(FakeProvider(catalog))
    service.series("XAUUSD", Timeframe.M1, "fake")
    service.consume_tick(make_tick(symbol="BTCUSDT", asset_class=AssetClass.CRYPTO))
    assert service.series("XAUUSD", Timeframe.M1, "fake").builder.forming is None


def test_service_does_not_register_the_same_provider_twice(catalog):
    from app.smdi.service import MarketDataService

    service = MarketDataService(catalog=catalog, persist_closed=False)
    provider = FakeProvider(catalog)
    service.install(provider)
    with pytest.raises((ValueError, RuntimeError)):
        service.install(provider)


def test_subscription_reference_counting_keeps_the_stream_alive(catalog):
    from app.smdi.service import MarketDataService

    service = MarketDataService(catalog=catalog, persist_closed=False)
    provider = FakeProvider(catalog)
    service.install(provider)

    payload = run(service.subscribe("XAUUSD", timeframes=(Timeframe.M1,)))
    assert payload[0]["symbol"] == "XAUUSD"
    assert "XAUUSD" in provider.subscriptions

    payload_again = run(service.subscribe("XAUUSD", timeframes=(Timeframe.M1,)))
    assert payload_again[0]["symbol"] == "XAUUSD"

    assert service.unsubscribe("XAUUSD") is False  # still one consumer left
    assert service.unsubscribe("XAUUSD") is True
    assert "XAUUSD" not in provider.subscriptions


def test_snapshot_keeps_two_providers_apart(catalog):
    from app.smdi.service import MarketDataService

    catalog.add_provider_mapping(
        "XAUUSD",
        ProviderMapping(
            provider="other",
            source_symbol="XAUUSD",
            exchange_or_broker="fixture-2",
            entitlement=DataStatus.PARTIAL,
            notes="second fixture",
        ),
    )
    first = FakeProvider(catalog)
    second = FakeProvider(catalog)
    second.capabilities = replace(second.capabilities, provider_id="other")
    # a provider that never connected cannot report a fresh feed
    run(first.connect())
    run(second.connect())
    first.mark_event()
    second.mark_event()
    first.set_status(DataStatus.LIVE, "fixture streaming")
    second.set_status(DataStatus.PARTIAL, "delayed fixture")

    service = MarketDataService(catalog=catalog, persist_closed=False)
    service.install(first)
    service.install(second)

    for provider_id in ("fake", "other"):
        service.series("XAUUSD", Timeframe.M1, provider_id)
    service.consume_tick(make_tick(price="2000", provider="fake"))
    service.consume_tick(make_tick(price="1990", provider="other"))

    rows = service.snapshot(["XAUUSD"], timeframe=Timeframe.M1)
    assert {r.provider for r in rows} == {"fake", "other"}
    by_provider = {r.provider: r for r in rows}
    assert by_provider["fake"].candle.close == Decimal("2000")
    assert by_provider["other"].candle.close == Decimal("1990")
    assert by_provider["other"].status is DataStatus.PARTIAL
    assert by_provider["other"].entitlement is DataStatus.PARTIAL


def test_service_status_reports_each_provider_honestly(catalog):
    from app.smdi.service import MarketDataService

    provider = FakeProvider(catalog)
    provider.set_status(DataStatus.UNAVAILABLE, "plan expired")
    service = MarketDataService(catalog=catalog, persist_closed=False)
    service.install(provider)

    payload = service.status().to_wire()
    assert payload["started"] is False
    entry = payload["providers"][0]
    assert entry["provider"] == "fake"
    assert entry["enabled"] is True
    assert entry["status"]["provider"] == "fake"
    assert entry["status"]["status"] == "UNAVAILABLE"
    assert entry["status"]["detail"] == "plan expired"


def test_closed_candles_are_published_with_their_closed_marker(catalog):
    from app.smdi.service import MarketDataService

    service = MarketDataService(catalog=catalog, persist_closed=False)
    service.install(FakeProvider(catalog))
    service.series("XAUUSD", Timeframe.M1, "fake")
    queue = service.bus.subscribe()

    service.consume_tick(make_tick(price="2000", ts=T0))
    service.consume_tick(make_tick(price="2001", ts=T0.replace(minute=1)))

    messages = []
    while not queue.empty():
        messages.append(queue.get_nowait())
    kinds = [m["type"] for m in messages]
    assert "candle_update" in kinds
    closed = [m for m in messages if m["type"] == "candle_closed"]
    assert closed and closed[0]["is_closed"] is True
    # the wire keeps exchange precision as strings; floats appear only for charts
    assert float(closed[0]["open"]) == 2000.0
    assert closed[0]["open_time"] % 60_000 == 0


def test_trade_volume_reaches_the_wire_but_quote_volume_does_not(catalog):
    from app.smdi.service import MarketDataService

    service = MarketDataService(catalog=catalog, persist_closed=False)
    service.install(FakeProvider(catalog))
    service.series("XAUUSD", Timeframe.M1, "fake")
    queue = service.bus.subscribe()

    service.consume_tick(make_tick(price="2000", volume="3", volume_type=VolumeType.TRADE, ts=T0))
    service.consume_tick(make_tick(price="2001", volume="500", volume_type=VolumeType.QUOTE, ts=T0))
    messages = []
    while not queue.empty():
        messages.append(queue.get_nowait())
    updates = [m for m in messages if m["type"] == "candle_update"]
    assert updates[-1]["volume"] == "3"
    assert updates[-1]["volume_type"] == "TRADE"
