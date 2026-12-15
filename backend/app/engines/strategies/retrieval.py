"""Which strategies actually apply to this instrument and timeframe.

Applicability is decided from the snapshot and the catalog's declared
``asset_classes`` / ``timeframes`` / ``data_required`` — never from guesswork.
An excluded strategy keeps its reason so the orchestrator can report *why* a
family produced nothing, instead of showing a silent gap.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.engines.strategies.catalog import StrategyDef, all_strategies, get_strategy
from app.engines.strategies.evidence import MarketSnapshot

VERSION = "1.0.0"


@dataclass(slots=True)
class Applicable:
    strategy: StrategyDef
    family_id: str
    included: bool
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy_id": self.strategy.id,
            "name": self.strategy.name,
            "family_id": self.family_id,
            "included": self.included,
            "reason": self.reason,
            "status": self.strategy.status,
            "executable": self.strategy.executable,
        }


@dataclass(slots=True)
class Retrieval:
    symbol: str
    timeframe: str
    asset_class: str
    included: list[Applicable] = field(default_factory=list)
    excluded: list[Applicable] = field(default_factory=list)

    @property
    def executable(self) -> list[Applicable]:
        return [item for item in self.included if item.strategy.executable]

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "asset_class": self.asset_class,
            "included": len(self.included),
            "excluded": len(self.excluded),
            "executable": len(self.executable),
            "excluded_detail": [item.to_dict() for item in self.excluded],
        }


def _supports_timeframe(definition: StrategyDef, timeframe: str) -> bool:
    if not definition.timeframes:
        return True
    return timeframe in definition.timeframes


def reason_for_exclusion(
    definition: StrategyDef, snapshot: MarketSnapshot
) -> str | None:
    """Return why a strategy cannot run here, or ``None`` when it can."""
    if definition.asset_classes and snapshot.asset_class not in definition.asset_classes:
        return (
            f"asset class {snapshot.asset_class!r} is not in {list(definition.asset_classes)}"
        )
    if not _supports_timeframe(definition, snapshot.timeframe):
        return f"timeframe {snapshot.timeframe!r} is not in {list(definition.timeframes)}"
    if "volume" in definition.data_required and not snapshot.has_volume:
        return "requires traded volume; this feed reports none"
    if definition.status == "UNAVAILABLE_DATA":
        return "declared UNAVAILABLE_DATA: the source this needs is not available"
    return None


def retrieve(
    snapshot: MarketSnapshot,
    *,
    family_ids: list[str] | None = None,
    strategy_ids: list[str] | None = None,
) -> Retrieval:
    """Split the catalog into what applies here and what does not, with reasons."""
    from app.engines.strategies.families import family_for_strategy

    wanted_families = set(family_ids) if family_ids else None
    wanted_strategies = set(strategy_ids) if strategy_ids else None

    result = Retrieval(
        symbol=snapshot.symbol,
        timeframe=snapshot.timeframe,
        asset_class=snapshot.asset_class,
    )

    candidates = (
        [get_strategy(sid) for sid in wanted_strategies]
        if wanted_strategies
        else all_strategies()
    )

    for definition in candidates:
        if definition is None:
            continue
        family = family_for_strategy(definition.id)
        family_id = family.id if family else "unmapped"
        # A context strategy (macro) never enters the setup path.
        if family is not None and family.kind == "context":
            result.excluded.append(
                Applicable(
                    definition,
                    family_id,
                    False,
                    "macro context informs bias; it is not a trade setup",
                )
            )
            continue
        if wanted_families is not None and family_id not in wanted_families:
            continue
        reason = reason_for_exclusion(definition, snapshot)
        if reason is None:
            result.included.append(Applicable(definition, family_id, True, "applies here"))
        else:
            result.excluded.append(Applicable(definition, family_id, False, reason))

    return result
