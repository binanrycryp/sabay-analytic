"""Regime classification and family compatibility.

The regime is derived from the **same closed snapshot** the engines read, using the
engine library's own indicator functions (``momentum.adx_from``,
``volatility.atr_percentile``) — no second implementation of ADX/ATR is created.

Two separate questions are answered, and they are never conflated:

* **What is the regime?** (descriptive: trending / range / transitional, plus the
  volatility state). Comes from the snapshot.
* **Is this family appropriate here?** (normative: the family declares the regimes
  it is structurally suited to). Comes from :mod:`app.engines.strategies.families`.

A family outside its regime is *not* silently dropped: it is returned with
``compatible=False`` and a reason, so the orchestrator can record why.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from app.engines.indicators.momentum import adx_from
from app.engines.indicators.volatility import atr, atr_percentile
from app.engines.strategies.evidence import (
    TREND_CLASSES,
    Evidence,
    MarketSnapshot,
    validate_evidence,
)
from app.engines.strategies.families import FamilyDef, get_family

VERSION = "1.0.0"

#: Bars below this cannot support a regime call (ADX(14) plus percentile warm-up).
MIN_BARS = 60


@dataclass(slots=True)
class RegimeRead:
    """The market state for one snapshot, with the numbers that produced it."""

    regime: str = "UNKNOWN"
    direction: str = "NONE"  # BULLISH | BEARISH | NONE
    adx: float | None = None
    plus_di: float | None = None
    minus_di: float | None = None
    atr_value: float | None = None
    atr_percentile: float | None = None
    volatility: str = "UNKNOWN"  # HIGH | NORMAL | LOW | UNKNOWN
    status: str = "OK"
    notes: list[str] = field(default_factory=list)

    @property
    def trending(self) -> bool:
        return self.regime in {"TRENDING_UP", "TRENDING_DOWN"}

    def to_evidence(self, timeframe: str | None = None) -> Evidence:
        bias: Literal["BULLISH", "BEARISH", "NEUTRAL"] = (
            "BULLISH" if self.direction == "BULLISH" else "BEARISH" if self.direction == "BEARISH" else "NEUTRAL"
        )
        statement = (
            f"ADX {self.adx:.1f} with +DI {self.plus_di:.1f} / -DI {self.minus_di:.1f} "
            f"→ {self.regime}"
            if self.adx is not None and self.plus_di is not None and self.minus_di is not None
            else f"Regime {self.regime}"
        )
        if self.atr_percentile is not None:
            statement += f"; ATR at the {self.atr_percentile * 100:.0f}th percentile ({self.volatility} volatility)"
        evidence = Evidence(
            component_id="regime.context",
            component_type="context",
            version=VERSION,
            status=self.status,  # type: ignore[arg-type]
            bias=bias,
            timeframe=timeframe,
            statement=statement,
            confidence=None,  # a regime is a description, not a probability
            invalidations=["regime change (ADX crossing its thresholds)"],
            data_dependencies=["ohlcv"],
            values={
                "regime": self.regime,
                "adx": _round(self.adx),
                "plus_di": _round(self.plus_di),
                "minus_di": _round(self.minus_di),
                "atr": _round(self.atr_value),
                "atr_percentile": _round(self.atr_percentile),
                "volatility": self.volatility,
            },
            diagnostics={"notes": list(self.notes)},
        )
        # Self-check: a regime record must satisfy the shared evidence contract.
        problems = validate_evidence(evidence)
        if problems:  # pragma: no cover - guarded by tests
            evidence.diagnostics["contract_violations"] = problems
        return evidence


def _round(value: float | None) -> float | None:
    return None if value is None else round(float(value), 4)


def classify(snapshot: MarketSnapshot) -> RegimeRead:
    """Classify the regime from one closed snapshot. Never raises."""
    bars = snapshot.bars
    if len(bars) < MIN_BARS:
        return RegimeRead(
            status="INSUFFICIENT_DATA",
            notes=[f"{len(bars)} closed bars; regime needs {MIN_BARS}"],
        )

    high = np.array([b["h"] for b in bars], dtype=float)
    low = np.array([b["l"] for b in bars], dtype=float)
    close = np.array([b["c"] for b in bars], dtype=float)

    try:
        dmi = adx_from(high, low, close, 14)
        adx_series = dmi["adx"]
        plus = dmi["plus_di"]
        minus = dmi["minus_di"]
        atr_series = atr(high, low, close, 14)
    except Exception as exc:  # pragma: no cover - indicator guards
        return RegimeRead(status="ERROR", notes=[f"indicator failure: {exc}"])

    adx_value = _last(adx_series)
    plus_value = _last(plus)
    minus_value = _last(minus)
    atr_value = _last(atr_series)
    percentile = atr_percentile(atr_series, 50)

    notes: list[str] = []
    if adx_value is None or plus_value is None or minus_value is None:
        # ADX is undefined when the window contains no directional movement at all.
        # That is not missing data: a series with no directional movement *is* the
        # clearest possible range. Calling it INSUFFICIENT_DATA blocked every
        # family on a flat tape, which is a false refusal.
        if atr_value is not None:
            return RegimeRead(
                regime="RANGE",
                direction="NONE",
                atr_value=atr_value,
                volatility="LOW" if (percentile is None or percentile <= 0.20) else "NORMAL",
                atr_percentile=percentile,
                status="OK",
                notes=["ADX undefined (no directional movement); flat series read as RANGE"],
            )
        return RegimeRead(
            status="INSUFFICIENT_DATA",
            notes=["ADX(14) has no valid value on this series"],
            atr_value=atr_value,
        )

    # Thresholds mirror the desk's existing regime engine (25 / 20) so the two
    # descriptions of "trending" can never disagree.
    if adx_value >= 25.0:
        direction = "BULLISH" if plus_value >= minus_value else "BEARISH"
        regime = "TRENDING_UP" if direction == "BULLISH" else "TRENDING_DOWN"
    elif adx_value < 20.0:
        direction = "NONE"
        regime = "RANGE"
    else:
        direction = "BULLISH" if plus_value >= minus_value else "BEARISH"
        regime = "TRANSITIONAL"
        notes.append("ADX between the weak and trend thresholds: transitional")

    volatility = "UNKNOWN"
    if percentile is not None:
        if percentile >= 0.80:
            volatility = "HIGH"
        elif percentile <= 0.20:
            volatility = "LOW"
        else:
            volatility = "NORMAL"

    if regime not in TREND_CLASSES:  # pragma: no cover - defensive
        notes.append(f"unexpected regime {regime!r}")

    return RegimeRead(
        regime=regime,
        direction=direction,
        adx=adx_value,
        plus_di=plus_value,
        minus_di=minus_value,
        atr_value=atr_value,
        atr_percentile=percentile,
        volatility=volatility,
        status="OK",
        notes=notes,
    )


def _last(series: np.ndarray) -> float | None:
    for value in reversed(series):
        if value is not None and not np.isnan(value):
            return float(value)
    return None


# ------------------------------------------------------------- compatibility


@dataclass(slots=True)
class Compatibility:
    family_id: str
    compatible: bool
    reason: str
    #: True when the family declared no regime constraint (regime-agnostic).
    agnostic: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "family_id": self.family_id,
            "compatible": self.compatible,
            "agnostic": self.agnostic,
            "reason": self.reason,
        }


def compatible(family: FamilyDef | str, read: RegimeRead) -> Compatibility:
    """Whether a family may trade in this regime, with the reason stated."""
    definition = get_family(family) if isinstance(family, str) else family
    if definition is None:
        return Compatibility(str(family), False, "unknown family")

    if read.status != "OK" or read.regime == "UNKNOWN":
        return Compatibility(
            definition.id,
            False,
            f"regime is {read.status.lower()}, so appropriateness cannot be established",
        )

    if not definition.regimes:
        return Compatibility(
            definition.id,
            True,
            "regime-agnostic: this family does not constrain itself by regime",
            agnostic=True,
        )

    if read.regime in definition.regimes:
        return Compatibility(
            definition.id, True, f"{read.regime} is within {list(definition.regimes)}"
        )

    return Compatibility(
        definition.id,
        False,
        f"{read.regime} is outside this family's regime set {list(definition.regimes)}",
    )


def compatibility_map(read: RegimeRead) -> dict[str, Compatibility]:
    """Compatibility for every trade family. Used by the orchestrator's ranking."""
    from app.engines.strategies.families import trade_families

    return {family.id: compatible(family, read) for family in trade_families()}
