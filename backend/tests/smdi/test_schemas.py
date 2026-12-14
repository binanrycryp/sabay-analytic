"""Canonical contract: precision, UTC, and the fields that must stay missing."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.smdi.schemas import (
    AssetClass,
    Candle,
    DataStatus,
    Tick,
    Timeframe,
    VolumeType,
    from_epoch_ms,
    parse_timeframe,
    to_decimal,
)


def test_timeframe_buckets_align_to_utc_boundaries():
    moment = datetime(2024, 5, 6, 12, 37, 41, tzinfo=UTC)
    assert Timeframe.M1.bucket_start(moment) == datetime(2024, 5, 6, 12, 37, tzinfo=UTC)
    assert Timeframe.M5.bucket_start(moment) == datetime(2024, 5, 6, 12, 35, tzinfo=UTC)
    assert Timeframe.M15.bucket_start(moment) == datetime(2024, 5, 6, 12, 30, tzinfo=UTC)
    assert Timeframe.M30.bucket_start(moment) == datetime(2024, 5, 6, 12, 30, tzinfo=UTC)
    assert Timeframe.H1.bucket_start(moment) == datetime(2024, 5, 6, 12, 0, tzinfo=UTC)
    assert Timeframe.H4.bucket_start(moment) == datetime(2024, 5, 6, 12, 0, tzinfo=UTC)
    assert Timeframe.D1.bucket_start(moment) == datetime(2024, 5, 6, 0, 0, tzinfo=UTC)


def test_week_starts_on_monday_and_month_on_the_first():
    # 2024-05-06 is a Monday; 2024-05-12 the Sunday that closes that week.
    sunday = datetime(2024, 5, 12, 23, 59, tzinfo=UTC)
    assert Timeframe.W1.bucket_start(sunday) == datetime(2024, 5, 6, tzinfo=UTC)
    assert Timeframe.W1.bucket_end(datetime(2024, 5, 6, tzinfo=UTC)) == datetime(2024, 5, 13, tzinfo=UTC)

    mid_month = datetime(2024, 5, 19, 17, 30, tzinfo=UTC)
    assert Timeframe.MO1.bucket_start(mid_month) == datetime(2024, 5, 1, tzinfo=UTC)
    assert Timeframe.MO1.bucket_end(datetime(2024, 5, 1, tzinfo=UTC)) == datetime(2024, 6, 1, tzinfo=UTC)
    # Year rollover
    assert Timeframe.MO1.bucket_end(datetime(2024, 12, 1, tzinfo=UTC)) == datetime(2025, 1, 1, tzinfo=UTC)


def test_non_utc_input_is_converted_not_guessed():
    elsewhere = datetime(2024, 5, 6, 14, 0, tzinfo=timezone(timedelta(hours=2)))
    bucket = Timeframe.H1.bucket_start(elsewhere)
    assert bucket == datetime(2024, 5, 6, 12, 0, tzinfo=UTC)


def test_naive_timestamp_is_rejected():
    naive = datetime(2024, 5, 6, 12, 0)
    with pytest.raises(ValueError):
        Timeframe.H1.bucket_start(naive)


def test_decimal_conversion_is_exact_and_rejects_nonsense():
    assert to_decimal("2000.10") == Decimal("2000.10")
    assert to_decimal(None) is None
    assert to_decimal("") is None
    with pytest.raises(ValueError):
        to_decimal("not-a-number")
    with pytest.raises(ValueError):
        to_decimal(float("nan"))
    with pytest.raises(ValueError):
        to_decimal(True)


def test_tick_keeps_missing_fields_missing():
    moment = datetime(2024, 5, 6, 12, 0, tzinfo=UTC)
    tick = Tick(
        event_id="t1",
        provider="binance",
        symbol="BTCUSDT",
        source_symbol="BTCUSDT",
        asset_class=AssetClass.CRYPTO,
        exchange_or_broker="Binance spot",
        event_timestamp=moment,
        received_timestamp=moment,
        last_price=Decimal("60000.00"),
    )
    assert tick.bid is None and tick.ask is None and tick.volume is None
    assert tick.volume_type is VolumeType.NONE
    # nothing is invented during serialization either
    wire = tick.to_wire()
    assert wire["bid"] is None and wire["volume"] is None


def test_tick_derives_spread_from_bid_ask_only_when_both_exist():
    moment = datetime(2024, 5, 6, 12, 0, tzinfo=UTC)
    tick = Tick(
        event_id="t2",
        provider="biquote",
        symbol="EURUSD",
        source_symbol="EURUSD",
        asset_class=AssetClass.FX,
        exchange_or_broker="BiQuote",
        event_timestamp=moment,
        received_timestamp=moment,
        bid=Decimal("1.08000"),
        ask=Decimal("1.08012"),
    )
    assert tick.spread == Decimal("0.00012")
    assert tick.last_price is None


def test_crossed_quote_is_rejected():
    moment = datetime(2024, 5, 6, 12, 0, tzinfo=UTC)
    with pytest.raises(ValidationError):
        Tick(
            event_id="t3",
            provider="biquote",
            symbol="EURUSD",
            source_symbol="EURUSD",
            asset_class=AssetClass.FX,
            exchange_or_broker="BiQuote",
            event_timestamp=moment,
            received_timestamp=moment,
            bid=Decimal("1.08100"),
            ask=Decimal("1.08000"),
        )


def test_tick_needs_at_least_one_price():
    moment = datetime(2024, 5, 6, 12, 0, tzinfo=UTC)
    with pytest.raises(ValidationError):
        Tick(
            event_id="t4",
            provider="biquote",
            symbol="EURUSD",
            source_symbol="EURUSD",
            asset_class=AssetClass.FX,
            exchange_or_broker="BiQuote",
            event_timestamp=moment,
            received_timestamp=moment,
        )


def test_volume_without_type_is_ambiguous():
    moment = datetime(2024, 5, 6, 12, 0, tzinfo=UTC)
    with pytest.raises(ValidationError):
        Tick(
            event_id="t5",
            provider="binance",
            symbol="BTCUSDT",
            source_symbol="BTCUSDT",
            asset_class=AssetClass.CRYPTO,
            exchange_or_broker="Binance spot",
            event_timestamp=moment,
            received_timestamp=moment,
            last_price=Decimal("1"),
            volume=Decimal("2"),
        )


def test_candle_rejects_incoherent_ohlc():
    base = dict(
        provider="binance",
        symbol="BTCUSDT",
        asset_class=AssetClass.CRYPTO,
        timeframe=Timeframe.M5,
        open_time=datetime(2024, 5, 6, 12, 0, tzinfo=UTC),
        close_time=datetime(2024, 5, 6, 12, 5, tzinfo=UTC),
        data_status=DataStatus.LIVE,
    )
    with pytest.raises(ValidationError):
        Candle(**base, open=Decimal("10"), high=Decimal("9"), low=Decimal("8"), close=Decimal("9"))
    with pytest.raises(ValidationError):
        Candle(**base, open=Decimal("10"), high=Decimal("12"), low=Decimal("8"), close=Decimal("13"))


def test_parse_timeframe_is_strict():
    assert parse_timeframe("15m") is Timeframe.M15
    with pytest.raises(ValueError):
        parse_timeframe("7m")


def test_epoch_round_trip():
    moment = datetime(2024, 5, 6, 12, 0, tzinfo=UTC)
    from app.smdi.schemas import epoch_ms

    assert from_epoch_ms(epoch_ms(moment)) == moment
