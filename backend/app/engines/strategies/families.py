"""The 16 canonical Strategy Families over the existing 99-strategy catalog.

Why a family layer instead of a re-taxonomy
-------------------------------------------
``catalog.py`` already defines 99 strategies in 12 categories and is covered by
tests. Rewriting those definitions to match the 16 brief-mandated families would
re-touch every strategy and risk regressions for no analytical gain. So the 16
families are a **view** over the catalog:

* every family owns an explicit, ordered list of catalog strategy ids;
* every catalog strategy belongs to **exactly one** family (a macro strategy is
  "context", never a trade setup);
* :func:`coverage` proves the mapping is total, and the test suite fails if a new
  catalog strategy is added without a family home.

That gives the brief's 16 families a single canonical identity source
(``catalog.py``) instead of a second competing definition.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.engines.strategies.catalog import all_strategies, get_strategy

#: Families that produce directional trade setups. Ordered as the brief lists them.
TRADE_FAMILIES: tuple[str, ...] = (
    "trend_following",
    "trend_reversal",
    "breakout",
    "ict",
    "smc",
    "price_action",
    "snr",
    "liquidity",
    "range_mean_reversion",
    "momentum",
    "volatility",
    "volume_orderflow",
    "session",
    "harmonic_patterns",
    "quant_statistical",
    "advanced_snr",
)

#: Not a trade family: macro data informs bias but never places a level.
CONTEXT_FAMILY = "macro_context"


@dataclass(frozen=True, slots=True)
class FamilyDef:
    id: str
    name: str
    order: int
    description: str
    strategy_ids: tuple[str, ...]
    #: Market regimes where this family is structurally appropriate. ``None``
    #: means "regime-agnostic" and is stated rather than guessed.
    regimes: tuple[str, ...] = ()
    timeframes: tuple[str, ...] = ()
    kind: str = "trade"  # "trade" | "context"

    @property
    def detectors(self) -> tuple[str, ...]:
        """Engine ids this family depends on, in catalog order, de-duplicated."""
        seen: list[str] = []
        for sid in self.strategy_ids:
            definition = get_strategy(sid)
            if definition and definition.detector and definition.detector not in seen:
                seen.append(definition.detector)
        return tuple(seen)

    @property
    def executable_ids(self) -> tuple[str, ...]:
        """Strategies in this family that have a working detector."""
        return tuple(
            sid
            for sid in self.strategy_ids
            if (definition := get_strategy(sid)) is not None and definition.executable
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "order": self.order,
            "description": self.description,
            "strategy_count": len(self.strategy_ids),
            "executable_count": len(self.executable_ids),
            "detectors": list(self.detectors),
            "regimes": list(self.regimes),
            "timeframes": list(self.timeframes),
            "strategies": list(self.strategy_ids),
        }


def _f(**kwargs: Any) -> FamilyDef:
    return FamilyDef(**kwargs)


#: The 16 trade families + 1 context family. Ids are the brief's, verbatim in intent.
FAMILIES: tuple[FamilyDef, ...] = (
    _f(
        id="trend_following",
        name="Trend Following",
        order=1,
        description=(
            "Ride an established direction: EMA/stack alignment, higher-high/higher-low "
            "structure, Ichimoku, ADX strength, PSAR, multi-timeframe agreement."
        ),
        regimes=("TRENDING_UP", "TRENDING_DOWN"),
        strategy_ids=(
            "trend.adx_strength",
            "trend.donchian",
            "trend.ema_stack",
            "trend.hh_hl",
            "trend.ichimoku",
            "trend.ma_crossover",
            "trend.macd_continuation",
            "trend.mtf_alignment",
            "trend.psar",
            "trend.supertrend",
        ),
    ),
    _f(
        id="trend_reversal",
        name="Trend Reversal",
        order=2,
        description=(
            "Fade an exhausted move at a structural turn: Wyckoff phase, exhaustion, "
            "failed breakout, double top/bottom, head and shoulders, Quasimodo."
        ),
        regimes=("RANGE", "TRANSITIONAL", "TRENDING_DOWN", "TRENDING_UP"),
        strategy_ids=(
            "rev.double_top_bottom",
            "rev.exhaustion",
            "rev.failed_breakout",
            "rev.head_shoulders",
            "rev.quasimodo",
            "rev.wyckoff",
        ),
    ),
    _f(
        id="breakout",
        name="Breakout",
        order=3,
        description=(
            "Trade acceptance beyond a defined boundary: Donchian, range breakout, "
            "S/R break, volatility expansion, volume-confirmed break."
        ),
        regimes=("TRENDING_UP", "TRENDING_DOWN", "TRANSITIONAL"),
        strategy_ids=(
            "bo.donchian",
            "bo.range",
            "bo.sr_breakout",
            "bo.volatility_expansion",
            "bo.volume_confirmed",
        ),
    ),
    _f(
        id="ict",
        name="ICT",
        order=4,
        description=(
            "Inner Circle Trader concepts: previous day/week levels, OTE, silver bullet, "
            "SMT divergence, unicorn model, ICT accumulation/manipulation legs."
        ),
        regimes=("RANGE", "TRANSITIONAL", "TRENDING_UP", "TRENDING_DOWN"),
        strategy_ids=(
            "ict.aml",
            "ict.ote",
            "ict.previous_levels",
            "ict.silver_bullet",
            "ict.smt_divergence",
            "ict.unicorn",
        ),
    ),
    _f(
        id="smc",
        name="SMC",
        order=5,
        description=(
            "Smart Money Concepts: BOS/CHoCH/MSS, order blocks, breaker and mitigation "
            "blocks, FVG, displacement, premium/discount."
        ),
        regimes=("TRENDING_UP", "TRENDING_DOWN", "RANGE"),
        strategy_ids=(
            "smc.bos",
            "smc.bpr",
            "smc.breaker_block",
            "smc.choch",
            "smc.displacement",
            "smc.fvg",
            "smc.mitigation_block",
            "smc.mss",
            "smc.order_block",
            "smc.premium_discount",
        ),
    ),
    _f(
        id="price_action",
        name="Price Action",
        order=6,
        description=(
            "Candle geometry and simple structure: pin bar, engulfing, doji, inside/outside, "
            "breakout-retest, false breakout, trendline break, morning/evening star."
        ),
        strategy_ids=(
            "pa.breakout_retest",
            "pa.doji",
            "pa.engulfing",
            "pa.false_breakout",
            "pa.inside_outside",
            "pa.morning_evening_star",
            "pa.pin_bar",
            "pa.trendline_break",
        ),
    ),
    _f(
        id="snr",
        name="Support and Resistance",
        order=7,
        description=(
            "Reaction at horizontal levels: clustered pivots, dynamic levels, daily/weekly "
            "pivots. The advanced variants live in their own family."
        ),
        regimes=("RANGE", "TRANSITIONAL"),
        strategy_ids=(
            "levels.dynamic",
            "levels.horizontal_sr",
            "levels.pivots",
        ),
    ),
    _f(
        id="liquidity",
        name="Liquidity-Based",
        order=8,
        description=(
            "Stop hunts and resting liquidity: turtle soup, Judas swing, BSL/SSL, "
            "inducement, liquidity sweep. Requires a swept level plus a reclaim."
        ),
        regimes=("RANGE", "TRANSITIONAL"),
        strategy_ids=(
            "ict.judas_swing",
            "ict.turtle_soup",
            "smc.bsl_ssl",
            "smc.inducement",
            "smc.liquidity_sweep",
        ),
    ),
    _f(
        id="range_mean_reversion",
        name="Range and Mean Reversion",
        order=9,
        description=(
            "Fade extension back toward a mean: z-score, RSI extremes, Bollinger reversion, "
            "grid/range rotation. Wrong in a strong trend, which the regime gate enforces."
        ),
        regimes=("RANGE",),
        strategy_ids=(
            "ind.bbma_reentry",
            "ind.bollinger",
            "ind.rsi_extremes",
            "quant.grid",
            "quant.mean_reversion",
            "quant.zscore",
        ),
    ),
    _f(
        id="momentum",
        name="Momentum",
        order=10,
        description=(
            "Directional acceleration: MACD cross, stochastic, ROC, CCI/Williams, "
            "RSI divergence."
        ),
        regimes=("TRENDING_UP", "TRENDING_DOWN", "TRANSITIONAL"),
        strategy_ids=(
            "ind.ccii_williams",
            "ind.macd_cross",
            "ind.momentum_roc",
            "ind.rsi_divergence",
            "ind.stochastic",
        ),
    ),
    _f(
        id="volatility",
        name="Volatility-Based",
        order=11,
        description=(
            "Volatility state rather than direction: ATR regime and squeeze. Used to size "
            "stops and veto setups, and to trade expansion/compression when it fires."
        ),
        strategy_ids=(
            "ind.atr",
            "ind.squeeze",
        ),
    ),
    _f(
        id="volume_orderflow",
        name="Volume and Order Flow",
        order=12,
        description=(
            "Participation and pressure: delta/CVD proxies, volume profile, VSA, VWAP, "
            "funding, open interest. Every proxy is labelled a proxy."
        ),
        strategy_ids=(
            "ind.vwap",
            "vol.delta",
            "vol.footprint",
            "vol.funding",
            "vol.open_interest",
            "vol.orderbook_imbalance",
            "vol.profile",
            "vol.vsa",
        ),
    ),
    _f(
        id="session",
        name="Session-Based",
        order=13,
        description=(
            "Clock-driven structure: opening-range breakout, session highs/lows, ICT kill "
            "zones. Needs a session context that the snapshot supplies."
        ),
        strategy_ids=(
            "bo.orb",
            "bo.session",
            "ict.kill_zones",
            "levels.sessions",
        ),
    ),
    _f(
        id="harmonic_patterns",
        name="Harmonic and Chart Patterns",
        order=14,
        description=(
            "Measured geometry: Gartley/Bat/Butterfly/Crab/Shark, Fibonacci retracement, "
            "extension, golden zone, fan/channel, time zones."
        ),
        strategy_ids=(
            "fib.confluence",
            "fib.extension",
            "fib.fan_channel",
            "fib.golden_zone",
            "fib.retracement",
            "fib.time_zones",
            "rev.harmonic",
        ),
    ),
    _f(
        id="quant_statistical",
        name="Quantitative and Statistical",
        order=15,
        description=(
            "Statistical context and systematic models: cross-asset correlation, regime "
            "classification, pairs, ML signals."
        ),
        strategy_ids=(
            "quant.correlation",
            "quant.ml_signals",
            "quant.pairs",
            "quant.regime",
        ),
    ),
    _f(
        id="advanced_snr",
        name="Advanced SNR Setups",
        order=16,
        description=(
            "Multi-source level confluence: several independent level sources at one price, "
            "psychological round numbers, role reversal (broken level retested)."
        ),
        regimes=("RANGE", "TRANSITIONAL"),
        strategy_ids=(
            "levels.confluence",
            "levels.psychological",
            "levels.role_reversal",
        ),
    ),
    _f(
        id=CONTEXT_FAMILY,
        name="Macro Context (not a trade family)",
        order=99,
        description=(
            "Economic and positioning data (CPI, NFP, PMI, rate decisions, COT, ETF flows, "
            "fear/greed, yields/DXY). It informs the panel's bias and vetoes around release "
            "windows; it never produces an entry. Kept separate so it can never be counted "
            "as a trade setup."
        ),
        kind="context",
        strategy_ids=(
            "macro.cot",
            "macro.cpi",
            "macro.etf_flows",
            "macro.fear_greed",
            "macro.nfp",
            "macro.pmi",
            "macro.rate_decisions",
            "macro.yields_dxy",
        ),
    ),
)

_FAMILY_BY_ID: dict[str, FamilyDef] = {family.id: family for family in FAMILIES}

#: strategy id -> family id, built once and validated on import.
_STRATEGY_FAMILY: dict[str, str] = {}
for _family in FAMILIES:
    for _sid in _family.strategy_ids:
        if _sid in _STRATEGY_FAMILY:
            raise RuntimeError(
                f"strategy {_sid!r} is claimed by both "
                f"{_STRATEGY_FAMILY[_sid]!r} and {_family.id!r}"
            )
        _STRATEGY_FAMILY[_sid] = _family.id


# ------------------------------------------------------------------- accessors


def all_families(*, include_context: bool = True) -> list[FamilyDef]:
    return [
        family
        for family in sorted(FAMILIES, key=lambda f: f.order)
        if include_context or family.kind == "trade"
    ]


def trade_families() -> list[FamilyDef]:
    return all_families(include_context=False)


def get_family(family_id: str) -> FamilyDef | None:
    return _FAMILY_BY_ID.get(family_id)


def family_for_strategy(strategy_id: str) -> FamilyDef | None:
    family_id = _STRATEGY_FAMILY.get(strategy_id)
    return _FAMILY_BY_ID.get(family_id) if family_id else None


def strategy_ids_for_family(family_id: str) -> tuple[str, ...]:
    family = get_family(family_id)
    return family.strategy_ids if family else ()


def family_index() -> list[dict[str, Any]]:
    return [family.to_dict() for family in all_families()]


def detectors_for_families(family_ids: list[str] | None = None) -> list[str]:
    """Every engine id needed to evaluate the requested families, de-duplicated."""
    chosen = (
        list(all_families(include_context=False))
        if not family_ids
        else [f for f in all_families() if f.id in set(family_ids)]
    )
    ordered: list[str] = []
    for family in chosen:
        for detector in family.detectors:
            if detector not in ordered:
                ordered.append(detector)
    return ordered


# -------------------------------------------------------------------- coverage


def coverage() -> dict[str, Any]:
    """Prove the 16 families cover the catalog exactly once.

    Returns the orphans (catalog strategies with no family), the ghosts (family
    entries that name a strategy the catalog does not have) and the total count.
    The integration test asserts both lists are empty.
    """
    catalog_ids = {s.id for s in all_strategies()}
    mapped_ids = set(_STRATEGY_FAMILY)
    return {
        "catalog_total": len(catalog_ids),
        "mapped_total": len(mapped_ids),
        "families": len(FAMILIES),
        "trade_families": len(trade_families()),
        "orphans": sorted(catalog_ids - mapped_ids),
        "ghosts": sorted(mapped_ids - catalog_ids),
        "complete": not (catalog_ids - mapped_ids) and not (mapped_ids - catalog_ids),
    }
