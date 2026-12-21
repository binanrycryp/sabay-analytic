"""Layer B — strategy detection.

The engine runs the detectors that already exist in ``app/engines/analyzers`` and
classifies each *catalogued* strategy in its own terms:

    DETECTED · CONFIRMED · DEVELOPING · INVALIDATED ·
    NO_SETUP · NOT_APPLICABLE · INSUFFICIENT_DATA

Two facts stay apart on purpose:

* A strategy whose detector does not exist reports ``NOT_IMPLEMENTED`` in the
  catalog and is never run here. It is not a ``NO_SETUP``.
* A detector that runs but finds nothing reports ``NO_SETUP``. That is a real
  answer, and it is what makes an empty result meaningful.

Direction is read from the detector's own published field (an explicit table,
never guessed), and every direction carries the evidence sentence that produced
it. Confidence below is *evidence completeness*, not a probability of profit.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from app.engines.strategies.catalog import StrategyDef, all_strategies, get_strategy
from app.engines.strategies.concepts import Finding, dedupe_findings

# --------------------------------------------------------------------- statuses

STATUSES: tuple[str, ...] = (
    "DETECTED",
    "CONFIRMED",
    "DEVELOPING",
    "INVALIDATED",
    "NO_SETUP",
    "NOT_APPLICABLE",
    "INSUFFICIENT_DATA",
)

#: Minimum completed bars a detector needs before its silence means anything.
MIN_BARS = 60


def _dig(obj: Any, path: Iterable[str] | None) -> Any:
    for key in path or ():
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def _direction(value: Any) -> str:
    if not isinstance(value, str):
        return "NEUTRAL"
    text = value.strip().lower()
    if text in _BULLISH or text.startswith("bullish"):
        return "BULLISH"
    if text in _BEARISH or text.startswith("bearish"):
        return "BEARISH"
    return "NEUTRAL"


_BULLISH = {
    "bullish",
    "bullish_bias",
    "bullish_stack",
    "bullish_alignment",
    "bullish_confluence",
    "above_cloud",
    "up",
    "long",
    "markup",
    "accumulation",
    "discount",
    "demand",
    "sell_side",
    "buy_side",
    "positive",
}
_BEARISH = {
    "bearish",
    "bearish_bias",
    "bearish_stack",
    "bearish_alignment",
    "bearish_confluence",
    "below_cloud",
    "down",
    "short",
    "markdown",
    "distribution",
    "premium",
    "supply",
    "negative",
}


# --------------------------------------------------------------- result objects


@dataclass(slots=True)
class StrategyResult:
    """One catalogue strategy, evaluated against one instrument/timeframe."""

    strategy_id: str
    name: str
    category: str
    status: str
    direction: str
    confidence: float
    evidence: list[str] = field(default_factory=list)
    levels: list[dict[str, Any]] = field(default_factory=list)
    concepts: list[str] = field(default_factory=list)
    detector: str | None = None
    data_quality: str = "unknown"
    note: str | None = None

    @property
    def finding(self) -> Finding | None:
        if not self.concepts or self.direction == "NEUTRAL":
            return None
        return Finding(
            strategy_id=self.strategy_id,
            detector=self.detector or "",
            concept=self.concepts[0],
            direction=self.direction,
            statement=self.evidence[0] if self.evidence else "",
            status=self.status,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy_id": self.strategy_id,
            "name": self.name,
            "category": self.category,
            "status": self.status,
            "direction": self.direction,
            "confidence": round(self.confidence, 3),
            "evidence": list(self.evidence),
            "levels": list(self.levels),
            "concepts": list(self.concepts),
            "detector": self.detector,
            "data_quality": self.data_quality,
            "note": self.note,
        }


# ----------------------------------------------------------- direction extractors
#
# One extractor per engine id. It reads the field that engine actually publishes.
# Returning NEUTRAL is a valid answer and is never upgraded by guesswork.

Extractor = Callable[[dict[str, Any]], tuple[str, str | None]]


def _ma_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    stack = results.get("ema_stack")
    direction = _direction(stack)
    if direction == "NEUTRAL":
        return "NEUTRAL", None
    return direction, f"EMA stack reads {stack}."


def _momentum_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    rsi = _dig(results, ("rsi", "state"))
    macd = _dig(results, ("macd", "bias"))
    if macd:
        return _direction(macd), f"MACD bias is {macd}; RSI state is {rsi or 'n/a'}."
    return _direction(rsi), f"RSI state is {rsi}."


def _trend_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    """The trend engine's side, in order of how current each fact is.

    Supertrend and the Donchian break are price-based and update on the bar that
    causes them; +DI/-DI and PSAR are smoothed and can lag a turn by several bars.
    """
    supertrend = _dig(results, ("supertrend", "side"))
    channel = _dig(results, ("donchian", "state"))
    plus_di = _dig(results, ("adx", "plus_di"))
    minus_di = _dig(results, ("adx", "minus_di"))
    psar = _dig(results, ("psar", "side"))
    if supertrend == "bullish":
        return "BULLISH", "Supertrend is below price."
    if supertrend == "bearish":
        return "BEARISH", "Supertrend is above price."
    if channel == "breakout_up":
        return "BULLISH", "Price broke the Donchian upper band."
    if channel == "breakout_down":
        return "BEARISH", "Price broke the Donchian lower band."
    if isinstance(plus_di, (int, float)) and isinstance(minus_di, (int, float)):
        if plus_di > minus_di:
            return "BULLISH", f"+DI {plus_di:.2f} > -DI {minus_di:.2f}; PSAR {psar or 'n/a'}."
        if minus_di > plus_di:
            return "BEARISH", f"-DI {minus_di:.2f} > +DI {plus_di:.2f}; PSAR {psar or 'n/a'}."
    if psar == "below_price":
        return "BULLISH", "PSAR sits below price."
    if psar == "above_price":
        return "BEARISH", "PSAR sits above price."
    return "NEUTRAL", None


def _volatility_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    percent_b = _dig(results, ("bollinger", "percent_b"))
    if not isinstance(percent_b, (int, float)):
        return "NEUTRAL", None
    if percent_b >= 1.0:
        return "BEARISH", f"Close is above the upper band (%B {percent_b:.2f}): stretched."
    if percent_b <= 0.0:
        return "BULLISH", f"Close is below the lower band (%B {percent_b:.2f}): stretched."
    return "NEUTRAL", None


def _price_action_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    events = results.get("events") or []
    for event in reversed(events):
        if isinstance(event, dict) and event.get("direction"):
            return _direction(event["direction"]), f"Latest candle event: {event.get('pattern')}."
    return _direction(_dig(results, ("momentum_shift", "state"))), None


def _structure_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    trend = _dig(results, ("external", "trend"))
    return _direction(trend), f"External structure is {trend}." if trend else None


def _smc_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    demand = results.get("demand_zones") or []
    supply = results.get("supply_zones") or []
    if demand and not supply:
        return "BULLISH", f"{len(demand)} valid demand zone(s), no supply zone."
    if supply and not demand:
        return "BEARISH", f"{len(supply)} valid supply zone(s), no demand zone."
    if demand and supply:
        return "NEUTRAL", f"{len(demand)} demand and {len(supply)} supply zones are both live."
    return "NEUTRAL", None


def _ict_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    # Sweeps are named by the liquidity they take. A sweep of sell-side liquidity
    # (equal lows) that closes back inside is a bullish read, and vice versa.
    sweeps = [s for s in (results.get("sweeps") or []) if isinstance(s, dict)]
    if sweeps:
        side = sweeps[-1].get("side")
        if side == "sell_side":
            return "BULLISH", "Sell-side liquidity swept and reclaimed."
        if side == "buy_side":
            return "BEARISH", "Buy-side liquidity swept and rejected."
    state = _dig(results, ("dealing_range", "state"))
    return _direction(state), f"Price is in {state} of the dealing range." if state else None


def _levels_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    # A cluster is reaction evidence, not direction. Direction comes from which
    # side price is on, so this detector is treated as context unless a level is
    # being tested right now.
    price = results.get("current_price") or results.get("price")
    if not isinstance(price, (int, float)):
        return "NEUTRAL", None
    nearest = results.get("supports") or []
    if not nearest:
        return "NEUTRAL", None
    return "NEUTRAL", None


def _pivots_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    price = results.get("price")
    ote = results.get("ote") or {}
    low, high = ote.get("low"), ote.get("high")
    inside = (
        isinstance(price, (int, float))
        and isinstance(low, (int, float))
        and isinstance(high, (int, float))
        and low <= price <= high
    )
    if inside:
        return "NEUTRAL", f"Price is inside the OTE band {low:.2f}-{high:.2f}."
    return "NEUTRAL", None


def _snr_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    nearest = results.get("nearest") or []
    if not nearest:
        return "NEUTRAL", None
    zone = nearest[0] if isinstance(nearest[0], dict) else {}
    side = zone.get("side")
    if side == "above":
        return "BEARISH", f"Nearest zone {zone.get('centre')} sits above price."
    if side == "below":
        return "BULLISH", f"Nearest zone {zone.get('centre')} sits below price."
    return "NEUTRAL", None


def _volume_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    direction = _dig(results, ("confirmation", "direction"))
    return _direction(direction), f"Volume confirmation is {direction}." if direction else None


def _profile_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    if not results.get("available"):
        return "NEUTRAL", None
    price = results.get("price")
    poc = results.get("poc")
    if isinstance(price, (int, float)) and isinstance(poc, (int, float)):
        if price > poc:
            return "BULLISH", f"Price {price:.2f} is above the POC {poc:.2f}."
        if price < poc:
            return "BEARISH", f"Price {price:.2f} is below the POC {poc:.2f}."
    return "NEUTRAL", None


def _orderflow_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    if not results.get("available"):
        return "NEUTRAL", None
    delta = results.get("delta") or {}
    value = delta.get("latest") if isinstance(delta, dict) else None
    if isinstance(value, (int, float)):
        if value > 0:
            return "BULLISH", f"Bar delta proxy is positive ({value:.2f})."
        if value < 0:
            return "BEARISH", f"Bar delta proxy is negative ({value:.2f})."
    return "NEUTRAL", None


def _wyckoff_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    bias = results.get("bias")
    phase = results.get("phase")
    return _direction(bias), f"Wyckoff phase {phase}, bias {bias}." if phase else None


def _ichimoku_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    position = _dig(results, ("cloud", "position"))
    return _direction(position), f"Price is {position}." if position else None


def _harmonic_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    best = results.get("best") or {}
    direction = best.get("direction") if isinstance(best, dict) else None
    if direction:
        return _direction(direction), f"{best.get('pattern')} completed at the PRZ."
    return "NEUTRAL", None


def _bbma_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    state = _dig(results, ("trend", "state"))
    return _direction(state), f"BBMA trend state is {state}." if state else None


def _mtf_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    verdict = results.get("confluence")
    return _direction(verdict), f"Multi-timeframe confluence is {verdict}." if verdict else None


def _regime_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    direction = _dig(results, ("trend", "direction"))
    regime = _dig(results, ("trend", "regime"))
    return _direction(direction), f"Regime is {regime} ({direction})." if regime else None


def _correlation_direction(results: dict[str, Any]) -> tuple[str, str | None]:
    return "NEUTRAL", None


EXTRACTORS: dict[str, Extractor] = {
    "technical.moving_averages": _ma_direction,
    "technical.momentum": _momentum_direction,
    "technical.trend": _trend_direction,
    "technical.volatility": _volatility_direction,
    "technical.volume": _volume_direction,
    "price_action.patterns": _price_action_direction,
    "structure.market_structure": _structure_direction,
    "smc.zones": _smc_direction,
    "ict.liquidity": _ict_direction,
    "levels.support_resistance": _levels_direction,
    "levels.pivots": _pivots_direction,
    "snr.confluence": _snr_direction,
    "volume.profile": _profile_direction,
    "orderflow.pressure": _orderflow_direction,
    "wyckoff.phase": _wyckoff_direction,
    "ichimoku.cloud": _ichimoku_direction,
    "patterns.harmonic": _harmonic_direction,
    "bbma.setups": _bbma_direction,
    "mtf.multi_timeframe": _mtf_direction,
    "regime.market_regime": _regime_direction,
    "correlation.cross_asset": _correlation_direction,
}


# -------------------------------------------------------- confirmation predicates
#
# A detector that is merely "on" is DETECTED. CONFIRMED means the detector itself
# published its confirmation condition (a confirmed event, a close-validated break,
# a completed pattern). This mirrors what each engine actually computes.

def _confirmed(engine_id: str, results: dict[str, Any]) -> bool:
    if engine_id == "price_action.patterns":
        events = results.get("events") or []
        return any(isinstance(e, dict) and e.get("confirmed") for e in events)
    if engine_id == "structure.market_structure":
        breaks = _dig(results, ("external", "breaks")) or []
        return bool(breaks)
    if engine_id == "bbma.setups":
        return bool(results.get("re_entries")) or bool(_dig(results, ("msb", "levels")))
    if engine_id == "wyckoff.phase":
        return bool(results.get("last_event"))
    if engine_id == "smc.zones":
        zones = (results.get("demand_zones") or []) + (results.get("supply_zones") or [])
        return any(isinstance(z, dict) and z.get("status", "valid") == "valid" for z in zones)
    if engine_id == "patterns.harmonic":
        return results.get("state") == "in_prz"
    if engine_id == "ichimoku.cloud":
        return bool(_dig(results, ("tk_cross",))) or bool(_dig(results, ("chikou", "state")))
    return False


def _invalidated(engine_id: str, results: dict[str, Any]) -> bool:
    if engine_id == "wyckoff.phase":
        invalidation = results.get("invalidation")
        if isinstance(invalidation, dict) and invalidation.get("hit") is True:
            return True
    if engine_id == "price_action.patterns":
        events = results.get("events") or []
        return any(isinstance(e, dict) and e.get("pattern") == "false_breakout" for e in events)
    if engine_id == "smc.zones":
        zones = (results.get("demand_zones") or []) + (results.get("supply_zones") or [])
        return bool(zones) and not any(
            isinstance(z, dict) and z.get("status", "valid") == "valid" for z in zones
        )
    return False


# ------------------------------------------------------------------ price levels


def _levels(engine_id: str, results: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if engine_id == "smc.zones":
        for zone in (results.get("demand_zones") or []) + (results.get("supply_zones") or []):
            if isinstance(zone, dict) and zone.get("zone_low") is not None:
                out.append(
                    {
                        "kind": zone.get("kind", "zone"),
                        "low": zone.get("zone_low"),
                        "high": zone.get("zone_high"),
                        "direction": zone.get("direction"),
                    }
                )
    elif engine_id == "levels.support_resistance":
        for level in (results.get("supports") or []) + (results.get("resistances") or []):
            if isinstance(level, dict) and level.get("level") is not None:
                out.append(
                    {
                        "kind": level.get("kind", "level"),
                        "price": level.get("level"),
                        "low": level.get("zone_low"),
                        "high": level.get("zone_high"),
                        "touches": level.get("touches"),
                    }
                )
    elif engine_id == "levels.pivots":
        for item in results.get("nearest") or []:
            if isinstance(item, dict) and item.get("price") is not None:
                out.append({"kind": item.get("name", "level"), "price": item.get("price")})
    elif engine_id == "snr.confluence":
        for item in results.get("nearest") or []:
            if isinstance(item, dict) and item.get("centre") is not None:
                out.append(
                    {
                        "kind": "confluence_zone",
                        "price": item.get("centre"),
                        "low": item.get("low"),
                        "high": item.get("high"),
                        "sources": item.get("sources"),
                    }
                )
    elif engine_id == "ict.liquidity":
        dealing = results.get("dealing_range") or {}
        if isinstance(dealing, dict) and dealing.get("available"):
            out.append(
                {
                    "kind": "dealing_range",
                    "price": dealing.get("equilibrium"),
                    "low": dealing.get("low"),
                    "high": dealing.get("high"),
                }
            )
    return out[:8]


# ------------------------------------------------------------------- the runner

#: ``run(engine_id, ctx) -> EngineOutput``. Injected so tests use fixtures and the
#: desk uses the real engine library (see :func:`default_runner`).
Runner = Callable[[str, dict[str, Any]], Any]


def default_runner(engine_id: str, ctx: dict[str, Any]) -> Any:
    from app.services import engine as engine_service

    return engine_service.run_strategy_output(engine_id, ctx)


def _bars_available(ctx: dict[str, Any]) -> int:
    bars = ctx.get("bars") or ctx.get("candles") or []
    return len(bars)


@dataclass(slots=True)
class ScanResult:
    symbol: str
    timeframe: str
    results: list[StrategyResult] = field(default_factory=list)
    detectors_run: int = 0
    detectors_failed: int = 0
    #: True when the wall-clock deadline stopped the scan before every strategy ran.
    timed_out: bool = False
    skipped_after_deadline: int = 0

    def by_status(self) -> dict[str, list[str]]:
        grouped: dict[str, list[str]] = {status: [] for status in STATUSES}
        for item in self.results:
            grouped.setdefault(item.status, []).append(item.strategy_id)
        return grouped

    def deduped(self) -> Any:
        findings = [r.finding for r in self.results if r.finding is not None]
        return dedupe_findings([f for f in findings if f is not None])

    def directional(self) -> list[StrategyResult]:
        return [
            r
            for r in self.results
            if r.status in {"DETECTED", "CONFIRMED"} and r.direction in {"BULLISH", "BEARISH"}
        ]

    def to_dict(self) -> dict[str, Any]:
        grouped = self.by_status()
        return {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "detectors_run": self.detectors_run,
            "detectors_failed": self.detectors_failed,
            "timed_out": self.timed_out,
            "skipped_after_deadline": self.skipped_after_deadline,
            "counts": {status: len(ids) for status, ids in grouped.items()},
            "results": [r.to_dict() for r in self.results],
            "confluence": self.deduped().to_dict(),
        }


def _evaluate_one(
    strategy: StrategyDef,
    *,
    ctx: dict[str, Any],
    run: Runner,
    cache: dict[str, Any],
    has_volume: bool,
    bars: int,
) -> StrategyResult:
    base = StrategyResult(
        strategy_id=strategy.id,
        name=strategy.name,
        category=strategy.category,
        status="NO_SETUP",
        direction="NEUTRAL",
        confidence=0.0,
        detector=strategy.detector,
        concepts=list(strategy.concepts),
    )

    # A catalogued strategy without a detector is NOT_IMPLEMENTED. It is not run,
    # and it is never reported as a no-setup — those are different facts.
    if not strategy.detector:
        base.status = "NOT_APPLICABLE"
        base.data_quality = "not_applicable"
        base.note = "No detector is implemented for this strategy; see the catalog status."
        return base

    if "volume" in strategy.data_required and not has_volume:
        base.status = "NOT_APPLICABLE"
        base.data_quality = "not_applicable"
        base.note = "The feed carries no volume for this instrument, so this strategy cannot be judged."
        return base

    if bars < MIN_BARS:
        base.status = "INSUFFICIENT_DATA"
        base.note = f"Only {bars} closed bars; this detector needs at least {MIN_BARS}."
        return base

    detector = strategy.detector
    if detector not in cache:
        try:
            cache[detector] = run(detector, ctx)
        except Exception as exc:
            cache[detector] = exc

    output = cache[detector]
    if isinstance(output, Exception):
        base.status = "INSUFFICIENT_DATA"
        base.data_quality = "unknown"
        base.note = f"{type(output).__name__}: {output}"[:160]
        return base

    status = getattr(output, "status", "success")
    results = getattr(output, "results", {}) or {}
    if status != "success":
        base.status = "INSUFFICIENT_DATA"
        base.data_quality = "unknown"
        error = getattr(output, "error", None)
        base.note = (getattr(error, "message", None) or str(status))[:160]
        return base

    base.evidence = [item.statement for item in (getattr(output, "evidence", []) or [])[:4]]
    base.levels = _levels(detector, results)
    extractor = EXTRACTORS.get(detector)
    direction, direction_note = extractor(results) if extractor else ("NEUTRAL", None)
    if direction_note:
        base.evidence.insert(0, direction_note)

    if _invalidated(detector, results):
        base.status = "INVALIDATED"
        base.direction = direction
        base.confidence = 0.35
    elif direction == "NEUTRAL":
        base.status = "NO_SETUP"
        base.direction = "NEUTRAL"
        base.confidence = 0.0
    elif _confirmed(detector, results):
        base.status = "CONFIRMED"
        base.direction = direction
        base.confidence = 0.75
    else:
        base.status = "DETECTED"
        base.direction = direction
        base.confidence = 0.6
    base.data_quality = "live"
    return base


def _supports(strategy: StrategyDef, asset_class: str | None, timeframe: str | None) -> bool:
    asset_ok = not (
        asset_class and strategy.asset_classes and asset_class not in strategy.asset_classes
    )
    time_ok = not (
        timeframe and strategy.timeframes and timeframe not in strategy.timeframes
    )
    return asset_ok and time_ok


def scan(
    ctx: dict[str, Any],
    *,
    run: Runner | None = None,
    asset_class: str | None = None,
    categories: Iterable[str] | None = None,
    strategy_ids: Iterable[str] | None = None,
    deadline: float | None = None,
) -> ScanResult:
    """Evaluate every applicable catalogued strategy over one instrument/timeframe.

    ``deadline`` is a ``time.monotonic()`` value. Once it passes, no further
    detector is started: the scan returns what it already has and marks itself
    ``timed_out`` instead of letting one slow engine hold the whole cycle.
    """
    runner = run or default_runner
    symbol = str(ctx.get("symbol", ""))
    timeframe = str(ctx.get("timeframe", ""))
    bars = _bars_available(ctx)
    has_volume = any(float((bar or {}).get("v") or 0.0) > 0.0 for bar in (ctx.get("bars") or []))

    wanted = set(strategy_ids) if strategy_ids else None
    wanted_categories = set(categories) if categories else None

    cache: dict[str, Any] = {}
    outcome = ScanResult(symbol=symbol, timeframe=timeframe)
    for strategy in all_strategies():
        if deadline is not None and time.monotonic() > deadline:
            outcome.timed_out = True
            outcome.skipped_after_deadline += 1
            continue
        if wanted is not None and strategy.id not in wanted:
            continue
        if wanted_categories is not None and strategy.category not in wanted_categories:
            continue
        if not _supports(strategy, asset_class, timeframe):
            outcome.results.append(
                StrategyResult(
                    strategy_id=strategy.id,
                    name=strategy.name,
                    category=strategy.category,
                    status="NOT_APPLICABLE",
                    direction="NEUTRAL",
                    confidence=0.0,
                    detector=strategy.detector,
                    concepts=list(strategy.concepts),
                    data_quality="not_applicable",
                    note="Not applicable to this asset class or timeframe.",
                )
            )
            continue
        outcome.results.append(
            _evaluate_one(
                strategy,
                ctx=ctx,
                run=runner,
                cache=cache,
                has_volume=has_volume,
                bars=bars,
            )
        )

    outcome.detectors_run = sum(1 for key in cache if not isinstance(cache[key], Exception))
    outcome.detectors_failed = sum(1 for key in cache if isinstance(cache[key], Exception))
    return outcome


def evaluate(strategy_id: str, ctx: dict[str, Any], *, run: Runner | None = None) -> StrategyResult | None:
    """Convenience for one strategy (used by the API detail route)."""
    strategy = get_strategy(strategy_id)
    if strategy is None:
        return None
    result = scan(ctx, run=run, strategy_ids=[strategy.id])
    return result.results[0] if result.results else None
