"""Canonical concepts — the anti-double-counting layer.

Five modules can each "find an FVG": ICT reports a fair value gap, SMC reports the
imbalance that created an order block, price-action reports a gap-and-go. Those are
*one underlying event*. If each becomes an independent confirmation, the desk
manufactures conviction out of vocabulary.

So every detector finding is mapped onto a canonical concept id first. Two findings
with the same concept id in the same direction are **related evidence**, not two
independent confirmations. This module owns that mapping and the dedupe.

The mapping is deliberately conservative: where two concepts are genuinely distinct
(e.g. ``displacement`` vs ``imbalance``) they stay distinct. The rule is "same
underlying price event", not "sounds similar".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# --------------------------------------------------------------------------- registry

#: concept id -> (label, family). A family groups concepts that describe the same
#: kind of market fact, so "structural" vs "momentum" can be counted separately.
CONCEPTS: dict[str, tuple[str, str]] = {
    # structure / SMC
    "market_structure": ("Market structure (BOS/CHoCH)", "structure"),
    "structure_shift": ("Structure shift", "structure"),
    "order_block": ("Order block / supply-demand", "structure"),
    "imbalance": ("Fair value gap / imbalance", "structure"),
    "displacement": ("Displacement", "structure"),
    "liquidity_sweep": ("Liquidity sweep", "liquidity"),
    "liquidity_pool": ("Liquidity pool (BSL/SSL)", "liquidity"),
    "dealing_range": ("Dealing range / premium-discount", "structure"),
    "wyckoff_event": ("Wyckoff spring / upthrust", "structure"),
    # levels
    "support_resistance": ("Support / resistance zone", "level"),
    "pivot_level": ("Pivot level", "level"),
    "session_level": ("Session / prior-period extreme", "level"),
    "round_number": ("Psychological round number", "level"),
    "confluence_zone": ("Multi-source confluence zone", "level"),
    "role_reversal": ("Support-resistance role reversal", "level"),
    "dynamic_sr": ("Dynamic support/resistance", "level"),
    "fib_retracement": ("Fibonacci retracement", "level"),
    "fib_extension": ("Fibonacci extension", "level"),
    # trend
    "trend_alignment": ("Trend alignment", "trend"),
    "trend_strength": ("Trend strength (ADX/DI)", "trend"),
    "trend_flip": ("Trend flip", "trend"),
    "ma_cross": ("Moving-average cross", "trend"),
    "cloud_position": ("Ichimoku cloud position", "trend"),
    "tk_cross": ("Ichimoku Tenkan/Kijun cross", "trend"),
    "chikou": ("Chikou confirmation", "trend"),
    "mtf_alignment": ("Multi-timeframe alignment", "trend"),
    "channel_break": ("Channel break", "trend"),
    "atr_trail": ("ATR trailing band", "trend"),
    # momentum
    "momentum_trend": ("Momentum trend", "momentum"),
    "momentum_cross": ("Momentum cross", "momentum"),
    "momentum_extreme": ("Momentum extreme", "momentum"),
    "indecision": ("Indecision candle", "momentum"),
    "divergence": ("Divergence", "momentum"),
    # price action
    "candle_reversal": ("Candle reversal", "price_action"),
    "candle_rejection": ("Candle rejection", "price_action"),
    "range_compression": ("Range compression", "price_action"),
    "breakout": ("Breakout", "price_action"),
    "breakout_retest": ("Breakout + retest", "price_action"),
    "failed_break": ("Failed / false break", "price_action"),
    "pattern_reversal": ("Reversal pattern", "price_action"),
    "harmonic_pattern": ("Harmonic pattern", "price_action"),
    "trendline_break": ("Trendline break", "price_action"),
    "opening_range": ("Opening range", "price_action"),
    # volatility
    "volatility_regime": ("Volatility regime", "volatility"),
    "volatility_band": ("Volatility band", "volatility"),
    "volatility_compression": ("Volatility compression", "volatility"),
    # volume / flow
    "volume_profile": ("Volume profile (POC/VA)", "volume"),
    "order_flow_delta": ("Order-flow delta proxy", "volume"),
    "volume_confirmation": ("Volume confirmation", "volume"),
    "order_book": ("Order book", "volume"),
    "funding": ("Funding", "volume"),
    "positioning": ("Positioning", "volume"),
    # quant / macro
    "market_regime": ("Market regime", "quant"),
    "correlation": ("Correlation", "quant"),
    "mean_reversion": ("Mean reversion", "quant"),
    "execution_model": ("Execution model", "quant"),
    "ml_signal": ("ML signal", "quant"),
    "macro_event": ("Macro event", "macro"),
    "macro_driver": ("Macro driver", "macro"),
    "sentiment": ("Sentiment", "macro"),
    "flows": ("Fund / ETF flows", "macro"),
    "time_window": ("Time window", "macro"),
    "session_phase": ("Session phase", "macro"),
    "news_event": ("News event", "macro"),
}

#: Reverse map: engine evidence `kind` (or concept word) -> canonical concept id.
#: This is how a detector's raw vocabulary is normalised.
_ALIASES: dict[str, str] = {
    # structure
    "bos": "market_structure",
    "choch": "market_structure",
    "mss": "structure_shift",
    "structure": "market_structure",
    "external_structure": "market_structure",
    "internal_structure": "market_structure",
    "swing": "market_structure",
    "order_block": "order_block",
    "order_blocks": "order_block",
    "ob": "order_block",
    "breaker": "order_block",
    "breaker_block": "order_block",
    "mitigation": "order_block",
    "mitigation_block": "order_block",
    "supply_demand": "order_block",
    "supply_zone": "order_block",
    "demand_zone": "order_block",
    "fvg": "imbalance",
    "fair_value_gap": "imbalance",
    "inverse_fvg": "imbalance",
    "imbalance": "imbalance",
    "bpr": "imbalance",
    "displacement": "displacement",
    "sweep": "liquidity_sweep",
    "liquidity_sweep": "liquidity_sweep",
    "liquidity_raid": "liquidity_sweep",
    "liquidity": "liquidity_pool",
    "bsl": "liquidity_pool",
    "ssl": "liquidity_pool",
    "equal_highs": "liquidity_pool",
    "equal_lows": "liquidity_pool",
    "dealing_range": "dealing_range",
    "premium_discount": "dealing_range",
    "equilibrium": "dealing_range",
    "ote": "fib_retracement",
    "spring": "wyckoff_event",
    "upthrust": "wyckoff_event",
    "sign_of_strength": "wyckoff_event",
    "sign_of_weakness": "wyckoff_event",
    # levels
    "support": "support_resistance",
    "resistance": "support_resistance",
    "support_resistance": "support_resistance",
    "level": "support_resistance",
    "pivot": "pivot_level",
    "pivots": "pivot_level",
    "camarilla": "pivot_level",
    "previous_levels": "session_level",
    "session_high": "session_level",
    "session_low": "session_level",
    "previous_day": "session_level",
    "previous_week": "session_level",
    "round_number": "round_number",
    "psychological": "round_number",
    "confluence": "confluence_zone",
    "role_reversal": "role_reversal",
    "dynamic": "dynamic_sr",
    "fibonacci": "fib_retracement",
    "fib_retracement": "fib_retracement",
    "fib_extension": "fib_extension",
    "golden_zone": "fib_retracement",
    # trend
    "ema_stack": "trend_alignment",
    "stack": "trend_alignment",
    "alignment": "trend_alignment",
    "trend_regime": "trend_strength",
    "adx": "trend_strength",
    "di": "trend_strength",
    "psar": "trend_flip",
    "parabolic_sar": "trend_flip",
    "ma_cross": "ma_cross",
    "crossover": "ma_cross",
    "cloud": "cloud_position",
    "kumo": "cloud_position",
    "tk_cross": "tk_cross",
    "chikou": "chikou",
    "mtf": "mtf_alignment",
    "multi_timeframe": "mtf_alignment",
    "donchian": "channel_break",
    "supertrend": "atr_trail",
    # momentum
    "macd": "momentum_cross",
    "macd_cross": "momentum_cross",
    "momentum": "momentum_trend",
    "roc": "momentum_trend",
    "rsi": "momentum_extreme",
    "stochastic": "momentum_extreme",
    "cci": "momentum_extreme",
    "williams_r": "momentum_extreme",
    "extreme": "momentum_extreme",
    "doji": "indecision",
    "divergence": "divergence",
    # price action
    "engulfing": "candle_reversal",
    "pin_bar": "candle_rejection",
    "hammer": "candle_rejection",
    "shooting_star": "candle_rejection",
    "rejection": "candle_rejection",
    "inside_bar": "range_compression",
    "outside_bar": "range_compression",
    "breakout": "breakout",
    "breakout_retest": "breakout_retest",
    "retest": "breakout_retest",
    "false_breakout": "failed_break",
    "failed_breakout": "failed_break",
    "double_top": "pattern_reversal",
    "double_bottom": "pattern_reversal",
    "head_shoulders": "pattern_reversal",
    "harmonic": "harmonic_pattern",
    "trendline": "trendline_break",
    "opening_range": "opening_range",
    # volatility
    "atr": "volatility_regime",
    "volatility": "volatility_regime",
    "bollinger": "volatility_band",
    "squeeze": "volatility_compression",
    # volume
    "poc": "volume_profile",
    "value_area": "volume_profile",
    "volume_profile": "volume_profile",
    "delta": "order_flow_delta",
    "cvd": "order_flow_delta",
    "order_flow": "order_flow_delta",
    "volume": "volume_confirmation",
    "relative_volume": "volume_confirmation",
    "order_book": "order_book",
    "funding": "funding",
    "open_interest": "positioning",
    # quant / macro
    "regime": "market_regime",
    "correlation": "correlation",
    "mean_reversion": "mean_reversion",
    "grid": "execution_model",
    "ml": "ml_signal",
    "macro": "macro_event",
    "macro_event": "macro_event",
    "yields": "macro_driver",
    "dxy": "macro_driver",
    "sentiment": "sentiment",
    "fear_greed": "sentiment",
    "flows": "flows",
    "session": "time_window",
    "kill_zone": "time_window",
    "phase": "session_phase",
    "news": "news_event",
}


def canonical_concept(word: str | None) -> str | None:
    """Map a detector's vocabulary onto a canonical concept id (or None)."""
    if not word:
        return None
    key = str(word).strip().lower().replace(" ", "_").replace("-", "_")
    if key in CONCEPTS:
        return key
    return _ALIASES.get(key)


def concept_label(concept_id: str) -> str:
    return CONCEPTS.get(concept_id, (concept_id, "other"))[0]


def concept_family(concept_id: str) -> str:
    return CONCEPTS.get(concept_id, (concept_id, "other"))[1]


def concept_for_evidence(kind: str) -> str | None:
    """Convenience wrapper so callers do not import the alias table."""
    return canonical_concept(kind)


# --------------------------------------------------------------------------- findings


@dataclass(slots=True)
class Finding:
    """One detector finding, already reduced to a canonical concept."""

    strategy_id: str
    detector: str
    concept: str | None
    direction: str  # BULLISH | BEARISH | NEUTRAL
    statement: str = ""
    value: float | None = None
    status: str = "DETECTED"

    @property
    def family(self) -> str:
        return concept_family(self.concept) if self.concept else "other"


@dataclass(slots=True)
class DedupedEvidence:
    """Findings grouped by concept, so duplicates are visible rather than summed."""

    independent: list[Finding] = field(default_factory=list)
    related: list[dict[str, Any]] = field(default_factory=list)
    duplicate: list[dict[str, Any]] = field(default_factory=list)

    @property
    def independent_concepts(self) -> list[str]:
        return [f.concept for f in self.independent if f.concept]

    def to_dict(self) -> dict[str, Any]:
        return {
            "independent": [
                {
                    "strategy_id": f.strategy_id,
                    "detector": f.detector,
                    "concept": f.concept,
                    "concept_label": concept_label(f.concept) if f.concept else None,
                    "family": f.family,
                    "direction": f.direction,
                    "statement": f.statement,
                    "status": f.status,
                }
                for f in self.independent
            ],
            "related": self.related,
            "duplicate": self.duplicate,
            "independent_count": len(self.independent),
            "independent_concepts": self.independent_concepts,
        }


def dedupe_findings(findings: list[Finding]) -> DedupedEvidence:
    """Collapse findings onto canonical concepts.

    Rules:
    * A concept seen once is independent evidence.
    * A concept seen again in the *same* direction is related evidence (it supports
      the same fact but does not add a second independent confirmation).
    * A concept seen in the *opposite* direction is a genuine conflict and stays
      visible as a contradiction rather than being silently dropped.
    """
    by_concept: dict[str, list[Finding]] = {}
    no_concept: list[Finding] = []
    for finding in findings:
        if not finding.concept:
            no_concept.append(finding)
            continue
        by_concept.setdefault(finding.concept, []).append(finding)

    result = DedupedEvidence()
    for concept, group in by_concept.items():
        directions = {f.direction for f in group}
        primary = group[0]
        result.independent.append(primary)
        if len(group) > 1:
            entry = {
                "concept": concept,
                "concept_label": concept_label(concept),
                "strategies": [f.strategy_id for f in group],
                "same_direction": len(directions) == 1,
                "directions": sorted(directions),
            }
            if len(directions) == 1:
                result.related.append(entry)
            else:
                result.duplicate.append(entry)
    # Findings with no canonical concept cannot be counted as independent evidence
    # (we cannot prove they are not duplicates), so they are reported separately.
    for finding in no_concept:
        result.duplicate.append(
            {
                "concept": None,
                "concept_label": "Unclassified finding",
                "strategies": [finding.strategy_id],
                "same_direction": True,
                "directions": [finding.direction],
            }
        )
    return result
