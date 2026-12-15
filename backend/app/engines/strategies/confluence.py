"""Confluence: independent evidence, duplicates, contradictions, and resolution.

The desk already has ``concepts.dedupe_findings`` for collapsing *findings* onto
canonical concepts. This module extends that to the family level and adds the part
that was missing: a **deterministic resolution** when evidence conflicts.

Independence rules (each one prevents double-counting the same market fact):

1. Two strategies with the **same detector** are the same measurement. One vote.
2. Two strategies in the **same family with the same canonical concept** describe one
   event. One vote, recorded as *related*.
3. Two strategies with **different concepts** are independent and each votes.
4. Findings with **no** canonical concept cannot be proven independent, so they never
   vote (they are listed for transparency).

Resolution rules, applied in order, with every step recorded in ``trace``:

1. Drop non-confirming evidence (stale / unavailable / error / refused).
2. If independent confirmations for the winning bias are below the quorum, the
   outcome is ``NO_SETUP``. A single candle pattern is not a trade.
3. If the two sides contradict and the winner has no strict majority, let the
   regime break the tie. If it still ties, the outcome is ``CONFLICT`` → no trade.
4. A hard blocker (stale feed, missing critical evidence, incompatible regime for
   every candidate family) forces ``BLOCKED`` regardless of vote counts.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from app.engines.strategies.concepts import Finding, concept_label, dedupe_findings
from app.engines.strategies.evidence import Evidence, MarketSnapshot, merge_evidence
from app.engines.strategies.families import family_for_strategy, get_family
from app.engines.strategies.regime import RegimeRead, compatible

VERSION = "1.0.0"

#: Independent confirmations required before a directional read is allowed.
QUORUM = 2

#: Extra confirmations demanded by market state. In a trend one structural break is
#: enough to lean on; inside a range or a transitional tape a single reading is noise,
#: so the bar is raised rather than letting two correlated indicators open a trade.
REGIME_QUORUM: dict[str, int] = {
    "TRENDING_UP": 2,
    "TRENDING_DOWN": 2,
    "TRANSITIONAL": 3,
    "RANGE": 3,
    "UNKNOWN": 3,
}


def quorum_for(regime: RegimeRead | None) -> int:
    """Confirmations required in this market state (never below ``QUORUM``)."""
    if regime is None or regime.status != "OK":
        return max(QUORUM, REGIME_QUORUM["UNKNOWN"])
    return max(QUORUM, REGIME_QUORUM.get(regime.regime, QUORUM))

Outcome = str  # "BULLISH" | "BEARISH" | "NO_SETUP" | "CONFLICT" | "BLOCKED"


@dataclass(slots=True)
class Contradiction:
    concept: str
    strategies: list[str]
    directions: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "concept": self.concept,
            "concept_label": concept_label(self.concept),
            "strategies": self.strategies,
            "directions": self.directions,
        }


@dataclass(slots=True)
class ConfluenceOutcome:
    outcome: Outcome
    net_bias: str
    independent: list[Finding] = field(default_factory=list)
    related: list[dict[str, Any]] = field(default_factory=list)
    duplicates: list[dict[str, Any]] = field(default_factory=list)
    contradictions: list[Contradiction] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    #: Components that could not contribute. Diagnostics only: one strategy that
    #: cannot compute is not a reason to veto the whole cycle.
    non_confirming: list[str] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)
    votes: dict[str, int] = field(default_factory=lambda: {"BULLISH": 0, "BEARISH": 0})
    quorum: int = QUORUM

    @property
    def quorum_met(self) -> bool:
        return max(self.votes.values(), default=0) >= self.quorum

    def to_dict(self) -> dict[str, Any]:
        return {
            "outcome": self.outcome,
            "net_bias": self.net_bias,
            "quorum": self.quorum,
            "quorum_met": self.quorum_met,
            "votes": self.votes,
            "independent": [
                {
                    "strategy_id": f.strategy_id,
                    "detector": f.detector,
                    "concept": f.concept,
                    "concept_label": concept_label(f.concept) if f.concept else None,
                    "direction": f.direction,
                    "status": f.status,
                    "statement": f.statement,
                }
                for f in self.independent
            ],
            "related": self.related,
            "duplicates": self.duplicates,
            "contradictions": [c.to_dict() for c in self.contradictions],
            "blockers": self.blockers,
            "non_confirming": self.non_confirming,
            "trace": self.trace,
        }


def _family_of(strategy_id: str) -> str:
    family = family_for_strategy(strategy_id)
    return family.id if family else "unmapped"


def resolve(
    findings: Iterable[Finding],
    *,
    snapshot: MarketSnapshot | None = None,
    regime: RegimeRead | None = None,
    evidence: Iterable[Evidence] | None = None,
    require_fresh: bool = True,
) -> ConfluenceOutcome:
    """Collapse findings into one deterministic confluence verdict."""
    items = list(findings)
    outcome = ConfluenceOutcome(outcome="NO_SETUP", net_bias="NONE")
    outcome.quorum = quorum_for(regime)

    # --- rule 0: hard blockers -------------------------------------------
    if snapshot is not None and require_fresh and not snapshot.is_fresh:
        outcome.blockers.append(
            f"market data is {snapshot.data_status}; a setup cannot be confirmed on it"
        )
    if evidence is not None:
        summary = merge_evidence(list(evidence))
        # A component that could not compute is reported, not fatal: with 60+
        # strategies in a cycle, some will legitimately be UNAVAILABLE or short of
        # bars. Only the *absence of every confirmation* blocks a setup.
        outcome.non_confirming = list(summary["blocked_components"])
    if regime is not None and regime.status != "OK":
        outcome.blockers.append(f"regime is {regime.status}; appropriateness unknown")

    # --- rule 1: drop non-confirming --------------------------------------
    confirming = [
        f
        for f in items
        if f.direction in {"BULLISH", "BEARISH"} and f.status in {"DETECTED", "CONFIRMED"}
    ]
    dropped = len(items) - len(confirming)
    if dropped:
        outcome.trace.append(
            f"dropped {dropped} non-confirming finding(s) (invalidated, neutral or failed)"
        )

    quorum = quorum_for(regime)

    if not confirming:
        outcome.trace.append("no confirming findings; nothing to resolve")
        if outcome.blockers:
            outcome.outcome = "BLOCKED"
            outcome.net_bias = "NONE"
        return outcome

    # --- rule 2: canonical concepts + detector independence ---------------
    deduped = dedupe_findings(confirming)
    outcome.related = deduped.related
    outcome.duplicates = deduped.duplicate

    # One vote per (family, concept) pair; a shared detector is one measurement.
    votes: list[Finding] = []
    seen_detectors: set[str] = set()
    seen_family_concept: set[tuple[str, str]] = set()
    for finding in deduped.independent:
        detector = finding.detector or ""
        family_concept = (_family_of(finding.strategy_id), finding.concept or "")
        if detector and detector in seen_detectors:
            outcome.trace.append(
                f"{finding.strategy_id}: same detector {detector!r} already voted — not double-counted"
            )
            continue
        if family_concept in seen_family_concept:
            outcome.trace.append(
                f"{finding.strategy_id}: duplicate {family_concept[1]!r} inside "
                f"{family_concept[0]!r} — not double-counted"
            )
            continue
        if detector:
            seen_detectors.add(detector)
        seen_family_concept.add(family_concept)
        votes.append(finding)

    outcome.independent = votes
    for finding in votes:
        if finding.direction in outcome.votes:
            outcome.votes[finding.direction] += 1

    bull, bear = outcome.votes["BULLISH"], outcome.votes["BEARISH"]
    regime_label = regime.regime if regime else "no regime"
    outcome.trace.append(
        f"independent votes: {bull} bullish / {bear} bearish "
        f"(quorum {quorum} in {regime_label})"
    )

    for entry in deduped.duplicate:
        if entry.get("same_direction") is False and entry.get("concept"):
            outcome.contradictions.append(
                Contradiction(
                    concept=str(entry["concept"]),
                    strategies=list(entry.get("strategies") or []),
                    directions=list(entry.get("directions") or []),
                )
            )

    # --- rule 3: quorum ---------------------------------------------------
    leader = "BULLISH" if bull > bear else "BEARISH" if bear > bull else "NONE"

    if leader == "NONE":
        outcome.outcome = "CONFLICT" if (bull and bear) else "NO_SETUP"
        outcome.net_bias = "NEUTRAL"
        outcome.trace.append("no directional leader between independent votes")
        if outcome.blockers:
            outcome.outcome = "BLOCKED"
        return outcome

    leader_votes = outcome.votes[leader]
    if leader_votes < quorum:
        outcome.outcome = "NO_SETUP"
        outcome.net_bias = leader
        outcome.trace.append(
            f"{leader} leads with {leader_votes} independent confirmation(s); "
            f"quorum {quorum} not met"
        )
        if outcome.blockers:
            outcome.outcome = "BLOCKED"
        return outcome

    # --- rule 4: regime tiebreak on a split -------------------------------
    if bull and bear and abs(bull - bear) <= 1 and regime is not None and regime.status == "OK":
        regime_bias = "BULLISH" if regime.regime == "TRENDING_UP" else (
            "BEARISH" if regime.regime == "TRENDING_DOWN" else "NONE"
        )
        if regime_bias == leader:
            outcome.trace.append(f"tight split broken by regime {regime.regime} toward {leader}")
        elif regime_bias == "NONE":
            outcome.outcome = "CONFLICT"
            outcome.net_bias = "NEUTRAL"
            outcome.trace.append(
                "tight split inside a non-directional regime; refusing to choose"
            )
            return outcome
        else:
            outcome.outcome = "CONFLICT"
            outcome.net_bias = "NEUTRAL"
            outcome.trace.append(
                f"independent evidence leans {leader} but regime {regime.regime} "
                f"leans {regime_bias}; refusing to choose"
            )
            return outcome

    if outcome.blockers:
        outcome.outcome = "BLOCKED"
        outcome.net_bias = leader
        outcome.trace.append("a hard blocker overrides the vote")
        return outcome

    outcome.outcome = leader
    outcome.net_bias = leader
    outcome.trace.append(f"{leader} confirmed by {leader_votes} independent vote(s)")
    return outcome


def family_view(findings: Iterable[Finding], regime: RegimeRead | None = None) -> list[dict[str, Any]]:
    """Per-family tally with regime compatibility, for ranking and diagnostics."""
    buckets: dict[str, dict[str, Any]] = {}
    for finding in findings:
        family = family_for_strategy(finding.strategy_id)
        family_id = family.id if family else "unmapped"
        bucket = buckets.setdefault(
            family_id,
            {
                "family_id": family_id,
                "name": family.name if family else family_id,
                "strategies": [],
                "bullish": 0,
                "bearish": 0,
            },
        )
        bucket["strategies"].append(finding.strategy_id)
        if finding.direction == "BULLISH":
            bucket["bullish"] += 1
        elif finding.direction == "BEARISH":
            bucket["bearish"] += 1

    rows = list(buckets.values())
    for row in rows:
        family = get_family(str(row["family_id"]))
        row["independent_total"] = row["bullish"] + row["bearish"]
        row["net_bias"] = (
            "BULLISH"
            if row["bullish"] > row["bearish"]
            else "BEARISH"
            if row["bearish"] > row["bullish"]
            else "NEUTRAL"
        )
        if family is not None and regime is not None:
            row["regime_compatible"] = compatible(family, regime).compatible
    rows.sort(key=lambda r: (-int(r["independent_total"]), str(r["name"])))
    return rows
