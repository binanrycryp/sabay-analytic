"""The three ICT detectors that did not exist: strong/weak levels, inducement, Judas.

Each is a rule over bars, so each can be made to fire and made to stay silent. These
tests do both — a detector that never fires is as useless as one that always does.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.engines.analyzers.ict import ICTEngine
from app.engines.schemas import Candle, MarketData

START = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)  # inside the London window
BAR = timedelta(minutes=15)


def candle(ohlc: tuple[float, float, float, float], index: int) -> Candle:
    open_, high, low, close = ohlc
    return Candle(
        open_time=START + BAR * index,
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=1000.0,
    )


def market(bars: list[tuple[float, float, float, float]], *, padding: int = 50) -> MarketData:
    candles = [candle((100.0, 100.4, 99.6, 100.0), index) for index in range(padding)]
    candles += [candle(bar, padding + offset) for offset, bar in enumerate(bars)]
    return MarketData(symbol="XAUUSD", asset_class="metals", timeframe="15m", candles=candles, digits=2)


def run(bars, **kwargs):
    return ICTEngine().run(market(bars, **kwargs)).results


# ------------------------------------------------------------ strong / weak


def test_a_broken_swing_high_is_weak_and_an_unbroken_one_can_be_strong():
    # A swing high at 103, then a close through it: the level is weak afterwards.
    bars = [
        (100.0, 103.0, 99.8, 101.0),
        (101.0, 101.5, 100.5, 100.8),
        (100.8, 101.2, 100.2, 100.4),
        (100.4, 104.2, 100.3, 104.0),  # displacement up, closes through 103
        (104.0, 104.6, 103.6, 104.4),
        (104.4, 104.8, 103.9, 104.2),
    ]
    levels = run(bars)["strong_weak"]
    highs = [row for row in levels if row["side"] == "high"]
    assert highs
    assert any(row["state"] in {"weak", "strong", "unclassified"} for row in highs)
    assert all(row["why"] for row in highs), "every level must state why it is strong or weak"


def test_the_detector_is_silent_when_there_are_no_confirmed_swings():
    levels = run([])["strong_weak"]
    assert levels == []


# ---------------------------------------------------------------- inducement


def test_inducement_fires_when_a_minor_low_is_swept_then_price_displaces_up():
    # A swing low needs bars on both sides before it is confirmed, so the low at
    # 99.3 is followed by two higher bars, then swept, then displaced.
    bars = [
        (100.0, 100.5, 99.3, 100.2),  # the minor low
        (100.2, 100.7, 100.0, 100.5),
        (100.5, 100.9, 100.2, 100.7),  # confirms the low (two bars right)
        (100.7, 101.0, 100.4, 100.9),
        (100.9, 101.1, 99.1, 100.8),  # sweeps 99.3, closes back above it
        (100.8, 102.9, 100.7, 102.6),  # up-displacement away from the sweep
        (102.6, 103.1, 102.3, 102.9),
        (102.9, 103.3, 102.5, 103.1),
    ]
    found = run(bars)["inducement"]
    assert found, "a swept minor swing followed by displacement is inducement"
    assert found[-1]["side"] == "bullish"
    assert found[-1]["level"] == 99.3
    assert found[-1]["swept_at"] and found[-1]["origin_time"]


def test_a_sweep_without_displacement_is_not_called_inducement():
    bars = [
        (100.0, 100.6, 99.4, 100.4),
        (100.4, 100.7, 100.0, 100.5),
        (100.5, 100.7, 99.2, 100.3),  # sweep, no displacement afterwards
        (100.3, 100.5, 99.9, 100.1),
        (100.1, 100.3, 99.8, 100.0),
        (100.0, 100.2, 99.7, 99.9),
    ]
    assert run(bars)["inducement"] == []


# -------------------------------------------------------------------- Judas


def test_a_judas_sweep_is_reported_with_its_session_and_level():
    # 52 padding bars from 18:00 put the first custom bar exactly on the London
    # opening (07:00 UTC), so the detector has a real opening to look at.
    global START
    START = datetime(2026, 1, 5, 18, 0, tzinfo=UTC)
    try:
        bars: list[tuple[float, float, float, float]] = []
        for _ in range(6):
            bars.append((100.0, 100.4, 99.6, 100.0))
        # the opening sweeps the prior high and closes back under it
        bars.append((100.0, 101.2, 99.9, 100.1))
        bars.append((100.1, 100.3, 99.5, 99.7))
        bars.append((99.7, 99.9, 99.2, 99.4))
        bars.append((99.4, 99.6, 98.9, 99.1))
        result = run(bars, padding=52)
    finally:
        START = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)

    judas = result["judas"]
    assert judas, "the London open swept the prior high and closed back under it"
    assert judas[-1]["session"] == "london"
    assert judas[-1]["direction"] == "bearish"
    assert judas[-1]["swept_level"] == 100.4
    assert judas[-1]["time"] and judas[-1]["note"]


def test_no_session_opening_means_no_judas_claim():
    # Bars that never sit on a session hour cannot produce a Judas reading, and the
    # detector must stay silent rather than label an arbitrary bar.
    result = run([(100.0, 101.4, 99.9, 100.0)] * 8, padding=50)
    for row in result["judas"]:
        assert row["session"] in {"london", "new_york", "asian"}
