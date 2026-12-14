"""Candle builder: boundaries, forming bars, late events, volume honesty."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from app.smdi.candles import CandleBuilder
from app.smdi.schemas import AssetClass, DataStatus, Timeframe, VolumeType
from tests.smdi.conftest import T0, make_tick


def builder(tf: Timeframe = Timeframe.M5, **kwargs) -> CandleBuilder:
    return CandleBuilder(
        "fake", "XAUUSD", AssetClass.METAL, tf, data_status=DataStatus.LIVE, **kwargs
    )


def test_first_tick_opens_a_forming_candle_at_the_bucket_start():
    b = builder()
    out = b.add(price=Decimal("2000"), timestamp=T0 + timedelta(seconds=30))
    assert len(out) == 1
    candle = out[0]
    assert candle.is_closed is False
    assert candle.open_time == T0
    assert candle.close_time == T0 + timedelta(minutes=5)
    assert candle.open == candle.high == candle.low == candle.close == Decimal("2000")


def test_ohlc_accumulates_inside_one_bucket():
    b = builder()
    b.add(price=Decimal("2000"), timestamp=T0 + timedelta(seconds=10))
    b.add(price=Decimal("2005"), timestamp=T0 + timedelta(seconds=20))
    out = b.add(price=Decimal("1998"), timestamp=T0 + timedelta(seconds=40))
    candle = out[-1]
    assert (candle.open, candle.high, candle.low, candle.close) == (
        Decimal("2000"),
        Decimal("2005"),
        Decimal("1998"),
        Decimal("1998"),
    )


def test_boundary_closes_the_previous_candle_exactly_once():
    b = builder()
    b.add(price=Decimal("2000"), timestamp=T0 + timedelta(seconds=10))
    out = b.add(price=Decimal("2010"), timestamp=T0 + timedelta(minutes=5, seconds=1))

    closed = [c for c in out if c.is_closed]
    assert len(closed) == 1
    assert closed[0].open_time == T0
    assert closed[0].close == Decimal("2000")
    assert b.stats.closed == 1
    # and the new bucket is open, not closed
    assert b.forming is not None and b.forming.open_time == T0 + timedelta(minutes=5)


def test_forming_candle_is_never_reported_as_closed():
    b = builder(Timeframe.H1)
    b.add(price=Decimal("1"), timestamp=T0)
    b.add(price=Decimal("2"), timestamp=T0 + timedelta(minutes=59))
    assert b.forming is not None
    assert b.forming.is_closed is False
    assert b.closed() == []


def test_late_event_for_a_closed_bucket_is_dropped_and_counted():
    b = builder()
    b.add(price=Decimal("2000"), timestamp=T0)
    b.add(price=Decimal("2001"), timestamp=T0 + timedelta(minutes=5))  # closes T0 bucket
    before = b.closed()[-1]
    out = b.add(price=Decimal("9999"), timestamp=T0 + timedelta(seconds=30))
    assert out == []
    assert b.stats.late_dropped == 1
    assert b.closed()[-1] == before  # history untouched


def test_skipped_buckets_are_counted_not_filled():
    b = builder()
    b.add(price=Decimal("2000"), timestamp=T0)
    b.add(price=Decimal("2010"), timestamp=T0 + timedelta(minutes=20))  # 15m gap
    assert b.stats.gap_buckets == 3
    assert len(b.closed()) == 1  # no invented bars


def test_volume_is_only_reported_when_the_source_had_it():
    b = builder()
    quotes = builder()
    b.add(
        price=Decimal("2000"),
        timestamp=T0,
        volume=Decimal("1.5"),
        volume_type=VolumeType.TRADE,
    )
    quotes.add(price=Decimal("2000"), timestamp=T0)

    assert b.forming.volume == Decimal("1.5")
    assert b.forming.volume_type is VolumeType.TRADE
    assert quotes.forming.volume is None
    assert quotes.forming.volume_type is VolumeType.NONE


def test_quote_volume_is_ignored_even_if_provided():
    b = builder()
    b.add(price=Decimal("1"), timestamp=T0, volume=Decimal("10"), volume_type=VolumeType.QUOTE)
    assert b.forming.volume is None


def test_tick_count_volume_is_used_only_when_no_trade_volume_exists():
    b = builder()
    b.add(price=Decimal("1"), timestamp=T0, volume=Decimal("3"), volume_type=VolumeType.TICK_COUNT)
    assert b.forming.volume == Decimal("3")
    assert b.forming.volume_type is VolumeType.TICK_COUNT
    b.add(price=Decimal("1.1"), timestamp=T0 + timedelta(seconds=1), volume=Decimal("2"), volume_type=VolumeType.TRADE)
    assert b.forming.volume == Decimal("2")
    assert b.forming.volume_type is VolumeType.TRADE


def test_quote_only_tick_uses_the_midpoint():
    b = builder(Timeframe.M1)
    tick = make_tick(price=None, bid="1999.90", ask="2000.10", ts=T0)
    out = b.process_tick(tick)
    assert out and out[0].close == Decimal("2000.00")


def test_tick_with_no_price_at_all_is_rejected_at_the_boundary():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        make_tick(price=None, ts=T0)


def test_seed_closed_never_overwrites_live_buckets():
    b = builder()
    live = b.add(price=Decimal("2000"), timestamp=T0)[0]
    seeded = b.seed_closed([live])
    assert seeded == 0  # forming candle is not history


def test_correction_replaces_only_a_known_closed_candle():
    b = builder()
    b.add(price=Decimal("2000"), timestamp=T0)
    closed = next(c for c in b.add(price=Decimal("2001"), timestamp=T0 + timedelta(minutes=5)) if c.is_closed)

    corrected = closed.model_copy(update={"high": Decimal("2050")})
    b.apply_correction(corrected)
    assert b.closed()[-1].high == Decimal("2050")
    assert b.stats.corrections == 1

    unknown = closed.model_copy(update={"open_time": T0 - timedelta(days=1)})
    with pytest.raises(KeyError):
        b.apply_correction(unknown)


def test_correction_must_be_closed_and_same_timeframe():
    b = builder()
    with pytest.raises(ValueError):
        b.apply_correction(builder(Timeframe.M15).add(price=Decimal("1"), timestamp=T0)[0])


def test_process_tick_rejects_a_foreign_tick():
    b = builder()
    foreign = make_tick(symbol="BTCUSDT", asset_class=AssetClass.CRYPTO)
    with pytest.raises(ValueError):
        b.process_tick(foreign)


def test_builder_retains_a_bounded_history():
    b = builder(Timeframe.M1, retain_closed=3)
    for minute in range(10):
        b.add(price=Decimal(2000 + minute), timestamp=T0 + timedelta(minutes=minute))
    assert len(b.closed()) == 3


def test_four_hour_buckets_start_on_utc_multiples():
    b = builder(Timeframe.H4)
    out = b.add(price=Decimal("1"), timestamp=datetime(2024, 5, 6, 13, 15, tzinfo=T0.tzinfo))
    assert out[0].open_time == datetime(2024, 5, 6, 12, 0, tzinfo=T0.tzinfo)
