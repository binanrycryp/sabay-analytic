"""Strategy Intelligence Engine — the strategy half of the unified system.

The catalog describes every strategy the desk *knows about*; the detectors are the
subset that can actually execute. Those are separate facts and are never mixed:

* :mod:`app.engines.strategies.catalog`     — definitions, honest implementation status (99).
* :mod:`app.engines.strategies.families`    — the 16 canonical families over that catalog.
* :mod:`app.engines.strategies.evidence`    — the one MarketSnapshot + Evidence contract.
* :mod:`app.engines.strategies.concepts`    — canonical concepts, so one underlying event is
  never counted twice just because two modules describe it.
* :mod:`app.engines.strategies.regime`      — regime classification + family compatibility.
* :mod:`app.engines.strategies.retrieval`   — which strategies apply to this asset/timeframe.
* :mod:`app.engines.strategies.discovery`   — runs the applicable detectors, speaks Evidence.
* :mod:`app.engines.strategies.confluence`  — independent vs duplicate vs contradictory.
* :mod:`app.engines.strategies.reliability` — observed performance, with sample size.
* :mod:`app.engines.strategies.setups`      — setup models (entry/SL/TP1/TP2/rejections).
* :mod:`app.engines.strategies.orchestrator`— the ONE pipeline that runs all of the above.

Nothing here invents a price, a probability or a headline. A strategy with no
detector reports ``NOT_IMPLEMENTED``; a detector with no setup reports ``NO_SETUP``.
The two are never conflated.
"""

from app.engines.strategies.catalog import (
    CATEGORIES,
    IMPLEMENTATION_STATUSES,
    StrategyDef,
    all_strategies,
    category_index,
    get_strategy,
    strategies_by_category,
    strategies_for_detector,
)
from app.engines.strategies.concepts import (
    CONCEPTS,
    canonical_concept,
    concept_for_evidence,
    dedupe_findings,
)
from app.engines.strategies.evidence import (
    STATUS_ORDER,
    Evidence,
    MarketSnapshot,
    merge_evidence,
    validate_evidence,
)
from app.engines.strategies.families import (
    CONTEXT_FAMILY,
    TRADE_FAMILIES,
    FamilyDef,
    all_families,
    coverage,
    detectors_for_families,
    family_for_strategy,
    family_index,
    get_family,
    trade_families,
)

__all__ = [
    # catalog
    "CATEGORIES",
    # concepts
    "CONCEPTS",
    # families
    "CONTEXT_FAMILY",
    "IMPLEMENTATION_STATUSES",
    # evidence
    "STATUS_ORDER",
    "TRADE_FAMILIES",
    "Evidence",
    "FamilyDef",
    "MarketSnapshot",
    "StrategyDef",
    "all_families",
    "all_strategies",
    "canonical_concept",
    "category_index",
    "concept_for_evidence",
    "coverage",
    "dedupe_findings",
    "detectors_for_families",
    "family_for_strategy",
    "family_index",
    "get_family",
    "get_strategy",
    "merge_evidence",
    "strategies_by_category",
    "strategies_for_detector",
    "trade_families",
    "validate_evidence",
]
