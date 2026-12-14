"""Skills for the analyst panel.

A "skill" here is two things that must stay together:

1. a **prompt rubric** — the concrete checks a role runs before it answers, written
   in the desk's own vocabulary (sweep vs breakout, displacement-validated zone, ATR
   stop band, R:R floor, event blackout); and
2. a **mechanical check** — something a program can verify on the reply, so a model
   that ignores its rubric is caught instead of trusted.

Skills are attached to roles by id and injected into the role's system prompt.
Nothing here invents market data: a skill only tells the model *how* to judge the
evidence it was given, and how its answer is audited.

Why mechanical checks matter: measured on this desk, the two failure modes that
actually cost money were (a) a directional call with no invalidation level, and
(b) an "answer" that cited evidence ids it was never given. Both are cheap to
detect without asking another model.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

VERSION = "1.0.0"

#: Roles that produce a directional call and therefore need the full rubric.
DIRECTIONAL_ROLES = frozenset(
    {
        "chart_analyst",
        "technical_analyst",
        "ict_analyst",
        "structure_analyst",
        "sentiment_analyst",
        "critic",
        "decision_maker",
    }
)

#: Roles that only supply context (macro/news/fundamental) and must not fake a bias.
CONTEXT_ROLES = frozenset(
    {"macro_analyst", "news_analyst", "fundamental_analyst", "risk_analyst"}
)


@dataclass(frozen=True, slots=True)
class Skill:
    id: str
    name: str
    purpose: str
    #: What the model must check before answering. Phrased as instructions.
    rules: tuple[str, ...]
    #: Roles this skill is given to.
    roles: tuple[str, ...] = ()
    #: Machine-check name implemented in :func:`check_decision` (may be empty).
    check: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "purpose": self.purpose,
            "rules": list(self.rules),
            "roles": list(self.roles),
            "check": self.check or None,
            "version": VERSION,
        }


def _s(**kwargs: Any) -> Skill:
    return Skill(**kwargs)


_EVERY = (
    "chart_analyst",
    "technical_analyst",
    "ict_analyst",
    "structure_analyst",
    "sentiment_analyst",
    "critic",
    "decision_maker",
)

SKILLS: tuple[Skill, ...] = (
    _s(
        id="evidence_grounding",
        name="Evidence grounding",
        purpose="Every claim traces to a supplied engine id; nothing is remembered or invented.",
        rules=(
            "Cite only engine ids that appear in the supplied evidence. "
            "An id you were not given is a fabrication.",
            "If a claim needs a number you were not given (price, ATR, spread, indicator value), "
            "do not state it — say what is missing.",
            "When two supplied engines disagree, report the disagreement instead of averaging it away.",
        ),
        roles=_EVERY,
        check="evidence_refs",
    ),
    _s(
        id="invalidation_discipline",
        name="Invalidation discipline",
        purpose="A directional call is only real if it names the price that proves it wrong.",
        rules=(
            "For any bullish or bearish call, state the level whose violation invalidates it, "
            "taken from structure or a zone.",
            "The invalidation must be closer than the first target and must not sit inside "
            "the spread.",
            "'No invalidation' means no trade — downgrade to neutral rather than answering without one.",
        ),
        roles=_EVERY,
        check="invalidation",
    ),
    _s(
        id="regime_fit",
        name="Regime fit",
        purpose="The same setup is good in one tape and dangerous in another.",
        rules=(
            "State the regime (trending up, trending down, range, transitional, unknown) before judging any setup.",
            "Trend-continuation logic is invalid inside a range; mean-reversion logic is "
            "invalid inside a strong trend.",
            "If the regime is unknown, treat confirmation as weaker and say so.",
        ),
        roles=(
            "chart_analyst",
            "technical_analyst",
            "ict_analyst",
            "structure_analyst",
            "critic",
            "decision_maker",
        ),
    ),
    _s(
        id="confluence_independence",
        name="Independent confluence",
        purpose="Correlated evidence is one fact, not three confirmations.",
        rules=(
            "Two indicators derived from the same closes (for example RSI and stochastic) are one piece of evidence.",
            "Count as independent only evidence from a different source: structure, liquidity, "
            "levels, volume, cross-asset.",
            "Report when your confirmation is really one fact repeated — the panel must not over-weight it.",
        ),
        roles=("technical_analyst", "structure_analyst", "critic", "decision_maker"),
    ),
    _s(
        id="liquidity_sweep_vs_break",
        name="Sweep versus break",
        purpose="A breached level is only a reversal if price closes back through it.",
        rules=(
            "A wick through a level that closes back on the original side is a sweep (reversal candidate).",
            "A close beyond the level is acceptance and a breakout — the opposite trade.",
            "Never call a sweep from a wick alone if the supplied evidence marks the bar "
            "closed beyond the level.",
        ),
        roles=("ict_analyst", "structure_analyst", "critic"),
    ),
    _s(
        id="zone_quality",
        name="Zone quality",
        purpose="Not every rectangle is an order block.",
        rules=(
            "An order block requires displacement and a close beyond a confirmed swing; a plain candle is not a zone.",
            "A zone already traded through by a close is dead — do not use it as support or resistance.",
            "Prefer untested zones, and state how many times the zone was tapped.",
        ),
        roles=("ict_analyst", "structure_analyst", "chart_analyst"),
    ),
    _s(
        id="momentum_vs_exhaustion",
        name="Momentum versus exhaustion",
        purpose="Acceleration and exhaustion look alike on a single oscillator reading.",
        rules=(
            "Rising momentum with expanding range is continuation; the same reading with "
            "contracting range is exhaustion.",
            "An oscillator at an extreme is not a reversal signal on its own.",
            "Say explicitly which of the two you are reading, and from which evidence.",
        ),
        roles=("technical_analyst", "chart_analyst", "sentiment_analyst"),
    ),
    _s(
        id="stop_and_sizing",
        name="Stop and sizing",
        purpose="A stop that ignores volatility is a lottery ticket.",
        rules=(
            "Derive the stop from ATR or structure, and check it sits inside the desk's band for this instrument.",
            "Never widen a stop to make a bad entry look acceptable; if the band cannot hold it, refuse the setup.",
            "Size is a function of account risk and stop distance — never state a lot size "
            "unless the contract specs were supplied.",
        ),
        roles=("risk_analyst", "decision_maker"),
        check="levels",
    ),
    _s(
        id="payoff_floor",
        name="Payoff floor",
        purpose="A good idea with bad payoff is a bad trade.",
        rules=(
            "Reward:risk must be at least 1.35 to first target; below that, refuse rather than squeeze the stop.",
            "TP1 must sit between entry and TP2, on the correct side for the direction.",
            "State the reward:risk you are proposing, computed from the levels you actually give.",
        ),
        roles=("risk_analyst", "decision_maker"),
        check="payoff",
    ),
    _s(
        id="event_risk",
        name="Event risk",
        purpose="A scheduled release can invalidate a perfect chart in one minute.",
        rules=(
            "If a high-importance release falls inside the trade's validity window, say so and "
            "shorten the window or refuse.",
            "Never assume an event number that was not supplied; 'no calendar data' is a legitimate answer.",
            "Distinguish event risk (scheduled) from news risk (unscheduled).",
        ),
        roles=("news_analyst", "risk_analyst", "decision_maker"),
    ),
    _s(
        id="timeframe_alignment",
        name="Timeframe alignment",
        purpose="A lower-timeframe setup against the higher timeframe is the most common loser.",
        rules=(
            "Check the higher timeframe direction before endorsing a lower-timeframe entry.",
            "If the higher timeframe opposes, require stronger evidence and say what would need to change.",
            "Never imply a timeframe you were not given evidence for.",
        ),
        roles=("technical_analyst", "structure_analyst", "critic", "decision_maker"),
    ),
    _s(
        id="no_trade_discipline",
        name="No-trade discipline",
        purpose="NO_SETUP is a decision, not a failure to decide.",
        rules=(
            "Answer NO_SETUP when evidence conflicts, is missing, is stale, or the payoff is below the floor.",
            "When answering NO_SETUP, name the specific missing piece that would change your mind.",
            "Never produce a priced plan just because other agents produced one.",
        ),
        roles=_EVERY,
        check="no_setup",
    ),
    _s(
        id="context_honesty",
        name="Context honesty",
        purpose="Macro, news and fundamentals must not be invented to fill a gap.",
        rules=(
            "Only use supplied records; if the calendar, headlines or macro series are unavailable, say 'unavailable'.",
            "A headline without a publication time is not evidence of anything happening now.",
            "Do not translate your own reading of a news item into a price level.",
        ),
        roles=tuple(CONTEXT_ROLES),
        check="context",
    ),
)

_SKILLS: dict[str, Skill] = {skill.id: skill for skill in SKILLS}


def all_skills() -> list[Skill]:
    return list(SKILLS)


def get_skill(skill_id: str) -> Skill | None:
    return _SKILLS.get(skill_id)


def skills_for(role_id: str) -> list[Skill]:
    """Skills attached to a role, in registry order."""
    return [skill for skill in SKILLS if role_id in skill.roles]


def skill_prompt(role_id: str) -> str:
    """The rubric block appended to a role's system prompt."""
    skills = skills_for(role_id)
    if not skills:
        return ""
    lines = ["", "SKILLS — run these checks before you answer:"]
    for skill in skills:
        lines.append(f"\n[{skill.name}] {skill.purpose}")
        for rule in skill.rules:
            lines.append(f"- {rule}")
    return "\n".join(lines)


def augment_system(role_id: str, system: str) -> str:
    """Return the role's system prompt with its skills appended (idempotent)."""
    block = skill_prompt(role_id)
    if not block or "SKILLS — run these checks" in system:
        return system
    return f"{system.rstrip()}\n{block}\n"


# ------------------------------------------------------------- mechanical audit

#: Violations that make a priced decision unpublishable rather than merely noted.
HARD_VIOLATIONS = frozenset({"missing_invalidation", "ungrounded_evidence", "payoff_below_floor", "bad_levels"})


def check_decision(
    payload: dict[str, Any],
    *,
    allowed_evidence: set[str] | None = None,
    min_reward_risk: float = 1.35,
) -> list[str]:
    """Audit a decision payload against the mechanical parts of the rubric.

    Returns human-readable violations. An empty list means the reply is internally
    consistent; it says nothing about whether the trade is *good*.
    """
    violations: list[str] = []
    side = str(payload.get("side") or "").upper()

    if payload.get("confidence") is not None:
        try:
            confidence = float(payload["confidence"])
        except (TypeError, ValueError):
            violations.append("confidence_not_numeric")
        else:
            if not 0.0 <= confidence <= 1.0:
                violations.append("confidence_out_of_range")

    # --- evidence grounding ------------------------------------------------
    refs = payload.get("evidence_refs") or payload.get("evidence") or []
    if isinstance(refs, str):
        refs = [refs]
    refs = [str(ref) for ref in refs]
    if side in {"BUY", "SELL"} and not refs:
        violations.append("ungrounded_evidence")
    if allowed_evidence:
        unknown = [ref for ref in refs if ref not in allowed_evidence]
        if unknown:
            violations.append(f"ungrounded_evidence: {', '.join(sorted(unknown)[:3])}")

    # --- invalidation ------------------------------------------------------
    invalidation = payload.get("invalidation") or []
    if isinstance(invalidation, str):
        invalidation = [invalidation]
    if side in {"BUY", "SELL"} and not [item for item in invalidation if str(item).strip()]:
        violations.append("missing_invalidation")

    if side not in {"BUY", "SELL"}:
        # NO_SETUP must say what is missing, not just give up.
        reason = str(payload.get("no_setup_reason") or payload.get("rationale") or "").strip()
        if not reason:
            violations.append("no_setup_without_reason")
        return violations

    # --- levels and payoff -------------------------------------------------
    try:
        entry = float(payload["entry"])
        stop = float(payload["stop_loss"])
        tp1 = float(payload["tp1"])
        tp2 = float(payload["tp2"])
    except (KeyError, TypeError, ValueError):
        violations.append("bad_levels")
        return violations
    if min(entry, stop, tp1, tp2) <= 0:
        violations.append("bad_levels")
        return violations

    ordered = stop < entry < tp1 < tp2 if side == "BUY" else stop > entry > tp1 > tp2
    if not ordered:
        violations.append("bad_levels")

    risk = abs(entry - stop)
    if risk <= 0:
        violations.append("bad_levels")
    elif ordered:
        reward = abs(tp1 - entry)
        if reward / risk < min_reward_risk:
            violations.append("payoff_below_floor")
    return violations


def hard_violations(violations: list[str]) -> list[str]:
    return [
        item for item in violations if item.split(":")[0].strip() in HARD_VIOLATIONS
    ]


def audit_report(role_id: str, violations: list[str]) -> dict[str, Any]:
    """What to attach to an outcome so the UI can explain a downgrade."""
    return {
        "role": role_id,
        "skills": [skill.id for skill in skills_for(role_id)],
        "violations": violations,
        "hard": hard_violations(violations),
        "version": VERSION,
    }


def registry_snapshot() -> dict[str, Any]:
    """Skills grouped by role, for /engines/llm/skills."""
    roles: dict[str, list[str]] = {}
    for skill in SKILLS:
        for role in skill.roles:
            roles.setdefault(role, []).append(skill.id)
    return {
        "version": VERSION,
        "count": len(SKILLS),
        "skills": [skill.to_dict() for skill in SKILLS],
        "by_role": dict(sorted(roles.items())),
    }


__all__ = [
    "SKILLS",
    "Skill",
    "all_skills",
    "audit_report",
    "augment_system",
    "check_decision",
    "get_skill",
    "hard_violations",
    "registry_snapshot",
    "skill_prompt",
    "skills_for",
]
