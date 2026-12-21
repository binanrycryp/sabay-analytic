"""Desk sentiment: real Fear & Greed, plus a volatility and regime read.

The Fear & Greed number comes from alternative.me. When it will not answer, the
endpoint says `available: false` — it does not fall back to a made-up index.
Volatility and regime are computed here from the same candles the chart draws:
ATR as a percentage of price, and where price sits against its two EMAs.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.request
from itertools import pairwise
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from app.core.timeutil import now_ms
from app.services import market

FNG_URL = "https://api.alternative.me/fng/?limit=1&format=json"
FNG_TTL = 30 * 60_000
_SNAPSHOT = Path(__file__).resolve().parents[2] / "data" / "fear-greed.json"

_cache: dict[str, Any] = {"at": 0, "value": None}
_memory: dict[str, Any] = {"at": 0, "value": None}
_fng_lock = threading.Lock()
#: Per-symbol snapshot cache: the regime strip is read on page loads and the
#: underlying bars only move once per minute, so a few seconds of shared cache
#: absorb bursts without changing what a user sees.
_SNAPSHOT_TTL_MS = 5_000
_SNAPSHOTS: dict[str, tuple[int, dict[str, Any]]] = {}
_snapshot_lock = threading.Lock()


def _read_snapshot() -> dict[str, Any] | None:
    try:
        return json.loads(_SNAPSHOT.read_text(encoding="utf-8"))
    except Exception:
        return None


def _write_snapshot(payload: dict[str, Any]) -> None:
    try:
        _SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        _SNAPSHOT.write_text(json.dumps(payload), encoding="utf-8")
    except Exception:
        pass


def fear_greed(force: bool = False) -> dict[str, Any]:
    """Crypto Fear & Greed, cached, with a disk snapshot for provider outages."""
    fresh = _cache["value"] and (now_ms() - _cache["at"]) < FNG_TTL
    if fresh and not force:
        return {**_cache["value"], "stale": False}
    # Single flight: when the 30-minute cache expires, one caller refreshes the
    # number while the rest wait for that answer instead of each opening its own
    # 6-second request to alternative.me.
    with _fng_lock:
        fresh = _cache["value"] and (now_ms() - _cache["at"]) < FNG_TTL
        if fresh and not force:
            return {**_cache["value"], "stale": False}
        return _refresh_fear_greed()


def _refresh_fear_greed() -> dict[str, Any]:
    try:
        # N-05: only https provider URLs may be opened.
        if urlparse(FNG_URL).scheme != "https":
            raise ValueError("provider URLs must be https")
        request = urllib.request.Request(
            FNG_URL,
            headers={"User-Agent": "Mozilla/5.0 (compatible; SabayDesk/1.0)", "Accept": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=6) as response:  # nosec B310
            body = json.loads(response.read().decode("utf-8"))
        item = (body.get("data") or [{}])[0]
        payload = {
            "available": True,
            "value": int(item.get("value", 0)),
            "label": str(item.get("value_classification", "")).replace("Fear", "Fear").strip(),
            "at": int(item.get("timestamp", 0)) * 1000 or now_ms(),
        }
        _cache.update(at=now_ms(), value=payload)
        _write_snapshot(payload)
        return {**payload, "stale": False}
    except Exception as error:  # provider refused or timed out
        if _cache["value"]:
            return {**_cache["value"], "stale": True, "error": str(error)}
        snapshot = _read_snapshot()
        if snapshot:
            return {**snapshot, "stale": True, "error": str(error)}
        return {"available": False, "value": None, "label": "", "at": now_ms(), "stale": False, "error": str(error)}


def _volatility(symbol: str) -> dict[str, Any]:
    """ATR(14) as a share of price, and where the last close sits in its range."""
    bars = market.candles(symbol, "15m", 200)
    if len(bars) < 20:
        return {"available": False, "atr_pct": None, "state": ""}

    true_ranges: list[float] = []
    for prev, bar in pairwise(bars):
        true_ranges.append(max(bar["h"] - bar["l"], abs(bar["h"] - prev["c"]), abs(bar["l"] - prev["c"])))
    atr = sum(true_ranges[-14:]) / 14.0
    price = bars[-1]["c"] or 1.0
    atr_pct = (atr / price) * 100.0
    state = "Low" if atr_pct < 0.25 else "Normal" if atr_pct < 0.9 else "High"
    recent = bars[-96:]
    high = max(b["h"] for b in recent)
    low = min(b["l"] for b in recent)
    position = ((price - low) / (high - low) * 100.0) if high > low else 50.0
    return {
        "available": True,
        "atr_pct": round(atr_pct, 3),
        "atr": round(atr, 4),
        "state": state,
        "range_position": round(position, 1),
        "lookback_bars": len(recent),
    }


def _regime(symbol: str) -> dict[str, Any]:
    """Trend from EMA20/EMA50 on 15m and 1h. Risk-on when both lean up."""
    votes = 0
    detail: dict[str, float | None] = {}
    for timeframe in ("15m", "1h"):
        bars = market.candles(symbol, timeframe, 200)
        closes = [b["c"] for b in bars]
        if len(closes) < 60:
            detail[timeframe] = None
            continue

        def ema(values: list[float], span: int) -> float:
            k = 2 / (span + 1)
            out = values[0]
            for value in values[1:]:
                out = value * k + out * (1 - k)
            return out

        fast = ema(closes, 20)
        slow = ema(closes, 50)
        gap = (fast - slow) / slow * 100.0
        detail[timeframe] = round(gap, 3)
        votes += 1 if gap > 0.02 else -1 if gap < -0.02 else 0

    state = "Risk-On" if votes >= 1 else "Risk-Off" if votes <= -1 else "Neutral"
    return {"available": any(v is not None for v in detail.values()), "state": state, "ema_gap_pct": detail}


def snapshot(symbol: str = "XAUUSD") -> dict[str, Any]:
    """Everything the terminal's regime strip needs, in one honest payload."""
    info = market.symbol_info(symbol)
    now = now_ms()
    cached = _SNAPSHOTS.get(info.id)
    if cached is not None and now - cached[0] < _SNAPSHOT_TTL_MS:
        return cached[1]
    rows = market.live_quotes()
    quotes = {row.get("symbol"): row for row in rows} if isinstance(rows, list) else (rows or {})
    data = {
        "fear_greed": fear_greed(),
        "volatility": _volatility(info.id),
        "regime": _regime(info.id),
        "crypto_24h": {
            "BTCUSDT": (quotes.get("BTCUSDT") or {}).get("change_pct"),
            "ETHUSDT": (quotes.get("ETHUSDT") or {}).get("change_pct"),
        },
        "computed_at": now_ms(),
        "elapsed_ms": int(time.time() * 1000) % 1000,
    }
    with _snapshot_lock:
        _SNAPSHOTS[info.id] = (now, data)
    return data
