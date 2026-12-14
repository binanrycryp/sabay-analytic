"""Market data validation: no fabrication, no silent repair, forming bars excluded."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.engines.data import align_series, quality_report
from app.engines.schemas import Candle, MarketData

UTC = UTC
START = datetime(2026, 1, 5, tzinfo=UTC)


def candle(
    minute: int, open_: float = 100, high: float = 101, low: float = 99, close: float = 100.5, volume: float = 10
):
    return Candle(
        open_time=START + timedelta(minutes=minute),
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=volume,
    )


def market(candles: list[Candle], timeframe: str = "15m") -> MarketData:
    return MarketData(symbol="XAUUSD", asset_class="metals", timeframe=timeframe, candles=candles)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"open": 100, "high": 99, "low": 98, "close": 100},  # high below open/close
        {"open": 100, "high": 101, "low": 100.5, "close": 100},  # low above open/close
        {"open": 100, "high": 101, "low": 99, "close": 100, "volume": -1},
    ],
)
def test_invalid_ohlcv_is_rejected(kwargs: dict) -> None:
    with pytest.raises(ValidationError):
        Candle(open_time=START, **kwargs)


def test_duplicate_or_unordered_timestamps_are_rejected() -> None:
    with pytest.raises(ValidationError):
        market([candle(0), candle(0)])
    with pytest.raises(ValidationError):
        market([candle(15), candle(0)])


def test_symbol_is_normalised_and_validated() -> None:
    data = MarketData(symbol=" xauusd ", asset_class="metals", timeframe="15m", candles=[candle(0)])
    assert data.symbol == "XAUUSD"
    with pytest.raises(ValidationError):
        MarketData(symbol="GOLD USD!", asset_class="metals", timeframe="15m", candles=[candle(0)])


def test_forming_candle_is_excluded_from_analysis() -> None:
    forming = Candle(
        open_time=START + timedelta(minutes=15),
        open=100,
        high=101,
        low=99,
        close=100.5,
        volume=5,
        complete=False,
    )
    data = market([candle(0), forming])
    assert len(data.completed) == 1
    assert len(data.completed_view().candles) == 1
    assert data.last_closed is not None and data.last_closed.complete


def test_quality_report_reports_gaps_without_filling_them() -> None:
    data = market([candle(0), candle(15), candle(45)])
    report = quality_report(data)
    assert report.bars == 3
    assert report.gaps_detected == 1
    assert report.gap_examples[0]["missing_bars"] == 1
    assert len(data.candles) == 3  # untouched


def test_quality_report_flags_non_exchange_volume() -> None:
    data = MarketData(
        symbol="EURUSD",
        asset_class="forex",
        timeframe="15m",
        candles=[candle(0)],
        volume_kind="tick",
        provider="broker",
    )
    report = quality_report(data)
    assert report.volume_kind == "tick"
    assert any("not exchange volume" in note for note in report.notes)


def test_alignment_keeps_only_common_timestamps() -> None:
    left = market([candle(0), candle(15), candle(30)])
    right = market([candle(15), candle(30), candle(45)])
    x, y, common = align_series(left, right)
    assert x.size == y.size == len(common) == 2
    assert common[0] == START + timedelta(minutes=15)
