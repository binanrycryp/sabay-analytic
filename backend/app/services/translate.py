"""English -> Khmer translation for headlines and calendar events.

The desk used to show Khmer only when a feed supplied it, which never happens for
these sources. Translation is now a real step with a real model, and it keeps the
rules that keep a desk honest:

* the original is never replaced — a translation is stored beside it and the UI
  shows both, so a mistranslated headline cannot become the only version of record;
* a failure is reported (``failed`` / ``reason``), never filled with a guess;
* tickers, numbers, percentages and publisher names are left alone: a translator
  that "helpfully" converts 3.4% into a sentence is worse than no translation.

Results are cached by text+language, because the same headline is rendered on
every poll and the free tiers do not have the quota to translate it repeatedly.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from typing import Any

from app.engines.llm.providers import router_from_env
from app.engines.llm.router import ModelRequest, ModelUnavailableError

LANGUAGES = {"km": "Khmer", "en": "English"}

SYSTEM = """You translate financial news headlines and economic-calendar labels into Khmer.

Rules:
- Keep every ticker, symbol, number, percentage, date and publisher name exactly as written.
- Translate the meaning, not the words. A headline must read like a Khmer headline, not a word-for-word copy.
- No commentary, no explanation, no added facts. Never invent a number that is not in the source.
- If an item is already Khmer, return it unchanged.
- Return only the JSON object asked for."""

PROMPT = """Translate each item into {language}.
Return exactly one JSON object:
{{"items": [{{"i": 0, "text": "..."}}]}}

The "i" values must match the input indexes. Translate all {count} items.

Items:
{items}"""

#: text digest -> (stamp, translated text). Bounded because headlines churn slowly.
_CACHE: dict[str, tuple[float, str]] = {}
CACHE_TTL_SECONDS = 3600.0
MAX_CACHE = 600
#: One translation call is cheap; twelve at a time is enough for a screenful.
MAX_BATCH = 24

_router: Any = None


def _get_router() -> Any:
    global _router
    if _router is None:
        _router = router_from_env(timeout=90.0)
    return _router


def _digest(target: str, text: str) -> str:
    return hashlib.sha1(f"{target}:{text}".encode()).hexdigest()


def clear_cache() -> None:
    """Drop every stored translation. Used when the guard rules change."""
    _CACHE.clear()


def _cached(target: str, text: str) -> str | None:
    hit = _CACHE.get(_digest(target, text))
    if hit is None:
        return None
    stamp, value = hit
    if time.time() - stamp > CACHE_TTL_SECONDS:
        _CACHE.pop(_digest(target, text), None)
        return None
    return value


def _store(target: str, text: str, value: str) -> None:
    if len(_CACHE) > MAX_CACHE:
        oldest = sorted(_CACHE.items(), key=lambda item: item[1][0])[: MAX_CACHE // 4]
        for key, _ in oldest:
            _CACHE.pop(key, None)
    _CACHE[_digest(target, text)] = (time.time(), value)


#: A reply longer than this multiple of its source is not a translation, it is a
#: model loop. Measured: short calendar labels ("GDP YoY") came back as a syllable
#: repeated a dozen times, which reads as broken text on the page.
MAX_GROWTH = 4.0
MAX_CHARS = 400


def _looped(text: str) -> bool:
    """True when the same short chunk repeats back-to-back — the loop signature."""
    compact = text.replace(" ", "")
    if len(compact) < 12:
        return False
    for size in range(2, 9):
        for start in range(0, min(len(compact) - size * 4, 12)):
            chunk = compact[start : start + size]
            repeats = 0
            cursor = start
            while compact.startswith(chunk, cursor):
                repeats += 1
                cursor += size
            if repeats >= 4 and cursor - start >= len(compact) * 0.6:
                return True
    return False


def _plausible(source: str, translated: str) -> bool:
    """A translation that is a loop, or wildly longer than its source, is refused."""
    if not translated:
        return False
    if len(translated) > MAX_CHARS:
        return False
    if len(translated) > max(24, len(source) * MAX_GROWTH):
        return False
    return not _looped(translated)


def _parse(raw: str) -> dict[int, str]:
    """Pull the indexed translations out of a model reply, tolerantly."""
    text = (raw or "").strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return {}
    try:
        payload = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return {}
    items = payload.get("items")
    if not isinstance(items, list):
        return {}
    out: dict[int, str] = {}
    for position, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        raw_index = item.get("i", position)
        try:
            index = int(raw_index)
        except (TypeError, ValueError):
            index = position
        value = item.get("text") or item.get("translation") or ""
        if isinstance(value, str) and value.strip():
            out[index] = value.strip()
    return out


async def translate(texts: list[str], *, target: str = "km") -> dict[str, Any]:
    """Translate up to ``MAX_BATCH`` strings, returning one result per input."""
    if target not in LANGUAGES:
        return {"items": [], "provider": None, "failed": len(texts), "reason": f"unsupported language {target!r}"}

    cleaned = [text.strip() if isinstance(text, str) else "" for text in texts[:MAX_BATCH]]
    results: list[str | None] = [None] * len(cleaned)
    pending: list[tuple[int, str]] = []
    for index, text in enumerate(cleaned):
        if not text:
            continue
        hit = _cached(target, text)
        if hit is not None:
            results[index] = hit
        else:
            pending.append((index, text))

    if not pending:
        return {"items": results, "provider": "cache", "failed": 0, "reason": None, "cached": True}

    router = _get_router()
    if router is None:
        return {
            "items": results,
            "provider": None,
            "failed": len(pending),
            "reason": "no translation model is configured",
        }

    listing = "\n".join(f"{position}. {text}" for position, (_, text) in enumerate(pending))
    request = ModelRequest(
        role="translator",
        system=SYSTEM,
        prompt=PROMPT.format(language=LANGUAGES[target], count=len(pending), items=listing),
        temperature=0.0,
        max_tokens=2200,
        json_mode=True,
    )
    provider: str | None = None
    model: str | None = None
    reason: str | None = None
    try:
        response = await asyncio.wait_for(router.complete(request), timeout=80)
        provider, model = response.provider, response.model
        parsed = _parse(response.text or "")
        for position, (original_index, text) in enumerate(pending):
            value = parsed.get(position)
            if value and _plausible(text, value):
                results[original_index] = value
                _store(target, text, value)
    except (TimeoutError, ModelUnavailableError) as exc:
        reason = f"{type(exc).__name__}: {exc}"[:160]
    except Exception as exc:  # a translation fault is reported, not hidden
        reason = f"{type(exc).__name__}: {exc}"[:160]

    failed = sum(1 for value in results if value is None)
    if failed and reason is None:
        reason = "the model did not return a translation for every item"
    return {
        "items": results,
        "provider": provider,
        "model": model,
        "failed": failed,
        "reason": reason,
        "cached": False,
    }
