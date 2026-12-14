"""The model's five answers, and that each one survives to the terminal intact.

BUY and SELL take the price now. BUY_LIMIT and SELL_LIMIT rest at a level the desk
validated. NO_SETUP is an answer, not an empty cell: it carries the reason and the
confirmations the desk is waiting for.
"""

from __future__ import annotations

from types import SimpleNamespace

from app.services import desk_llm


def _final(decision: str, *, entry_type: str = "MARKET", reason: str | None = None) -> SimpleNamespace:
    priced = decision in {"BUY", "SELL", "BUY_LIMIT", "SELL_LIMIT"}
    return SimpleNamespace(
        decision=decision,
        entry_type=entry_type,
        entry=100.0 if priced else None,
        stop=96.0 if priced else None,
        tp1=106.0 if priced else None,
        tp2=110.0 if priced else None,
        rr_tp1=3.0 if priced else None,
        confidence=0.71,
        entry_source="model level, validated by the desk" if entry_type == "LIMIT" else ("desk plan" if priced else "none"),
        entry_validation=[],
        technical_summary="pullback into demand",
        no_setup_reason=reason if not priced else None,
        awaiting=["a 15m close back above 101.2"] if not priced else [],
        supporting_strategies=["EMA stack"],
    )


def _payload(decision: str, **kwargs):
    final = _final(decision, **kwargs)
    priced = decision in {"BUY", "SELL", "BUY_LIMIT", "SELL_LIMIT"}
    outcome = SimpleNamespace(
        news=SimpleNamespace(agent=SimpleNamespace(summary="news ok")),
        fundamental=SimpleNamespace(agent=SimpleNamespace(summary="macro ok")),
        risk=SimpleNamespace(
            rejection_reasons=[],
            warnings=[],
            agent=SimpleNamespace(confidence=0.6, summary="risk ok", status="ok"),
        ),
    )
    findings = [
        {"role": "technical", "name": "Technical", "direction": "bullish", "confidence": 0.6, "summary": "up", "status": "ok"}
    ]
    return desk_llm.read_payload(final=final, findings=findings, outcome=outcome, priced=priced, missing=[])


def test_a_market_buy_reports_buy_and_an_entry():
    payload = _payload("BUY")
    assert payload["decision"] == "BUY"
    assert payload["side"] == "BUY"
    assert payload["order_type"] == "MARKET"
    assert payload["levels"]["entry"] == 100.0
    assert payload["no_setup_reason"] is None


def test_a_market_sell_reports_sell():
    payload = _payload("SELL")
    assert payload["decision"] == "SELL"
    assert payload["side"] == "SELL"
    assert payload["order_type"] == "MARKET"


def test_a_buy_limit_reports_the_pending_level_not_just_buy():
    payload = _payload("BUY_LIMIT", entry_type="LIMIT")
    assert payload["decision"] == "BUY_LIMIT"
    assert payload["side"] == "BUY_LIMIT", "the coarse side must not hide that this is a resting order"
    assert payload["order_type"] == "LIMIT"
    assert payload["levels"]["order_type"] == "LIMIT"
    assert payload["levels"]["entry_source"].startswith("model level")


def test_a_sell_limit_reports_the_pending_level():
    payload = _payload("SELL_LIMIT", entry_type="LIMIT")
    assert payload["decision"] == "SELL_LIMIT"
    assert payload["order_type"] == "LIMIT"
    assert payload["levels"]["entry"] == 100.0


def test_no_setup_carries_its_reason_and_what_it_is_waiting_for():
    payload = _payload("NO_SETUP", reason="the 15m has no displacement out of the range")
    assert payload["decision"] == "NO_SETUP"
    assert payload["side"] == "NO_SETUP"
    assert payload["order_type"] == "NONE"
    assert payload["levels"] is None
    assert "displacement" in payload["no_setup_reason"]
    assert payload["awaiting"] == ["a 15m close back above 101.2"]


def test_the_panel_proposal_keeps_the_same_five_way_side():
    """A limit shown as BUY in the panel would be a market order in the ticket."""
    proposal_side = _payload("BUY_LIMIT", entry_type="LIMIT")["decision"]
    assert proposal_side == "BUY_LIMIT"


def test_confidence_is_not_multiplied_by_a_hundred():
    assert _payload("BUY")["confidence"] == 0.71
