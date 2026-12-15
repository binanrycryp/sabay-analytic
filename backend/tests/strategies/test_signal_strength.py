"""Signal strength: the entry-quality gates that decide whether a setup is worth it.

These tests pin behaviour that used to be absent — a cascade is not a trend, a wide
spread is not an edge, an extended entry is a chase, and a score below the floor is
not a signal.
"""

from __future__ import annotations

import math

from app.engines.strategies.evidence import MarketSnapshot
from app.engines.strategies.regime import classify
from app.engines.strategies.reliability import (
    MIN_REGIME_SAMPLE,
    Outcome,
    conditional_weights,
)
from app.engines.strategies.setups import (
    MAX_EXTENSION_ATR,
    MAX_SPREAD_R,
    MIN_SCORE,
    _extension_atr,
    _reliability_for,
    _volatility_spike,
    build,
)

START = 1_700_000_000_000
TF = 15 * 60 * 1000


def candles(n: int = 220, step: float = 0.6, wick: float = 0.2) -> list[dict]:
    out, price = [], 2000.0
    for index in range(n):
        cycle = math.sin(index / 7.0) * 0.8
        open_ = price
        close = price + step + cycle * 0.4
        high = max(open_, close) + abs(cycle) * 0.3 + wick
        low = min(open_, close) - abs(cycle) * 0.3 - wick
        out.append({"t": START + index * TF, "o": open_, "h": high, "l": low, "c": close, "v": 1000})
        price = close
    return out


def snapshot(bars: list[dict], **overrides) -> MarketSnapshot:
    ctx = {
        "symbol": "BTCUSDT",
        "timeframe": "15m",
        "asset_class": "crypto",
        "bars": bars,
        "data_status": "LIVE",
    }
    ctx.update(overrides)
    return MarketSnapshot.from_context(ctx)


# ------------------------------------------------------------ helpers


def test_volatility_spike_measures_atr_against_its_own_median():
    calm = candles()
    spiking = candles()[:-14] + [
        {**bar, "h": bar["h"] + 40, "l": bar["l"] - 40} for bar in candles()[-14:]
    ]

    calm_ratio = _volatility_spike(tuple((b["t"], b["o"], b["h"], b["l"], b["c"], 0) for b in calm))
    spike_ratio = _volatility_spike(
        tuple((b["t"], b["o"], b["h"], b["l"], b["c"], 0) for b in spiking)
    )

    assert calm_ratio is not None and spiking is not None
    assert calm_ratio < 1.5
    assert spike_ratio > 2.5


def test_volatility_spike_is_silent_without_enough_history():
    assert _volatility_spike(tuple((i, 1.0, 1.1, 0.9, 1.0, 0) for i in range(10))) is None


def test_extension_is_zero_near_the_mean_and_large_on_a_ramp():
    flat = tuple((b["t"], b["o"], b["h"], b["l"], 2000.0, 0) for b in candles())
    ramp = tuple((b["t"], b["o"], b["h"], b["l"], 2000.0 + i * 5, 0) for i, b in enumerate(candles()))

    assert _extension_atr(flat, 1.0) == 0.0
    ramped = _extension_atr(ramp, 1.0)
    assert ramped is not None and ramped > MAX_EXTENSION_ATR


def test_extension_needs_history():
    assert _extension_atr(tuple((i, 1.0, 1.1, 0.9, 1.0, 0) for i in range(5)), 1.0) is None


# ------------------------------------------------------------ reliability


def test_reliability_accepts_flat_and_regime_nested_maps():
    assert _reliability_for({"trend_following": 0.7}, "trend_following", "TRENDING_UP") == 0.7
    nested = {"trend_following": {"all": 0.6, "TRENDING_UP": 0.42}}
    assert _reliability_for(nested, "trend_following", "TRENDING_UP") == 0.42
    # An unseen regime falls back to the family record, not to a guess.
    assert _reliability_for(nested, "trend_following", "RANGE") == 0.6
    assert _reliability_for(None, "trend_following", "RANGE") == 0.5
    assert _reliability_for({"x": {"all": "bad"}}, "x", "RANGE") == 0.5


def _record(family: str, regime: str, result: str, r: float) -> Outcome:
    return Outcome(
        strategy_id=None,
        family_id=family,
        symbol="BTCUSDT",
        timeframe="15m",
        regime=regime,
        outcome=result,
        r_multiple=r,
    )


def test_conditional_weights_split_by_regime_only_when_the_sample_allows():
    records = [
        *[_record("breakout", "TRENDING_UP", "tp2", 2.0) for _ in range(MIN_REGIME_SAMPLE)],
        *[_record("breakout", "RANGE", "sl", -1.0) for _ in range(3)],
    ]
    table = conditional_weights(records)

    entry = table["breakout"]
    assert "all" in entry
    assert "TRENDING_UP" in entry
    # Three range outcomes are below the bar, so RANGE gets no weight of its own.
    assert "RANGE" not in entry


def test_conditional_weights_ignore_unlabelled_regimes():
    records = [_record("breakout", "", "tp2", 2.0) for _ in range(MIN_REGIME_SAMPLE)]
    table = conditional_weights(records)

    assert set(table["breakout"]) == {"all"}


# ------------------------------------------------------------ gates in build


def test_a_cascade_is_refused_even_when_the_bias_is_clear():
    spiking = candles()[:-14] + [
        {**bar, "h": bar["h"] + 40, "l": bar["l"] - 40} for bar in candles()[-14:]
    ]
    snap = snapshot(spiking)
    outcome = build(
        snap,
        classify(snap),
        bias_votes={"BULLISH": 3, "BEARISH": 0},
        confirmations_by_family={"trend_following": ["trend.ema_stack", "smc.bos"]},
    )

    assert outcome.proposals == []
    assert any(r["reason"] == "volatility_spike" for r in outcome.rejections)


def test_a_spread_that_eats_the_risk_is_refused():
    snap = snapshot(candles(), spread=50.0)
    outcome = build(
        snap,
        classify(snap),
        bias_votes={"BULLISH": 3, "BEARISH": 0},
        confirmations_by_family={"trend_following": ["trend.ema_stack", "smc.bos"]},
    )

    reasons = {r["reason"] for r in outcome.rejections}
    assert "spread_dominates_risk" in reasons
    assert outcome.proposals == []
    assert MAX_SPREAD_R < 1.0


def test_below_the_score_floor_is_not_a_signal():
    snap = snapshot(candles())
    outcome = build(
        snap,
        classify(snap),
        bias_votes={"BULLISH": 3, "BEARISH": 0},
        confirmations_by_family={"trend_following": ["trend.ema_stack", "smc.bos"]},
        # The floor is a dial now: the risk profile supplies the default, and an
        # explicit min_score overrides it.
        min_score=0.99,
    )

    assert outcome.proposals == []
    assert any(r["reason"] == "below_quality_floor" for r in outcome.rejections)
    assert MIN_SCORE < 0.99


def test_regime_reliability_reaches_the_score():
    snap = snapshot(candles())
    read = classify(snap)
    common = dict(bias_votes={"BULLISH": 3, "BEARISH": 0})
    confirmations = {"trend_following": ["trend.ema_stack", "smc.bos"]}

    weak = build(snap, read, min_score=0.0, family_reliability={"trend_following": {"all": 0.0}}, **common,
                 confirmations_by_family=confirmations)
    strong = build(snap, read, min_score=0.0, family_reliability={"trend_following": {"all": 1.0}}, **common,
                   confirmations_by_family=confirmations)

    assert weak.proposals and strong.proposals
    assert strong.proposals[0].score > weak.proposals[0].score


# ------------------------------------------------------------ signal density

from app.engines.strategies.regime import RegimeRead  # noqa: E402


def _transitional() -> RegimeRead:
    return RegimeRead(regime="TRANSITIONAL", status="OK", atr_value=2.0)


def _structural_build(snap, **overrides):
    kwargs = dict(
        bias_votes={"BULLISH": 5, "BEARISH": 0},
        confirmations_by_family={"trend_following": ["smc.bos"]},
        confirmed_by_family={"trend_following": ["smc.bos"]},
        # A single confirmation is a thin setup: it only clears the floor when the
        # family itself has a measured record. This keeps the test about the gate.
        family_reliability={"trend_following": {"all": 1.0}},
    )
    kwargs.setdefault("min_score", 0.0)  # this file tests the tape gate, not the floor
    kwargs.update(overrides)
    return build(snap, _transitional(), **kwargs)


def test_a_strong_tape_lets_one_confirmed_structural_reading_trade():
    """One confirmation is enough when the tape clears quorum by two votes."""
    snap = snapshot(candles())

    outcome = _structural_build(snap)

    assert outcome.proposals, [r["reason"] for r in outcome.rejections]
    assert outcome.proposals[0].family_id == "trend_following"


def test_a_bare_quorum_does_not_buy_the_single_confirmation_rule():
    snap = snapshot(candles())

    outcome = _structural_build(snap, bias_votes={"BULLISH": 3, "BEARISH": 0})

    reasons = {r["reason"] for r in outcome.rejections}
    assert outcome.proposals == []
    # TRENDING-only family on a TRANSITIONAL tape, and the tape is only at quorum.
    assert "regime_incompatible" in reasons or "insufficient_confirmation" in reasons


def test_the_single_confirmation_must_actually_be_confirmed():
    snap = snapshot(candles())

    outcome = _structural_build(snap, confirmed_by_family={})

    assert outcome.proposals == []
    assert any(r["reason"] == "insufficient_confirmation" for r in outcome.rejections)


def test_one_indicator_reading_still_cannot_trade_on_a_strong_tape():
    snap = snapshot(candles())

    outcome = _structural_build(
        snap,
        confirmations_by_family={"trend_following": ["trend.ema_stack"]},
        confirmed_by_family={"trend_following": ["trend.ema_stack"]},
    )

    assert outcome.proposals == []
    reasons = {r["reason"] for r in outcome.rejections}
    assert "no_structural_evidence" in reasons or "insufficient_confirmation" in reasons


def test_min_score_override_moves_the_density_dial():
    snap = snapshot(candles())

    strict = _structural_build(snap, min_score=0.99)
    loose = _structural_build(snap, min_score=0.30)

    assert strict.proposals == []
    assert any(r["reason"] == "below_quality_floor" for r in strict.rejections)
    assert loose.proposals
