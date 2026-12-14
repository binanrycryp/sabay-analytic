"""S/R, regime, multi-timeframe aggregation and correlation."""

from __future__ import annotations

import pytest

from app.engines.analyzers.levels import LevelsEngine
from app.engines.analyzers.mtf import CorrelationEngine, MultiTimeframeEngine, aggregate_candles
from app.engines.analyzers.regime import RegimeEngine
from app.engines.schemas import TIMEFRAMES
from tests.engines.conftest import make_market, synthetic_walk

ZIGZAG = (
    [100.0] * 16
    + [100, 101, 102, 101.5, 101, 100.5, 100, 99.5, 99, 98.5]
    + [99, 99.5, 100, 100.5, 101, 101.5, 102, 101.5, 101, 100.5]
    + [100, 99.5, 99, 98.5, 99, 99.5, 100, 100.5, 101]
)


# -------------------------------------------------------------------- levels


def test_levels_are_clustered_and_scored() -> None:
    result = LevelsEngine().run(make_market(ZIGZAG))
    assert result.status == "success"
    levels = result.results["levels"]
    assert levels
    for level in levels:
        assert level["zone_low"] <= level["level"] <= level["zone_high"]
        assert level["reactions"] >= 2
        assert 0.0 <= level["strength"]["score"] <= 1.0
        assert level["strength"]["weights"]
        assert "not a probability" in level["strength"]["note"].lower()
        assert level["last_tested_time"]


def test_levels_are_classified_relative_to_current_price() -> None:
    result = LevelsEngine().run(make_market(ZIGZAG))
    price = result.results["current_price"]
    for level in result.results["levels"]:
        if level["level"] > price:
            assert level["kind"] == "resistance"
        else:
            assert level["kind"] == "support"


def test_level_count_is_capped() -> None:
    result = LevelsEngine().run(make_market(synthetic_walk(600, seed=21)), overrides={"sr_max_levels": 4})
    assert len(result.results["levels"]) <= 4


# -------------------------------------------------------------------- regime


def test_trending_market_is_classified_as_trending() -> None:
    market = make_market([100 + i * 0.7 for i in range(300)])
    result = RegimeEngine().run(market)
    assert result.status == "success"
    assert result.results["trend"]["regime"] == "trending"
    assert result.results["trend"]["direction"] == "bullish"
    assert "not a forecast" in result.results["disclaimer"]


def test_choppy_market_is_not_strongly_trending() -> None:
    import numpy as np

    closes = [100 + float(np.sin(2 * np.pi * index / 20) * 1.5) for index in range(300)]
    result = RegimeEngine().run(make_market(closes))
    assert result.results["trend"]["regime"] in ("ranging", "transitional", "unknown")
    assert result.results["volatility"]["state"] in (
        "high_volatility",
        "low_volatility",
        "normal_volatility",
        "unknown",
    )


def test_regime_thresholds_are_reported() -> None:
    result = RegimeEngine().run(make_market(synthetic_walk(300, seed=3)))
    thresholds = result.results["thresholds"]
    assert thresholds["adx_trend"] == 25.0
    assert thresholds["adx_weak"] == 20.0
    assert thresholds["regime_lookback"] == 50


# ----------------------------------------------------------------------- MTF


def test_aggregation_uses_bucket_boundaries_and_conserves_volume() -> None:
    market = make_market(synthetic_walk(160, seed=5), volume=1000.0)
    candles, dropped = aggregate_candles(market.candles, TIMEFRAMES["15m"], TIMEFRAMES["1h"])
    assert candles
    for candle in candles:
        assert candle.open_time.minute == 0
        assert candle.open_time.second == 0
        assert candle.volume == pytest.approx(4000.0)
    assert dropped >= 0


def test_aggregation_drops_incomplete_buckets() -> None:
    market = make_market(synthetic_walk(10, seed=6))
    candles, dropped = aggregate_candles(market.candles, TIMEFRAMES["15m"], TIMEFRAMES["1h"])
    # 10 bars of 15m = 2 complete hours + 2 leftover bars
    assert len(candles) == 2
    assert dropped == 1


def test_mtf_reports_confluence_and_alignment() -> None:
    market = make_market([100 + i * 0.5 for i in range(400)])
    result = MultiTimeframeEngine().run(market, options={"aggregate": ["1h", "4h"]})
    assert result.status == "success"
    assert set(result.results["timeframes"]) == {"15m", "1h", "4h"}
    assert result.results["confluence"] in {
        "bullish_confluence",
        "bearish_confluence",
        "conflict",
        "no_directional_confluence",
    }
    assert result.results["alignment"]["method"] == "UTC bucket aggregation"
    assert result.results["conflicts"] == []


def test_mtf_rejects_unsupported_timeframe() -> None:
    result = MultiTimeframeEngine().run(make_market(), options={"aggregate": ["nope"]})
    assert result.status == "invalid_input"


# --------------------------------------------------------------- correlation


def test_correlation_of_identical_series_is_one() -> None:
    closes = synthetic_walk(200, seed=11)
    left = make_market(closes)
    right = make_market(closes, symbol="XAGUSD")
    result = CorrelationEngine().run(left, options={"other": right.model_dump(mode="json")})
    assert result.status == "success"
    assert result.results["pearson"] == pytest.approx(1.0, abs=1e-6)
    assert result.results["strength"] == "strong"


def test_correlation_of_inverse_series_is_minus_one() -> None:
    closes = [5000 - value for value in synthetic_walk(200, seed=12)]
    left = make_market(synthetic_walk(200, seed=12))
    right = make_market(closes, symbol="USDCHF")
    result = CorrelationEngine().run(left, options={"other": right.model_dump(mode="json")})
    assert result.results["pearson"] == pytest.approx(-1.0, abs=1e-6)
    assert result.results["direction"] == "negative"


def test_correlation_requires_aligned_observations() -> None:
    from datetime import timedelta

    left = make_market(synthetic_walk(200, seed=1))
    right = make_market(synthetic_walk(30, seed=2), symbol="EURUSD")
    shifted = [
        candle.model_copy(update={"open_time": candle.open_time + timedelta(days=30)}) for candle in right.candles
    ]
    right = right.model_copy(update={"candles": shifted})
    result = CorrelationEngine().run(left, options={"other": right.model_dump(mode="json")})
    assert result.status == "insufficient_data"


def test_correlation_rejects_mismatched_timeframes() -> None:
    left = make_market(synthetic_walk(200, seed=1))
    right = make_market(synthetic_walk(200, seed=2), symbol="EURUSD", timeframe="1h")
    result = CorrelationEngine().run(left, options={"other": right.model_dump(mode="json")})
    assert result.status == "invalid_input"


def test_correlation_requires_the_second_series() -> None:
    result = CorrelationEngine().run(make_market(synthetic_walk(200, seed=1)))
    assert result.status == "invalid_input"
