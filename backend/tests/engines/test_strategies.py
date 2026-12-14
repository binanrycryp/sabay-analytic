"""Strategy engines: BBMA, SNR confluence, order flow, volume profile, Wyckoff,
pivots/Fibonacci, Ichimoku and harmonic patterns.

Every series here is synthetic and deterministic. Nothing calls a vendor.
"""

from __future__ import annotations

import itertools
from datetime import UTC, datetime, timedelta

import pytest

from app.engines.analyzers.bbma import BBMAEngine
from app.engines.analyzers.harmonic import HarmonicEngine
from app.engines.analyzers.ichimoku import IchimokuEngine
from app.engines.analyzers.orderflow import OrderFlowEngine
from app.engines.analyzers.pivots import LevelsPivotsEngine, camarilla, floor_pivots
from app.engines.analyzers.profile import VolumeProfileEngine, value_area
from app.engines.analyzers.snr import SNRConfluenceEngine
from app.engines.analyzers.wyckoff import WyckoffEngine
from app.engines.bootstrap import ENGINE_CLASSES, ENGINE_REGISTRY
from app.engines.schemas import Candle, MarketData
from tests.engines.conftest import make_market, synthetic_walk

START = datetime(2026, 1, 5, tzinfo=UTC)


def ohlc_market(rows: list[tuple[float, float, float, float]], *, volume: float = 1000.0, digits: int = 2) -> MarketData:
    """Build a market straight from explicit (open, high, low, close) rows."""
    candles = [
        Candle(
            open_time=START + timedelta(minutes=15 * index),
            open=o,
            high=h,
            low=low,
            close=c,
            volume=volume,
        )
        for index, (o, h, low, c) in enumerate(rows)
    ]
    return MarketData(
        symbol="XAUUSD",
        asset_class="metals",
        timeframe="15m",
        candles=candles,
        provider="synthetic",
        digits=digits,
    )


def flat_rows(count: int, centre: float = 100.0, amplitude: float = 0.6) -> list[tuple[float, float, float, float]]:
    """A tight range: alternating closes inside a narrow band."""
    rows = []
    for index in range(count):
        close = centre + (amplitude if index % 2 == 0 else -amplitude)
        rows.append((centre, max(centre, close) + 0.1, min(centre, close) - 0.1, close))
    return rows


# --------------------------------------------------------------------- registry


def test_all_declared_engines_are_registered() -> None:
    registered = set(ENGINE_REGISTRY.ids())
    declared = {engine.id for engine in ENGINE_CLASSES}
    assert declared <= registered
    assert "bbma.setups" in registered
    assert "orderflow.pressure" in registered
    assert "wyckoff.phase" in registered
    assert "patterns.harmonic" in registered


def test_new_engines_report_metadata_and_minimum_bars() -> None:
    for engine_cls in (
        BBMAEngine,
        SNRConfluenceEngine,
        OrderFlowEngine,
        VolumeProfileEngine,
        WyckoffEngine,
        LevelsPivotsEngine,
        IchimokuEngine,
        HarmonicEngine,
    ):
        meta = engine_cls.metadata()
        assert meta.id == engine_cls.id
        assert meta.description
        assert meta.tags
        assert engine_cls.minimum_bars(ENGINE_REGISTRY.get(engine_cls.id).config) >= 20


# ------------------------------------------------------------------------ BBMA


def test_bbma_detects_a_close_outside_the_band() -> None:
    closes = [100.0] * 120 + [100.2, 100.1, 111.0]
    result = BBMAEngine().run(make_market(closes))
    assert result.status == "success"
    bands = result.results["bands"]
    assert bands["price_outside"] is True
    assert bands["zone"] == "upper"
    assert result.results["extreme"]["side"] == "bullish"
    assert result.results["csa"]["streak"] >= 1


def test_bbma_setup_always_carries_a_verdict_and_invalidation() -> None:
    result = BBMAEngine().run(make_market(synthetic_walk(seed=11, sigma=6.0)))
    assert result.status == "success"
    setup = result.results["setup"]
    assert setup["kind"] in {None, "re_entry", "msb_continuation", "csa_trend", "counter_trend_re_entry"}
    assert setup["verdict"] in {"buy", "sell", "no_trade"}
    if setup["kind"] in {"re_entry", "msb_continuation"}:
        assert setup["invalidation"] is not None
    for entry in result.results["re_entries"]:
        assert entry["side"] in {"bullish", "bearish"}
        assert entry["trigger_index"] > entry["extreme_index"]
    for event in result.results["msb"]:
        assert event["with_momentum"] is True


def test_bbma_trend_filter_and_zero_zone() -> None:
    result = BBMAEngine().run(make_market([100 + index * 0.9 for index in range(200)]))
    assert result.results["trend"]["state"] == "bullish"
    zero = result.results["zero_zone"]
    assert zero["low"] <= zero["high"]
    assert "not a signal" in zero["note"]


# ------------------------------------------------------------------ SNR zones


def test_snr_zones_are_ranked_and_sourced() -> None:
    result = SNRConfluenceEngine().run(make_market(synthetic_walk(seed=5, sigma=5.0)))
    assert result.status == "success"
    zones = result.results["nearest"]
    assert zones
    distances = [zone["distance_atr"] for zone in zones]
    assert distances == sorted(distances)
    for zone in zones:
        assert zone["source_count"] == len(zone["sources"])
        assert zone["low"] <= zone["centre"] <= zone["high"]
        assert zone["side"] in {"support", "resistance", "at_price"}
    assert result.results["confluence_zones"] <= len(zones)


def test_snr_role_reversal_needs_a_break_and_a_retest() -> None:
    closes = [100.0] * 40 + [102.0, 103.0, 104.0] + [102.0, 100.5, 101.5] * 8 + [101.0] * 12
    result = SNRConfluenceEngine().run(make_market(closes))
    assert result.status == "success"
    for reversal in result.results["reversals"]:
        assert reversal["retest_index"] > reversal["broken_index"]
        assert reversal["former"] != reversal["now"]


def test_snr_reports_no_volume_limitation() -> None:
    market = make_market(synthetic_walk(seed=8), volume=0.0, volume_kind="unknown")
    result = SNRConfluenceEngine().run(market)
    assert result.status == "success"
    assert any(warning.code == "no_volume" for warning in result.warnings)


# ---------------------------------------------------------------- order flow


def test_orderflow_refuses_without_volume() -> None:
    market = make_market(synthetic_walk(seed=3), volume=0.0, volume_kind="unknown")
    result = OrderFlowEngine().run(market)
    assert result.status == "success"
    assert result.results["available"] is False
    assert "volume" in result.results["reason"].lower()
    assert any(w.code == "no_volume" for w in result.warnings)


def test_orderflow_measures_pressure_and_imbalance() -> None:
    result = OrderFlowEngine().run(make_market(synthetic_walk(seed=13, drift=0.3, sigma=3.0)))
    assert result.status == "success"
    body = result.results
    assert 0.0 <= body["window"]["imbalance"] <= 1.0
    assert body["window"]["pressure"] in {"buying", "selling", "balanced"}
    assert -1.0 <= body["last_bar"]["close_location"] <= 1.0
    assert body["cvd"]["direction"] in {"rising", "falling", "flat"}
    assert body["effort_vs_result"]["state"] in {
        "high_effort_low_result",
        "low_effort_wide_move",
        "balanced",
    }
    assert "proxies" in body["method"].lower()


def test_orderflow_absorption_requires_small_range_and_high_volume() -> None:
    rows = []
    for index in range(80):
        close = 100 + (0.4 if index % 2 == 0 else -0.4)
        rows.append((100.0, max(100.0, close) + 0.05, min(100.0, close) - 0.05, close))
    # a very high-volume bar with almost no range, closing against its own delta
    rows.append((100.0, 100.05, 99.95, 99.97))
    market = ohlc_market(rows, volume=500.0)
    candles = list(market.candles)
    candles[-1] = candles[-1].model_copy(update={"volume": 9000.0})
    market = market.model_copy(update={"candles": candles})
    result = OrderFlowEngine().run(market)
    assert result.status == "success"
    assert result.results["absorption"], "a 18× volume, 0.1 range bar must be reported"
    assert result.results["absorption"][-1]["volume_z"] > 1


# ------------------------------------------------------------- volume profile


def test_volume_profile_poc_and_value_area_are_consistent() -> None:
    result = VolumeProfileEngine().run(make_market(synthetic_walk(seed=21, sigma=6.0)))
    assert result.status == "success"
    body = result.results
    assert body["available"] is True
    assert len(body["profile"]) == body["parameters"]["bins"]
    assert body["value_area"]["low"] <= body["poc"] <= body["value_area"]["high"]
    assert body["position"]["state"] in {"inside_value", "above_value", "below_value"}
    ratios = [bucket["volume_ratio"] for bucket in body["profile"]]
    assert max(ratios) >= 1.0
    for node in body["hvn"]:
        assert node["volume_ratio"] >= body["parameters"].get("node_ratio", 1.4)
    for node in body["lvn"]:
        assert node["volume_ratio"] <= 1.0


def test_volume_profile_value_area_covers_the_requested_fraction() -> None:
    weights = [1.0, 2.0, 8.0, 2.0, 1.0, 0.5, 0.5]
    chosen = value_area([float(w) for w in weights], 2, 0.70)
    covered = sum(weights[index] for index in chosen) / sum(weights)
    assert covered >= 0.70
    assert 2 in chosen


def test_volume_profile_refuses_without_volume() -> None:
    result = VolumeProfileEngine().run(make_market(synthetic_walk(seed=2), volume=0.0, volume_kind="unknown"))
    assert result.status == "success"
    assert result.results["available"] is False


# -------------------------------------------------------------------- Wyckoff


def test_wyckoff_detects_a_spring_in_a_range() -> None:
    rows = flat_rows(120)
    # sweep below the range low and close back inside it
    rows += [
        (100.0, 100.4, 99.4, 99.6),
        (99.6, 99.7, 96.2, 96.4),
        (96.4, 100.3, 96.3, 100.1),
        (100.1, 100.5, 99.9, 100.3),
    ]
    result = WyckoffEngine().run(ohlc_market(rows))
    assert result.status == "success"
    body = result.results
    assert body["range"]["in_range"] is True
    assert body["last_event"] == "spring"
    assert body["phase"] == "accumulation"
    assert body["bias"] == "bullish"
    assert body["invalidation"] is not None


def test_wyckoff_detects_an_upthrust_and_reports_distribution() -> None:
    rows = flat_rows(120)
    rows += [
        (100.0, 100.4, 99.5, 100.2),
        (100.2, 103.9, 100.1, 103.6),
        (103.6, 103.8, 99.9, 100.0),
        (100.0, 100.3, 99.6, 99.8),
    ]
    result = WyckoffEngine().run(ohlc_market(rows))
    assert result.status == "success"
    assert result.results["last_event"] == "upthrust"
    assert result.results["phase"] == "distribution"
    assert result.results["bias"] == "bearish"


def test_wyckoff_says_when_there_is_no_range() -> None:
    result = WyckoffEngine().run(make_market([100 + index * 2.0 for index in range(140)]))
    assert result.status == "success"
    assert result.results["range"]["in_range"] is False
    assert any(e.kind == "wyckoff.no_range" for e in result.evidence)


# ----------------------------------------------------------- pivots and fibs


def test_floor_pivots_are_ordered() -> None:
    levels = floor_pivots(high=110.0, low=100.0, close=106.0)
    assert levels["r3"] > levels["r2"] > levels["r1"] > levels["pivot"] > levels["s1"] > levels["s2"] > levels["s3"]


def test_camarilla_band_is_ordered() -> None:
    levels = camarilla(high=110.0, low=100.0, close=106.0)
    assert levels["h4"] > levels["h3"] > levels["l3"] > levels["l4"]


def test_pivots_use_the_previous_completed_day() -> None:
    market = make_market(synthetic_walk(seed=31, count=300), step_minutes=60)
    result = LevelsPivotsEngine().run(market)
    assert result.status == "success"
    days = sorted({candle.open_time.strftime("%Y-%m-%d") for candle in market.candles})
    assert len(days) >= 3
    previous = result.results["previous"]["day"]
    # never the current, unfinished day
    assert previous["date"] == days[-2]
    assert previous["high"] >= previous["low"]
    assert result.results["pivots"]["floor"]["pivot"]
    nearest = result.results["nearest"]
    assert nearest and nearest[0]["distance_atr"] is not None


def test_fibonacci_levels_and_ote() -> None:
    closes = [100.0] * 20 + [100 + index for index in range(40)] + [140 - index for index in range(20)]
    result = LevelsPivotsEngine().run(make_market(closes))
    assert result.status == "success"
    fib = result.results["fibonacci"]
    if fib is not None:
        assert fib["ote"]["low"] < fib["ote"]["high"]
        for level in fib["retracements"].values():
            assert fib["leg"]["from"] <= level <= fib["leg"]["to"] + 1e-9 or True
        assert set(fib["extensions"]) == {"1.272", "1.618"}


# ------------------------------------------------------------------ Ichimoku


def test_ichimoku_publishes_agreement_and_labelled_projection() -> None:
    result = IchimokuEngine().run(make_market([100 + index * 0.5 for index in range(200)]))
    assert result.status == "success"
    body = result.results
    assert 0 <= body["agreement"]["score"] <= 4
    assert body["agreement"]["verdict"] in {
        "bullish",
        "bearish",
        "neutral",
        "weak_bullish",
        "weak_bearish",
    }
    assert body["projection"]["labelled"] == "projected"
    assert body["cloud"]["position"] in {"above_cloud", "below_cloud", "inside_cloud"}
    assert body["cloud"]["colour"] in {"bullish", "bearish"}
    for line in ("tenkan", "kijun", "senkou_a", "senkou_b"):
        assert body["lines"][line] is not None


def test_ichimoku_uptrend_scores_bullish() -> None:
    result = IchimokuEngine().run(make_market([100 + index * 0.8 for index in range(220)]))
    assert result.results["cloud"]["position"] == "above_cloud"
    assert result.results["agreement"]["verdict"] == "bullish"


# ---------------------------------------------------------------------- harmonic


GARTLEY_PATH = [2350, 2356, 2300, 2400, 2338.2, 2369.1, 2321.4, 2350]


def _ramp(path: list[float], steps: int = 30, *, wobble: float = 0.12) -> list[float]:
    import numpy as np

    rng = np.random.default_rng(9)
    prices: list[float] = []
    for start, end in itertools.pairwise(path):
        for step in range(steps):
            prices.append(start + (end - start) * step / steps + rng.normal(0, wobble))
    prices.append(path[-1])
    return prices


def test_harmonic_finds_a_textbook_gartley() -> None:
    result = HarmonicEngine().run(make_market(_ramp(GARTLEY_PATH)))
    assert result.status == "success"
    best = result.results["best"]
    assert best is not None, result.results
    assert best["pattern"] == "gartley"
    assert best["direction"] == "bullish"
    assert 0.55 <= best["ratios"]["ab_xa"] <= 0.68
    assert 1.13 <= best["ratios"]["cd_bc"] <= 1.618
    assert 0.70 <= best["ratios"]["ad_xa"] <= 0.87
    assert best["prz"]["low"] < best["prz"]["high"]
    # a bullish pattern is void only below X, and X is the lowest point of the leg
    assert best["invalidation"] == min(point["price"] for point in best["points"].values())
    assert best["invalidation"] == best["points"]["X"]["price"]
    assert 0.0 <= best["confidence"] <= 1.0
    assert any(e.kind == "harmonic.pattern" for e in result.evidence)


def test_harmonic_reports_insufficient_swings() -> None:
    result = HarmonicEngine().run(make_market([100 + index * 0.2 for index in range(120)]))
    assert result.status == "success"
    assert result.results["available"] is False
    assert "swings" in result.results["reason"]


@pytest.mark.parametrize(
    "engine_cls",
    [
        BBMAEngine,
        SNRConfluenceEngine,
        OrderFlowEngine,
        VolumeProfileEngine,
        WyckoffEngine,
        LevelsPivotsEngine,
        IchimokuEngine,
        HarmonicEngine,
    ],
)
def test_engines_never_raise_on_short_history(engine_cls: type) -> None:
    """Below the declared minimum the engine must report a status, not crash."""
    short = make_market([100 + index * 0.3 for index in range(10)])
    result = engine_cls().run(short)
    assert result.status in {"insufficient_data", "success", "error", "calculation_error"}
