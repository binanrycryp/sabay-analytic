"""Bridge the desk's real RSS news into the engine library's research registry.

The engine layer defines a ``NewsProvider`` protocol and ships with none
registered, so ``/engines/research/news`` correctly reports `unavailable_data`.
This module registers the same public feeds the news page uses, with the
publisher, link, language and retrieval time attached to every item — the
provenance the engine contract requires.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.engines.fundamentals import NewsItem, SourceMetadata, research_registry
from app.services import news as news_service

#: Keywords that tie a headline to a desk symbol, mirroring the AI desk reader.
SYMBOL_TERMS: dict[str, tuple[str, ...]] = {
    "XAUUSD": ("gold", "xau", "bullion", "metal"),
    "BTCUSDT": ("bitcoin", "btc", "crypto"),
    "ETHUSDT": ("ethereum", "ether", "eth "),
    "EURUSD": ("euro", "eur", "ecb"),
    "GBPUSD": ("sterling", "pound", "gbp", "boe"),
    "NAS100": ("nasdaq", "ndx", "tech stocks"),
    "USO": ("oil", "crude", "opec", "wti"),
}


class DeskRssNewsProvider:
    """Every registered public feed, filtered by symbol when symbols are given."""

    name = "desk-rss"

    def fetch_news(self, *, symbols: list[str], since: datetime, limit: int = 50) -> list[NewsItem]:
        feed = news_service.snapshot(limit=120)
        cutoff = int(since.timestamp() * 1000)
        wanted = [f"#{sym.lstrip('#').upper()}" for sym in symbols] if symbols else []
        out: list[NewsItem] = []
        for row in feed.get("items") or []:
            published = int(row.get("published_at") or 0)
            if published < cutoff:
                continue
            text = f"{row.get('headline_en') or ''} {row.get('summary') or ''}".lower()
            tags: list[str] = []
            for symbol, terms in SYMBOL_TERMS.items():
                if any(term in text for term in terms):
                    tags.append(f"#{symbol}")
            if wanted and not any(tag in tags for tag in wanted):
                continue
            out.append(
                NewsItem(
                    id=str(row["id"]),
                    title=str(row["headline_en"]),
                    summary=row.get("summary") or None,
                    url=row.get("url") or None,
                    published_at=datetime.fromtimestamp(published / 1000, tz=UTC),
                    symbols=tags,
                    source=SourceMetadata(
                        provider=str(row.get("source") or "unknown"),
                        url=row.get("url") or None,
                        language="en",
                    ),
                )
            )
            if len(out) >= limit:
                break
        return out


_provider = DeskRssNewsProvider()


def register() -> bool:
    """Idempotent registration with the process-wide research registry."""
    if any(getattr(entry, "name", None) == _provider.name for entry in research_registry.news_providers):
        return False
    research_registry.register_news(_provider)
    return True
