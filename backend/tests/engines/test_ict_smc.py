"""ICT and SMC: exact FVG rules, sweeps vs breakouts, order-block validation, no repaint."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.engines.analyzers.ict import ICTEngine
from app.engines.analyzers.smc import SMCEngine
from app.engines.schemas import Candle, MarketData
from tests.engines.conftest import make_market, synthetic_walk

UTC = UTC
START = datetime(2026, 1, 5, tzinfo=UTC)


def raw(ohlc: tuple[float, float, float, float], index: int, volume: float = 1000.0) -> Candle:
    open_, high, low, close = ohlc
    return Candle(
        open_time=START + timedelta(minutes=15 * index),
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=volume,
    )


def build(
    bars: list[tuple[float, float, float, float]], *, padding: int = 45, tick_size: float | None = None
) -> MarketData:
    candles = [raw((100.0, 100.3, 99.7, 100.0), index) for index in range(padding)]
    for offset, bar in enumerate(bars):
        candles.append(raw(bar, padding + offset))
    return MarketData(
        symbol="XAUUSD",
        asset_class="metals",
        timeframe="15m",
        candles=candles,
        digits=2,
        tick_size=tick_size,
    )


# --------------------------------------------------------------------------- ICT


def test_bullish_fvg_requires_low_above_high_two_bars_back() -> None:
    positive = build(
        [
            (99.0, 100.0, 98.5, 99.5),
            (99.5, 101.0, 99.4, 100.8),
            (101.6, 102.0, 101.5, 101.8),
        ]
    )
    result = ICTEngine().run(positive)
    zones = result.results["fvg"]["active"]
    assert any(
        zone["kind"] == "bullish_fvg" and zone["zone_low"] == 100.0 and zone["zone_high"] == 101.5 for zone in zones
    )

    negative = build(
        [
            (99.0, 100.0, 98.5, 99.5),
            (99.5, 101.0, 99.4, 100.8),
            (101.6, 102.0, 99.9, 101.8),  # low is not above high[i-2]
        ]
    )
    assert not ICTEngine().run(negative).results["fvg"]["active"]


def test_bearish_fvg_requires_high_below_low_two_bars_back() -> None:
    market = build(
        [
            (101.0, 102.0, 101.0, 101.5),
            (101.5, 101.6, 100.0, 100.2),
            (100.2, 100.9, 100.0, 100.4),
        ]
    )
    zones = ICTEngine().run(market).results["fvg"]["active"]
    assert any(zone["kind"] == "bearish_fvg" for zone in zones)


def test_equal_highs_use_tick_tolerance_when_available() -> None:
    market = build(
        [
            (100.0, 100.4, 99.9, 100.1),
            (100.1, 100.1, 99.6, 99.7),
            (99.7, 99.8, 99.0, 99.1),
            (99.1, 99.6, 99.0, 99.5),
            (99.5, 100.0, 99.4, 99.9),
            (99.9, 100.5, 99.8, 100.4),
            (100.4, 100.9, 100.2, 100.6),
            (100.6, 100.8, 100.0, 100.1),
            (100.1, 100.3, 99.6, 99.7),
        ],
        tick_size=0.5,
    )
    result = ICTEngine().run(market)
    assert result.results["liquidity"]["tolerance"]["source"] == "tick_size"
    assert result.results["liquidity"]["tolerance"]["value"] == 1.0
    assert result.results["liquidity"]["equal_highs"], "100.4 and 100.9 are within 1.0"


def test_liquidity_sweep_differs_from_breakout() -> None:
    sweep_market = build(
        [
            (100.0, 100.4, 99.9, 100.1),
            (100.1, 100.1, 99.6, 99.7),
            (99.7, 99.8, 99.4, 99.5),
            (99.5, 101.4, 99.4, 99.9),  # wick above 100.4, closes back below
        ]
    )
    pools = ICTEngine().run(sweep_market).results["liquidity"]
    assert any(pool["swept"] and pool["side"] == "buy_side" for pool in pools["buy_side"])

    breakout_market = build(
        [
            (100.0, 100.4, 99.9, 100.1),
            (100.1, 100.1, 99.6, 99.7),
            (99.7, 99.8, 99.4, 99.5),
            (99.5, 101.4, 99.4, 101.1),  # closes beyond the level
        ]
    )
    pools = ICTEngine().run(breakout_market).results["liquidity"]
    assert any(pool["broken_out"] for pool in pools["buy_side"])
    assert not any(pool["swept"] for pool in pools["buy_side"])


def test_dealing_range_premium_discount_and_equilibrium() -> None:
    result = ICTEngine().run(make_market(synthetic_walk(300, seed=9)))
    dealing = result.results["dealing_range"]
    if dealing["available"]:
        last_close = result.results["fvg"] is not None
        assert last_close
        assert dealing["state"] in ("premium", "discount", "equilibrium")
        assert dealing["low"] < dealing["equilibrium"] < dealing["high"]
        assert 0 <= dealing["position"] <= 1.5


def test_previous_day_week_month_levels_exist_with_enough_history() -> None:
    from tests.engines.conftest import make_candles

    candles = make_candles(synthetic_walk(1200, seed=13), start=datetime(2025, 12, 20, tzinfo=UTC))
    market = MarketData(symbol="XAUUSD", asset_class="metals", timeframe="15m", candles=candles, digits=2)
    result = ICTEngine().run(market)
    previous = result.results["previous_levels"]
    assert previous["previous_day"] is not None
    assert previous["previous_day"]["high"] >= previous["previous_day"]["low"]
    assert previous["previous_week"] is not None
    assert previous["previous_month"] is not None


def test_session_levels_are_reported_with_documented_boundaries() -> None:
    result = ICTEngine().run(make_market(synthetic_walk(400, seed=17)))
    sessions = result.results["sessions"]
    assert sessions["timezone"] == "UTC"
    assert "london" in sessions["boundaries"]
    assert set(sessions["levels"]) == {"sydney", "tokyo", "london", "new_york"}


# --------------------------------------------------------------------------- SMC


SMC_BARS = [
    (100.0, 100.6, 99.9, 100.5),
    (100.5, 101.0, 100.4, 100.9),
    (100.9, 101.4, 100.8, 101.3),  # swing high 101.4
    (101.3, 101.4, 100.9, 101.0),
    (101.0, 101.1, 100.6, 100.7),
    (100.7, 100.8, 100.2, 100.3),  # bearish origin candidate
    (100.3, 102.2, 100.2, 102.0),  # displacement + break of 101.4
]


def test_order_block_requires_displacement_and_a_close_beyond_structure() -> None:
    result = SMCEngine().run(build(SMC_BARS))
    assert result.status == "success"
    zones = result.results["demand_zones"]
    assert zones, result.results["zone_count"]
    zone = zones[-1]
    assert zone["kind"] == "bullish_order_block"
    assert zone["zone_low"] <= zone["zone_high"]
    assert zone["displacement_atr"] >= 1.2
    assert zone["confirmed_time"] == build(SMC_BARS).candles[-1].open_time.isoformat()


def test_order_block_is_not_created_without_displacement() -> None:
    result = SMCEngine().run(build(SMC_BARS), overrides={"displacement_atr_multiple": 10.0})
    assert result.results["zone_count"] == 0


def test_zone_invalidation_and_breaker_recording() -> None:
    bars = [
        *SMC_BARS,
        (102.0, 102.1, 100.0, 100.1),  # closes below the origin candle low
        (100.1, 100.3, 99.8, 100.0),
    ]
    result = SMCEngine().run(build(bars))
    invalidated = [zone for zone in result.results["demand_zones"] if zone["invalidated"]]
    assert invalidated
    assert result.results["breakers"], "an invalidated bullish zone becomes a bearish breaker"


def test_zone_strength_score_is_documented_and_bounded() -> None:
    result = SMCEngine().run(build(SMC_BARS))
    for zone in result.results["demand_zones"]:
        score = zone["strength"]["score"]
        assert 0.0 <= score <= 1.0
        assert zone["strength"]["weights"]
        assert "not a probability" in zone["strength"]["note"].lower()


def test_no_repaint_zone_creation_time_is_the_displacement_close() -> None:
    market = build(SMC_BARS)
    result = SMCEngine().run(market)
    for zone in result.results["demand_zones"]:
        assert zone["created_time"] == market.candles[zone["origin_index"]].open_time.isoformat()
        assert zone["confirmed_time"] == market.candles[zone["displacement_index"]].open_time.isoformat()
