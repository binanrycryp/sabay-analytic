"""Bridge between the unified strategy cycle and the existing decision stack.

This module exists so that **no second authority is created**. It converts a
:class:`~app.engines.strategies.orchestrator.UnifiedOutcome` into:

* options for the existing 11-agent panel (``llm/agents.py``), and
* the arguments for the existing Trade Card Engine (``plans.create_card``),

and nothing else. It never builds a card, never prices a signal, and never
publishes one. Publication still happens exactly where it always did:
``plans.create_card`` → ``plans._publish_signal`` → ``grading``.
"""

from __future__ import annotations

from typing import Any

from app.engines.strategies.catalog import get_strategy
from app.engines.strategies.orchestrator import UnifiedOutcome
from app.engines.strategies.setups import Proposal

VERSION = "1.0.0"


class NotPublishable(RuntimeError):
    """Raised when a cycle result may not be turned into a card, with the reasons."""

    def __init__(self, reasons: list[str]) -> None:
        super().__init__("; ".join(reasons))
        self.reasons = reasons


def publication_gate(outcome: UnifiedOutcome) -> list[str]:
    """Every reason this cycle must NOT become a card. Empty means eligible."""
    reasons: list[str] = []

    if outcome.status == "FAILED":
        reasons.append("the analysis cycle failed")
    if outcome.snapshot is None:
        reasons.append("no market snapshot")
    elif not outcome.snapshot.is_fresh:
        reasons.append(f"market data is {outcome.snapshot.data_status}")
    if outcome.decision not in {"BUY", "SELL"}:
        reasons.append(f"decision is {outcome.decision}, not a trade")
    if not outcome.candidates:
        reasons.append("no validated strategy proposal")
    else:
        top = outcome.candidates[0]
        if not top.validated:
            reasons.append("the leading proposal did not pass the risk validator")
        if top.validation_issues:
            reasons.append("risk validator reported: " + "; ".join(top.validation_issues))
        if top.reward_risk < 1.35:
            reasons.append(f"reward:risk {top.reward_risk:.2f} is below the desk floor 1.35")
    if outcome.blockers:
        reasons.extend(outcome.blockers)
    # The same blocker can arrive from the orchestrator and from confluence. Report
    # each distinct reason once, in first-seen order, so the refusal reads cleanly.
    return list(dict.fromkeys(reasons))


def is_publishable(outcome: UnifiedOutcome) -> bool:
    return not publication_gate(outcome)


def panel_options(outcome: UnifiedOutcome) -> dict[str, Any]:
    """Options for the existing LLM panel so agents argue over qualified candidates.

    The panel keeps gathering its own engine evidence; this only adds the
    coordinated verdict, so 11 agents do not each invent a different setup.
    """
    context = outcome.panel_context()
    return {
        "strategy_cycle": context,
        "strategy_candidates": context["candidates"],
        "strategy_decision": context["strategy_decision"],
        "strategy_confluence": context["confluence"],
    }


def leading_playbook(outcome: UnifiedOutcome) -> str | None:
    """The engine id that produced the leading proposal, for the card engine.

    The card then runs *the same detector* the strategy layer used, which is what
    keeps the card and the strategy from disagreeing about the same bars.
    """
    top = outcome.top
    if top is None:
        return None
    for strategy_id in top.strategies:
        definition = get_strategy(strategy_id)
        if definition and definition.detector:
            return definition.detector
    return None


def card_request(outcome: UnifiedOutcome) -> dict[str, Any]:
    """Keyword arguments for ``plans.create_card``. Raises if not publishable."""
    reasons = publication_gate(outcome)
    if reasons:
        raise NotPublishable(reasons)
    assert outcome.snapshot is not None  # guaranteed by the gate

    return {
        "symbol": outcome.snapshot.symbol,
        "timeframe": outcome.snapshot.timeframe,
        "source": "strategies",
        "playbook": leading_playbook(outcome),
    }


def candidate_summary(outcome: UnifiedOutcome, limit: int = 3) -> list[dict[str, Any]]:
    """Compact rows for the frontend/panel, ranked, with refusals attached."""
    rows: list[dict[str, Any]] = []
    for proposal in outcome.candidates[:limit]:
        rows.append(
            {
                **proposal.to_dict(),
                "playbook": _playbook_for(proposal),
            }
        )
    return rows


def _playbook_for(proposal: Proposal) -> str | None:
    for strategy_id in proposal.strategies:
        definition = get_strategy(strategy_id)
        if definition and definition.detector:
            return definition.detector
    return None


def attach_to_options(base: dict[str, Any] | None, outcome: UnifiedOutcome) -> dict[str, Any]:
    """Merge the strategy cycle into an existing panel options dict, non-destructively."""
    merged = dict(base or {})
    merged.update(panel_options(outcome))
    return merged
