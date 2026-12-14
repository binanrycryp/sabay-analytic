"""Economic calendar.

Source: TradingView's public economic-calendar JSON (the same feed their widget
uses). It is key-free, needs a browser-style Origin/Referer, and returns
importance as -1 / 0 / 1 (high / medium / low).

The feed rate-limits aggressively, so this module:

  * caches a parsed window and refreshes it on an **adaptive** clock: every 45
    seconds while a release is within ten minutes of now (so the printed number
    appears as it lands), every five minutes otherwise,
  * writes the last good copy to ``data/calendar.json``,
  * serves that snapshot (marked ``stale``) when the provider refuses,
  * and reports ``available: false`` rather than inventing events.

A 15-minute cache used to sit in front of this and made every print look late.
An empty calendar means "unknown", never "no events".
"""

from __future__ import annotations

import contextlib
import json
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from app.core.config import DATA_DIR

URL = "https://economic-calendar.tradingview.com/events"
SNAPSHOT = Path(DATA_DIR) / "calendar.json"
#: How long a fetched window may be reused. The desk tightens this around a print:
#: a stale "forecast" row is harmless, a stale "actual" row is not.
TTL_CALM = 60.0
TTL_HOT = 20.0
#: An event this close to now puts the calendar on the fast clock.
HOT_WINDOW_MS = 15 * 60_000
TTL = TTL_CALM
COUNTRIES = "US,EU,GB,JP,CN,DE,CA,AU,CH,NZ"
IMPORTANCE = {"-1": "High", "0": "Medium", "1": "Low"}
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"

_cache: tuple[float, list[dict[str, Any]]] | None = None
_last_error: str | None = None

#: A background thread keeps the window warm, so a page view never waits on the
#: provider's 3-second round-trip and never reads a 15-minute-old print.
_warmer: threading.Thread | None = None
_stop = threading.Event()
_lock = threading.Lock()


def _short(title: str) -> str:
    """A label short enough to sit on a chart marker."""
    words = [w for w in title.replace("/", " ").replace("-", " ").split() if w]
    if not words:
        return ""
    known = {
        "Non": "NFP",
        "Nonfarm": "NFP",
        "Payrolls": "NFP",
        "Employment": "NFP",
        "Consumer": "CPI",
        "Inflation": "CPI",
        "Producer": "PPI",
        "Interest": "RATE",
        "Rate": "RATE",
        "FOMC": "FOMC",
        "Federal": "FOMC",
        "GDP": "GDP",
        "Retail": "RETAIL",
        "Unemployment": "UNEMP",
        "Crude": "CRUDE",
        "Claims": "CLAIMS",
        "PMI": "PMI",
        "Trade": "TRADE",
    }
    for w in words:
        if w in known:
            return known[w]
    # Otherwise keep whole words: never cut one in half, cap the total length.
    out = words[0]
    for w in words[1:]:
        if len(out) + 1 + len(w) > 12:
            break
        out = f"{out} {w}"
    return out.upper()


def _normalize(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for e in raw:
        try:
            when = datetime.fromisoformat(str(e["date"]).replace("Z", "+00:00"))
        except Exception:
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        impact = IMPORTANCE.get(str(e.get("importance")), "Low")
        title = e.get("title") or e.get("indicator") or ""
        out.append(
            {
                "id": str(e.get("id") or f"{title}-{when.timestamp()}"),
                "title": title,
                "short": _short(title),
                "country": e.get("country") or "",
                "impact": impact,
                "ts": int(when.timestamp() * 1000),
                "date": when.astimezone(UTC).isoformat(),
                "forecast": "" if str(e.get("forecast")) in ("None", "NoneNone") else str(e.get("forecast") or ""),
                "previous": "" if str(e.get("previous")) in ("None", "NoneNone") else str(e.get("previous") or ""),
                "actual": "" if str(e.get("actual")) in ("None", "NoneNone") else str(e.get("actual") or ""),
                "period": e.get("period") or "",
                "unit": e.get("unit") or "",
            }
        )
    out.sort(key=lambda x: x["ts"])
    return out


def _load_snapshot() -> tuple[list[dict[str, Any]], float] | None:
    try:
        payload = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        return payload["events"], float(payload["fetched_at"])
    except Exception:
        return None


def _save_snapshot(events: list[dict[str, Any]], fetched_at: float) -> None:
    try:
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT.write_text(json.dumps({"fetched_at": fetched_at, "events": events}), encoding="utf-8")
    except Exception:
        pass


def _fetch() -> list[dict[str, Any]]:
    today = datetime.now(tz=UTC).date()
    start = (today - timedelta(days=3)).isoformat()
    end = (today + timedelta(days=7)).isoformat()
    headers = {
        "User-Agent": UA,
        "Origin": "https://www.tradingview.com",
        "Referer": "https://www.tradingview.com/",
        "Accept": "application/json",
    }
    with httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0), headers=headers) as client:
        response = client.get(URL, params={"from": start, "to": end, "countries": COUNTRIES})
        response.raise_for_status()
        payload = response.json()
    rows = payload.get("result") if isinstance(payload, dict) else payload
    return _normalize(rows or [])


def _ttl(events: list[dict[str, Any]], now_ms: int) -> float:
    """45 s around a print, 5 min the rest of the day."""
    for event in events:
        if abs(int(event["ts"]) - now_ms) <= HOT_WINDOW_MS:
            return TTL_HOT
    return TTL_CALM


def week(force: bool = False) -> dict[str, Any]:
    """This window's releases, with an honest freshness report."""
    global _cache, _last_error
    now = time.time()
    now_ms = int(now * 1000)
    ttl = _ttl(_cache[1], now_ms) if _cache else TTL_CALM
    if not force and _cache and now - _cache[0] < ttl:
        return {"available": True, "stale": False, "fetched_at": int(_cache[0] * 1000), "events": _cache[1]}
    try:
        events = _fetch()
        if not events:
            raise ValueError("empty calendar")
        _cache = (now, events)
        _save_snapshot(events, now)
        _last_error = None
        return {
            "available": True,
            "stale": False,
            "fetched_at": int(now * 1000),
            "events": events,
            "refreshes_every_seconds": int(_ttl(events, now_ms)),
        }
    except Exception as exc:
        _last_error = f"{type(exc).__name__}: {exc}"[:200]
        snap = _load_snapshot()
        if snap:
            events, fetched = snap
            _cache = (fetched, events)
            return {
                "available": True,
                "stale": True,
                "fetched_at": int(fetched * 1000),
                "events": events,
                "error": _last_error,
            }
        return {"available": False, "stale": True, "fetched_at": None, "events": [], "error": _last_error}


def upcoming(limit: int = 6, min_impact: str = "High") -> list[dict[str, Any]]:
    """The next releases at or above `min_impact`, soonest first."""
    data = week()
    now_ms = int(time.time() * 1000)
    order = {"high": 3, "medium": 2, "low": 1}
    floor = order.get(min_impact.lower(), 3)
    return [
        e for e in data["events"] if e["ts"] >= now_ms - 15 * 60 * 1000 and order.get(e["impact"].lower(), 1) >= floor
    ][:limit]


def _warmer_loop() -> None:
    """Refresh on the fastest clock the window allows.

    A page view then reads memory. Without this the first request after a gap
    pays ~3 s on TradingView, which is exactly the "news is delayed" feeling.
    """
    while not _stop.is_set():
        # A failed refresh leaves the previous week in place; the page says stale.
        with contextlib.suppress(Exception):
            week(force=False)
        with _lock:
            cached = _cache
        wait = TTL_HOT if cached and _ttl(cached[1], int(time.time() * 1000)) <= TTL_HOT else TTL_CALM / 3
        _stop.wait(max(20.0, wait))


def start() -> bool:
    """Start the warmer once per process. Returns False if it is already running."""
    global _warmer
    with _lock:
        if _warmer is not None and _warmer.is_alive():
            return False
        _stop.clear()
        _warmer = threading.Thread(target=_warmer_loop, name="calendar-warmer", daemon=True)
        _warmer.start()
        return True


def stop() -> None:
    _stop.set()
