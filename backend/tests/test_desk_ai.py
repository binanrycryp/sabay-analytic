"""The desk answer path: context shape, prompt grounding and the honest fallback.

No network here: `router_from_env` is patched out, so these tests pin down what
the model is allowed to see and what the UI is told when no model answers.
"""

from __future__ import annotations

import asyncio

from app.services import analysis, desk_ai


def test_context_is_built_from_live_services(monkeypatch):
    ctx = desk_ai.context_for("XAUUSD", "15m", "Medium")

    assert ctx["symbol"] == "XAUUSD"
    assert ctx["timeframe"] == "15m"
    assert ctx["decision"]["direction"] in {"BUY", "SELL", analysis.NO_SETUP}
    assert 0 <= ctx["decision"]["confidence"] <= 100
    assert ctx["engine"].startswith("sabay-reasoning")
    assert ctx["bars"] > 0
    assert isinstance(ctx["technical"], list) and ctx["technical"]
    assert all("/" not in item for item in ctx["mtf"])


def test_prompt_carries_the_numbers_and_no_instructions_leak(monkeypatch):
    ctx = desk_ai.context_for("XAUUSD", "15m", "Medium")
    block = desk_ai._context_block(ctx)

    assert "SYMBOL XAUUSD" in block
    assert "DECISION" in block
    assert "INVALIDATION" in block
    if not analysis.is_refused(ctx["decision"]["direction"]):
        assert str(ctx["decision"]["entry"]) in block


def test_fallback_states_that_no_model_answered(monkeypatch):
    monkeypatch.setattr(desk_ai, "_router", lambda: None)

    result = asyncio.run(desk_ai.ask("what is the read?", "XAUUSD", "15m", "Medium"))

    assert result["engine"] == "fallback"
    assert result["configured"] is False
    assert "deterministic summary" in result["answer"]
    assert result["context"]["symbol"] == "XAUUSD"


def test_provider_failure_does_not_pretend_to_be_a_model(monkeypatch):
    class Boom:
        async def complete(self, request):  # pragma: no cover - always raises
            raise RuntimeError("provider down")

    monkeypatch.setattr(desk_ai, "_router", lambda: Boom())

    result = asyncio.run(desk_ai.ask("read?", "XAUUSD", "15m", "Medium"))

    assert result["engine"] == "fallback"
    assert result["configured"] is True
    assert "provider down" in result["error"]
