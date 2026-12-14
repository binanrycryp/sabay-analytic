"""Router strength behaviours: best model for the decision, empty bodies fail over.

These pin the two changes made after the 2026-12-12 live audit:

* the decision/critic roles are ordered by **capability tier**, not by whichever
  provider happened to answer fastest last time;
* a reply with no ``content`` (a thinking model that spent its whole budget on
  reasoning) is a **failure**, not a blank answer presented as a read.
"""

from __future__ import annotations

import asyncio

import httpx

from app.engines.llm.providers import OpenAICompatibleRouter, ProviderConfig
from app.engines.llm.router import ModelRequest, ModelUnavailableError


def provider(pid: str, *, quality: int, key: str = "test-key") -> ProviderConfig:
    return ProviderConfig(
        id=pid,
        label=pid.upper(),
        base_url=f"https://{pid}.test/v1",
        api_key=key,
        reasoning_model=f"{pid}-big",
        fast_model=f"{pid}-small",
        quality=quality,
    )


def _router(*providers: ProviderConfig, handler) -> OpenAICompatibleRouter:
    return OpenAICompatibleRouter(
        list(providers), transport=httpx.MockTransport(handler), timeout=5.0
    )


def _request(role: str = "decision_maker") -> ModelRequest:
    return ModelRequest(
        role=role,
        system="Return JSON.",
        prompt="Decide.",
        json_mode=True,
        max_tokens=300,
    )


def test_decision_role_prefers_the_strongest_model():
    weak = provider("weak", quality=1)
    strong = provider("strong", quality=3)
    # The weak provider is artificially "faster" — capability must still win.
    router = _router(weak, strong, handler=lambda request: httpx.Response(200, json={
        "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
    }))
    router._latency_ms = {"weak": 50.0, "strong": 900.0}

    order = [p.id for p in router._order_for_role(router.providers, "decision_maker")]
    assert order[0] == "strong"
    assert order == ["strong", "weak"]


def test_specialist_roles_still_prefer_speed():
    slow_strong = provider("slow_strong", quality=3)
    fast_weak = provider("fast_weak", quality=1)
    router = _router(slow_strong, fast_weak, handler=lambda request: httpx.Response(200))
    router._latency_ms = {"slow_strong": 4000.0, "fast_weak": 120.0}

    order = [p.id for p in router._order_for_role(router.providers, "technical_analyst")]
    assert order == ["fast_weak", "slow_strong"]


def test_explicit_role_assignment_still_wins():
    first = provider("first", quality=1)
    second = provider("second", quality=3)
    router = _router(first, second, handler=lambda request: httpx.Response(200))
    router.role_providers = {"decision_maker": "first"}

    order = [p.id for p in router._order_for_role(router.providers, "decision_maker")]
    assert order[0] == "first"


def test_empty_content_is_a_failure_and_fails_over():
    """A thinking model with no content must not be accepted as an answer."""

    def handler(request: httpx.Request) -> httpx.Response:
        if "empty" in str(request.url):
            return httpx.Response(
                200,
                json={
                    # exactly what gemini returned with a too-small token budget
                    "choices": [{"message": {"role": "assistant"}, "finish_reason": "length"}],
                    "usage": {"completion_tokens": 0},
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": '{"side":"NO_SETUP"}'}, "finish_reason": "stop"}
                ],
            },
        )

    empty = provider("empty", quality=3)
    good = provider("good", quality=2)
    router = _router(empty, good, handler=handler)
    router.role_providers = {"decision_maker": "empty"}

    response = asyncio.run(router.complete(_request()))
    assert response.provider == "good"
    assert "NO_SETUP" in response.text


def test_all_providers_empty_raises_instead_of_returning_blank_text():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"choices": [{"message": {"role": "assistant"}, "finish_reason": "length"}]}
        )

    router = _router(provider("empty", quality=3), handler=handler)
    try:
        asyncio.run(router.complete(_request()))
    except ModelUnavailableError:
        return
    raise AssertionError("an empty answer must not be returned as a successful read")


def test_reasoning_content_is_accepted_when_content_is_missing():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"reasoning_content": '{"side":"BUY"}'},
                        "finish_reason": "stop",
                    }
                ],
            },
        )

    router = _router(provider("thinker", quality=3), handler=handler)
    response = asyncio.run(router.complete(_request()))
    assert "BUY" in response.text
