"""Live market data endpoints.

These are the only routes that touch an external provider, and they are public
(no session) because a price is not private data. The response always says where
the number came from: `live: true` with the provider ticker, or `live: false`
when the desk fell back to its deterministic tape.
"""

from __future__ import annotations

import asyncio
import itertools
import uuid
from typing import Any

from fastapi import APIRouter, Query

from app.core.deps import DB, OptionalUser
from app.engines.llm import memory as desk_memory
from app.core.timeutil import now_ms
from app.services import analysis, calendar, desk_ai, desk_llm, engine, event_desk, feed, market, sentiment, usage

router = APIRouter(prefix="/markets", tags=["markets"])


@router.get("/quotes")
def quotes():
    """Last price and session change for every symbol on the desk."""
    rows = market.live_quotes()
    return {
        "ok": True,
        "data": {
            "live": bool(rows),
            "server_time": now_ms(),
            "quotes": rows,
            "symbols": [
                {
                    "id": info.id,
                    "label": info.label,
                    "digits": info.digits,
                    "pip": info.pip,
                    "session": info.session,
                }
                for info in market.SYMBOLS.values()
            ],
        },
    }


@router.get("/candles")
def candles(
    symbol: str = Query(default="XAUUSD"),
    timeframe: str = Query(default="15m"),
    count: int = Query(default=200, ge=20, le=800),
):
    """Real OHLC bars for one instrument and timeframe."""
    info = market.symbol_info(symbol)
    tf = timeframe if timeframe in market.TIMEFRAMES else "15m"
    chart = market.chart(info.id, tf, count)
    quote = feed.quote(info.id)
    if chart is None:
        # Provider refused and nothing is cached: an empty series with an honest
        # status beats a fabricated one.
        return {
            "ok": True,
            "data": {
                "symbol": info.id,
                "timeframe": tf,
                "digits": info.digits,
                "live": False,
                "quote": quote,
                "source": market.source(info.id),
                "candles": [],
                "forming": None,
                "data_status": "OFFLINE",
                "provider": None,
                "provider_symbol": None,
                "received_at": None,
                "provider_ts": None,
                "age_ms": None,
                "cache_age_ms": None,
                "closed_count": 0,
            },
        }
    return {
        "ok": True,
        "data": {
            "symbol": info.id,
            "timeframe": tf,
            "digits": info.digits,
            "live": quote is not None,
            "quote": quote,
            "source": market.source(info.id),
            # closed bars only — this is what the engines may use
            "candles": chart["candles"],
            "closed_count": len(chart["candles"]),
            # the bar that is still forming; display only, never analysed
            "forming": chart["forming"],
            "data_status": chart["data_status"],
            "provider": chart["provider"],
            "provider_symbol": chart["provider_symbol"],
            "received_at": chart["received_at"],
            "provider_ts": chart["provider_ts"],
            "age_ms": chart["age_ms"],
            "cache_age_ms": chart["cache_age_ms"],
        },
    }


@router.get("/calendar")
def economic_calendar(impact: str = Query(default="High"), limit: int = Query(default=80, ge=1, le=200)):
    """This week's releases. `available: false` means the provider refused — it is
    not the same thing as "no events", and the UI keeps them distinct."""
    data = calendar.week()
    now_ms = market.now_ms()
    rows = [
        e
        for e in data["events"]
        if e["impact"].lower() in ("high", "medium") and e["ts"] >= now_ms - 36 * 3_600_000
    ]
    if impact.lower() in ("high", "medium", "low"):
        rows = [e for e in rows if e["impact"].lower() == impact.lower()]
    return {
        "ok": True,
        "data": {
            "available": data["available"],
            "stale": data.get("stale", False),
            "fetched_at": data.get("fetched_at"),
            "error": data.get("error"),
            "events": rows[:limit],
            "upcoming": calendar.upcoming(limit=6),
        },
    }


@router.get("/analysis")
def analysis_read(
    db: DB,
    user: OptionalUser,
    symbol: str = Query(default="XAUUSD"),
    timeframe: str = Query(default="15m"),
    risk: str = Query(default="Medium"),
    playbook: str | None = Query(default=None, max_length=40),
):
    """The SABAY reasoning panel: decision, evidence, conflicts, invalidation.

    ``playbook`` may be any strategy id from ``/strategies``. That strategy is
    then actually run over the same bars, and its own verdict and evidence are
    attached — the picker is not decoration.
    """
    info = market.symbol_info(symbol)
    payload = analysis.analyze(symbol=info.id, timeframe=timeframe, risk=risk)
    payload["source"] = market.source(info.id)
    strategy = None
    if playbook and engine.resolve_strategy(playbook):
        bars = market.candles(info.id, timeframe, 120)
        if bars:
            card = engine.analyze(
                symbol=info.id,
                timeframe=timeframe,
                playbook=playbook,
                risk=risk,
                mode="Intraday",
                candle_ts=int(bars[-1]["t"]),
            )
            strategy = card.strategy
    payload["strategy"] = strategy
    # Record exactly which data snapshot produced this read, so a stored result
    # can never be mistaken for one computed on fresher bars.
    chart = market.chart(info.id, timeframe, 60)
    payload["snapshot"] = (
        {
            "symbol": info.id,
            "timeframe": timeframe,
            "provider": chart["provider"],
            "provider_symbol": chart["provider_symbol"],
            "data_status": chart["data_status"],
            "received_at": chart["received_at"],
            "provider_ts": chart["provider_ts"],
            "closed_bars": len(chart["candles"]),
            "forming_excluded": True,
        }
        if chart
        else {"symbol": info.id, "timeframe": timeframe, "data_status": "OFFLINE", "closed_bars": 0}
    )
    events = calendar.week()["events"]
    if events:
        now = market.now_ms()
        payload["events"] = analysis.markers_from_calendar(events, now - 3 * 86_400_000, now + 3 * 86_400_000)
    else:
        payload["events"] = []
    # The plan's daily signals are spent here, and only by a tradeable read: a
    # NO TRADE desk read costs nothing, because there is no card to trade. The
    # key is the closed bar, so pressing Analyze again on the same bar is a
    # refresh rather than a second signal. A plan at zero is refused with 402
    # before the read is handed out, not after.
    if user is not None:
        if payload["decision"]["direction"] != "NO TRADE":
            quota = usage.consume_signal(db, user, key=f"{info.id}:{timeframe}:{payload.get('as_of')}")
        else:
            quota = usage.snapshot(db, user)
        payload["quota"] = quota.as_dict()
    return {"ok": True, "data": payload}


@router.post("/ask")
async def ask_desk(payload: dict):
    """A real model turn grounded in the live read. Public, rate limited by IP."""
    question = str(payload.get("question") or "").strip()[:600]
    symbol = str(payload.get("symbol") or "XAUUSD")
    timeframe = str(payload.get("timeframe") or "15m")
    risk = str(payload.get("risk") or "Medium")
    if not question:
        return {"ok": False, "error": {"code": "empty_question", "message": "Ask something first."}}

    result = await desk_ai.ask(question, symbol, timeframe, risk)
    body = {
        "answer": result["answer"],
        "engine": result["engine"],
        "model": result["model"],
        "provider": result["provider"],
        "elapsed_ms": result["elapsed_ms"],
        "configured": result["configured"],
        "context": {
            "symbol": result["context"]["symbol"],
            "timeframe": result["context"]["timeframe"],
            "decision": result["context"]["decision"]["direction"],
            "confidence": result["context"]["decision"]["confidence"],
            "spot": result["context"]["spot"],
        },
    }
    if result.get("error"):
        body["error"] = result["error"]
    return {"ok": True, "data": body}


@router.post("/analyze")
async def analyze_with_llm(db: DB, user: OptionalUser, payload: dict | None = None) -> dict:
    """Deterministic read **plus** an LLM desk read grounded in engines, macro and news.

    The deterministic part is returned even when every model provider is down; the
    `ai` block then says `engine: "fallback"` and carries the reason, so the UI can
    never present a template as a model answer.
    """
    body = payload or {}
    symbol = market.symbol_info(str(body.get("symbol") or "XAUUSD")).id
    timeframe = str(body.get("timeframe") or "15m")
    risk = str(body.get("risk") or "Medium")
    if timeframe not in market.TIMEFRAMES:
        return {"ok": False, "error": {"code": "bad_timeframe", "message": f"unsupported timeframe {timeframe!r}"}}
    if not desk_ai._allow(f"analyze:{symbol}:{timeframe}"):
        return {"ok": False, "error": {"code": "rate_limited", "message": "Too many reads; wait a moment."}}
    note = usage.spend(db, user, "desk_analyze")

    base = analysis.analyze(symbol=symbol, timeframe=timeframe, risk=risk)
    base["source"] = market.source(symbol)
    # Market, limit or plan — the card engine decides, and the terminal shows it.
    base["execution"] = engine.preview_execution(
        symbol=symbol,
        timeframe=timeframe,
        risk=risk,
        playbook=str(body.get("playbook") or "Auto (AI picks best)"),
        mode=str(body.get("mode") or "Intraday"),
    )
    ai = await desk_llm.ai_read(
        symbol,
        timeframe,
        risk,
        deep=bool(body.get("deep")),
        profile=str(body.get("profile") or "") or None,
        style=str(body.get("style") or "") or None,
        # Self-learning: the model is told what this desk has measured about its
        # own closed reads on this pair. None when there is no history, so an
        # empty memory can never read as a model opinion.
        memory=desk_memory.prompt_block(db, symbol, timeframe),
    )
    return {"ok": True, "data": {"read": base, "ai": ai, "quota": note.as_dict() if note else None}}


# The six-agent panel takes 12-40 s. A single long request dies at the web
# proxy's 30 s ceiling (measured: 500 / "socket hang up"), so the panel is a job:
# start it, then poll. The job store is in-process and pruned on every start.
_PANEL_JOBS: dict[str, dict[str, Any]] = {}
# Tasks are kept referenced until they finish: an unreferenced task can be
# garbage-collected mid-flight, which would leave a job stuck at "running".
_PANEL_TASKS: set[asyncio.Task[None]] = set()
_PANEL_TTL_SECONDS = 600.0


def _prune_jobs() -> None:
    cutoff = now_ms() - _PANEL_TTL_SECONDS * 1000
    for key in [k for k, job in _PANEL_JOBS.items() if job["started"] < cutoff]:
        _PANEL_JOBS.pop(key, None)


async def _run_panel(
    job_id: str, symbol: str, timeframe: str, risk: str, memory_block: str | None = None
) -> None:
    job = _PANEL_JOBS.get(job_id)
    if job is None:
        return
    try:
        ai = await desk_llm.ai_read(
            symbol,
            timeframe,
            risk,
            deep=True,
            memory=memory_block,
        )
    except Exception as exc:  # a crashed panel reports itself, it does not hang
        job.update(status="failed", error=f"{type(exc).__name__}: {exc}"[:200], finished=now_ms())
        return
    job.update(status="done", ai=ai, finished=now_ms())


@router.post("/panel")
async def start_panel(db: DB, user: OptionalUser, payload: dict | None = None) -> dict:
    """Start the six-agent panel and return a job id immediately."""
    body = payload or {}
    symbol = market.symbol_info(str(body.get("symbol") or "XAUUSD")).id
    timeframe = str(body.get("timeframe") or "15m")
    risk = str(body.get("risk") or "Medium")
    if timeframe not in market.TIMEFRAMES:
        return {"ok": False, "error": {"code": "bad_timeframe", "message": f"unsupported timeframe {timeframe!r}"}}
    if not desk_ai._allow(f"panel:{symbol}:{timeframe}"):
        return {"ok": False, "error": {"code": "rate_limited", "message": "Too many panels; wait a moment."}}
    note = usage.spend(db, user, "panel")
    _prune_jobs()
    job_id = uuid.uuid4().hex[:12]
    _PANEL_JOBS[job_id] = {
        "status": "running",
        "started": now_ms(),
        "symbol": symbol,
        "timeframe": timeframe,
        "ai": None,
        "error": None,
    }
    task = asyncio.create_task(
        _run_panel(job_id, symbol, timeframe, risk, desk_memory.prompt_block(db, symbol, timeframe))
    )
    _PANEL_TASKS.add(task)
    task.add_done_callback(_PANEL_TASKS.discard)
    return {
        "ok": True,
        "data": {
            "job_id": job_id,
            "status": "running",
            "symbol": symbol,
            "timeframe": timeframe,
            "quota": note.as_dict() if note else None,
        },
    }


@router.get("/panel/{job_id}")
def panel_status(job_id: str) -> dict:
    """Poll one panel job: running, done (with the full `ai` block) or failed."""
    job = _PANEL_JOBS.get(job_id)
    if job is None:
        return {"ok": False, "error": {"code": "unknown_job", "message": "that panel job is gone; start a new one"}}
    payload = {
        "job_id": job_id,
        "status": job["status"],
        "symbol": job["symbol"],
        "timeframe": job["timeframe"],
        "error": job.get("error"),
        "elapsed_ms": int((job.get("finished") or now_ms()) - job["started"]),
    }
    if job["status"] == "done":
        payload["ai"] = job["ai"]
    return {"ok": True, "data": payload}


@router.post("/best-setup")
async def best_setup(db: DB, user: OptionalUser, payload: dict | None = None) -> dict:
    """Compare timeframes with engines, then let one model call rank them."""
    body = payload or {}
    symbol = market.symbol_info(str(body.get("symbol") or "XAUUSD")).id
    risk = str(body.get("risk") or "Medium")
    raw = body.get("timeframes") or ["5m", "15m", "1h"]
    timeframes = tuple(tf for tf in raw if tf in market.TIMEFRAMES)[:3] or ("5m", "15m", "1h")
    if not desk_ai._allow(f"best:{symbol}"):
        return {"ok": False, "error": {"code": "rate_limited", "message": "Too many scans; wait a moment."}}
    note = usage.spend(db, user, "best_setup")
    result = await desk_llm.best_setup(symbol, risk, timeframes)
    result["quota"] = note.as_dict() if note else None
    return {"ok": True, "data": result}


@router.get("/news")
def market_news(symbol: str = Query(default="XAUUSD"), limit: int = Query(default=8, ge=1, le=30)) -> dict:
    """Headlines that mention this instrument, with source and age.

    `available: false` means the feeds refused or nothing relevant arrived; the
    desk never fills the gap with a headline it did not read.
    """
    info = market.symbol_info(symbol)
    return {"ok": True, "data": desk_llm.symbol_news(info.id, limit)}


@router.get("/events")
async def high_impact_events(limit: int = Query(default=12, ge=1, le=40), include_past: bool = True) -> dict:
    """The releases a desk trades, in Cambodia time, with an automatic read.

    Only CPI / PPI / PCE / NFP / FOMC / GDP / retail / ISM / claims / inventories
    class events survive the filter — the provider's bond auctions and USDA
    inspections are dropped, not shown. As a release enters its window the desk
    asks one model what each exposed instrument leans toward.
    """
    return {"ok": True, "data": await event_desk.board(limit=limit, include_past=include_past)}


@router.get("/events/{event_id}/read")
async def high_impact_event_read(event_id: str, db: DB, user: OptionalUser) -> dict:
    """Read one event on demand (bypasses the 10-minute cache)."""
    listing = event_desk.events(limit=40, include_low_grade=True)
    row = next((item for item in listing["events"] if item["id"] == event_id), None)
    if row is None:
        return {"ok": False, "error": {"code": "not_found", "message": "That release is not in the current window."}}
    if not desk_ai._allow(f"event:{event_id}"):
        return {"ok": False, "error": {"code": "rate_limited", "message": "Too many event reads; wait a moment."}}
    usage.spend(db, user, "event_read")
    return {"ok": True, "data": {**row, "read": await event_desk.read(row, force=True)}}


@router.get("/news/impact")
def news_impact(limit: int = Query(default=24, ge=1, le=60)) -> dict:
    """Headlines tagged with the instruments they mention.

    Relevance is keyword-based (`gold`, `bitcoin`, `euro`, ...) so a reader can see
    *why* a headline is attached to a symbol, and an untagged headline is not shown
    at all rather than guessed at.
    """
    return {"ok": True, "data": desk_llm.news_impact(limit)}


@router.post("/news/analyze")
async def news_analyze(db: DB, user: OptionalUser, payload: dict | None = None) -> dict:
    """One gated model call: how do these headlines lean, per instrument?"""
    body = payload or {}
    items = body.get("items")
    if not isinstance(items, list) or not items:
        impact = desk_llm.news_impact(int(body.get("limit") or 12))
        items = impact.get("items") or []
    focus = [str(symbol) for symbol in (body.get("symbols") or []) if symbol]
    if not desk_ai._allow("news:analyze"):
        return {"ok": False, "error": {"code": "rate_limited", "message": "Too many news reads; wait a moment."}}
    note = usage.spend(db, user, "news_read")
    result = await desk_llm.news_read(items, focus=focus or None)
    if note is not None:
        result["quota"] = note.as_dict()
    return {"ok": True, "data": result}


@router.get("/diagnostics")
def market_diagnostics():
    """Freshness, cache age and breaker state per symbol. No secrets, no payloads."""
    return {"ok": True, "data": market.diagnostics()}


@router.get("/sentiment")
def desk_sentiment(symbol: str = Query(default="XAUUSD")):
    """Regime strip: real Fear & Greed plus volatility and trend read from bars."""
    info = market.symbol_info(symbol)
    return {"ok": True, "data": sentiment.snapshot(info.id)}


@router.get("/status")
def status():
    """Provider health, so the UI can label a fallback as a fallback."""
    payload = feed.status()
    return {"ok": True, "data": payload}


# --------------------------------------------------------------------------- read


def _ema(values: list[float], span: int) -> float:
    k = 2 / (span + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1 - k)
    return out


def _rsi(values: list[float], period: int = 14) -> float:
    gains = losses = 0.0
    for i in range(1, period + 1):
        delta = values[i] - values[i - 1]
        gains += max(delta, 0.0)
        losses += max(-delta, 0.0)
    if losses == 0:
        return 100.0
    rs = (gains / period) / (losses / period)
    return 100 - 100 / (1 + rs)


def _atr(bars: list[dict], period: int = 14) -> float:
    ranges = []
    for prev, bar in itertools.pairwise(bars):
        ranges.append(max(bar["h"] - bar["l"], abs(bar["h"] - prev["c"]), abs(bar["l"] - prev["c"])))
    window = ranges[-period:]
    return sum(window) / len(window) if window else 0.0


@router.get("/read")
def read(
    symbol: str = Query(default="XAUUSD"),
    timeframe: str = Query(default="15m"),
    risk: str = Query(default="Medium"),
):
    """One desk read computed from the real bars.

    No seed, no stored state: the direction comes from the actual EMA/RSI/ATR of
    the series that was just fetched, and the levels are ATR multiples of the last
    close. It is analysis, not advice, and it is reproducible from the same bars.
    """
    info = market.symbol_info(symbol)
    tf = timeframe if timeframe in market.TIMEFRAMES else "15m"
    bars = market.candles(info.id, tf, 220)
    quote = feed.quote(info.id)
    if len(bars) < 60:
        return {"ok": False, "error": {"code": "no_data", "message": "Not enough real bars for this symbol."}}

    closes = [b["c"] for b in bars]
    last = closes[-1]
    ema20, ema50 = _ema(closes[-60:], 20), _ema(closes[-120:], 50)
    rsi = _rsi(closes[-15:])
    atr = _atr(bars[-30:]) or abs(last) * 0.002
    hi = max(b["h"] for b in bars[-40:])
    lo = min(b["l"] for b in bars[-40:])

    bullish = ema20 > ema50
    direction = "BUY" if bullish else "SELL"
    drift = (last - ema50) / max(atr, 1e-9)

    risk_mult = {"Low": 0.9, "Medium": 1.1, "High": 1.35}.get(risk, 1.1)
    stop_dist = round(atr * 1.5 * risk_mult, info.digits)
    entry = round(last, info.digits)
    stop = round(entry - stop_dist if direction == "BUY" else entry + stop_dist, info.digits)
    tp1 = round(entry + stop_dist * 1.5 if direction == "BUY" else entry - stop_dist * 1.5, info.digits)
    tp2 = round(entry + stop_dist * 2.5 if direction == "BUY" else entry - stop_dist * 2.5, info.digits)

    factors = [
        {"name": "Trend alignment", "met": bullish == (last > ema20), "value": round(ema20, info.digits)},
        {"name": "Momentum (RSI)", "met": (rsi > 52) if bullish else (rsi < 48), "value": round(rsi, 1)},
        {"name": "Volatility (ATR)", "met": atr > abs(last) * 0.0004, "value": round(atr, info.digits)},
        {
            "name": "Structure",
            "met": (last >= hi * 0.995) if bullish else (last <= lo * 1.005),
            "value": round(hi if bullish else lo, info.digits),
        },
        {"name": "Distance from mean", "met": abs(drift) < 2.5, "value": round(drift, 2)},
    ]
    met = sum(1 for f in factors if f["met"])
    read_text = (
        f"{info.label} is {'above' if bullish else 'below'} its 50-EMA on {tf}; RSI {rsi:.0f} and ATR "
        f"{atr:.{info.digits}f}. A {direction} at {entry} risks {stop_dist:.{info.digits}f} to the stop, "
        f"with targets at {tp1} and {tp2}. {met}/{len(factors)} rules agree."
    )

    return {
        "ok": True,
        "data": {
            "symbol": info.id,
            "timeframe": tf,
            "digits": info.digits,
            "direction": direction,
            "entry": entry,
            "stop": stop,
            "tp1": tp1,
            "tp2": tp2,
            "rr": round(abs(tp1 - entry) / max(stop_dist, 1e-9), 2),
            "factors": factors,
            "factors_met": met,
            "factors_total": len(factors),
            "atr": round(atr, info.digits),
            "rsi": round(rsi, 1),
            "ema20": round(ema20, info.digits),
            "ema50": round(ema50, info.digits),
            "reasoning": read_text,
            "live": quote is not None,
            "source": market.source(info.id),
            "as_of": bars[-1]["t"],
        },
    }


# ------------------------------------------------------------ Biquote feed
@router.get("/biquote/status")
def biquote_status():
    """Provider, connection, market state and measured freshness (Phases 7-8).

    Public on purpose: the same block is what the chart header prints, and a
    closed market or a stale tick must be visible without an account.
    """
    return {"ok": True, "data": feed.biquote.snapshot()}


@router.get("/stream")
async def stream(
    symbol: str = Query(default="XAUUSD"),
    timeframe: str = Query(default="1m"),
):
    """Server-sent events: validated ticks, closed candles and feed status.

    The frontend never opens its own provider connection — it reads this stream,
    which is fed by the single managed Biquote socket in the backend.
    """
    import asyncio
    import json

    from fastapi.responses import StreamingResponse

    info = market.symbol_info(symbol)
    tf = timeframe if timeframe in market.TIMEFRAMES else "1m"
    use_biquote = info.id == feed.biquote.SYMBOL

    async def events():
        last_tick = -1
        last_candle = None
        last_status = None
        heartbeat = 0.0
        try:
            while True:
                now = now_ms()
                if use_biquote:
                    snapshot = feed.biquote.snapshot()
                    if snapshot["data_status"] != last_status:
                        last_status = snapshot["data_status"]
                        status_payload = {
                            "provider": "biquote",
                            "status": last_status,
                            "connection": snapshot["connection"],
                            "market_state": snapshot["market_state"],
                            "data_status": last_status,
                            "last_tick_at": snapshot["last_tick_at"],
                            "last_tick_age_ms": snapshot["last_tick_age_ms"],
                            "bid": snapshot["bid"],
                            "ask": snapshot["ask"],
                            "mid": snapshot["mid"],
                            "spread": snapshot["spread"],
                            "feed_source": snapshot["feed_source"],
                            "last_candle_at": snapshot["last_candle_at"],
                            "last_candle_age_ms": snapshot["last_candle_age_ms"],
                            "reconnects": snapshot["reconnects"],
                            "server_time": snapshot["server_time"],
                        }
                        yield ("event: status\ndata: " + json.dumps(status_payload) + "\n\n").encode()
                    number = feed.biquote.tick_number()
                    if number != last_tick:
                        last_tick = number
                        tick = feed.biquote.latest_tick()
                        if tick is not None:
                            payload = {
                                "symbol": info.id,
                                "bid": tick["bid"],
                                "ask": tick["ask"],
                                "mid": tick["mid"],
                                "spread": tick["spread"],
                                "source": tick["source"],
                                "ts": tick["ts"],
                                "received_at": tick["received_at"],
                                "provider_age_ms": max(0, now - int(tick["ts"])),
                            }
                            yield f"event: tick\ndata: {json.dumps(payload)}\n\n".encode()

                    series = feed.biquote.bars(tf, 2)
                    if series is not None:
                        candles = series["candles"]
                        key = (
                            len(candles),
                            candles[-1]["t"] if candles else None,
                            series["forming"]["t"] if series["forming"] else None,
                        )
                        if key != last_candle:
                            last_candle = key
                            payload = {
                                "symbol": info.id,
                                "timeframe": tf,
                                "candle": candles[-1] if candles else None,
                                "forming": series["forming"],
                                "provider": series["provider"],
                                "data_status": series["data_status"],
                            }
                            yield f"event: candle\ndata: {json.dumps(payload)}\n\n".encode()
                else:
                    # Non-Biquote symbols: poll the desk feed at a sane cadence and
                    # label the provider that actually answered.
                    quote = feed.quote(info.id)
                    chart = market.chart(info.id, tf, 2)
                    payload = {
                        "symbol": info.id,
                        "price": (quote or {}).get("price"),
                        "provider": (quote or {}).get("provider"),
                        "data_status": (quote or {}).get("data_status"),
                        "bid": None,
                        "ask": None,
                        "mid": (quote or {}).get("price"),
                        "spread": None,
                        "source": (quote or {}).get("note"),
                        "ts": (quote or {}).get("provider_ts"),
                        "forming": (chart or {}).get("forming"),
                        "candle": ((chart or {}).get("candles") or [None])[-1],
                        "timeframe": tf,
                    }
                    yield f"event: snapshot\ndata: {json.dumps(payload)}\n\n".encode()

                heartbeat += 0.25
                if heartbeat >= 15:
                    heartbeat = 0.0
                    yield b": keep-alive\n\n"
                await asyncio.sleep(0.25)
        except asyncio.CancelledError:
            return

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )
