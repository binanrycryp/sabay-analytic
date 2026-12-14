"""SABAY reasoning engine.

Turns the live bars the desk already fetches into one auditable read:

  decision · main reasons · technical evidence · ICT/SMC evidence ·
  multi-timeframe evidence · conflicting evidence · invalidation

Nothing here is random or stored. Every line is computed from the same candles
the chart draws, across four timeframes, so pressing Analyze twice on the same
closed bar produces the same answer and every claim can be traced to a number.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any

from app.services import engine_checks, market

TF_ORDER = ("5m", "15m", "1h", "4h")


# ----------------------------------------------------------------- primitives


def _ema(values: list[float], span: int) -> float:
    k = 2 / (span + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1 - k)
    return out


def _ema_series(values: list[float], span: int) -> list[float]:
    k = 2 / (span + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def _rsi(closes: list[float], period: int = 14) -> float:
    if len(closes) <= period:
        return 50.0
    gains = losses = 0.0
    for i in range(len(closes) - period, len(closes)):
        delta = closes[i] - closes[i - 1]
        gains += max(delta, 0.0)
        losses += max(-delta, 0.0)
    if losses == 0:
        return 100.0
    rs = (gains / period) / (losses / period)
    return 100 - 100 / (1 + rs)


def _atr(bars: list[dict], period: int = 14) -> float:
    ranges = []
    for prev, bar in pairwise(bars):
        ranges.append(max(bar["h"] - bar["l"], abs(bar["h"] - prev["c"]), abs(bar["l"] - prev["c"])))
    window = ranges[-period:]
    return sum(window) / len(window) if window else 0.0


def _macd(closes: list[float]) -> tuple[float, float]:
    fast = _ema_series(closes, 12)
    slow = _ema_series(closes, 26)
    line = [f - s for f, s in zip(fast, slow, strict=True)]
    signal = _ema_series(line, 9)[-1]
    return line[-1], line[-1] - signal


def _swings(bars: list[dict], span: int = 2) -> tuple[list[float], list[float]]:
    highs: list[float] = []
    lows: list[float] = []
    for i in range(span, len(bars) - span):
        window = bars[i - span : i + span + 1]
        if bars[i]["h"] >= max(b["h"] for b in window):
            highs.append(bars[i]["h"])
        if bars[i]["l"] <= min(b["l"] for b in window):
            lows.append(bars[i]["l"])
    return highs, lows


# --------------------------------------------------------------------- engine


@dataclass
class FrameRead:
    timeframe: str
    bias: str  # BUY | SELL | NEUTRAL
    score: float
    close: float
    ema20: float
    ema50: float
    rsi: float
    note: str


def _frame_read(symbol: str, timeframe: str) -> FrameRead | None:
    bars = market.candles(symbol, timeframe, 220)
    if len(bars) < 60:
        return None
    closes = [b["c"] for b in bars]
    ema20 = _ema(closes[-80:], 20)
    ema50 = _ema(closes[-160:], 50)
    rsi = _rsi(closes)
    close = closes[-1]

    score = 0.0
    score += 1.4 if close > ema20 else -1.4
    score += 1.6 if ema20 > ema50 else -1.6
    score += (rsi - 50) / 22.0
    bias = "BUY" if score > 0.8 else "SELL" if score < -0.8 else "NEUTRAL"
    close_side = "above" if close > ema20 else "below"
    ema_side = "above" if ema20 > ema50 else "below"
    note = f"close {close_side} EMA20, EMA20 {ema_side} EMA50, RSI {rsi:.1f}"
    return FrameRead(
        timeframe, bias, round(score, 2), round(close, 6), round(ema20, 6), round(ema50, 6), round(rsi, 1), note
    )


def _ict(symbol: str, timeframe: str, bars: list[dict]) -> dict[str, Any]:
    highs, lows = _swings(bars)
    last = bars[-1]
    prev_bars = bars[-40:]

    # Break of structure: the last close vs the most recent confirmed swing.
    bos = "none"
    if highs and last["c"] > highs[-1]:
        bos = "bullish BOS"
    elif lows and last["c"] < lows[-1]:
        bos = "bearish BOS"

    # Change of character: the most recent swing failure in the other direction.
    choch = "none"
    if len(highs) >= 2 and len(lows) >= 2:
        if highs[-1] < highs[-2] and lows[-1] > lows[-2]:
            choch = "compression (higher low + lower high)"
        elif highs[-1] > highs[-2] and lows[-1] > lows[-2]:
            choch = "higher highs and higher lows"
        elif highs[-1] < highs[-2] and lows[-1] < lows[-2]:
            choch = "lower highs and lower lows"

    # Fair value gap: a three-candle imbalance that price has not yet filled.
    fvgs = []
    for i in range(2, len(bars)):
        a, c = bars[i - 2], bars[i]
        if c["l"] > a["h"]:
            top, bottom, kind = c["l"], a["h"], "bullish FVG"
        elif c["h"] < a["l"]:
            top, bottom, kind = a["l"], c["h"], "bearish FVG"
        else:
            continue
        filled = (
            any(b["l"] <= bottom for b in bars[i + 1 :])
            if kind == "bullish FVG"
            else any(b["h"] >= top for b in bars[i + 1 :])
        )
        if not filled:
            fvgs.append({"kind": kind, "top": round(top, 6), "bottom": round(bottom, 6), "index": i})
    fvgs = fvgs[-3:]

    # Order block: the last candle against the move that produced the BOS.
    ob = None
    if bos != "none":
        opposite = "SELL" if "bullish" in bos else "BUY"
        for i in range(len(bars) - 2, max(0, len(bars) - 30), -1):
            up = bars[i]["c"] >= bars[i]["o"]
            if (opposite == "SELL" and not up) or (opposite == "BUY" and up):
                ob = {
                    "kind": f"{'bullish' if opposite == 'SELL' else 'bearish'} order block",
                    "top": round(max(bars[i]["o"], bars[i]["c"]), 6),
                    "bottom": round(min(bars[i]["o"], bars[i]["c"]), 6),
                }
                break

    # Liquidity sweep: a wick through a prior extreme that closed back inside.
    sweep = "none"
    if highs and last["h"] > highs[-1] and last["c"] < highs[-1]:
        sweep = "swept highs and closed back below"
    if lows and last["l"] < lows[-1] and last["c"] > lows[-1]:
        sweep = "swept lows and closed back above"

    hi = max(b["h"] for b in prev_bars)
    lo = min(b["l"] for b in prev_bars)
    span = hi - lo or 1.0
    position = (last["c"] - lo) / span
    discount = position < 0.45
    premium = position > 0.55

    return {
        "bos": bos,
        "choch": choch,
        "fvgs": fvgs,
        "order_block": ob,
        "liquidity_sweep": sweep,
        "range_position": round(position, 2),
        "zone": "discount" if discount else "premium" if premium else "equilibrium",
        "swing_high": round(highs[-1], 6) if highs else None,
        "swing_low": round(lows[-1], 6) if lows else None,
    }


def analyze(symbol: str = "XAUUSD", timeframe: str = "15m", risk: str = "Medium") -> dict[str, Any]:
    info = market.symbol_info(symbol)
    tf = timeframe if timeframe in market.TIMEFRAMES else "15m"
    bars = market.candles(symbol, tf, 260)
    if len(bars) < 80:
        return {"available": False, "reason": "Not enough real bars for this instrument."}

    # A read computed on a stale series is the failure a trader cannot see in the
    # numbers, so it is checked before anything else and vetoes the read outright.
    fresh = engine_checks.freshness(bars, tf, symbol=symbol)

    closes = [b["c"] for b in bars]
    close = closes[-1]
    ema20 = _ema(closes[-80:], 20)
    ema50 = _ema(closes[-160:], 50)
    rsi = _rsi(closes)
    macd, hist = _macd(closes[-160:])
    atr = _atr(bars[-40:]) or abs(close) * 0.002
    ict = _ict(symbol, tf, bars)

    htf = engine_checks.higher_timeframe(symbol, tf)

    frames = [f for f in (_frame_read(symbol, t) for t in TF_ORDER) if f]
    bull = sum(1 for f in frames if f.bias == "BUY")
    bear = sum(1 for f in frames if f.bias == "SELL")
    neutral = len(frames) - bull - bear
    mtf_bias = "BUY" if bull > bear else "SELL" if bear > bull else "MIXED"

    # ── votes: every one carries the sentence it will be shown with
    technical: list[dict[str, Any]] = []
    technical.append(
        {
            "label": "Trend (EMA 20/50)",
            "state": "bullish"
            if close > ema20 and ema20 > ema50
            else "bearish"
            if close < ema20 and ema20 < ema50
            else "mixed",
            "value": f"{market.pretty(ema20, info.digits)} / {market.pretty(ema50, info.digits)}",
            "vote": 1.4 if close > ema20 and ema20 > ema50 else -1.4 if close < ema20 and ema20 < ema50 else 0.0,
        }
    )
    technical.append(
        {
            "label": "Momentum (RSI 14)",
            "state": "overbought"
            if rsi > 70
            else "oversold"
            if rsi < 30
            else "bullish"
            if rsi > 52
            else "bearish"
            if rsi < 48
            else "neutral",
            "value": f"{rsi:.1f}",
            "vote": (rsi - 50) / 20.0,
        }
    )
    technical.append(
        {
            "label": "MACD histogram",
            "state": "expanding up" if hist > 0 else "expanding down",
            "value": f"{macd:+.{info.digits}f}",
            "vote": 0.8 if hist > 0 else -0.8,
        }
    )
    technical.append(
        {
            "label": "Volatility (ATR 14)",
            "state": "tradeable" if atr > abs(close) * 0.0003 else "too quiet",
            "value": market.pretty(atr, info.digits),
            "vote": 0.0,
        }
    )

    ict_evidence: list[dict[str, Any]] = [
        {
            "label": "Structure",
            "state": ict["bos"],
            "value": ict["choch"],
            "vote": 1.0 if "bullish" in ict["bos"] else -1.0 if "bearish" in ict["bos"] else 0.0,
        },
        {
            "label": "Liquidity",
            "state": ict["liquidity_sweep"],
            "value": ict["zone"],
            "vote": 0.6 if "above" in ict["liquidity_sweep"] else -0.6 if "below" in ict["liquidity_sweep"] else 0.0,
        },
    ]
    if ict["fvgs"]:
        latest = ict["fvgs"][-1]
        ict_evidence.append(
            {
                "label": "Fair value gap",
                "state": latest["kind"],
                "value": (
                    f"{market.pretty(latest['bottom'], info.digits)} – {market.pretty(latest['top'], info.digits)}"
                ),
                "vote": 0.7 if "bullish" in latest["kind"] else -0.7,
            }
        )
    if ict["order_block"]:
        ob = ict["order_block"]
        ict_evidence.append(
            {
                "label": "Order block",
                "state": ob["kind"],
                "value": f"{market.pretty(ob['bottom'], info.digits)} – {market.pretty(ob['top'], info.digits)}",
                "vote": 0.5 if "bullish" in ob["kind"] else -0.5,
            }
        )

    mtf_evidence: list[dict[str, Any]] = [
        {
            "label": f.timeframe,
            "timeframe": f.timeframe,
            "state": f.bias,
            "value": f"RSI {f.rsi}",
            "vote": f.score / 2.0,
            "note": f.note,
        }
        for f in frames
    ]

    total = sum(float(v["vote"]) for v in technical + ict_evidence + mtf_evidence)
    mtf_aligned = (mtf_bias == "BUY" and bull >= 3) or (mtf_bias == "SELL" and bear >= 3)

    # ── the checklist decides, not the vote sum ──────────────────────────
    # The vote sum proposes a side. The confluence checklist, the timeframe above
    # and the freshness of the bars decide whether that side is allowed to become
    # a read — the discipline the Chart Analyzer already had and this engine did.
    proposed = "BUY" if total > 0 else "SELL"
    confluence_block = engine_checks.confluence(
        direction=proposed,
        close=close,
        ema20=ema20,
        ema50=ema50,
        rsi=rsi,
        hist=hist,
        ict=ict,
        htf=htf,
        atr_pct=atr / close if close else 0.0,
    )
    htf_state = engine_checks.agreement(proposed, htf)

    vetoes: list[str] = []
    if abs(total) < 2.0:
        vetoes.append(
            f"Vote sum {total:+.1f} is below the desk threshold of 2.0 — the lenses are not telling one story."
        )
    if not mtf_aligned:
        vetoes.append(
            f"Multi-timeframe check failed: {bull} buy / {bear} sell / {neutral} neutral, "
            f"so the {proposed.lower()} bias is not confirmed."
        )
    if htf_state == "conflicts":
        vetoes.append(f"The {htf['timeframe']} reads {htf['bias'].lower()} against this {proposed.lower()} read.")
    if not confluence_block["passed"]:
        vetoes.append(
            f"Confluence {confluence_block['met']}/{confluence_block['total']} — the floor is "
            f"{confluence_block['required']}; missing {', '.join(confluence_block['failed'])}."
        )
    if fresh["stale"]:
        vetoes.append(
            f"The last {tf} bar is {fresh['age_bars']} bars old (limit {fresh['limit_minutes']:.0f} min); "
            "a read on a stale series is not a read."
        )

    direction = "NO TRADE" if vetoes else proposed

    conflicts: list[str] = []
    if direction != "NO TRADE":
        if direction == "BUY" and rsi > 68:
            conflicts.append(f"RSI {rsi:.1f} is stretched; a long here buys into momentum that is already spent.")
        if direction == "SELL" and rsi < 32:
            conflicts.append(f"RSI {rsi:.1f} is stretched to the downside; the easy part of the move is behind it.")
        if neutral:
            conflicts.append(
                f"{neutral} of {len(frames)} timeframes are neutral, so the higher-timeframe bias is not confirmed."
            )
        opposite = [f for f in frames if f.bias not in (direction, "NEUTRAL")]
        if opposite:
            conflicts.append(
                "Against: " + ", ".join(f"{f.timeframe} reads {f.bias} (RSI {f.rsi})" for f in opposite) + "."
            )
        if ict["zone"] == "premium" and direction == "BUY":
            conflicts.append("Price sits in premium of the recent range; a long pays retail for wholesale liquidity.")
        if ict["zone"] == "discount" and direction == "SELL":
            conflicts.append("Price sits in discount of the recent range; a short sells wholesale into demand.")
    else:
        conflicts.extend(vetoes)
    if not conflicts:
        conflicts.append("No material conflict flagged by the four lenses on this bar.")

    # ── levels: the zone is the entry, the stop is sized from it ─────────
    stop_mult = {"Low": 1.3, "Medium": 1.5, "High": 1.9}.get(risk, 1.5)
    if direction == "NO TRADE":
        entry = stop = tp1 = tp2 = round(close, info.digits)
        order = {"order_type": "NONE", "entry": entry, "zone": None, "why": "no card, so no order"}
    else:
        order = engine_checks.zone_entry(direction=direction, close=close, atr=atr, ict=ict, digits=info.digits)
        entry = order["entry"]
        risk_distance = atr * stop_mult
        if order["zone"]:
            # The stop sits behind the zone that motivated the entry, not at an ATR
            # multiple that happens to look tidy.
            edge = order["zone"]["bottom"] if direction == "BUY" else order["zone"]["top"]
            risk_distance = max(risk_distance, abs(entry - edge) + atr * 0.25)
        sign = 1 if direction == "BUY" else -1
        stop = round(entry - sign * risk_distance, info.digits)
        tp1 = round(entry + sign * risk_distance * 1.5, info.digits)
        tp2 = round(entry + sign * risk_distance * 2.5, info.digits)

    # ── arithmetic audit: a read cannot talk its way past the numbers ────
    if direction == "NO TRADE":
        # Nothing to audit: a refused read has no levels, and printing a list of
        # failures against levels that were never proposed would be noise.
        audit = {"ok": None, "checks": [], "failed": [], "skipped": "the read was refused, so it has no levels"}
    else:
        audit = engine_checks.audit_levels(
            direction=direction, entry=entry, stop=stop, tp1=tp1, tp2=tp2, price=close, atr=atr
        )
    if direction != "NO TRADE" and not audit["ok"]:
        # Geometry failed its own checks: refuse rather than print a stop on the
        # wrong side or a target that pays less than the floor.
        direction = "NO TRADE"
        conflicts.extend(f"Level check failed: {name}." for name in audit["failed"])
        entry = stop = tp1 = tp2 = round(close, info.digits)
        order = {"order_type": "NONE", "entry": entry, "zone": None, "why": "the levels failed their audit"}

    score = engine_checks.confidence(
        total=total,
        confluence_block=confluence_block,
        htf_state=htf_state,
        conflicts=len(conflicts) if direction != "NO TRADE" else len(conflicts),
    )

    reasons: list[str] = []
    if direction != "NO TRADE":
        reasons.append(
            f"{mtf_bias} bias on {bull if mtf_bias == 'BUY' else bear}/{len(frames)} timeframes, "
            f"led by the {max(frames, key=lambda f: abs(f.score)).timeframe}."
        )
        missing = f", missing {', '.join(confluence_block['failed'])}" if confluence_block["failed"] else ""
        reasons.append(
            f"Confluence {confluence_block['met']}/{confluence_block['total']}{missing}; "
            f"the {htf['timeframe']} {htf_state} it."
        )
        reasons.append(f"Structure: {ict['bos']} with price in {ict['zone']} of the recent range.")
        if order["zone"]:
            reasons.append(f"{order['order_type']} at the {order['zone']['kind']}: {order['why']}.")
        elif ict["fvgs"]:
            reasons.append(
                f"An unfilled {ict['fvgs'][-1]['kind'].lower()} sits at "
                f"{market.pretty(ict['fvgs'][-1]['bottom'], info.digits)}–"
                f"{market.pretty(ict['fvgs'][-1]['top'], info.digits)}."
            )
        reasons.append(
            f"ATR {market.pretty(atr, info.digits)} sizes a {market.pretty(abs(entry - stop), info.digits)} "
            f"stop at {stop_mult}x, so tp1 pays {audit['rr_tp1']}R."
        )
    else:
        reasons.append("A no-trade read is a result: the engine would rather print nothing than a coin flip.")
        reasons.extend(vetoes if vetoes else ["The levels failed their own arithmetic, so there is nothing to publish."])

    invalidation = [
        f"A {tf} close beyond {market.pretty(stop, info.digits)} voids the idea.",
        f"RSI crossing back through 50 against the {direction.lower()} removes the momentum leg.",
        "A high-impact release inside the next 30 minutes pauses entries.",
        "Two timeframes flipping bias retires the read until the next candle close.",
    ]

    return {
        "available": True,
        "symbol": info.id,
        "timeframe": tf,
        "digits": info.digits,
        "as_of": bars[-1]["t"],
        "bars": len(bars),
        "decision": {
            "direction": direction,
            "confidence": score,
            "score": round(total, 2),
            "entry": entry,
            "stop": stop,
            "tp1": tp1,
            "tp2": tp2,
            "rr": round(abs(tp1 - entry) / max(abs(entry - stop), 1e-9), 2),
            "atr": round(atr, info.digits),
            "order_type": order["order_type"],
            "entry_zone": order["zone"],
            "proposed": proposed,
        },
        "main_reasons": reasons,
        "technical": technical,
        "ict": {"summary": ict_evidence, "raw": ict},
        "mtf": mtf_evidence,
        "mtf_bias": mtf_bias,
        "htf": {**htf, "agreement": htf_state},
        "confluence": confluence_block,
        "audit": audit,
        "freshness": fresh,
        "conflicts": conflicts,
        "invalidation": invalidation,
        "sources": {
            "provider": "live feed",
            "timeframes": [f.timeframe for f in frames],
            "engine": "sabay-reasoning/2.0",
        },
        "computed_at": int(datetime.now(tz=UTC).timestamp() * 1000),
    }


def markers_from_calendar(events: Iterable[dict[str, Any]], from_ms: int, to_ms: int) -> list[dict[str, Any]]:
    """Chart markers for calendar events inside the visible window."""
    out = []
    for e in events:
        ts = e.get("ts")
        if not ts or not (from_ms <= ts <= to_ms):
            continue
        impact = (e.get("impact") or "").lower()
        if impact not in ("high", "medium"):
            continue
        out.append(
            {
                "t": ts,
                "text": e.get("short") or (e.get("title") or "")[:12],
                "impact": impact,
                "currency": e.get("country"),
                "title": e.get("title"),
            }
        )
    return out
