"""Fundamental and macro research infrastructure.

Provider interfaces and normalised records only. No provider is configured in
this repository, so every call returns an explicit ``unavailable_data`` result
rather than invented numbers, events or headlines.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.engines.errors import UnavailableDataError
from app.engines.schemas import utcnow

Importance = Literal["low", "medium", "high"]
EventKind = Literal[
    "economic_release",
    "central_bank",
    "interest_rate",
    "inflation",
    "gdp",
    "employment",
    "geopolitical",
    "financial_news",
]


class SourceMetadata(BaseModel):
    """Provenance that must travel with every external record."""

    model_config = ConfigDict(extra="forbid")

    provider: str
    url: str | None = None
    retrieved_at: datetime = Field(default_factory=utcnow)
    reliability: float | None = Field(default=None, ge=0, le=1)
    language: str = "en"

    @field_validator("retrieved_at")
    @classmethod
    def _tz(cls, value: datetime) -> datetime:
        return value if value.tzinfo else value.replace(tzinfo=UTC)


class EconomicEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: EventKind
    name: str
    country: str
    currency: str | None = None
    importance: Importance = "medium"
    scheduled_at: datetime
    actual: float | None = None
    forecast: float | None = None
    previous: float | None = None
    unit: str | None = None
    source: SourceMetadata

    @field_validator("scheduled_at")
    @classmethod
    def _tz(cls, value: datetime) -> datetime:
        return value if value.tzinfo else value.replace(tzinfo=UTC)


class NewsItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    summary: str | None = None
    url: str | None = None
    published_at: datetime
    symbols: list[str] = Field(default_factory=list)
    source: SourceMetadata
    translations: dict[str, str] = Field(default_factory=dict)

    @field_validator("published_at")
    @classmethod
    def _tz(cls, value: datetime) -> datetime:
        return value if value.tzinfo else value.replace(tzinfo=UTC)


class MacroObservation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    indicator: str
    country: str
    period: str
    value: float
    unit: str | None = None
    published_at: datetime
    source: SourceMetadata

    @field_validator("published_at")
    @classmethod
    def _tz(cls, value: datetime) -> datetime:
        return value if value.tzinfo else value.replace(tzinfo=UTC)


class ResearchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["success", "unavailable_data"]
    kind: Literal["calendar", "news", "macro"]
    items: list[dict[str, Any]] = Field(default_factory=list)
    providers: list[str] = Field(default_factory=list)
    retrieved_at: datetime = Field(default_factory=utcnow)
    warnings: list[str] = Field(default_factory=list)
    scope: dict[str, Any] = Field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == "success"


@runtime_checkable
class EconomicCalendarProvider(Protocol):
    name: str

    def fetch_events(
        self, *, start: datetime, end: datetime, currencies: list[str] | None = None
    ) -> list[EconomicEvent]: ...


@runtime_checkable
class NewsProvider(Protocol):
    name: str

    def fetch_news(self, *, symbols: list[str], since: datetime, limit: int = 50) -> list[NewsItem]: ...


@runtime_checkable
class MacroProvider(Protocol):
    name: str

    def fetch_series(self, *, indicator: str, country: str) -> list[MacroObservation]: ...


@runtime_checkable
class Translator(Protocol):
    name: str

    def translate(self, texts: list[str], *, target: str = "km") -> list[str]: ...


class ResearchRegistry:
    """Holds configured providers. Empty by default — by design."""

    def __init__(self) -> None:
        self.calendar_providers: list[EconomicCalendarProvider] = []
        self.news_providers: list[NewsProvider] = []
        self.macro_providers: list[MacroProvider] = []
        self.translator: Translator | None = None

    # ---------------------------------------------------------- registration
    def register_calendar(self, provider: EconomicCalendarProvider) -> None:
        self.calendar_providers.append(provider)

    def register_news(self, provider: NewsProvider) -> None:
        self.news_providers.append(provider)

    def register_macro(self, provider: MacroProvider) -> None:
        self.macro_providers.append(provider)

    def register_translator(self, translator: Translator) -> None:
        self.translator = translator

    def status(self) -> dict[str, Any]:
        return {
            "configured": {
                "calendar": [provider.name for provider in self.calendar_providers],
                "news": [provider.name for provider in self.news_providers],
                "macro": [provider.name for provider in self.macro_providers],
                "translator": self.translator.name if self.translator else None,
            },
            "available": bool(self.calendar_providers or self.news_providers or self.macro_providers),
            "note": "No external provider is configured by default; calls return unavailable_data.",
        }

    # -------------------------------------------------------------- queries
    def calendar(
        self,
        *,
        start: datetime,
        end: datetime,
        currencies: list[str] | None = None,
    ) -> ResearchResult:
        if not self.calendar_providers:
            return ResearchResult(
                status="unavailable_data",
                kind="calendar",
                scope={"start": start.isoformat(), "end": end.isoformat(), "currencies": currencies or []},
                warnings=["No economic-calendar provider is configured."],
            )
        items: list[dict[str, Any]] = []
        used: list[str] = []
        warnings: list[str] = []
        for provider in self.calendar_providers:
            try:
                events = provider.fetch_events(start=start, end=end, currencies=currencies)
            except UnavailableDataError as exc:
                warnings.append(f"{provider.name}: {exc.message}")
                continue
            used.append(provider.name)
            items.extend(event.model_dump(mode="json") for event in events)
        items.sort(key=lambda item: item["scheduled_at"])
        return ResearchResult(
            status="success" if items else "unavailable_data",
            kind="calendar",
            items=items,
            providers=used,
            warnings=warnings,
            scope={"start": start.isoformat(), "end": end.isoformat(), "currencies": currencies or []},
        )

    def news(self, *, symbols: list[str], since: datetime, limit: int = 50) -> ResearchResult:
        if not self.news_providers:
            return ResearchResult(
                status="unavailable_data",
                kind="news",
                scope={"symbols": symbols, "since": since.isoformat(), "limit": limit},
                warnings=["No news provider is configured."],
            )
        items: list[dict[str, Any]] = []
        used: list[str] = []
        warnings: list[str] = []
        for provider in self.news_providers:
            try:
                news = provider.fetch_news(symbols=symbols, since=since, limit=limit)
            except UnavailableDataError as exc:
                warnings.append(f"{provider.name}: {exc.message}")
                continue
            used.append(provider.name)
            items.extend(item.model_dump(mode="json") for item in news)
        items.sort(key=lambda item: item["published_at"], reverse=True)
        return ResearchResult(
            status="success" if items else "unavailable_data",
            kind="news",
            items=items[:limit],
            providers=used,
            warnings=warnings,
            scope={"symbols": symbols, "since": since.isoformat(), "limit": limit},
        )

    def macro(self, *, indicator: str, country: str) -> ResearchResult:
        if not self.macro_providers:
            return ResearchResult(
                status="unavailable_data",
                kind="macro",
                scope={"indicator": indicator, "country": country},
                warnings=["No macro-data provider is configured."],
            )
        items: list[dict[str, Any]] = []
        used: list[str] = []
        warnings: list[str] = []
        for provider in self.macro_providers:
            try:
                observations = provider.fetch_series(indicator=indicator, country=country)
            except UnavailableDataError as exc:
                warnings.append(f"{provider.name}: {exc.message}")
                continue
            used.append(provider.name)
            items.extend(item.model_dump(mode="json") for item in observations)
        items.sort(key=lambda item: item["published_at"])
        return ResearchResult(
            status="success" if items else "unavailable_data",
            kind="macro",
            items=items,
            providers=used,
            warnings=warnings,
            scope={"indicator": indicator, "country": country},
        )

    def translate(self, result: ResearchResult, *, target: str = "km") -> ResearchResult:
        """Translate headlines for research agents; never invents content."""
        if self.translator is None or not result.items:
            return result
        if result.kind != "news":
            return result
        texts = [item.get("title") or "" for item in result.items]
        try:
            translations = self.translator.translate(texts, target=target)
        except UnavailableDataError as exc:
            updated = result.model_copy()
            updated.warnings = [*result.warnings, f"translation unavailable: {exc.message}"]
            return updated
        items = []
        for item, translated in zip(result.items, translations, strict=False):
            enriched = dict(item)
            enriched.setdefault("translations", {})
            enriched["translations"][target] = translated
            items.append(enriched)
        return result.model_copy(update={"items": items})


#: Process-wide registry. Empty until a real provider is registered by the host.
research_registry = ResearchRegistry()
