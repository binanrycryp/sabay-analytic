"""Biquote multi-symbol market-data adapter — the desk's real-time gold and FX feed.

Documented, key-free provider (https://biquote.io/docs/):

    GET  https://biquote.io/api/<SYMBOL>                -> latest tick (quote)
    GET  https://biquote.io/api/<SYMBOL>/ohlc?interval= -> OHLCV bars
    HUB  https://biquote.io/hubs/tick                   -> SignalR tick stream

Every configured instrument (``SYMBOLS``: XAUUSD, EURUSD, GBPUSD by default) is
subscribed on the same upstream connection; per-symbol ticks, bars, counters and
freshness are kept isolated so one quiet venue never hides another.

SignalR protocol (the official contract — not raw WebSocket JSON):

    client -> server   Subscribe(symbols: string[])
    client -> server   SubscribeCandles(symbols: string[], interval: string)
    server -> client   ReceiveTick(payload)     # payload is a list of ticks
    server -> client   ReceiveCandle(candle)    # closed bars only

Subscriptions do *not* survive a reconnect, so every open re-subscribes.

Design rules
------------
1. **One managed upstream connection.** A single worker thread owns one SignalR
   connection for the whole process. REST history and the tick stream share it;
   consumers never open their own socket.
2. **Never fabricate.** Missing bars stay missing (a gap is counted and reported),
   invalid OHLC/tick payloads are rejected rather than repaired, and a stale tick
   is returned *labelled* stale instead of being dressed up as live.
3. **Price is the mid.** Biquote reports ``last = 0`` for FX/CFD sources, so the
   chart price is ``mid`` (falling back to ``(bid+ask)/2``). Bid, ask and spread
   are preserved next to it.
4. **Freshness is measured, not assumed.** A connected socket is not "LIVE": the
   data status comes from the provider tick timestamp, and a closed market shows
   the last known price as CLOSED, never as a new tick.
5. **Bounded and monotone.** Tick history is a bounded deque; out-of-order ticks
   are dropped, exact duplicates are dropped, bars stay chronological.

Everything the rest of the backend consumes comes from the two sync entry points
:func:`quote` and :func:`bars`, which return the same shapes the legacy feed did.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import os
import random
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast

import httpx

BASE_URL = os.getenv("SPT_BIQUOTE_BASE_URL", "https://biquote.io").rstrip("/")
API_URL = f"{BASE_URL}/api"
HUB_URL = os.getenv("SPT_BIQUOTE_HUB_URL", f"{BASE_URL}/hubs/tick")
DOCS_URL = "https://biquote.io/docs/"


def _configured_symbols() -> tuple[str, ...]:
    """Instruments the adapter streams — every one is subscribed on the hub."""
    primary = os.getenv("SPT_BIQUOTE_SYMBOL", "XAUUSD").upper()
    raw = os.getenv("SPT_BIQUOTE_SYMBOLS", f"{primary},EURUSD,GBPUSD")
    items = [part.strip().upper() for part in raw.split(",") if part.strip()]
    if primary not in items:
        items.insert(0, primary)
    return tuple(dict.fromkeys(items))


SYMBOLS: tuple[str, ...] = _configured_symbols()
#: Backwards-compatible name for the default (first) instrument.
SYMBOL = SYMBOLS[0]
UA = "SabayAnalytics/1.0 (desk market data)"

#: interval -> milliseconds. Only the documented set is accepted from the API;
#: the desk aggregates anything coarser locally from ticks.
TIMEFRAMES: dict[str, int] = {"1m": 60, "5m": 300, "15m": 900, "30m": 1_800, "1h": 3_600, "4h": 14_400, "1d": 86_400}
#: Documented per-interval archive depth (a larger limit is clamped, not trusted).
HISTORY_LIMIT: dict[str, int] = {"1m": 300, "5m": 288, "15m": 192, "30m": 192, "1h": 168, "4h": 180, "1d": 500}

LIVE_MS = int(os.getenv("SPT_BIQUOTE_LIVE_MS", "5000"))
DELAYED_MS = int(os.getenv("SPT_BIQUOTE_DELAYED_MS", "30_000"))
STALE_MS = int(os.getenv("SPT_BIQUOTE_STALE_MS", "120_000"))
HISTORY_TTL_MS = 45_000  # REST history refresh cadence
TICK_BUFFER = 600  # bounded tick history
MAX_CLOSED = 1_500  # per interval, keeps memory flat


def _now_ms() -> int:
    return int(time.time() * 1000)


def _iso(ms: int | None) -> str | None:
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=UTC).isoformat().replace("+00:00", "Z")


def _epoch_ms(value: Any) -> int | None:
    """Parse the provider's ISO-8601 ``timestamp`` (its ``time`` field is not)."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return int(number * 1000) if number < 1e11 else int(number)
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return int(parsed.timestamp() * 1000)


def _number(value: Any) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if number != number:  # NaN
        return None
    return number


# ------------------------------------------------------------------- state
@dataclass
class BarStore:
    """One interval's bars plus how they were obtained."""

    closed: list[dict[str, Any]] = field(default_factory=list)
    forming: dict[str, Any] | None = None
    history_at: int = 0
    history_source: str = "none"
    gaps: int = 0
    rejected: int = 0
    closed_from_candle: int = 0
    closed_from_tick: int = 0


@dataclass
class State:
    symbol: str = "XAUUSD"
    lock: threading.RLock = field(default_factory=threading.RLock)
    # last accepted tick, provider-shaped and validated
    tick: dict[str, Any] | None = None
    ticks: deque[dict[str, Any]] = field(default_factory=lambda: deque(maxlen=TICK_BUFFER))
    bars: dict[str, BarStore] = field(default_factory=dict)
    # connection
    connection: str = "DISCONNECTED"  # CONNECTED | CONNECTING | DISCONNECTED
    connected_at: int | None = None
    disconnected_at: int | None = None
    reconnects: int = 0
    last_error: str | None = None
    subscribed: bool = False
    subscribed_at: int | None = None
    worker_started_at: int | None = None
    # counters (evidence, not estimation)
    ticks_total: int = 0
    ticks_rejected: int = 0
    ticks_duplicate: int = 0
    ticks_out_of_order: int = 0
    candles_total: int = 0
    candles_rejected: int = 0
    last_candle_at: int | None = None
    last_candle_interval: str | None = None
    #: market state as last reported by a REST quote (hub ticks carry no state)
    rest_market_state: str = ""
    rest_market_at: int = 0


# One shared re-entrant lock guards every state; the connection fields
# (connection, subscribed, reconnects, last_error) live on the default state so
# the existing snapshots and tests keep reading them from ``_S``.
_LOCK = threading.RLock()
_SYMBOLS: dict[str, State] = {sym: State(symbol=sym, lock=_LOCK) for sym in SYMBOLS}
_S = _SYMBOLS[SYMBOL]
_STOP = threading.Event()
_CLIENT: httpx.Client | None = None
_HISTORY_LOCKS: dict[tuple[str, str], threading.Lock] = {}


def _state(symbol: str | None = None) -> State:
    """Per-symbol state bucket (the default instrument when none is given)."""
    key = (symbol or SYMBOL).upper()
    state = _SYMBOLS.get(key)
    if state is None:
        state = State(symbol=key, lock=_LOCK)
        _SYMBOLS[key] = state
    return state


def _history_lock(symbol: str, tf: str) -> threading.Lock:
    return _HISTORY_LOCKS.setdefault((symbol.upper(), tf), threading.Lock())


def _store(state: State, tf: str) -> BarStore:
    store = state.bars.get(tf)
    if store is None:
        store = BarStore()
        state.bars[tf] = store
    return store


def _client() -> httpx.Client:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = httpx.Client(
            timeout=httpx.Timeout(8.0, connect=5.0),
            headers={"User-Agent": UA, "Accept": "application/json"},
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
        )
    return _CLIENT


def enabled() -> bool:
    return os.getenv("SPT_BIQUOTE_ENABLED", "1") not in {"0", "false", "False", ""}


# ------------------------------------------------------- normalisation
def _normalise_tick(raw: Any) -> dict[str, Any] | None:
    """Validate one provider tick. Returns ``None`` for anything unusable."""
    if not isinstance(raw, dict):
        return None
    symbol = str(raw.get("symbol") or "").upper()
    if symbol not in SYMBOLS:
        return None
    bid = _number(raw.get("bid"))
    ask = _number(raw.get("ask"))
    if bid is None or ask is None or bid <= 0 or ask <= 0 or ask < bid:
        return None
    mid = _number(raw.get("mid"))
    if mid is None or mid <= 0:
        mid = (bid + ask) / 2
    if not (bid <= mid <= ask):
        # The provider's own mid disagrees with its book: trust the book.
        mid = (bid + ask) / 2
    ts = _epoch_ms(raw.get("timestamp")) or _epoch_ms(raw.get("lastQuoteAt"))
    if ts is None:
        return None
    spread = _number(raw.get("spread"))
    if spread is None:
        spread = ask - bid
    return {
        "symbol": symbol,
        "bid": round(bid, 5),
        "ask": round(ask, 5),
        "mid": round(mid, 5),
        "spread": round(max(0.0, spread), 5),
        "ts": ts,
        "received_at": _now_ms(),
        "source": str(raw.get("source") or "unknown"),
        "exchange": str(raw.get("exchange") or ""),
        "description": str(raw.get("description") or ""),
        "market_state": str(raw.get("marketState") or raw.get("market_state") or "").lower(),
        "day_diff_pct": _number(raw.get("dayDiffPercent")),
        "day_high": _number(raw.get("high")),
        "day_low": _number(raw.get("low")),
        "provider_stale": bool(raw.get("stale")),
    }


def _valid_ohlc(open_: Any, high: Any, low: Any, close: Any) -> tuple[float, float, float, float] | None:
    o, h, low, c = _number(open_), _number(high), _number(low), _number(close)
    if None in (o, h, low, c):
        return None
    assert o is not None and h is not None and low is not None and c is not None
    if min(o, h, low, c) <= 0:
        return None
    if h < max(o, c) or low > min(o, c) or h < low:
        return None
    return o, h, low, c


def _normalise_bar(raw: Any, tf: str, symbol: str | None = None) -> dict[str, Any] | None:
    """Validate one provider bar. Malformed bars are rejected, never repaired."""
    if not isinstance(raw, dict):
        return None
    ticker = str(raw.get("symbol") or symbol or SYMBOL).upper()
    if ticker not in SYMBOLS:
        return None
    interval = str(raw.get("interval") or tf)
    if interval != tf:
        return None
    open_time = _epoch_ms(raw.get("openTime"))
    if open_time is None:
        return None
    step_ms = TIMEFRAMES[tf] * 1000
    if open_time % step_ms != 0:
        return None  # not aligned to its own bucket: refuse rather than guess
    if open_time > _now_ms() + step_ms:
        return None  # a bar starting in the future does not exist yet
    prices = _valid_ohlc(raw.get("open"), raw.get("high"), raw.get("low"), raw.get("close"))
    if prices is None:
        return None
    o, h, low, c = prices
    volume = _number(raw.get("tickVolume")) or _number(raw.get("volume")) or 0.0
    return {
        "t": open_time,
        "o": round(o, 5),
        "h": round(h, 5),
        "l": round(low, 5),
        "c": round(c, 5),
        "v": round(float(volume), 5),
        "symbol": ticker,
        "timeframe": tf,
        "provider": "biquote",
        "provider_ts": open_time,
        "received_at": _now_ms(),
        "is_closed": not bool(raw.get("isOpen")),
    }


def _dedupe_sorted(bars: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Chronological, unique by open time; returns (bars, duplicate_count)."""
    seen: dict[int, dict[str, Any]] = {}
    duplicates = 0
    for bar in bars:
        key = int(bar["t"])
        if key in seen:
            duplicates += 1
            # keep the newer record (more recent close/volume)
            seen[key] = bar
            continue
        seen[key] = bar
    return sorted(seen.values(), key=lambda b: int(b["t"])), duplicates


def _count_gaps(bars: list[dict[str, Any]], tf: str) -> int:
    if len(bars) < 2:
        return 0
    step = TIMEFRAMES[tf] * 1000
    gaps = 0
    for previous, current in itertools.pairwise(bars):
        if int(current["t"]) - int(previous["t"]) > step:
            gaps += 1
    return gaps


# ------------------------------------------------------------- REST side
def fetch_quote(symbol: str | None = None, *, allow_stale: bool = True) -> dict[str, Any] | None:
    """One REST tick. Used for the very first paint and by the background warmer."""
    state = _state(symbol)
    try:
        response = _client().get(
            f"{API_URL}/{state.symbol}", params={"allowStale": "true" if allow_stale else "false"}
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:  # network, timeout, non-2xx, bad JSON
        _record_error(f"quote {state.symbol}: {type(exc).__name__}: {exc}")
        return None
    tick = _normalise_tick(payload)
    if tick is None or tick["symbol"] != state.symbol:
        _record_error(f"quote {state.symbol}: provider payload failed validation")
        return None
    with _S.lock:
        state.rest_market_state = str(payload.get("marketState") or "").lower()
        state.rest_market_at = _now_ms()
    _ingest_tick(tick)
    return tick


def fetch_history(tf: str, symbol: str | None = None) -> list[dict[str, Any]] | None:
    """Closed + forming bars straight from the provider, oldest first."""
    tf = tf if tf in TIMEFRAMES else "1m"
    state = _state(symbol)
    try:
        response = _client().get(
            f"{API_URL}/{state.symbol}/ohlc",
            params={"interval": tf, "limit": HISTORY_LIMIT[tf]},
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        _record_error(f"ohlc {state.symbol} {tf}: {type(exc).__name__}: {exc}")
        return None
    raw_bars = payload.get("bars") if isinstance(payload, dict) else None
    if not isinstance(raw_bars, list):
        _record_error(f"ohlc {state.symbol} {tf}: provider returned no bars array")
        return None
    validated: list[dict[str, Any]] = []
    rejected = 0
    for raw in raw_bars:
        bar = _normalise_bar(raw, tf, symbol=state.symbol)
        if bar is None:
            rejected += 1
            continue
        validated.append(bar)
    bars, duplicates = _dedupe_sorted(validated)
    store = _store(state, tf)
    with _S.lock:
        store.rejected += rejected + duplicates
    if not bars:
        return None
    _apply_history(state, tf, bars)
    return bars


# ------------------------------------------------------------- bar book
def _settle_forming(store: BarStore, tf: str, now_ms: int) -> None:
    """A forming bar whose window ended is closed — by the clock, not by opinion.

    Safe to call twice: a bar already in ``closed`` is replaced, not duplicated.
    """
    forming = store.forming
    if forming is None:
        return
    if int(forming["t"]) + TIMEFRAMES[tf] * 1000 <= now_ms:
        store.closed.append({**forming, "is_closed": True})
        store.closed, _duplicates = _dedupe_sorted(store.closed)
        if len(store.closed) > MAX_CLOSED:
            store.closed = store.closed[-MAX_CLOSED:]
        store.gaps = _count_gaps(store.closed, tf)
        store.forming = None


def _advance_bar(state: State, tf: str, tick: dict[str, Any]) -> None:
    """Fold one tick into the forming bar of ``tf``. Caller holds the lock."""
    step_ms = TIMEFRAMES[tf] * 1000
    bucket = int(tick["ts"]) - int(tick["ts"]) % step_ms
    store = _store(state, tf)
    forming = store.forming
    mid = float(tick["mid"])
    if forming is not None and bucket < int(forming["t"]):
        return  # this timeframe already moved past the tick
    if forming is None or bucket > int(forming["t"]):
        if forming is not None:
            store.closed.append({**forming, "is_closed": True})
            store.closed_from_tick += 1
            store.closed, _duplicates = _dedupe_sorted(store.closed)
            if len(store.closed) > MAX_CLOSED:
                store.closed = store.closed[-MAX_CLOSED:]
            store.gaps = _count_gaps(store.closed, tf)
        store.forming = {
            "t": bucket,
            "o": mid,
            "h": mid,
            "l": mid,
            "c": mid,
            "v": 0.0,
            "symbol": state.symbol,
            "timeframe": tf,
            "provider": "biquote",
            "provider_ts": int(tick["ts"]),
            "received_at": int(tick["received_at"]),
            "is_closed": False,
            "provenance": "tick",
        }
        return
    # same window: update the bar in place
    forming["h"] = max(float(forming["h"]), mid)
    forming["l"] = min(float(forming["l"]), mid)
    forming["c"] = mid
    forming["provider_ts"] = int(tick["ts"])
    forming["received_at"] = int(tick["received_at"])


def _apply_history(state: State, tf: str, bars: list[dict[str, Any]]) -> None:
    """Replace the REST-sourced part of the book, keeping newer local bars."""
    step_ms = TIMEFRAMES[tf] * 1000
    now = _now_ms()
    closed = [bar for bar in bars if bar["is_closed"]]
    forming = next((bar for bar in reversed(bars) if not bar["is_closed"]), None)
    with _S.lock:
        store = _store(state, tf)
        newest_rest = int(closed[-1]["t"]) if closed else None
        if newest_rest is not None:
            # Bars this process closed itself from real ticks are newer than the
            # snapshot and must survive it.
            closed = closed + [bar for bar in store.closed if int(bar["t"]) > newest_rest]
        closed, _duplicates = _dedupe_sorted(closed)
        if forming is None and store.forming is not None:
            local = store.forming
            last_closed = int(closed[-1]["t"]) if closed else 0
            if int(local["t"]) >= last_closed:
                forming = local
        store.closed = closed[-MAX_CLOSED:]
        store.forming = forming
        store.history_at = now
        store.history_source = "biquote-rest"
        store.gaps = _count_gaps(store.closed, tf)
        _settle_forming(store, tf, now + step_ms)


def _ingest_tick(tick: dict[str, Any]) -> bool:
    """Accept one validated tick. Duplicates and out-of-order prints are dropped."""
    with _S.lock:
        state = _state(str(tick.get("symbol") or SYMBOL))
        last = state.tick
        if last is not None:
            if int(tick["ts"]) < int(last["ts"]):
                state.ticks_out_of_order += 1
                return False
            if (
                int(tick["ts"]) == int(last["ts"])
                and tick["bid"] == last["bid"]
                and tick["ask"] == last["ask"]
            ):
                state.ticks_duplicate += 1
                return False
        state.tick = tick
        state.ticks_total += 1
        state.ticks.append(
            {
                "ts": int(tick["ts"]),
                "bid": tick["bid"],
                "ask": tick["ask"],
                "mid": tick["mid"],
                "source": tick["source"],
            }
        )
        for tf in TIMEFRAMES:
            _advance_bar(state, tf, tick)
    return True


def _ingest_candle(raw: Any) -> bool:
    """Confirm a closed candle from ``ReceiveCandle``."""
    if not isinstance(raw, dict):
        with _S.lock:
            _S.candles_rejected += 1
        return False
    interval = str(raw.get("interval") or "")
    symbol = str(raw.get("symbol") or SYMBOL).upper()
    if interval not in TIMEFRAMES or symbol not in SYMBOLS:
        with _S.lock:
            _S.candles_rejected += 1
        return False
    bar = _normalise_bar({**raw, "isOpen": False}, interval, symbol=symbol)
    if bar is None:
        with _S.lock:
            _S.candles_rejected += 1
        return False
    state = _state(symbol)
    with _S.lock:
        store = _store(state, interval)
        previous = len(store.closed)
        store.closed.append({**bar, "provenance": "candle"})
        store.closed, _duplicates = _dedupe_sorted(store.closed)
        if len(store.closed) > MAX_CLOSED:
            store.closed = store.closed[-MAX_CLOSED:]
        store.closed_from_candle += 1
        store.gaps = _count_gaps(store.closed, interval)
        forming = store.forming
        if forming is not None and int(forming["t"]) <= int(bar["t"]):
            store.forming = None  # the provider says this window is over
        state.candles_total += 1
        state.last_candle_at = _now_ms()
        state.last_candle_interval = interval
        if len(store.closed) < previous:
            state.candles_rejected += 1
    return True


# ------------------------------------------------------------- freshness
def _freshness(now_ms: int, tick: dict[str, Any] | None, state: State | None = None) -> tuple[str, str]:
    """(data_status, market_state) — measured from the provider timestamp."""
    if tick is None:
        return "OFFLINE", "UNKNOWN"
    st = state or _state(str(tick.get("symbol") or SYMBOL))
    raw_state = str(tick.get("market_state") or "").lower()
    if not raw_state:
        # Hub ticks do not carry marketState; REST does. Use the REST verdict for
        # a few minutes, and treat a brand-new tick as proof the market is open.
        with _S.lock:
            rest_state = st.rest_market_state
            rest_at = st.rest_market_at
        if rest_state and now_ms - rest_at <= 300_000:
            raw_state = rest_state
        elif now_ms - int(tick["ts"]) <= LIVE_MS:
            raw_state = "open"
    if raw_state == "open":
        market = "OPEN"
    elif raw_state in {"closed", "close", "halted"}:
        market = "CLOSED"
    else:
        market = "UNKNOWN"
    age = max(0, now_ms - int(tick["ts"]))
    if age <= LIVE_MS:
        status = "LIVE"
    elif age <= DELAYED_MS:
        status = "DELAYED"
    elif age <= STALE_MS:
        status = "STALE"
    else:
        return "OFFLINE", market
    if market == "CLOSED" and status == "LIVE":
        # A closed market never prints a "new" tick.
        status = "DELAYED"
    return status, market


def _record_error(message: str) -> None:
    with _S.lock:
        _S.last_error = message[:300]


def _set_connection(state: str) -> None:
    with _S.lock:
        now = _now_ms()
        if state == "CONNECTED":
            if _S.connected_at is not None:
                _S.reconnects += 1
            _S.connection = "CONNECTED"
            _S.connected_at = now
            _S.disconnected_at = None
        elif state == "CONNECTING":
            _S.connection = "CONNECTING"
            _S.subscribed = False
        else:
            if _S.connection == "CONNECTED":
                _S.disconnected_at = now
            _S.connection = "DISCONNECTED"
            _S.subscribed = False


# ------------------------------------------------------------ public API
def quote(symbol: str | None = None) -> dict[str, Any] | None:
    """Feed-shaped quote for the desk. ``price`` is the mid, never ``last``."""
    state = _state(symbol)
    now = _now_ms()
    with _S.lock:
        tick = state.tick
    if tick is None:
        tick = fetch_quote(state.symbol)  # cold start: one REST call, then the stream owns it
        if tick is None:
            return None
    status, market = _freshness(now, tick, state)
    price = float(tick["mid"])
    pct = tick.get("day_diff_pct")
    change_pct = float(pct) if pct is not None else 0.0
    prev_close = price / (1 + change_pct / 100) if change_pct not in (0.0, -100.0) else price
    source = str(tick["source"])
    exchange = str(tick["exchange"])
    note_bits = ["Biquote", source] if source else ["Biquote"]
    if exchange:
        note_bits.append(exchange)
    return {
        "price": price,
        "change_pct": round(change_pct, 3),
        "prev_close": round(prev_close, 5),
        "provider": "biquote",
        "ticker": state.symbol,
        "note": " · ".join(note_bits),
        "fetched_at": int(tick["received_at"]),
        "received_at": int(tick["received_at"]),
        "ts": int(tick["ts"]),
        "provider_ts": int(tick["ts"]),
        "provider_age_ms": max(0, now - int(tick["ts"])),
        "cache_age_ms": max(0, now - int(tick["received_at"])),
        "data_status": status,
        "market_state": market,
        "bid": float(tick["bid"]),
        "ask": float(tick["ask"]),
        "mid": price,
        "spread": float(tick["spread"]),
        "source": source,
        "exchange": exchange,
        "provider_stale": bool(tick["provider_stale"]),
    }


def bars(timeframe: str, count: int = 300, symbol: str | None = None) -> dict[str, Any] | None:
    """Closed bars plus the forming bar, in the shape the desk feed returns."""
    tf = timeframe if timeframe in TIMEFRAMES else "1m"
    state = _state(symbol)
    now = _now_ms()

    def _has_bars() -> bool:
        with _S.lock:
            store = state.bars.get(tf)
            return store is not None and bool(store.closed or store.forming)

    if not _has_bars():
        # First paint: wait for one REST history call so the chart is never blank
        # just because the socket is still negotiating.
        lock = _history_lock(state.symbol, tf)
        if lock.acquire(timeout=9):
            try:
                with _S.lock:
                    store = state.bars.get(tf)
                    history_fresh = store is not None and (now - store.history_at) < HISTORY_TTL_MS
                if not _has_bars() and not history_fresh:
                    fetch_history(tf, state.symbol)
            finally:
                lock.release()
        if not _has_bars():
            return None

    with _S.lock:
        store = state.bars.get(tf)
        if store is None:
            return None
        _settle_forming(store, tf, now)
        closed = store.closed[-max(1, count):]
        forming = store.forming
        tick = state.tick
        history_at = store.history_at
        gaps = store.gaps
        from_candle = store.closed_from_candle
        from_tick = store.closed_from_tick

    if not closed and forming is None:
        return None
    status, market = _freshness(now, tick, state)
    received_at = history_at
    if forming is not None:
        received_at = max(received_at, int(forming["received_at"]))
    if tick is not None:
        received_at = max(received_at, int(tick["received_at"]))
    elif history_at and (now - history_at) <= DELAYED_MS:
        # No socket in this process (script, test, REST-only caller) but the bars
        # were just fetched from the provider: real data, not live-streamed.
        status = "DELAYED"
    newest_start = int(forming["t"]) if forming is not None else (int(closed[-1]["t"]) if closed else None)
    return {
        "candles": closed,
        "forming": forming,
        "provider": "biquote",
        "provider_symbol": state.symbol,
        "received_at": received_at,
        "provider_ts": int(tick["ts"]) if tick is not None else newest_start,
        "age_ms": max(0, now - received_at),
        "data_status": status if tick is not None else "OFFLINE",
        "cache_age_ms": 0,
        "market_state": market,
        "gaps": gaps,
        "provenance": {
            "history": "biquote-rest",
            "closed_from_candle": from_candle,
            "closed_from_tick": from_tick,
            "history_at": _iso(history_at),
        },
    }


def _symbol_brief(state: State, now: int) -> dict[str, Any]:
    """Compact per-symbol status for the ``symbols`` map in a snapshot."""
    with _S.lock:
        tick = state.tick
        last_candle_at = state.last_candle_at
        counters = {
            "ticks_total": state.ticks_total,
            "ticks_rejected": state.ticks_rejected,
            "ticks_duplicate": state.ticks_duplicate,
            "ticks_out_of_order": state.ticks_out_of_order,
            "candles_total": state.candles_total,
            "candles_rejected": state.candles_rejected,
        }
    status, market = _freshness(now, tick, state)
    if not enabled():
        status = "OFFLINE"
    return {
        "symbol": state.symbol,
        "data_status": status,
        "market_state": market,
        "last_tick_at": _iso((tick or {}).get("ts")),
        "last_tick_age_ms": max(0, now - int(tick["ts"])) if tick else None,
        "last_candle_at": _iso(last_candle_at),
        "last_candle_interval": state.last_candle_interval,
        "bid": (tick or {}).get("bid"),
        "ask": (tick or {}).get("ask"),
        "mid": (tick or {}).get("mid"),
        "spread": (tick or {}).get("spread"),
        "feed_source": (tick or {}).get("source"),
        "exchange": (tick or {}).get("exchange"),
        "day_diff_pct": (tick or {}).get("day_diff_pct"),
        "provider_stale": (tick or {}).get("provider_stale"),
        "counters": counters,
    }


def snapshot(symbol: str | None = None) -> dict[str, Any]:
    """Everything the UI needs to describe this feed honestly (Phases 7–8).

    Top-level fields describe the requested instrument (the default instrument
    when none is given); ``symbols`` carries every configured instrument.
    """
    now = _now_ms()
    state = _state(symbol)
    with _S.lock:
        tick = state.tick
        connection = _S.connection
        connected_at = _S.connected_at
        disconnected_at = _S.disconnected_at
        reconnects = _S.reconnects
        subscribed = _S.subscribed
        subscribed_at = _S.subscribed_at
        last_error = _S.last_error
        counters = {
            "ticks_total": state.ticks_total,
            "ticks_rejected": state.ticks_rejected,
            "ticks_duplicate": state.ticks_duplicate,
            "ticks_out_of_order": state.ticks_out_of_order,
            "candles_total": state.candles_total,
            "candles_rejected": state.candles_rejected,
        }
        last_candle_at = state.last_candle_at
        last_candle_interval = state.last_candle_interval
        recent = [row for row in state.ticks if now - int(row["ts"]) <= 60_000]
        intervals = {
            tf: {
                "closed": len(state.bars[tf].closed) if tf in state.bars else 0,
                "forming": bool(state.bars[tf].forming) if tf in state.bars else False,
                "gaps": state.bars[tf].gaps if tf in state.bars else 0,
                "history_at": _iso(state.bars[tf].history_at) if tf in state.bars else None,
            }
            for tf in TIMEFRAMES
        }
        symbols_brief = {sym: _symbol_brief(st, now) for sym, st in _SYMBOLS.items()}
    status, market = _freshness(now, tick, state)
    if not enabled():
        status = "OFFLINE"
    return {
        "provider": "biquote",
        "provider_display": "Biquote",
        "docs_url": DOCS_URL,
        "symbol": state.symbol,
        "symbols_configured": list(SYMBOLS),
        "hub_url": HUB_URL,
        "enabled": enabled(),
        "feed_source": (tick or {}).get("source"),
        "exchange": (tick or {}).get("exchange"),
        "description": (tick or {}).get("description"),
        "connection": connection,
        "subscribed": subscribed,
        "subscribed_at": _iso(subscribed_at),
        "connected_at": _iso(connected_at),
        "disconnected_at": _iso(disconnected_at),
        "reconnects": reconnects,
        "last_error": last_error,
        "market_state": market,
        "data_status": status,
        "last_tick_at": _iso((tick or {}).get("ts")),
        "last_tick_age_ms": max(0, now - int(tick["ts"])) if tick else None,
        "last_tick_received_at": _iso((tick or {}).get("received_at")),
        "last_candle_at": _iso(last_candle_at),
        "last_candle_interval": last_candle_interval,
        "last_candle_age_ms": max(0, now - last_candle_at) if last_candle_at else None,
        "bid": (tick or {}).get("bid"),
        "ask": (tick or {}).get("ask"),
        "mid": (tick or {}).get("mid"),
        "spread": (tick or {}).get("spread"),
        "day_diff_pct": (tick or {}).get("day_diff_pct"),
        "provider_stale": (tick or {}).get("provider_stale"),
        "tick_rate_per_min": len(recent),
        "thresholds_ms": {"live": LIVE_MS, "delayed": DELAYED_MS, "stale": STALE_MS},
        "counters": counters,
        "intervals": intervals,
        "symbols": symbols_brief,
        "server_time": _iso(now),
    }


def latest_tick(symbol: str | None = None) -> dict[str, Any] | None:
    """A copy of the accepted tick, for the SSE stream and tests."""
    with _S.lock:
        tick = _state(symbol).tick
        return dict(tick) if tick is not None else None


def tick_number(symbol: str | None = None) -> int:
    """Monotonic counter so a reader can tell a new tick from the same one."""
    with _S.lock:
        return _state(symbol).ticks_total


def provider_ok(symbol: str | None = None) -> bool:
    """True when the adapter holds a tick fresh enough to beat a fallback feed."""
    state = _state(symbol)
    with _S.lock:
        tick = state.tick
    if tick is None:
        return False
    return (_now_ms() - int(tick["ts"])) <= STALE_MS


# ------------------------------------------------------------- hub worker
def _flatten(node: Any, out: list[dict[str, Any]]) -> None:
    """SignalR handlers receive nested argument lists; walk to the objects."""
    if isinstance(node, dict):
        out.append(node)
    elif isinstance(node, (list, tuple)):
        for item in node:
            _flatten(item, out)


def _ticks_from(args: tuple[Any, ...]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for arg in args:
        _flatten(arg, found)
    return [item for item in found if ("bid" in item and "ask" in item)]


def _candles_from(args: tuple[Any, ...]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for arg in args:
        _flatten(arg, found)
    return [item for item in found if "openTime" in item and "close" in item]


class _Worker:
    """Owns the single upstream SignalR connection, with its own event loop."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.Lock()

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        with self._lock:
            if self.running():
                return False
            _STOP.clear()
            self._thread = threading.Thread(target=self._run, name="biquote-signalr", daemon=True)
            _S.worker_started_at = _now_ms()
            self._thread.start()
            return True

    def stop(self, timeout: float = 5.0) -> bool:
        _STOP.set()
        loop = self._loop
        if loop is not None:
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(self._cancel_all)
        thread = self._thread
        if thread is not None:
            thread.join(timeout=timeout)
        with self._lock:
            self._thread = None
        _set_connection("DISCONNECTED")
        return thread is not None and not thread.is_alive()

    def _cancel_all(self) -> None:
        loop = self._loop
        if loop is None:
            return
        for task in asyncio.all_tasks(loop):
            task.cancel()

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._main())
        except Exception as exc:  # pragma: no cover - last-resort guard
            _record_error(f"worker: {type(exc).__name__}: {exc}")
        finally:
            try:
                pending = [task for task in asyncio.all_tasks(loop) if not task.done()]
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                pass
            loop.close()
            self._loop = None
            _set_connection("DISCONNECTED")

    async def _main(self) -> None:
        backoff = 1.0
        while not _STOP.is_set():
            try:
                await self._session()
                backoff = 1.0
            except asyncio.CancelledError:
                break
            except Exception as exc:
                _record_error(f"{type(exc).__name__}: {exc}")
            _set_connection("DISCONNECTED")
            if _STOP.is_set():
                break
            await asyncio.sleep(backoff + random.uniform(0.0, 0.5))
            backoff = min(backoff * 2, 30.0)

    async def _session(self) -> None:
        try:
            from pysignalr.client import SignalRClient
        except RuntimeError:  # pragma: no cover - only when asyncio is absent
            _record_error("signalr client unavailable")
            await asyncio.sleep(30)
            return

        client = SignalRClient(
            HUB_URL,
            retry_count=0,  # reconnect policy lives here so state stays observable
            connection_timeout=10,
            ping_interval=20,
            max_size=4_000_000,
        )

        async def heartbeat() -> None:
            """REST state probe when the hub is quiet (closed market, dead feed).

            A connected socket is not proof of a live feed, so silence for 20s is
            checked against the provider instead of being assumed healthy.
            """
            while True:
                await asyncio.sleep(30)
                if _STOP.is_set():
                    return
                for sym, state in list(_SYMBOLS.items()):
                    with _S.lock:
                        tick = state.tick
                    if tick is None or (_now_ms() - int(tick["ts"])) > 20_000:
                        await asyncio.to_thread(fetch_quote, sym)

        async def on_open() -> None:
            _set_connection("CONNECTED")
            symbols = list(SYMBOLS)
            await client.send("Subscribe", cast(Any, [symbols]))
            for tf in TIMEFRAMES:
                try:
                    await client.send("SubscribeCandles", cast(Any, [symbols, tf]))
                except Exception as exc:  # one interval failing must not stop the rest
                    _record_error(f"SubscribeCandles {tf}: {type(exc).__name__}: {exc}")
            with _S.lock:
                _S.subscribed = True
                _S.subscribed_at = _now_ms()
            # History and the REST market verdict arrive once per session;
            # afterwards the hub owns the price.
            await asyncio.to_thread(_bootstrap_history)
            asyncio.get_running_loop().create_task(heartbeat())

        async def on_tick(*args: Any) -> None:
            for raw in _ticks_from(args):
                tick = _normalise_tick(raw)
                if tick is None:
                    with _S.lock:
                        _S.ticks_rejected += 1
                    continue
                _ingest_tick(tick)

        async def on_candle(*args: Any) -> None:
            for raw in _candles_from(args):
                _ingest_candle(raw)

        async def on_close() -> None:
            _set_connection("DISCONNECTED")

        async def on_error(*args: Any) -> None:
            _record_error("hub: " + " ".join(str(arg) for arg in args)[:250])

        client.on_open(on_open)
        client.on("ReceiveTick", on_tick)
        client.on("ReceiveCandle", on_candle)
        client.on_close(on_close)
        client.on_error(on_error)

        _set_connection("CONNECTING")
        await client.run()


def _bootstrap_history() -> None:
    """REST history for every symbol and interval, once per connection."""
    for sym in SYMBOLS:
        for tf in TIMEFRAMES:
            if _STOP.is_set():
                return
            lock = _history_lock(sym, tf)
            if not lock.acquire(blocking=False):
                continue
            try:
                fetch_history(tf, sym)
            finally:
                lock.release()


_WORKER = _Worker()


def start() -> bool:
    """Idempotent: at most one upstream connection exists per process."""
    if not enabled():
        return False
    return _WORKER.start()


def stop() -> bool:
    global _CLIENT
    stopped = _WORKER.stop()
    client = _CLIENT
    _CLIENT = None
    if client is not None:
        with contextlib.suppress(Exception):
            client.close()
    return stopped


def running() -> bool:
    return _WORKER.running()
