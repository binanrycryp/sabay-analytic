"""The desk assistant: an LLM answer only ships if it stays inside the context."""

from __future__ import annotations

import asyncio

from app.engines.llm.router import StaticRouter
from app.services import agent

CONTEXT = {
    "latest_card": {
        "symbol": "XAUUSD",
        "timeframe": "15m",
        "kind": "PLAN",
        "direction": "BUY",
        "entry": 3797.08,
        "stop": 3782.81,
        "tp1": 3820.01,
        "tp2": 3832.04,
        "rr": 2.45,
        "cancel_if": "a 15m candle closes beyond 3782.81",
        "valid_until_label": "13:15 (GMT+7)",
    },
    "open_trades": [],
    "settings": {"symbol": "XAUUSD", "timeframe": "15m", "risk": "Medium"},
    "rules": {"min_rr": 1.35, "plan_ttl_minutes": 90, "rechecks_per_card_per_day": 3},
}


def _router(text: str) -> StaticRouter:
    return StaticRouter(handler=lambda request: text)


def test_grounded_answer_is_returned():
    text = "The PLAN is waiting at 3797.08 with a stop at 3782.81; R:R 2.45."
    result = asyncio.run(agent.answer_with_llm(_router(text), "What is my plan?", CONTEXT))
    assert result is not None
    assert result["source"] == "llm"
    assert result["answer"] == text


def test_answer_with_an_invented_price_is_discarded():
    text = "Price is about to hit 4123.55, so enter now."
    result = asyncio.run(agent.answer_with_llm(_router(text), "Is it a buy?", CONTEXT))
    assert result is not None
    assert result.get("discarded") is True
    assert "4123.55" in result["reason"]


def test_no_provider_falls_back_to_rules():
    class Unavailable:
        def select(self, role, *, require=()):
            return None

        async def complete(self, request):
            from app.engines.llm.router import ModelUnavailableError

            raise ModelUnavailableError("none")

    result = asyncio.run(agent.answer_with_llm(Unavailable(), "What is my plan?", CONTEXT))
    assert result is None


class _DB:
    """The smallest thing `answer()` needs: no rows, so the context is empty."""

    def scalar(self, *args, **kwargs):
        return None

    def scalars(self, *args, **kwargs):
        class _Rows:
            def all(self):
                return []

        return _Rows()

    def get(self, *args, **kwargs):
        return None


def test_answer_prefers_the_llm_and_falls_back_cleanly():
    class User:
        id = "usr_test"
        plan = "vip"

    db = _DB()
    grounded = asyncio.run(agent.answer(db, User(), "What is my plan?", _router("There is no card yet.")))
    assert grounded["source"] == "llm"

    falling = asyncio.run(agent.answer(db, User(), "What is my plan?", _router("Buy at 4123.55.")))
    assert falling["source"] == "rules"
    assert falling["answer"]
    assert "not on the desk" in (falling["fallback_reason"] or "")
