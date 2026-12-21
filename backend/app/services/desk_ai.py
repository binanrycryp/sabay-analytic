"""Desk answers: a real LLM turn grounded in the live read.

The prompt carries only numbers the desk computed from the same bars the chart
draws — quotes, the analysis payload, the next calendar releases. When no model
provider is configured or every provider fails, the reply says so and falls back
to a deterministic summary that is labelled `engine: "fallback"`; the terminal
never presents a template as a model answer.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from app.core.timeutil import now_ms
from app.engines.llm.providers import router_from_env
from app.engines.llm.router import ModelRequest, ModelUnavailableError
from app.services import analysis, calendar, market

SYSTEM = """You are SABAY AI, the analyst inside a trading terminal.
Rules:
- Use ONLY the numbers in the CONTEXT block. Never invent a price, level, indicator value or release.
- If the context says "no read", say that plainly and explain what would produce one.
- Answer in at most 90 words, plain prose, no markdown, no bullet lists.
- Never give financial advice; describe the read and its invalidation.
- Quote prices with the symbol's own decimals."""

# tiny in-process limiter: the endpoint is public
_BUCKET: dict[str, list[float]] = {}

# One router for the process, not one per request. A fresh router on every turn threw
# away the cooldown and latency memory, so a dead key was retried on every
# question and the per-provider concurrency cap never applied to real traffic.
_ROUTER: Any = None
_ROUTER_READY = False
_ROUTER_KEY: Any = None

# Measured on this deployment: nvidia's minimax-m3.1-flash answers a prompt by
# narrating how it will answer ("We need answer at most 90 words..."). A desk
# answer has to be the answer, so such a completion is rejected and the router
# fails over. Keep this list tight: it only matches meta narration, never a read.
_PREAMBLE = (
    "we need ",
    "we should ",
    "we must ",
    "the user is asking",
    "the user asks",
    "the user wants",
    "let me ",
    "i need to ",
    "i should ",
    "i will ",
    "step 1",
    "first, i ",
)


def clean_answer(text: str) -> bool:
    """True when the model actually answered instead of describing its plan."""
    body = (text or "").strip().lower()
    if len(body) < 20:
        return False
    return not body.startswith(_PREAMBLE)


def _router() -> Any:
    """The process-wide router, rebuilt only when the factory itself changes.

    Keying on the function identity keeps tests (and a runtime .env swap that
    replaces ``router_from_env``) honest without giving production a new router
    per request.
    """
    global _ROUTER, _ROUTER_READY, _ROUTER_KEY
    if not _ROUTER_READY or _ROUTER_KEY is not router_from_env:
        _ROUTER = router_from_env(response_filter=clean_answer)
        _ROUTER_READY = True
        _ROUTER_KEY = router_from_env
    return _ROUTER


def reset_router() -> None:
    """Drop the cached router (tests, or after editing .env at runtime)."""
    global _ROUTER, _ROUTER_READY, _ROUTER_KEY
    _ROUTER = None
    _ROUTER_READY = False
    _ROUTER_KEY = None
_LIMIT = 20
_WINDOW = 60_000


def _allow(key: str) -> bool:
    now = time.time() * 1000
    hits = [t for t in _BUCKET.get(key, []) if now - t < _WINDOW]
    if len(hits) >= _LIMIT:
        _BUCKET[key] = hits
        return False
    hits.append(now)
    _BUCKET[key] = hits
    return True


def context_for(symbol: str, timeframe: str, risk: str) -> dict[str, Any]:
    """Everything the model is allowed to use, assembled from live services."""
    info = market.symbol_info(symbol)
    rows = market.live_quotes()
    quotes = {row["symbol"]: row for row in rows} if isinstance(rows, list) else rows
    quote = quotes.get(info.id) or {}
    read = analysis.analyze(symbol=info.id, timeframe=timeframe, risk=risk)
    events = calendar.week().get("events") or []
    now = now_ms()
    upcoming = sorted([e for e in events if e["ts"] > now and e["impact"].lower() == "high"], key=lambda e: e["ts"])[:3]

    decision = read["decision"]
    return {
        "symbol": info.id,
        "label": info.label,
        "timeframe": timeframe,
        "digits": info.digits,
        "spot": quote.get("price"),
        "change_pct": quote.get("change_pct"),
        "provider": quote.get("provider"),
        "digits_quote": quote.get("digits"),
        "decision": decision,
        "main_reasons": read["main_reasons"][:4],
        "technical": [f"{e['label']}: {e['value']} ({e['state']})" for e in read["technical"]],
        "ict": [f"{e['label']}: {e['value']} ({e['state']})" for e in read["ict"]["summary"]],
        "mtf": [f"{m['timeframe']} {m['state']}" for m in read["mtf"]],
        "mtf_bias": read["mtf_bias"],
        "conflicts": read["conflicts"][:2],
        "invalidation": read["invalidation"][:3],
        "engine": read["sources"]["engine"],
        "bars": read["bars"],
        "upcoming": [
            {"country": e["country"], "title": e["title"], "minutes": round((e["ts"] - now) / 60_000)} for e in upcoming
        ],
    }


def _context_block(ctx: dict[str, Any]) -> str:
    lines = [
        f"SYMBOL {ctx['symbol']} ({ctx['label']}) timeframe {ctx['timeframe']}",
        f"SPOT {ctx['spot']} change_pct {ctx['change_pct']} source {ctx['provider']}",
        (
            f"DECISION {ctx['decision']['direction']} confidence {ctx['decision']['confidence']}% "
            f"score {ctx['decision']['score']}"
        ),
    ]
    if not analysis.is_refused(ctx["decision"]["direction"]):
        lines.append("LEVELS entry {entry} stop {stop} tp1 {tp1} tp2 {tp2} rr {rr} atr {atr}".format(**ctx["decision"]))
    lines.append(f"MTF {' / '.join(ctx['mtf'])} bias {ctx['mtf_bias']}")
    lines.append("REASONS " + " | ".join(ctx["main_reasons"]))
    lines.append("TECHNICAL " + " | ".join(ctx["technical"]))
    lines.append("ICT " + " | ".join(ctx["ict"]))
    if ctx["conflicts"]:
        lines.append("CONFLICTS " + " | ".join(ctx["conflicts"]))
    lines.append("INVALIDATION " + " | ".join(ctx["invalidation"]))
    if ctx["upcoming"]:
        lines.append(
            "UPCOMING " + " | ".join(f"{e['country']} {e['title']} in {e['minutes']}m" for e in ctx["upcoming"])
        )
    return "\n".join(lines)


def _fallback(ctx: dict[str, Any], question: str) -> str:
    d = ctx["decision"]
    bits = [
        f"{ctx['symbol']} {ctx['timeframe']}: {d['direction']} at {d['confidence']}% confidence.",
    ]
    if not analysis.is_refused(d["direction"]):
        bits.append(f"Entry {d['entry']}, stop {d['stop']}, TP1 {d['tp1']}, TP2 {d['tp2']} ({d['rr']}:1).")
    if ctx["mtf_bias"]:
        bits.append(f"Multi-timeframe bias {ctx['mtf_bias']}.")
    if ctx["main_reasons"]:
        bits.append(ctx["main_reasons"][0])
    bits.append("Model providers are unavailable right now, so this is the desk's deterministic summary.")
    return " ".join(bits)


async def ask(question: str, symbol: str, timeframe: str, risk: str) -> dict[str, Any]:
    ctx = context_for(symbol, timeframe, risk)
    router = _router()

    if router is None:
        return {
            "answer": _fallback(ctx, question),
            "engine": "fallback",
            "configured": False,
            "model": None,
            "provider": None,
            "context": ctx,
            "elapsed_ms": 0,
        }

    started = time.time()
    request = ModelRequest(
        role="specialist",
        system=SYSTEM,
        prompt=f"CONTEXT\n{_context_block(ctx)}\n\nQUESTION\n{question}\n\nAnswer from the context only.",
        max_tokens=260,
        temperature=0.2,
    )
    try:
        response = await asyncio.wait_for(router.complete(request), timeout=25)
        text = (response.text or "").strip()
        if not text:
            raise ModelUnavailableError("empty completion")
        return {
            "answer": text,
            "engine": "llm",
            "configured": True,
            "model": response.model,
            "provider": response.provider,
            "context": ctx,
            "elapsed_ms": int((time.time() - started) * 1000),
        }
    except Exception as error:  # provider down, rate-limited or timed out
        return {
            "answer": _fallback(ctx, question),
            "engine": "fallback",
            "configured": True,
            "error": f"{type(error).__name__}: {error}"[:200],
            "model": None,
            "provider": None,
            "context": ctx,
            "elapsed_ms": int((time.time() - started) * 1000),
        }
