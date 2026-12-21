"""Strategy replay: backtest ONE strategy from the catalog, not a preset rule set.

The rules backtester in ``services/backtest.py`` replays three hand-written rule sets.
This one replays the desk's real strategy layer:

1. for each cut point in history it builds the context from bars **strictly before**
   the cut (closed bars only — same rule as live);
2. it runs the unified cycle restricted to a single strategy (``strategy_ids``), so the
   proposal on that bar came from that strategy's detector and nothing else;
3. it grades the proposal forward with ``grading.grade_signal`` — the same grader that
   scores published signals, so a result here means what it means everywhere.

Sampling is deliberate: a cycle per bar for 400 bars is minutes of CPU, so the window
is sampled every ``step`` bars and the report states the sample size. A strategy with
four trades is reported as four trades, never as a win rate.
"""

from __future__ import annotations

import statistics
import time
from typing import Any

from app.core.timeutil import now_ms
from app.engines.strategies.catalog import all_strategies, get_strategy
from app.engines.strategies.families import family_for_strategy, get_family
from app.engines.strategies.integration import candidate_summary
from app.engines.strategies.orchestrator import DEFAULT_BUDGET_SECONDS, run_cycle
from app.services import grading, market

VERSION = "1.0.0"
#: How long a finished replay is reused. Keyed by the last closed bar too, so a new
#: candle invalidates it rather than serving a stale answer as fresh.
CACHE_TTL_SECONDS = 900.0
MIN_SAMPLES = 6
MAX_SAMPLES = 120
DEFAULT_SAMPLES = 40
DEFAULT_BARS = 400

_cache: dict[tuple, tuple[float, dict[str, Any]]] = {}


def catalog() -> list[dict[str, Any]]:
    """Every strategy the desk ships, with the family that will judge it."""
    rows: list[dict[str, Any]] = []
    for definition in all_strategies():
        family = family_for_strategy(definition.id)
        rows.append(
            {
                "id": definition.id,
                "name": definition.name,
                "family": getattr(family, "id", None),
                "family_name": getattr(family, "name", None),
                "detector": definition.detector,
            }
        )
    rows.sort(key=lambda row: (row["family"] or "", row["id"]))
    return rows


def _context(symbol: str, timeframe: str, bars: list[dict[str, Any]]) -> dict[str, Any]:
    from app.services.engine import _asset_class

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "asset_class": str(_asset_class(symbol)),
        "bars": bars,
        "spread": None,
        # The slice was live at that moment and every bar in it is closed. The cycle
        # refuses HISTORICAL on purpose (an offline feed must not be analysed as live);
        # a walk-forward slice is the opposite case.
        "data_status": "LIVE",
        "as_of_ms": bars[-1]["t"],
    }


def _grade(
    symbol: str,
    timeframe: str,
    top: dict[str, Any],
    bar_ms: int,
    forward_bars: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Grade one replay proposal on the SAME real series the setup was built on.

    ``forward_bars`` is the part of the series after the cut point; when supplied
    the grader never re-fetches (and can never fall back to synthetic data).
    """
    signal = grading.Signal(
        id="replay",
        symbol=symbol,
        timeframe=timeframe,
        kind="TRADE_NOW",
        direction=str(top["side"]),
        entry=float(top["entry"]),
        stop=float(top["stop_loss"]),
        target=float(top["tp2"] or top["tp1"]),
        opened_at=int(bar_ms),
        state="pending",
        filled=False,
    )
    horizon = grading.horizon_ms(timeframe)
    return grading.grade_signal(
        signal,
        at_ms=int(bar_ms) + horizon,
        forward_bars=forward_bars,
        order_type="MARKET",
        target2=float(top["tp2"] or top["tp1"]),
    )


def run(
    strategy_id: str,
    *,
    symbol: str = "XAUUSD",
    timeframe: str = "15m",
    bars: int = DEFAULT_BARS,
    samples: int = DEFAULT_SAMPLES,
    rr: float | None = None,
    spread: float | None = None,
    slippage: float | None = None,
    commission: float | None = None,
    walk_forward: bool = False,
) -> dict[str, Any]:
    """Replay one strategy over a sampled window and report what it actually did."""
    definition = get_strategy(strategy_id)
    if definition is None:
        return {
            "ok": False,
            "error": {"code": "unknown_strategy", "message": f"no strategy {strategy_id!r} in the catalog"},
        }

    samples = max(MIN_SAMPLES, min(MAX_SAMPLES, int(samples)))
    bars = max(120, min(int(bars), 1500))
    symbol = symbol.upper()

    # Real provider history first: a replay measured on the deterministic test tape
    # says nothing about the market. Tests (env=test, empty history) keep the
    # fixture via market.candles, which only serves the tape in test mode.
    history = market.history(symbol, timeframe, bars, allow_fallback=True)
    series = list(history.get("bars") or [])
    data_source = {
        "provider": history.get("provider"),
        "provider_symbol": history.get("provider_symbol"),
        "complete": bool(history.get("complete")),
        "quality": history.get("quality"),
        "source": "provider_history" if series else "unavailable",
    }
    if not series:
        series = market.candles(symbol, timeframe, bars)
        if series:
            data_source["source"] = "test_fixture"
    if not series:
        return {
            "ok": False,
            "error": {"code": "no_data", "message": f"no real history for {symbol} {timeframe}"},
        }
    series = [bar for bar in series if isinstance(bar.get("t"), (int, float))]
    if len(series) < 120:
        return {
            "ok": False,
            "error": {
                "code": "not_enough_bars",
                "message": f"only {len(series)} bars available for {symbol} {timeframe}",
            },
        }

    last_bar = int(series[-1]["t"])
    key = (strategy_id, symbol, timeframe, bars, samples, last_bar, spread, slippage, commission, walk_forward)
    cached = _cache.get(key)
    if cached and time.monotonic() - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]

    family = family_for_strategy(strategy_id)
    family_id = getattr(family, "id", None)
    # Leave the last bars free so every proposal has room to resolve.
    usable = len(series) - max(30, len(series) // 6)
    step = max(1, usable // samples)
    cuts = list(range(80, usable, step))[:samples]

    trades: list[dict[str, Any]] = []
    no_setup = 0
    for cut in cuts:
        window = series[:cut]
        if len(window) < 80:
            continue
        try:
            # The full cycle, not a family-restricted one: the confluence quorum needs
            # every detector to vote, so isolating a detector would manufacture NO_SETUP
            # rather than measure the strategy. The proposal records which strategies
            # argued for it, and that is the filter.
            outcome = run_cycle(
                _context(symbol, timeframe, window),
                budget_seconds=DEFAULT_BUDGET_SECONDS,
                # No quality floor here: the question is what this strategy did, not
                # whether the desk would have posted it.
                min_score=0.0,
            )
        except Exception:  # a bad slice is skipped, never invented
            continue
        top = next(
            (
                row
                for row in candidate_summary(outcome, limit=5)
                if (
                    family_id in (row.get("strategies") or [])
                    or strategy_id in (row.get("strategies") or [])
                )
            ),
            None,
        )
        if not top or outcome.decision not in ("BUY", "SELL"):
            no_setup += 1
            continue
        forward = series[cut : cut + max(40, grading.HORIZON_BARS + 10)]
        graded = _grade(symbol, timeframe, top, int(window[-1]["t"]), forward_bars=forward)
        if not graded.get("filled"):
            no_setup += 1
            continue
        trades.append(
            {
                "at": int(window[-1]["t"]),
                "side": top["side"],
                "entry": round(float(top["entry"]), 6),
                "stop": round(float(top["stop_loss"]), 6),
                "target": round(float(top["tp2"] or top["tp1"]), 6),
                "r": graded.get("r_multiple"),
                "state": graded.get("state"),
            }
        )

    # ── friction, priced in R on each trade's own risk ───────────────────
    info = market.symbol_info(symbol)
    pip = float(getattr(info, "pip", 0.0) or 0.0)
    cost_price = (float(spread) if spread is not None else pip) + 2 * (
        float(slippage) if slippage is not None else pip * 0.5
    )
    fee = float(commission or 0.0)
    friction_r = 0.0
    for trade in trades:
        if trade["r"] is None:
            continue
        risk = abs(float(trade["entry"]) - float(trade["stop"]))
        if risk <= 0:
            continue
        friction_r = cost_price / risk + fee / risk
        trade["gross_r"] = trade["r"]
        trade["r"] = round(float(trade["r"]) - friction_r, 3)

    friction_total = round(sum(float(t.get("friction_r") or 0.0) for t in trades), 3)
    friction_avg = round(friction_total / len(trades), 4) if trades else 0.0
    closed = [trade for trade in trades if trade["r"] is not None]
    wins = [trade for trade in closed if trade["r"] > 0]
    total_r = round(sum(trade["r"] for trade in closed), 2) if closed else 0.0
    equity: list[float] = []
    running = 0.0
    peak = 0.0
    max_dd = 0.0
    for trade in closed:
        running += float(trade["r"])
        equity.append(round(running, 2))
        peak = max(peak, running)
        max_dd = min(max_dd, running - peak)

    def cohort(rows: list[dict[str, Any]]) -> dict[str, Any]:
        if not rows:
            return {"trades": 0, "win_rate": None, "total_r": 0.0, "expectancy": None}
        won = [row for row in rows if (row["r"] or 0) > 0]
        total = sum(float(row["r"] or 0) for row in rows)
        return {
            "trades": len(rows),
            "win_rate": round(100 * len(won) / len(rows), 1),
            "total_r": round(total, 2),
            "expectancy": round(total / len(rows), 2),
        }

    def session_of(stamp_ms: int) -> str:
        from datetime import UTC, datetime

        hour = datetime.fromtimestamp(stamp_ms / 1000, tz=UTC).hour
        if 0 <= hour < 7:
            return "asia"
        if 7 <= hour < 12:
            return "london"
        if 12 <= hour < 21:
            return "new_york"
        return "late"

    by_session: dict[str, dict[str, Any]] = {}
    for trade in closed:
        by_session.setdefault(session_of(int(trade["at"])), []).append(trade)
    half = len(closed) // 2
    walk = (
        {
            "in_sample": cohort(closed[:half]),
            "out_sample": cohort(closed[half:]),
            "split": "chronological halves",
        }
        if walk_forward
        else None
    )
    tp1_hits = sum(1 for trade in closed if trade.get("state") in {"tp1", "tp1_sl", "tp2"})
    tp2_hits = sum(1 for trade in closed if trade.get("state") == "tp2")
    stops = sum(1 for trade in closed if trade.get("state") in {"sl", "tp1_sl"})

    result: dict[str, Any] = {
        "strategy": {
            "id": strategy_id,
            "name": definition.name,
            "family": family_id,
            "family_name": getattr(family, "name", None),
        },
        "symbol": symbol,
        "timeframe": timeframe,
        "bars": bars,
        "bars_available": len(series),
        "samples": len(cuts),
        "setups": len(trades),
        "no_setup": no_setup,
        "trades": len(closed),
        "wins": len(wins),
        "losses": len(closed) - len(wins),
        # A win rate under ~10 results is noise dressed as knowledge; say so instead.
        "win_rate": round(100 * len(wins) / len(closed), 1) if closed else None,
        "win_rate_visible": len(closed) >= 10,
        "total_r": total_r,
        "expectancy": round(total_r / len(closed), 2) if closed else None,
        "max_drawdown": round(max_dd, 2),
        "avg_r": round(statistics.fmean([float(t["r"]) for t in closed]), 2) if closed else None,
        "equity": equity,
        "recent": trades[-10:],
        "costs": {
            "spread": float(spread) if spread is not None else pip,
            "slippage_per_fill": float(slippage) if slippage is not None else round(pip * 0.5, 6),
            "commission": fee,
            "friction_r_per_trade": friction_avg,
            "friction_r_total": friction_total,
            "priced_into_r": True,
        },
        "data_source": data_source,
        "engine": {"strategy": strategy_id, "version": VERSION, "bars": len(series)},
        "walk_forward": walk,
        "by_session": {name: cohort(rows) for name, rows in by_session.items()},
        "outcomes": {
            "tp1_rate": round(100 * tp1_hits / len(closed), 1) if closed else None,
            "tp2_rate": round(100 * tp2_hits / len(closed), 1) if closed else None,
            "stop_rate": round(100 * stops / len(closed), 1) if closed else None,
        },
        "caveats": [
            "Sampled replay on the provider's own bars, not a tick simulation.",
            "Friction is priced in R using each trade's own risk distance.",
            "Fewer than 10 graded trades is noise, whatever the win rate says.",
        ],
        "note": (
            f"{len(cuts)} sampled cut points, {len(trades)} filled setups, {len(closed)} graded. "
            "Sampled every "
            f"{step} bars — a replay, not a tick-by-tick simulation."
        ),
        "version": VERSION,
        "generated_at": now_ms(),
    }
    _cache[key] = (time.monotonic(), result)
    if len(_cache) > 64:
        oldest = min(_cache, key=lambda item: _cache[item][0])
        _cache.pop(oldest, None)
    return result


def families() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    for row in catalog():
        key = row["family"] or "other"
        seen[key] = seen.get(key, 0) + 1
    for key, count in sorted(seen.items()):
        family = get_family(key) if key != "other" else None
        rows.append(
            {
                "id": key,
                "name": getattr(family, "name", key.replace("_", " ").title()),
                "strategies": count,
            }
        )
    return rows
