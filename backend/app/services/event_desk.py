"""High-impact release desk: the calendar events that actually move the tape.

`services.calendar` returns everything the provider publishes — 200+ rows a week,
most of them bond auctions, USDA inspections and FX reserve updates, all tagged
"High" by the provider. A trading desk cannot read that, so this module keeps only
the releases a desk trades:

    CPI · PPI · PCE · NFP · FOMC · GDP · Retail Sales · ISM/PMI ·
    Jobless Claims · ADP · JOLTS · Consumer Confidence · Durable Goods ·
    Crude Inventories · rate decisions (ECB / BoE)

and drops the provider's noise (auctions, "allotted at high", "bid-to-cover",
USDA inspections, reserves). Each kept event is mapped to the instruments on this
desk that it actually moves.

As a release approaches, one gated model call reads it: which way each exposed
instrument leans, and why. The model never predicts the printed number and never
sets a price — it says what the reaction leans toward, and the payload says so.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import time
from datetime import UTC, datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from app.engines.llm.providers import router_from_env
from app.engines.llm.router import ModelRequest, ModelUnavailableError
from app.services import calendar, sentiment

#: Cambodia has no DST, so a fixed-zone name is exact rather than approximate.
PHNOM_PENH = ZoneInfo("Asia/Phnom_Penh")

#: Titles a desk trades. Matched case-insensitively against the event title.
CURATED: tuple[tuple[str, str], ...] = (
    (r"core cpi|cpi", "CPI"),
    (r"core ppi|ppi", "PPI"),
    (r"core pce|pce price|personal consumption expenditures", "PCE"),
    (r"nonfarm|non-farm|nfp", "NFP"),
    (r"adp employment", "ADP"),
    (r"unemployment rate", "UNEMP"),
    (r"average hourly earnings", "WAGES"),
    (r"jobless claims|unemployment claims", "CLAIMS"),
    (r"jolts", "JOLTS"),
    (r"fomc|interest rate decision|federal funds rate|fed funds", "FOMC"),
    (r"ecb.*(rate|decision)|interest rate decision", "RATE"),
    (r"gdp", "GDP"),
    (r"retail sales", "RETAIL"),
    (r"ism|pmi", "PMI"),
    (r"consumer confidence|michigan consumer", "SENTIMENT"),
    (r"durable goods", "DURABLE"),
    (r"industrial production", "IP"),
    (r"crude oil inventories|eia crude", "CRUDE"),
    (r"trade balance", "TRADE"),
    (r"building permits|housing starts", "HOUSING"),
)

#: The provider tags these "High" too. None of them is a desk event.
NOISE = (
    "auction",
    "allotted at high",
    "bid-to-cover",
    "total accepted",
    "high yield",
    "average yield",
    "usda",
    "export inspections",
    "foreign exchange reserves",
    "speaks",
    "speech",
    "testimony",
    "press conference",
    "holiday",
)

#: Country → the desk instruments that price its currency or its demand.
COUNTRY_SYMBOLS: dict[str, tuple[str, ...]] = {
    "US": ("XAUUSD", "EURUSD", "GBPUSD", "NAS100", "USO", "BTCUSDT"),
    "EU": ("EURUSD", "XAUUSD"),
    "GB": ("GBPUSD", "EURUSD"),
    "CN": ("USO", "XAUUSD"),
    "DE": ("EURUSD",),
    "CA": ("USO",),
}

#: A single release can be narrower than its country (oil inventories are not a
#: gold event). These override the country map.
TITLE_SYMBOLS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (r"crude oil inventories|eia crude", ("USO",)),
    (r"natural gas", ("USO",)),
    (r"consumer confidence|michigan", ("XAUUSD", "NAS100")),
    (r"building permits|housing starts", ("NAS100", "XAUUSD")),
)

SYMBOL_TONE = "reading"

SCENARIOS = ("hot", "cold", "consensus")

#: How far before a release the desk starts reading it, and how long it keeps the
#: read afterwards. Before the print the read is a scenario; after it, the answer
#: is already in the tape.
WINDOW_BEFORE_MIN = 120
WINDOW_AFTER_MIN = 45

CACHE_TTL = 600.0  # one read per event per 10 minutes
_cache: dict[str, tuple[float, dict[str, Any]]] = {}


class EventItem(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL", "WAIT"]
    confidence: float = Field(ge=0, le=1)
    why: str


class EventRead(BaseModel):
    #: Loosened on purpose. A model that writes "hawkish" or "above forecast"
    #: still gave a usable read; the strict Literal threw the whole answer away and
    #: left the page saying "reading…" forever.
    scenario: str = "consensus"
    summary: str = ""
    items: list[EventItem] = Field(default_factory=list)


SYSTEM = (
    "You are the event desk of SABAY ANALYTICS. You receive ONE scheduled macro "
    "release, its forecast and previous values, and the instruments on this desk that "
    "the release moves. You say which way each instrument leans and why. You never "
    "predict the printed number, never invent a forecast, and never give a price, an "
    "entry, a stop or a target. WAIT is a valid answer. Return STRICT JSON only."
)


def _clock_kh(ts_ms: int) -> str:
    """`7:00 PM` — 12-hour, the way the desk reads a release time in Cambodia.

    The release list is scanned by traders in Phnom Penh, so it prints the clock
    they use: 11:00 PM, 2:00 PM, 8:30 AM. AM/PM is always carried, so 07:00 and
    19:00 can never be confused.
    """
    stamp = datetime.fromtimestamp(ts_ms / 1000, tz=PHNOM_PENH)
    hour = stamp.hour % 12 or 12
    return f"{hour}:{stamp.minute:02d} {'AM' if stamp.hour < 12 else 'PM'}"


def _fmt_kh(ts_ms: int) -> str:
    day = datetime.fromtimestamp(ts_ms / 1000, tz=PHNOM_PENH).strftime("%a %d %b")
    return f"{day} · {_clock_kh(ts_ms)}"


def _day_kh(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000, tz=PHNOM_PENH).strftime("%d %b")


def symbol_label(symbol: str) -> str:
    return symbol


def _symbols_for(country: str, title: str) -> tuple[str, ...]:
    low = title.lower()
    for pattern, symbols in TITLE_SYMBOLS:
        if re.search(pattern, low):
            return symbols
    return COUNTRY_SYMBOLS.get(country.upper(), ())


def _label_for(title: str) -> str | None:
    low = title.lower()
    for pattern, label in CURATED:
        if re.search(pattern, low):
            return label
    return None


def _is_noise(title: str) -> bool:
    low = title.lower()
    return any(fragment in low for fragment in NOISE)


def _state(release_ms: int, actual: str, now_ms: int) -> str:
    if actual:
        return "released"
    if release_ms > now_ms:
        return "scheduled"
    if now_ms - release_ms <= WINDOW_AFTER_MIN * 60_000:
        return "printing"
    return "missed"


def _shape(event: dict[str, Any], now_ms: int) -> dict[str, Any] | None:
    """One provider row → one desk event, or None when it is not a desk event."""
    title = str(event.get("title") or "")
    if not title or _is_noise(title):
        return None
    if str(event.get("impact")) != "High":
        return None
    label = _label_for(title)
    if label is None:
        return None
    country = str(event.get("country") or "").upper()
    symbols = _symbols_for(country, title)
    if not symbols:
        return None
    release = int(event["ts"])
    actual = str(event.get("actual") or "")
    state = _state(release, actual, now_ms)
    minutes = round((release - now_ms) / 60_000)
    forecast = str(event.get("forecast") or "")
    previous = str(event.get("previous") or "")
    return {
        "id": str(event["id"]),
        "title": title,
        "label": label,
        "short": str(event.get("short") or label),
        "country": country,
        "impact": "High",
        "release_at": release,
        "when_kh": _fmt_kh(release),
        "clock_kh": _clock_kh(release),
        "when_utc": datetime.fromtimestamp(release / 1000, tz=UTC).strftime("%H:%M UTC"),
        "day_kh": _day_kh(release),
        "minutes": minutes,
        "state": state,
        "forecast": forecast,
        "previous": previous,
        "actual": actual or "",
        "period": str(event.get("period") or ""),
        "unit": str(event.get("unit") or ""),
        "symbols": list(symbols),
        # True while the desk should be reading this event rather than describing it.
        "in_window": -WINDOW_AFTER_MIN <= minutes <= WINDOW_BEFORE_MIN,
    }


def events(limit: int = 40, include_low_grade: bool = False) -> dict[str, Any]:
    """This window's curated, high-impact releases with a Khmer-time clock."""
    week = calendar.week()
    now_ms = int(time.time() * 1000)
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in week.get("events") or []:
        shaped = _shape(raw, now_ms)
        if shaped is None:
            continue
        key = f"{shaped['title']}|{shaped['release_at']}"
        if key in seen:
            continue
        seen.add(key)
        rows.append(shaped)
    rows.sort(key=lambda row: row["release_at"])
    upcoming = [row for row in rows if row["release_at"] >= now_ms - WINDOW_AFTER_MIN * 60_000]
    past = [row for row in rows if row["release_at"] < now_ms - WINDOW_AFTER_MIN * 60_000]
    selected = upcoming[:limit]
    if include_low_grade:
        selected = selected + list(reversed(past[-8:]))
    return {
        "available": bool(week.get("available")),
        "stale": bool(week.get("stale")),
        "fetched_at": week.get("fetched_at"),
        "error": week.get("error"),
        "source": "TradingView economic calendar",
        "timezone": "Asia/Phnom_Penh (GMT+7)",
        "total_curated": len(rows),
        "events": selected,
        "next": upcoming[0] if upcoming else None,
    }


# --------------------------------------------------------------------- read


#: A read that fell back is remembered for less time than a model read: it is
#: still an answer, but the desk would rather try the model again soon.
FALLBACK_TTL = 90.0


def _scenario(word: str) -> str:
    """Any phrasing the model used, folded onto the three the desk knows."""
    low = (word or "").lower()
    if any(token in low for token in ("hot", "above", "beat", "strong", "hawkish", "higher")):
        return "hot"
    if any(token in low for token in ("cold", "below", "miss", "weak", "dovish", "lower")):
        return "cold"
    return "consensus"


def _remember(key: str, payload: dict[str, Any]) -> None:
    """Cache a read — including a fallback, so it is not restarted on every poll."""
    _cache[key] = (time.time(), payload)


def _parse(text: str) -> dict[str, Any] | None:
    decoder = json.JSONDecoder()
    index = text.find("{")
    while index != -1:
        try:
            payload, _end = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            index = text.find("{", index + 1)
            continue
        if isinstance(payload, dict) and isinstance(payload.get("items"), list):
            return payload
        index = text.find("{", index + 1)
    return None


def _fallback(event: dict[str, Any], reason: str) -> dict[str, Any]:
    """No model: say so, and give the arithmetic lean a desk would use.

    A hot print lifts the currency and caps gold; a cold print does the reverse.
    That is a labelled rule of thumb, not a model read.
    """
    items = []
    for symbol in event["symbols"][:4]:
        if symbol in ("XAUUSD", "BTCUSDT"):
            side, why = "SELL", "a hot print lifts real yields and caps metals"
        elif symbol in ("USO",):
            side, why = "WAIT", "oil responds to the inventory number, not the USD print"
        else:
            side, why = "BUY", "a hot print supports the quoted currency"
        items.append({"symbol": symbol, "side": side, "confidence": 0.45, "why": why})
    return {
        "engine": "rule",
        "provider": None,
        "model": None,
        "scenario": "hot",
        "summary": "Rule of thumb only — no model answered.",
        "items": items,
        "reason": reason,
        "elapsed_ms": 0,
        "cached": False,
    }


async def read(event: dict[str, Any], *, force: bool = False) -> dict[str, Any]:
    """One gated model call: how does this release lean, per exposed instrument?"""
    key = f"{event['id']}:{event.get('actual') or ''}:{event['state']}"
    now = time.time()
    if not force and key in _cache:
        stamped, cached_payload = _cache[key]
        ttl = CACHE_TTL if cached_payload.get("engine") == "llm" else FALLBACK_TTL
        if now - stamped < ttl:
            return {**cached_payload, "cached": True}

    started = time.perf_counter()
    forecast = event.get("forecast") or "not published"
    previous = event.get("previous") or "not published"
    actual = event.get("actual") or "not released yet"
    lines = (
        f"Release: {event['title']} ({event['country']}, {event['label']})\n"
        f"Time: {event['when_kh']} Cambodia (GMT+7) · {event['when_utc']}\n"
        f"Forecast: {forecast} · Previous: {previous} · Actual: {actual}\n"
        f"Desk instruments it moves: {', '.join(event['symbols'])}\n"
    )
    prompt = (
        f"{lines}\n"
        "For each of those instruments answer with:\n"
        '{"scenario": "hot|cold|consensus", "summary": "one sentence", '
        '"items": [{"symbol": "XAUUSD", "side": "BUY|SELL|WAIT", "confidence": 0.0-1.0, '
        '"why": "one sentence naming the mechanism"}]}\n'
        "scenario is which surprise path your lean assumes. Use only the instruments "
        "listed. WAIT is valid. Never give a price or a level."
    )

    router = router_from_env()
    if router is None:
        result = {**_fallback(event, "no LLM provider configured"), "elapsed_ms": 0}
        _remember(key, result)
        return result

    try:
        response = await asyncio.wait_for(
            router.complete(
                ModelRequest(role="event_reader", system=SYSTEM, prompt=prompt, max_tokens=2600, json_mode=True)
            ),
            timeout=40,
        )
    except (TimeoutError, ModelUnavailableError) as exc:
        return {
            **_fallback(event, f"{type(exc).__name__}: {exc}"[:140]),
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
        }

    payload: dict[str, Any] | None = _parse(response.text or "")
    if payload is None:
        return {
            **_fallback(event, "the model did not return JSON"),
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
        }
    try:
        parsed = EventRead.model_validate(payload)
    except Exception as exc:
        return {
            **_fallback(event, f"model JSON failed validation: {exc}"[:140]),
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
        }

    allowed = set(event["symbols"])
    kept = [item for item in parsed.items if item.symbol in allowed]
    if not kept:
        result = {
            **_fallback(event, "the model named no instrument this release moves"),
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
        }
        _remember(key, result)
        return result

    result = {
        "engine": "llm",
        "provider": response.provider,
        "model": response.model,
        "scenario": _scenario(parsed.scenario),
        "summary": parsed.summary[:400],
        "items": [item.model_dump() for item in kept],
        "reason": None,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "cached": False,
    }
    _remember(key, result)
    return result


def clear_cache() -> None:
    _cache.clear()


#: Reads that are already running, so a page refresh does not start a second call
#: for the same release while the first is still thinking.
_inflight: dict[str, asyncio.Task] = {}


def cached(event: dict[str, Any]) -> dict[str, Any] | None:
    """The read we already have for this event, if it is still fresh."""
    key = f"{event['id']}:{event.get('actual') or ''}:{event['state']}"
    hit = _cache.get(key)
    if hit is None:
        return None
    stamped, payload = hit
    ttl = CACHE_TTL if payload.get("engine") == "llm" else FALLBACK_TTL
    if time.time() - stamped >= ttl:
        return None
    return {**payload, "cached": True}


def _start_read(event: dict[str, Any]) -> None:
    """Kick a model read off in the background. Never blocks the request."""
    if event["id"] in _inflight and not _inflight[event["id"]].done():
        return

    async def run() -> None:
        # A failed read stays absent; the page says "not read yet" instead.
        with contextlib.suppress(Exception):
            await read(event)

    try:
        _inflight[event["id"]] = asyncio.create_task(run())
    except RuntimeError:  # no running loop (a unit test calling board() serially)
        _inflight.pop(event["id"], None)


async def board(limit: int = 12, include_past: bool = True, *, wait: bool = False) -> dict[str, Any]:
    """The release list. A model read is attached **only** when it is already cached.

    Desk rule: a model runs when the user asks. Opening the release list is not
    asking, so this function never starts a read. An unread release comes back with
    ``reading: false`` and no read; the page shows a "read it" action which hits
    ``GET /events/{id}/read`` — that click is the only thing that spends a model
    call. `wait=True` exists for tests and one-off probes.
    """
    listing = events(limit=limit, include_low_grade=include_past)
    rows = listing["events"]
    watched = [row for row in rows if row["in_window"]][:2]

    for row in watched:
        hit = cached(row)
        if hit is not None:
            row["read"] = hit
            row["reading"] = False
            continue
        row["read"] = None
        if wait:
            row["reading"] = True
            row["read"] = await read(row)
            row["reading"] = False
        else:
            # Deliberately no background read: see the docstring.
            row["reading"] = False

    for row in rows:
        row.setdefault("read", None)
        row.setdefault("reading", False)

    next_event = listing["next"]
    if next_event and next_event["id"] in {row["id"] for row in rows}:
        focus = next(row for row in rows if row["id"] == next_event["id"])
    else:
        focus = rows[0] if rows else None
    return {
        **listing,
        "focus": focus,
        "window": {"before_minutes": WINDOW_BEFORE_MIN, "after_minutes": WINDOW_AFTER_MIN},
        "computed_at": int(time.time() * 1000),
    }


def regime_note(symbol: str = "XAUUSD") -> dict[str, Any]:
    """A short 'what the tape already does' line, so a read has context."""
    try:
        snap = sentiment.snapshot(symbol)
    except Exception:
        return {"available": False}
    regime = snap.get("regime") or {}
    return {
        "available": True,
        "regime": regime.get("label"),
        "atr_percent": (snap.get("volatility") or {}).get("atr_percent"),
    }
