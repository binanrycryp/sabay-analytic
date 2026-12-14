"""Translation: real Khmer, never a loop, and the original always kept."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.engines.llm.router import ModelResponse, ModelUnavailableError
from app.services import translate


@pytest.fixture(autouse=True)
def _clean():
    translate.clear_cache()
    yield
    translate.clear_cache()


class FakeRouter:
    def __init__(self, reply: str | Exception) -> None:
        self.reply = reply
        self.requests: list[object] = []

    async def complete(self, request):
        self.requests.append(request)
        if isinstance(self.reply, Exception):
            raise self.reply
        return ModelResponse(text=self.reply, provider="fake", model="fake-1", usage={})


def _use(monkeypatch, router: FakeRouter) -> None:
    monkeypatch.setattr(translate, "_get_router", lambda: router)


def test_khmer_comes_back_per_item(monkeypatch) -> None:
    reply = '{"items":[{"i":0,"text":"មាសធ្លាក់ថ្លៃ"},{"i":1,"text":"សន្ទស្សន៍តម្លៃ"}]}'
    _use(monkeypatch, FakeRouter(reply))
    out = asyncio.run(translate.translate(["Gold falls", "Price index"]))
    assert out["failed"] == 0
    assert out["items"][0] == "មាសធ្លាក់ថ្លៃ"
    assert out["provider"] == "fake"


def test_a_looping_reply_is_refused(monkeypatch) -> None:
    """Measured: short labels came back as one syllable repeated a dozen times."""
    loop = "ព្យួរ" * 12
    _use(monkeypatch, FakeRouter(f'{{"items":[{{"i":0,"text":"{loop}"}}]}}'))
    out = asyncio.run(translate.translate(["GDP YoY"]))
    assert out["items"][0] is None
    assert out["failed"] == 1
    assert "did not return a translation" in (out["reason"] or "")


def test_an_absurdly_long_reply_is_refused(monkeypatch) -> None:
    _use(monkeypatch, FakeRouter('{"items":[{"i":0,"text":"' + ("ក" * 500) + '"}]}'))
    out = asyncio.run(translate.translate(["CPI MoM"]))
    assert out["items"][0] is None
    assert out["failed"] == 1


def test_a_dead_provider_reports_instead_of_guessing(monkeypatch) -> None:
    _use(monkeypatch, FakeRouter(ModelUnavailableError("every provider is cooling down")))
    out = asyncio.run(translate.translate(["Gold falls"]))
    assert out["items"] == [None]
    assert out["failed"] == 1
    assert "ModelUnavailableError" in (out["reason"] or "")


def test_the_second_call_is_served_from_cache(monkeypatch) -> None:
    router = FakeRouter('{"items":[{"i":0,"text":"មាសធ្លាក់ថ្លៃ"}]}')
    _use(monkeypatch, router)
    asyncio.run(translate.translate(["Gold falls"]))
    again = asyncio.run(translate.translate(["Gold falls"]))
    assert again["provider"] == "cache"
    assert again["items"] == ["មាសធ្លាក់ថ្លៃ"]
    assert len(router.requests) == 1


def test_an_unsupported_language_is_refused() -> None:
    out = asyncio.run(translate.translate(["Gold falls"], target="fr"))
    assert out["failed"] == 1
    assert "unsupported language" in (out["reason"] or "")


def test_parser_accepts_the_shapes_models_send() -> None:
    assert translate._parse('prelude {"items":[{"i":0,"text":"ក"}]} trailing') == {0: "ក"}
    assert translate._parse('{"items":[{"text":"ខ"}]}') == {0: "ខ"}
    assert translate._parse("not json") == {}
    assert translate._plausible("Gold falls", "មាសធ្លាក់ថ្លៃ") is True
    assert translate._plausible("GDP YoY", "ព្យួរ" * 12) is False
    assert translate._plausible("x", "") is False
    assert SimpleNamespace(x=1).x == 1
