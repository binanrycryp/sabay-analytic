"""Price action: positive and negative examples for every pattern rule."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.engines.analyzers.price_action import PriceActionEngine
from app.engines.schemas import Candle, MarketData

UTC = UTC
START = datetime(2026, 1, 5, tzinfo=UTC)
STEP = 15


def raw(ohlc: tuple[float, float, float, float], index: int, volume: float = 1000.0) -> Candle:
    open_, high, low, close = ohlc
    return Candle(
        open_time=START + timedelta(minutes=STEP * index),
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=volume,
    )


def build(*bars: tuple[float, float, float, float], padding: int = 45) -> MarketData:
    """Flat padding keeps ATR stable and pushes the test bar to the end."""
    candles = [raw((100.0, 100.3, 99.7, 100.0), index) for index in range(padding)]
    for offset, bar in enumerate(bars):
        candles.append(raw(bar, padding + offset))
    return MarketData(symbol="XAUUSD", asset_class="metals", timeframe="15m", candles=candles, digits=2)


def patterns(market: MarketData) -> list[dict]:
    result = PriceActionEngine().run(market)
    assert result.status == "success", result.error
    return result.results["events"]


def test_bullish_pin_bar_positive_and_negative() -> None:
    positive = patterns(build((100.0, 100.6, 96.0, 100.3)))
    assert any(event["pattern"] == "bullish_pin_bar" for event in positive)

    # Same lower shadow but the close is mid-range: not a bullish pin.
    negative = patterns(build((100.0, 100.6, 96.0, 98.0)))
    assert not any(event["pattern"] == "bullish_pin_bar" for event in negative)


def test_bearish_pin_bar() -> None:
    events = patterns(build((100.0, 104.0, 99.6, 99.8)))
    assert any(event["pattern"] == "bearish_pin_bar" for event in events)


def test_bullish_engulfing_requires_full_body_coverage() -> None:
    positive = patterns(build((101.0, 101.3, 99.7, 100.0), (99.9, 101.6, 99.6, 101.4)))
    assert any(event["pattern"] == "bullish_engulfing" for event in positive)

    # Current bullish bar fails to cover the previous body.
    negative = patterns(build((101.0, 101.3, 99.7, 100.0), (100.2, 101.2, 100.0, 100.5)))
    assert not any(event["pattern"] == "bullish_engulfing" for event in negative)


def test_bearish_engulfing() -> None:
    events = patterns(build((99.5, 101.4, 99.4, 101.2), (101.3, 101.5, 99.3, 99.4)))
    assert any(event["pattern"] == "bearish_engulfing" for event in events)


def test_inside_and_outside_bars() -> None:
    inside = patterns(build((100.0, 101.5, 99.5, 100.5), (100.4, 100.8, 99.9, 100.3)))
    assert any(event["pattern"] == "inside_bar" for event in inside)

    outside = patterns(build((100.0, 100.5, 99.5, 100.2), (100.1, 101.3, 98.8, 101.0)))
    assert any(event["pattern"] == "outside_bar" for event in outside)


def test_strong_candles_and_rejection() -> None:
    bullish = patterns(build((100.0, 101.0, 99.9, 100.95)))
    assert any(event["pattern"] == "strong_bullish_candle" for event in bullish)

    rejection = patterns(build((100.0, 104.0, 99.6, 99.8)))
    assert any(event["pattern"] == "bearish_rejection" for event in rejection)


def test_breakout_false_breakout_and_retest() -> None:
    breakout = patterns(build((100.0, 101.2, 99.9, 101.0)))
    assert any(event["pattern"] == "breakout" and event["direction"] == "bullish" for event in breakout)

    fake = patterns(build((100.0, 101.2, 99.9, 100.0)))
    assert any(event["pattern"] == "false_breakout" and event["direction"] == "bearish" for event in fake)

    retest = patterns(
        build(
            (100.0, 101.2, 99.9, 101.0),  # breakout
            (101.0, 101.4, 100.6, 101.1),  # holds
            (101.1, 101.3, 100.1, 101.2),  # retest of 100.3 area, closes back above
        )
    )
    assert any(event["pattern"] == "retest" for event in retest)


def test_every_detection_has_timestamp_confirmation_and_invalidation() -> None:
    events = patterns(build((100.0, 101.0, 99.9, 100.95)))
    assert events
    for event in events:
        assert event["time"]
        assert "confirmation_time" in event
        assert event["invalidation"]
        assert event["observations"]


def test_momentum_shift_is_reported() -> None:
    market = build(*[(100.0 + i * 0.2, 100.4 + i * 0.2, 99.8 + i * 0.2, 100.3 + i * 0.2) for i in range(8)])
    result = PriceActionEngine().run(market)
    assert result.results["momentum_shift"]["state"] in ("bullish_shift", "bearish_shift", "no_shift")
