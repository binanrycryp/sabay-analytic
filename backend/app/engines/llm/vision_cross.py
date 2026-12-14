"""Cross-check what the vision model drew against what the engines measured.

The analyzer already compared the *series* to the live price and refused a read that
sat too far away. That catches a bad transcription, but not a confident drawing: a
model can quote a support level, a resistance level and a bias that no engine can
find anywhere near those prices, and the audit would still pass.

This module answers three questions per level the model reported:

1. **Is there a measured level near it?** (nearest swing high/low, FVG edge, session
   or previous-day level, within a tolerance in ATR)
2. **Is it on the right side?** (support below price, resistance above it)
3. **Does the model's bias agree with the engines' bias?**

Nothing here rewrites the model's answer. It annotates it, so a claim that survives
is worth more than one that does not — and a claim nobody can corroborate is
reported as `uncorroborated` instead of quietly counting as evidence.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

#: How close a measured level has to be to count as "the same level", in ATR.
MATCH_TOLERANCE_ATR = 0.35


@dataclass
class CrossCheck:
    level: str
    quoted: float | None
    measured: float | None
    distance_atr: float | None
    status: str  # corroborated | far | wrong_side | unmeasurable | uncorroborated
    note: str

    def as_payload(self) -> dict[str, Any]:
        return {
            "level": self.level,
            "quoted": self.quoted,
            "measured": self.measured,
            "distance_atr": self.distance_atr,
            "status": self.status,
            "note": self.note,
        }


@dataclass
class CrossCheckReport:
    checks: list[CrossCheck] = field(default_factory=list)
    bias: str = "unknown"
    engine_bias: str | None = None
    agreement: str = "unknown"
    corroborated: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def score(self) -> float:
        measured = [row for row in self.checks if row.status != "unmeasurable"]
        if not measured:
            return 0.0
        weight = {"corroborated": 1.0, "far": 0.4, "wrong_side": 0.0, "uncorroborated": 0.25}
        return round(sum(weight.get(row.status, 0.0) for row in measured) / len(measured), 3)

    def as_payload(self) -> dict[str, Any]:
        return {
            "bias": self.bias,
            "engine_bias": self.engine_bias,
            "agreement": self.agreement,
            "score": self.score,
            "corroborated": self.corroborated,
            "checks": [row.as_payload() for row in self.checks],
            "notes": self.notes,
        }


def _nearest(value: float, candidates: Iterable[float]) -> tuple[float | None, float | None]:
    best: tuple[float | None, float | None] = (None, None)
    for candidate in candidates:
        distance = abs(candidate - value)
        if best[1] is None or distance < best[1]:
            best = (candidate, distance)
    return best


def cross_check(
    *,
    reading: Any,
    price: float | None,
    atr: float | None,
    swings: Iterable[float] = (),
    zones: Iterable[float] = (),
    reference_levels: Iterable[float] = (),
    engine_bias: str | None = None,
    tolerance_atr: float = MATCH_TOLERANCE_ATR,
) -> CrossCheckReport:
    """Annotate the model's levels with what the engines can actually find.

    ``reading`` is the vision reading (attribute or mapping): ``support``,
    ``resistance`` and ``bias`` are used. Everything else is a flat list of prices
    from the engines, so the caller decides what counts as a level.
    """
    report = CrossCheckReport()

    def get(name: str) -> Any:
        return reading.get(name) if isinstance(reading, dict) else getattr(reading, name, None)

    endorsed = [float(value) for value in list(swings) + list(zones) + list(reference_levels) if value]
    atr = float(atr) if atr else 0.0
    tolerance = atr * tolerance_atr if atr else None

    for label, side in (("support", "below"), ("resistance", "above")):
        quoted = get(label)
        try:
            quoted = float(quoted) if quoted is not None else None
        except (TypeError, ValueError):
            quoted = None
        if quoted is None:
            report.checks.append(
                CrossCheck(label, None, None, None, "unmeasurable", f"the model quoted no {label}")
            )
            continue
        measured, distance = _nearest(quoted, endorsed)
        distance_atr = round(distance / atr, 2) if (atr and distance is not None) else None

        if price is not None:
            wrong_side = (side == "below" and quoted > price) or (side == "above" and quoted < price)
            if wrong_side:
                report.checks.append(
                    CrossCheck(
                        label,
                        quoted,
                        measured,
                        distance_atr,
                        "wrong_side",
                        f"{label} is on the wrong side of the price ({quoted} vs {price}): it cannot act as {label}",
                    )
                )
                continue

        if measured is None:
            report.checks.append(
                CrossCheck(
                    label,
                    quoted,
                    None,
                    None,
                    "uncorroborated",
                    "no measured level was available to compare against",
                )
            )
            continue

        if tolerance is not None and distance_atr is not None and distance_atr <= tolerance_atr:
            report.checks.append(
                CrossCheck(
                    label,
                    quoted,
                    round(measured, 6),
                    distance_atr,
                    "corroborated",
                    f"an engine level sits {distance_atr:.2f} ATR away",
                )
            )
        else:
            report.checks.append(
                CrossCheck(
                    label,
                    quoted,
                    round(measured, 6),
                    distance_atr,
                    "far",
                    f"nearest measured level is {distance_atr if distance_atr is not None else '>1'} ATR away",
                )
            )

    report.corroborated = sum(1 for row in report.checks if row.status == "corroborated")

    bias = str(get("bias") or "unknown").lower()
    report.bias = bias
    report.engine_bias = (engine_bias or "").lower() or None
    if engine_bias is None or bias == "neutral" or report.engine_bias == "neutral":
        report.agreement = "unknown"
    elif (bias in {"bullish", "buy"} and report.engine_bias in {"bullish", "buy"}) or (
        bias in {"bearish", "sell"} and report.engine_bias in {"bearish", "sell"}
    ):
        report.agreement = "agrees"
    else:
        report.agreement = "opposes"

    unmeasurable = [row.level for row in report.checks if row.status == "unmeasurable"]
    if unmeasurable:
        report.notes.append(f"no level quoted for: {', '.join(unmeasurable)}")
    if report.agreement == "opposes":
        report.notes.append("the model's bias is against the engines' bias on the same bars")
    if report.checks and report.corroborated == 0:
        report.notes.append("none of the model's levels could be corroborated by an engine")
    return report
