"""Skills attached to the analyst panel: prompt rubrics + mechanical audits.

The point of these tests is that a skill is not just text. Each one that can be
verified on a reply is verified, so a model that ignores its rubric is caught.
"""

from __future__ import annotations

from app.engines.llm.agents import DECISION, ROLES, SPECIALIST_ROLES
from app.engines.llm.skills import (
    HARD_VIOLATIONS,
    all_skills,
    audit_report,
    augment_system,
    check_decision,
    get_skill,
    hard_violations,
    registry_snapshot,
    skill_prompt,
    skills_for,
)


def test_every_panel_role_has_at_least_one_skill():
    snapshot = registry_snapshot()
    role_ids = {role.id for role in (*SPECIALIST_ROLES, DECISION)}
    assert role_ids <= set(snapshot["by_role"]), "a role without a skill is a role without a rubric"
    for role_id in role_ids:
        assert snapshot["by_role"][role_id], f"{role_id} has no skills"


def test_skill_registry_is_coherent():
    assert len(all_skills()) == len({skill.id for skill in all_skills()})
    for skill in all_skills():
        assert skill.rules, f"{skill.id} has no rules"
        assert skill.roles, f"{skill.id} is attached to no role"
        assert skill.purpose


def test_augment_system_injects_the_rubric_and_is_idempotent():
    original = ROLES["technical_analyst"].system
    augmented = augment_system("technical_analyst", original)
    assert "SKILLS" in augmented
    assert "Momentum versus exhaustion" in augmented
    # applying twice must not duplicate the block
    assert augment_system("technical_analyst", augmented) == augmented


def test_decision_role_receives_the_risk_skills():
    ids = {skill.id for skill in skills_for("decision_maker")}
    assert {"payoff_floor", "invalidation_discipline", "evidence_grounding"} <= ids
    assert "SKILLS" in augment_system("decision_maker", DECISION.system)


def test_context_roles_get_context_honesty_not_trade_construction():
    ids = {skill.id for skill in skills_for("news_analyst")}
    assert "context_honesty" in ids
    assert "payoff_floor" not in ids


def test_a_clean_decision_passes_the_audit():
    payload = {
        "side": "BUY",
        "entry": 1.0800,
        "stop_loss": 1.0770,
        "tp1": 1.0850,
        "tp2": 1.0900,
        "confidence": 0.7,
        "evidence_refs": ["structure.market_structure", "technical.trend"],
        "invalidation": ["close below 1.0770"],
        "rationale": ["structure aligned"],
    }
    allowed = {"structure.market_structure", "technical.trend"}
    assert check_decision(payload, allowed_evidence=allowed) == []


def test_a_priced_call_without_invalidation_is_rejected():
    payload = {
        "side": "SELL",
        "entry": 1.08,
        "stop_loss": 1.09,
        "tp1": 1.07,
        "tp2": 1.06,
        "confidence": 0.6,
        "evidence_refs": ["technical.trend"],
        "invalidation": [],
    }
    violations = check_decision(payload, allowed_evidence={"technical.trend"})
    assert "missing_invalidation" in violations
    assert "missing_invalidation" in hard_violations(violations)


def test_evidence_the_model_was_never_given_is_rejected():
    payload = {
        "side": "BUY",
        "entry": 100.0,
        "stop_loss": 99.0,
        "tp1": 102.0,
        "tp2": 104.0,
        "confidence": 0.6,
        "evidence_refs": ["made.up_engine"],
        "invalidation": ["below 99"],
    }
    violations = check_decision(payload, allowed_evidence={"technical.trend"})
    assert any(item.startswith("ungrounded_evidence") for item in violations)


def test_unordered_levels_are_rejected_by_side():
    buy_with_inverted_stop = {
        "side": "BUY",
        "entry": 100.0,
        "stop_loss": 101.0,  # above the entry on a BUY
        "tp1": 102.0,
        "tp2": 104.0,
        "confidence": 0.6,
        "evidence_refs": ["technical.trend"],
        "invalidation": ["below 99"],
    }
    assert "bad_levels" in check_decision(buy_with_inverted_stop)


def test_payoff_below_the_desk_floor_is_caught():
    payload = {
        "side": "BUY",
        "entry": 100.0,
        "stop_loss": 99.0,  # risk 1.0
        "tp1": 100.5,  # reward 0.5 -> 0.5R
        "tp2": 101.0,
        "confidence": 0.6,
        "evidence_refs": ["technical.trend"],
        "invalidation": ["below 99"],
    }
    violations = check_decision(payload)
    assert "payoff_below_floor" in violations
    assert "payoff_below_floor" in HARD_VIOLATIONS


def test_no_setup_must_say_what_is_missing():
    assert "no_setup_without_reason" in check_decision({"side": "NO_SETUP", "confidence": 0.3})
    assert check_decision(
        {"side": "NO_SETUP", "confidence": 0.3, "rationale": ["volume unavailable"]}
    ) == []


def test_confidence_outside_zero_to_one_is_flagged():
    payload = {
        "side": "NO_SETUP",
        "confidence": 1.4,
        "rationale": ["conflicting evidence"],
    }
    assert "confidence_out_of_range" in check_decision(payload)


def test_audit_report_names_the_skills_used():
    report = audit_report("decision_maker", ["missing_invalidation"])
    assert report["role"] == "decision_maker"
    assert "payoff_floor" in report["skills"]
    assert report["hard"] == ["missing_invalidation"]


def test_specific_skills_exist_for_the_desk_vocabulary():
    for skill_id in (
        "liquidity_sweep_vs_break",
        "zone_quality",
        "regime_fit",
        "confluence_independence",
        "event_risk",
        "timeframe_alignment",
    ):
        assert get_skill(skill_id) is not None


def test_skill_prompt_is_plain_text_and_not_empty_for_traders():
    text = skill_prompt("critic")
    assert text.strip()
    assert "```" not in text  # no code fences in a system prompt
