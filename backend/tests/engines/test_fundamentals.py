"""Research providers: unavailable by default, normalised when configured."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.engines.fundamentals import (
    EconomicEvent,
    NewsItem,
    ResearchRegistry,
    SourceMetadata,
    UnavailableDataError,
)

UTC = UTC
START = datetime(2026, 1, 5, tzinfo=UTC)


class FakeCalendar:
    name = "fake-calendar"

    def __init__(self, events: list[EconomicEvent]) -> None:
        self.events = events

    def fetch_events(self, *, start, end, currencies=None):
        if not self.events:
            raise UnavailableDataError("calendar is down")
        return self.events


class FakeNews:
    name = "fake-news"

    def fetch_news(self, *, symbols, since, limit=50):
        return [
            NewsItem(
                id="n1",
                title="Gold holds gains",
                published_at=START,
                symbols=symbols,
                source=SourceMetadata(provider="fake-news", url="https://example.test/n1", language="en"),
            )
        ]


class FakeTranslator:
    name = "fake-km"

    def translate(self, texts, *, target="km"):
        return [f"[{target}] {text}" for text in texts]


def test_registry_is_unavailable_without_providers() -> None:
    registry = ResearchRegistry()
    assert registry.status()["available"] is False

    calendar = registry.calendar(start=START, end=START + timedelta(days=1))
    assert calendar.status == "unavailable_data"
    assert calendar.items == []

    news = registry.news(symbols=["XAUUSD"], since=START)
    assert news.status == "unavailable_data"

    macro = registry.macro(indicator="cpi", country="US")
    assert macro.status == "unavailable_data"


def test_configured_calendar_returns_normalised_sorted_events() -> None:
    later = EconomicEvent(
        id="e2",
        kind="economic_release",
        name="CPI",
        country="US",
        currency="USD",
        importance="high",
        scheduled_at=START + timedelta(hours=4),
        source=SourceMetadata(provider="fake-calendar", reliability=0.9),
    )
    earlier = EconomicEvent(
        id="e1",
        kind="central_bank",
        name="FOMC",
        country="US",
        scheduled_at=START + timedelta(hours=1),
        source=SourceMetadata(provider="fake-calendar"),
    )
    registry = ResearchRegistry()
    registry.register_calendar(FakeCalendar([later, earlier]))
    result = registry.calendar(start=START, end=START + timedelta(days=1))
    assert result.status == "success"
    assert [item["id"] for item in result.items] == ["e1", "e2"]
    assert result.providers == ["fake-calendar"]


def test_failing_provider_is_reported_as_a_warning() -> None:
    registry = ResearchRegistry()
    registry.register_calendar(FakeCalendar([]))
    result = registry.calendar(start=START, end=START + timedelta(days=1))
    assert result.status == "unavailable_data"
    assert any("calendar is down" in warning for warning in result.warnings)


def test_translation_is_optional_and_never_invented() -> None:
    registry = ResearchRegistry()
    registry.register_news(FakeNews())
    untranslated = registry.news(symbols=["XAUUSD"], since=START, limit=5)
    assert untranslated.items[0]["translations"] == {}

    registry.register_translator(FakeTranslator())
    translated = registry.translate(registry.news(symbols=["XAUUSD"], since=START, limit=5), target="km")
    assert translated.items[0]["translations"]["km"].startswith("[km]")


def test_source_metadata_defaults_to_utc() -> None:
    source = SourceMetadata(provider="x", retrieved_at=datetime(2026, 1, 1))
    assert source.retrieved_at.tzinfo is not None
