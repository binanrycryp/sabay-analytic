"""Unified data-quality contract and decision helpers for every publisher.

Why this module exists
----------------------
Data quality was computed in three different places with three different answers
(`snapshot.data_quality`, `engine_checks.freshness`, `feed._candle_status`) and
none of the publishers consulted it. This module is the one place that answers
"may this market be traded right now?" — used before a Signal is published by
the Terminal card engine, the background broadcaster and the Chart Analyzer.

Rules
-----
* Closed bars only, sorted, unique, OHLC-consistent.
* Fresh: the newest closed bar must be within 1.5 bars of the clock while the
  market is open; a closed market (weekend for non-24/7 instruments) is reported
  as ``market_closed`` and blocks order publication, not analysis.
* The live quote must be present and not OFFLINE/UNAVAILABLE/STALE when a
  publisher asks (``require_quote``). Test environments keep the old tape quote
  behaviour unless the caller asks for the strict check explicitly.
* Spread is measured from the provider quote when bid/ask are present; a missing
  spread is a warning, never silently assumed tight.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from app.core.config import settings as cfg
from app.services import feed, market, structural

#: Higher-timeframe bars requested from the market module for gate confirmation.
HTF_SERIES_BARS = 140

#: Minimum closed base bars for a plan to be priced at all.
MIN_QUALITY_BARS = 20

#: Hard-blocking quote states for a market order.
BLOCKING_QUOTE_STATES = {"OFFLINE", "UNAVAILABLE", "STALE", "CLOSED"}


def higher_timeframe(timeframe: str) -> str | None:
    """The standard next-timeframe used for confirmation (None at the top)."""
    return structural.htf_timeframe(timeframe)


def fetch_htf_bars(
    symbol: str,
    timeframe: str,
    *,
    count: int = HTF_SERIES_BARS,
    end_ts: int | None = None,
    allow_tape: bool | None = None,
) -> list[dict[str, Any]]:
    """Closed higher-timeframe bars for the gate, or [] when unavailable.

    Never falls back to folding the base series: an unavailable HTF series means
    the gate cannot confirm and the setup is not gated.
    """
    higher = higher_timeframe(timeframe)
    if higher is None:
        return []
    try:
        bars = market.candles(symbol, higher, count, end_ts=end_ts, allow_tape=allow_tape)
    except Exception:
        return []
    return list(bars or [])


def market_session(symbol: str, now_ms: int | None = None) -> dict[str, Any]:
    """Open/closed state of an instrument's venue.

    Crypto is 24/7. Everything else uses the desk's UTC week approximation:
    spot FX / metals / index / oil are closed from Friday 22:00 UTC to Sunday
    22:00 UTC. Exchange holidays are not modelled here — callers should also
    treat a STALE quote as closed.
    """
    info = market.symbol_info(symbol)
    now = market.now_ms() if now_ms is None else now_ms
    from app.services import market_hours

    if getattr(info, "session", "") == "24/7":
        return {
            "session": "24/7",
            "open": True,
            "weekday": datetime.fromtimestamp(now / 1000, tz=UTC).weekday(),
            "hour_utc": datetime.fromtimestamp(now / 1000, tz=UTC).hour,
            "holiday": None,
            "market": "crypto",
            "note": "crypto trades continuously",
        }
    return market_hours.state(info.id, now, getattr(info, "session", ""))


def _bar_problems(bars: Sequence[dict[str, Any]], timeframe: str, now_ms: int) -> dict[str, Any]:
    step = market.TIMEFRAME_MINUTES.get(timeframe, 15) * 60_000
    invalid = 0
    duplicates = 0
    out_of_order = 0
    future = 0
    seen: set[int] = set()
    prev_t: int | None = None
    for bar in bars:
        try:
            t = int(bar["t"])
            o, h, low, c = float(bar["o"]), float(bar["h"]), float(bar["l"]), float(bar["c"])
        except (KeyError, TypeError, ValueError):
            invalid += 1
            continue
        if not all(math.isfinite(x) for x in (o, h, low, c)) or low <= 0 or h < max(o, c) or low > min(o, c):
            invalid += 1
            continue
        if t in seen:
            duplicates += 1
        seen.add(t)
        if prev_t is not None and t < prev_t:
            out_of_order += 1
        prev_t = t
        if t + step > now_ms + step:  # a bar that has not even started is future data
            future += 1
    gaps = 0
    ordered = sorted(seen)
    for index in range(1, len(ordered)):
        delta = ordered[index] - ordered[index - 1]
        if delta > step * 1.5:
            gaps += max(1, round(delta / step) - 1)
    return {
        "invalid": invalid,
        "duplicates": duplicates,
        "out_of_order": out_of_order,
        "future": future,
        "gaps": gaps,
    }


def assess(
    symbol: str,
    timeframe: str,
    *,
    bars: Sequence[dict[str, Any]] | None = None,
    now_ms: int | None = None,
    require_quote: bool | None = None,
) -> dict[str, Any]:
    """The one market-data quality verdict. Never mutates or fabricates data."""
    info = market.symbol_info(symbol)
    tf = timeframe if timeframe in market.TIMEFRAMES else "15m"
    now = market.now_ms() if now_ms is None else int(now_ms)
    step = market.TIMEFRAME_MINUTES.get(tf, 15) * 60_000
    if bars is None:
        bars = market.candles(info.id, tf, 260)
    bars = list(bars or [])
    session = market_session(info.id, now)
    strict_quote = (str(cfg.env) != "test") if require_quote is None else bool(require_quote)

    reasons: list[str] = []
    warnings: list[str] = []
    problems = _bar_problems(bars, tf, now)

    if not bars:
        reasons.append("no closed bars were returned for this instrument")
        age_bars = None
        last_t = None
    else:
        last = bars[-1]
        last_t = int(last["t"])
        age_bars = round(max(0.0, (now - (last_t + step)) / step), 2)
    if len(bars) < MIN_QUALITY_BARS:
        reasons.append(f"only {len(bars)} closed bars available (needs {MIN_QUALITY_BARS})")
    if problems["invalid"] or problems["future"] > 0:
        reasons.append(
            f"invalid OHLCV in series (invalid={problems['invalid']}, future={problems['future']})"
        )
    if problems["duplicates"] or problems["out_of_order"]:
        warnings.append(
            f"series had duplicates={problems['duplicates']} out_of_order={problems['out_of_order']}"
        )
    if bars:
        total = len(bars)
        if problems["gaps"] and problems["gaps"] > max(2, total * 0.25):
            warnings.append(f"{problems['gaps']} missing bars in the window (provider sessions/gaps)")
        if age_bars is not None and age_bars > 1.5 and not session["open"]:
            warnings.append(f"market closed; newest bar is {age_bars} bars old")
        elif age_bars is not None and age_bars > 1.5:
            reasons.append(f"newest {tf} bar is {age_bars} bars old while the market is open")
        if session["open"] is False:
            # A closed venue cannot be traded; analysis may still describe it.
            reasons.append(f"market closed ({session.get('note') or 'weekend'})")

    quote: dict[str, Any] | None = None
    quote_status = None
    spread = None
    try:
        quote = feed.quote(info.id)
    except Exception:
        quote = None
    if quote:
        quote_status = quote.get("data_status")
        bid, ask = quote.get("bid"), quote.get("ask")
        if bid is not None and ask is not None and float(ask) > float(bid):
            spread = float(ask) - float(bid)
        if quote_status in BLOCKING_QUOTE_STATES:
            if strict_quote:
                reasons.append(f"quote is {quote_status}")
            else:
                # Explicit non-strict callers (tests/tape replays) keep the bar
                # quality verdict; the quote state is recorded as a warning only.
                warnings.append(f"quote is {quote_status} (non-strict read)")
    elif strict_quote:
        reasons.append("no live quote available from the feed")
    else:
        warnings.append("no live quote available (test fallback)")

    if spread is None:
        warnings.append("spread unavailable from provider; risk sizing cannot price it")
    elif bars:
        atr_proxy = abs(float(bars[-1]["h"]) - float(bars[-1]["l"])) or 1e-9
        if spread > atr_proxy * 2:
            warnings.append(f"spread {spread:.6g} is wide versus the last bar range")

    usable = not reasons
    return {
        "usable": usable,
        "reasons": reasons,
        "warnings": warnings,
        "symbol": info.id,
        "timeframe": tf,
        "checked_at": now,
        "bars": len(bars),
        "last_bar_ts": last_t,
        "last_bar_age_bars": age_bars,
        "problems": problems,
        "provider": (quote or {}).get("provider"),
        "quote_status": quote_status,
        "spread": spread,
        "session": session,
        "closed_bars_only": True,
        "strict_quote": strict_quote,
    }


def publication_gate(
    symbol: str,
    timeframe: str,
    *,
    bars: Sequence[dict[str, Any]] | None = None,
    now_ms: int | None = None,
    require_quote: bool | None = None,
) -> dict[str, Any]:
    """Hard precondition before a Signal/order may be published."""
    verdict = assess(
        symbol, timeframe, bars=bars, now_ms=now_ms, require_quote=require_quote
    )
    verdict["allowed"] = bool(verdict["usable"])
    if not verdict["allowed"]:
        verdict["block_reason"] = "; ".join(verdict["reasons"])[:240]
    else:
        verdict["block_reason"] = None
    return verdict
