"""The router must answer through faults it can survive, and say so when it cannot.

Each test corresponds to a failure the customer saw as "the LLM did not answer":
a timeout, a 502, a half-written JSON object, a reasoning model that spent the whole
budget, and a provider that is genuinely down. The last one must still be reported as
a failure — an invented answer would be worse than no answer.
"""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.engines.llm import providers as providers_module
from app.engines.llm.providers import OpenAICompatibleRouter, ProviderConfig
from app.engines.llm.router import ModelRequest, ModelUnavailableError


def provider(pid: str = "p1", key: str = "k", model: str = "m1") -> ProviderConfig:
    return ProviderConfig(
        id=pid,
        label=pid.upper(),
        base_url=f"https://{pid}.example/v1",
        api_key=key,
        reasoning_model=model,
        fast_model=model,
    )


def ok_body(text: str = '{"direction":"BUY"}', finish: str = "stop") -> dict:
    return {"choices": [{"message": {"content": text}, "finish_reason": finish}], "model": "m1"}


def run(coro):
    return asyncio.run(coro)


def make_router(handler, *, retry_backoff: float = 0.0, attempts: int = 3, response_filter=None):
    transport = httpx.MockTransport(handler)
    return OpenAICompatibleRouter(
        [provider()],
        transport=transport,
        retry_backoff=retry_backoff,
        retry_attempts=attempts,
        response_filter=response_filter,
    )


def ask(router: OpenAICompatibleRouter, role: str = "technical"):
    return router.complete(ModelRequest(role=role, system="s", prompt="p", max_tokens=100))


# --------------------------------------------------------------- transient faults
def test_a_timeout_is_retried_and_the_answer_survives():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ReadTimeout("read timed out", request=request)
        return httpx.Response(200, json=ok_body())

    router = make_router(handler)
    response = run(ask(router))
    assert response.text == '{"direction":"BUY"}'
    assert calls["n"] == 2, "the same provider was asked again instead of being parked"


def test_a_502_is_retried_before_the_provider_cools_down():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(502, text="bad gateway")
        return httpx.Response(200, json=ok_body())

    router = make_router(handler)
    response = run(ask(router))
    assert response.text.startswith("{")
    assert calls["n"] == 3
    assert "p1" not in router.cooling(), "a provider that answered was not parked"


def test_retries_are_bounded_and_then_reported():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(503, text="unavailable")

    router = make_router(handler, attempts=3)
    with pytest.raises(ModelUnavailableError):
        run(ask(router))
    assert calls["n"] == 3, "three attempts, not an endless loop"


def test_an_error_that_will_not_fix_itself_is_not_retried():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(400, text="bad request: unknown field")

    router = make_router(handler)
    with pytest.raises(ModelUnavailableError):
        run(ask(router))
    assert calls["n"] == 1, "a 400 is a bug in our request, not a fault to hammer"


# ------------------------------------------------------------- truncated answers
def test_a_reasoning_model_that_spent_its_budget_is_asked_again_with_more_room():
    seen_tokens: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        seen_tokens.append(payload["max_tokens"])
        if len(seen_tokens) == 1:
            return httpx.Response(200, json=ok_body(text="", finish="length"))
        return httpx.Response(200, json=ok_body())

    router = make_router(handler)
    response = run(ask(router))
    assert response.text.startswith("{")
    assert seen_tokens == [100, 200], f"the retry asked for double the budget, got {seen_tokens}"


def test_the_doubled_budget_is_capped_by_the_router_ceiling():
    seen: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content)["max_tokens"])
        return httpx.Response(200, json=ok_body(text="", finish="length"))

    transport = httpx.MockTransport(handler)
    router = OpenAICompatibleRouter([provider()], transport=transport, retry_backoff=0.0, max_tokens=150)
    with pytest.raises(ModelUnavailableError):
        run(router.complete(ModelRequest(role="technical", system="s", prompt="p", max_tokens=100)))
    assert seen == [100, 150], "the ceiling holds even when the answer never arrives"


# ------------------------------------------------------------- JSON repair
@pytest.mark.parametrize(
    "fragment, expected",
    [
        ('{"direction":"BUY","confidence":0.7', {"direction": "BUY", "confidence": 0.7}),
        ('{"direction":"BUY","summary":"price is holding', {"direction": "BUY"}),
        ('{"levels":[1,2,3],"note":"x', {"levels": [1, 2, 3]}),
        ('{"a":1,', {"a": 1}),
    ],
)
def test_a_cut_off_object_is_closed_instead_of_discarded(fragment: str, expected: dict):
    from app.engines.llm.json_repair import repair_object

    repaired = repair_object(fragment)
    assert repaired is not None, f"could not repair {fragment!r}"
    for key, value in expected.items():
        assert repaired[key] == value


def test_repair_never_invents_a_field():
    from app.engines.llm.json_repair import repair_object

    repaired = repair_object('{"direction":"BUY","confi')
    assert repaired == {"direction": "BUY"}, "a half-written key was not guessed at"


def test_something_that_is_not_json_is_not_answered_with_a_guess():
    from app.engines.llm.json_repair import repair_object

    assert repair_object("I could not read this chart.") is None
    assert repair_object('{"a": }') is None


def test_the_specialist_parser_uses_the_repair_on_a_truncated_reply():
    from app.engines.llm.agents import _parse_all

    found = _parse_all('Here is the read: {"direction":"SELL","confidence":0.62,"summary":"lower highs')
    assert found and found[0]["direction"] == "SELL"
    assert found[0].get("_truncated") is True, "the caller can tell the reply was cut off"


# ------------------------------------------------------------- honest failure
def test_a_dead_provider_still_reports_failure_rather_than_inventing_a_read():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="invalid api key")

    router = make_router(handler)
    with pytest.raises(ModelUnavailableError) as caught:
        run(ask(router))
    assert "p1" in str(caught.value)


def test_the_error_names_the_attempts_that_were_made():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="unavailable")

    router = make_router(handler, attempts=2)
    with pytest.raises(ModelUnavailableError):
        run(ask(router))
    assert "attempt" in (router._last_error.get("p1") or ""), router._last_error


def test_transient_and_truncated_classification():
    assert providers_module._transient(None) is True
    assert providers_module._transient(502) is True
    assert providers_module._transient(429) is False, "a throttle rotates the key, it does not retry it"
    assert providers_module._transient(401) is False
    assert providers_module._truncated("token budget exhausted before any answer (reasoning model)")
    assert providers_module._truncated("truncated at max tokens")
    assert providers_module._truncated("empty response body") is False
