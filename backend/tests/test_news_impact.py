"""Headline → instrument tagging, and the gated stance over those headlines.

Every feed and every model here is a fake. Nothing touches the network.
"""

from __future__ import annotations

import asyncio

from app.services import desk_llm


def feed(*items: dict) -> dict:
    return {"available": True, "items": list(items), "feeds_failed": [], "stale": False}


def wire_feed(monkeypatch, items: list[dict]) -> None:
    monkeypatch.setattr(desk_llm.news, "snapshot", lambda limit=60: feed(*items))
    monkeypatch.setattr(desk_llm.market, "now_ms", lambda: 1_700_000_000_000)


class FakeResponse:
    def __init__(self, text: str) -> None:
        self.text = text
        self.provider = "fake"
        self.model = "fake-1"


class FakeRouter:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls: list[object] = []

    async def complete(self, request):
        self.calls.append(request)
        return FakeResponse(self.text)


# --------------------------------------------------------------- tagging


def test_a_headline_is_tagged_only_with_instruments_it_names(monkeypatch) -> None:
    wire_feed(
        monkeypatch,
        [
            {
                "headline_en": "Gold slides as the Fed signals another hike",
                "source": "Reuters",
                "published_at": 1_700_000_000_000 - 5 * 60_000,
            }
        ],
    )
    result = desk_llm.news_impact(10)
    assert result["available"] is True
    row = result["items"][0]
    assert "XAUUSD" in row["symbols"]
    assert "BTCUSDT" not in row["symbols"], "gold news must not be attached to bitcoin"
    assert row["tone"] == "down"
    assert row["age_minutes"] == 5


def test_an_untagged_headline_is_dropped_not_guessed(monkeypatch) -> None:
    wire_feed(
        monkeypatch,
        [
            {
                "headline_en": "Local council approves a new library roof",
                "source": "Herald",
                "published_at": 1_700_000_000_000,
            }
        ],
    )
    result = desk_llm.news_impact(10)
    assert result["items"] == []
    assert result["available"] is False


def test_two_day_old_news_is_not_todays_news(monkeypatch) -> None:
    wire_feed(
        monkeypatch,
        [
            {
                "headline_en": "Bitcoin rallies past 50k",
                "source": "CoinDesk",
                # 49 hours back: past the 48-hour window this view keeps.
                "published_at": 1_700_000_000_000 - 49 * 60 * 60_000,
            }
        ],
    )
    assert desk_llm.news_impact(10)["items"] == []


def test_the_publisher_suffix_is_stripped_once(monkeypatch) -> None:
    wire_feed(
        monkeypatch,
        [
            {
                "headline_en": "Euro slips on ECB comments - Reuters",
                "source": "Reuters",
                "published_at": 1_700_000_000_000,
            }
        ],
    )
    title = desk_llm.news_impact(10)["items"][0]["title"]
    assert title == "Euro slips on ECB comments"


# --------------------------------------------------------------- stance


def test_the_keyword_fallback_is_labelled_and_never_claims_to_be_a_model(monkeypatch) -> None:
    items = [
        {"id": "1", "title": "Gold falls 3% as the Fed hikes", "source": "Reuters", "symbols": ["XAUUSD"], "tone": "down", "age_minutes": 3},
        {"id": "2", "title": "Gold drops again after hawkish Fed", "source": "FT", "symbols": ["XAUUSD"], "tone": "down", "age_minutes": 9},
    ]
    monkeypatch.setattr(desk_llm, "_router", lambda: None)
    result = asyncio.run(desk_llm.news_read(items))
    assert result["engine"] == "keyword"
    assert result["provider"] is None
    row = result["items"][0]
    assert row["symbol"] == "XAUUSD"
    assert row["side"] == "SELL"


def test_a_model_stance_is_validated_against_the_instruments_asked_about(monkeypatch) -> None:
    items = [
        {"id": "1", "title": "Gold slides", "source": "Reuters", "symbols": ["XAUUSD"], "tone": "down", "age_minutes": 3},
        {"id": "2", "title": "Bitcoin stalls", "source": "CoinDesk", "symbols": ["BTCUSDT"], "tone": "neutral", "age_minutes": 4},
    ]
    router = FakeRouter(
        '{"items": [{"symbol": "XAUUSD", "side": "SELL", "confidence": 0.8, "why": "Fed hike"},'
        ' {"symbol": "NAS100", "side": "BUY", "confidence": 0.9, "why": "invented"}], "summary": "bearish"}'
    )
    monkeypatch.setattr(desk_llm, "_router", lambda: router)
    result = asyncio.run(desk_llm.news_read(items, focus=["XAUUSD", "BTCUSDT"]))
    assert result["engine"] == "llm"
    assert [row["symbol"] for row in result["items"]] == ["XAUUSD"]
    assert result["items"][0]["side"] == "SELL"
    assert result["summary"] == "bearish"


def test_a_bare_array_answer_is_still_read(monkeypatch) -> None:
    """Measured: one provider answers this prompt with a top-level array."""
    items = [{"id": "1", "title": "Gold slides", "source": "Reuters", "symbols": ["XAUUSD"], "tone": "down", "age_minutes": 3}]
    router = FakeRouter('[{"symbol": "XAUUSD", "side": "BUY", "confidence": 0.4, "why": "dip"}]')
    monkeypatch.setattr(desk_llm, "_router", lambda: router)
    result = asyncio.run(desk_llm.news_read(items))
    assert result["engine"] == "llm"
    assert result["items"][0]["side"] == "BUY"


def test_truncated_json_falls_back_without_pretending(monkeypatch) -> None:
    items = [{"id": "1", "title": "Gold slides", "source": "Reuters", "symbols": ["XAUUSD"], "tone": "down", "age_minutes": 3}]
    router = FakeRouter('{   "items": [     {       "symbol":')
    monkeypatch.setattr(desk_llm, "_router", lambda: router)
    result = asyncio.run(desk_llm.news_read(items))
    assert result["engine"] == "keyword"
    assert "did not return JSON" in (result["reason"] or "")


def test_no_headline_means_no_call(monkeypatch) -> None:
    router = FakeRouter("{}")
    monkeypatch.setattr(desk_llm, "_router", lambda: router)
    result = asyncio.run(desk_llm.news_read([]))
    assert result["available"] is False
    assert router.calls == []
