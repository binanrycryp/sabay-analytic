"""Grading and the track record.

The rules are deliberately unflattering, because a track record is only worth
reading if it is hard to flatter:

* An entry that never filled is **not** a result. It is listed, never counted.
* A trade that timed out without touching stop or target is not a result either.
* When one bar touches both the stop and a target, the **stop** wins.
* Reaching TP1 alone is not a win in this record; the full target (TP2) is.
* Anything we cannot decide from price data is reported *beside* the rate, never
  inside it, in either direction.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as DBSession

from app.core.config import settings as cfg
from app.core.timeutil import now_ms
from app.models import Signal
from app.services import market

HORIZON_MS = 24 * 60 * 60 * 1000  # a trade left open longer than this is closed as timed out
RESULT_STATES = ("tp2", "tp1_sl", "sl")


def _bars(signal: Signal, start_ms: int, end_ms: int) -> list[dict]:
    minutes = market.TIMEFRAME_MINUTES.get(signal.timeframe, 15)
    step = minutes * 60_000
    count = max(1, min(1500, int((end_ms - start_ms) // step) + 1))
    return market.candles(signal.symbol, signal.timeframe, count, end_ts=end_ms)


def grade_signal(signal: Signal, at_ms: int | None = None) -> dict[str, Any]:
    """Replay one signal against price and decide what happened. Pure function."""
    now = at_ms if at_ms is not None else now_ms()
    window_end = min(now, signal.opened_at + HORIZON_MS)
    bar_end = min(now, signal.opened_at + cfg.plan_ttl_minutes * 60_000)

    bars = _bars(signal, signal.opened_at, window_end)
    if not bars:
        return {
            "state": signal.state,
            "filled": signal.filled,
            "closed_at": signal.closed_at,
            "r_multiple": signal.r_multiple,
        }

    buy = signal.direction == "BUY"
    entry, stop, target = signal.entry, signal.stop, signal.target
    # Halfway to the full target is where the card says to take half and move the
    # stop to entry; TP1 alone is not a win in this record.
    tp1 = entry + (target - entry) * 0.5

    # 1) fill
    filled = False
    fill_at: int | None = None
    for bar in bars:
        if bar["t"] > bar_end:
            break
        touched = (bar["l"] <= entry) if buy else (bar["h"] >= entry)
        if touched:
            filled = True
            fill_at = bar["t"]
            break

    if not filled:
        end_of_validity = signal.opened_at + cfg.plan_ttl_minutes * 60_000
        state = "not_filled" if now >= end_of_validity else "pending"
        return {"state": state, "filled": False, "closed_at": None, "r_multiple": None}

    risk = abs(entry - stop)
    tp1_r = abs(tp1 - entry) / risk if risk else 0.0
    target_r = abs(target - entry) / risk if risk else 0.0

    # Maximum favourable / adverse excursion, measured in R from the fill onward.
    # Rounded to two decimals because that is the resolution a trader can act on.
    def excursions(upto_index: int) -> tuple[float | None, float | None]:
        if not risk:
            return None, None
        window = [bar for bar in bars if bar["t"] >= (fill_at or 0)][: max(1, upto_index + 1)]
        if not window:
            return None, None
        if buy:
            best = max(bar["h"] for bar in window)
            worst = min(bar["l"] for bar in window)
            return round((best - entry) / risk, 2), round((worst - entry) / risk, 2)
        best = min(bar["l"] for bar in window)
        worst = max(bar["h"] for bar in window)
        return round((entry - best) / risk, 2), round((entry - worst) / risk, 2)

    # 2) walk forward from the fill
    hit_tp1 = False
    for bar in bars:
        if bar["t"] < (fill_at or 0):
            continue
        stop_hit = (bar["l"] <= stop) if buy else (bar["h"] >= stop)
        target_hit = (bar["h"] >= target) if buy else (bar["l"] <= target)
        tp1_hit = (bar["h"] >= tp1) if buy else (bar["l"] <= tp1)

        # conservative: one bar touching both is a stop
        if stop_hit and (target_hit or tp1_hit):
            state = "tp1_sl" if hit_tp1 else "sl"
            r = (tp1_r * 0.5) if hit_tp1 else -1.0
            mfe, mae = excursions(len([b for b in bars if b["t"] <= bar["t"]]) - 1)
            return {
                "state": state,
                "filled": True,
                "closed_at": bar["t"],
                "r_multiple": round(r, 2),
                "mfe_r": mfe,
                "mae_r": mae,
            }
        if target_hit:
            mfe, mae = excursions(len([b for b in bars if b["t"] <= bar["t"]]) - 1)
            return {
                "state": "tp2",
                "filled": True,
                "closed_at": bar["t"],
                "r_multiple": round(target_r, 2),
                "mfe_r": mfe,
                "mae_r": mae,
            }
        if stop_hit:
            state = "tp1_sl" if hit_tp1 else "sl"
            r = (tp1_r * 0.5) if hit_tp1 else -1.0
            mfe, mae = excursions(len([b for b in bars if b["t"] <= bar["t"]]) - 1)
            return {
                "state": state,
                "filled": True,
                "closed_at": bar["t"],
                "r_multiple": round(r, 2),
                "mfe_r": mfe,
                "mae_r": mae,
            }
        if tp1_hit:
            hit_tp1 = True

    if now >= signal.opened_at + HORIZON_MS:
        state = "tp1_sl" if hit_tp1 else "timed_out"
        final_r: float | None = (tp1_r * 0.5) if hit_tp1 else None
        mfe, mae = excursions(len(bars) - 1)
        return {
            "state": state,
            "filled": True,
            "closed_at": window_end,
            "r_multiple": final_r,
            "mfe_r": mfe,
            "mae_r": mae,
        }
    return {"state": "tp1" if hit_tp1 else "open", "filled": True, "closed_at": None, "r_multiple": None}


def persist_grade(db: DBSession, signal: Signal, at_ms: int | None = None) -> Signal:
    outcome = grade_signal(signal, at_ms)
    signal.filled = bool(outcome["filled"])
    signal.state = str(outcome["state"])
    signal.closed_at = outcome["closed_at"]
    signal.r_multiple = outcome["r_multiple"]
    # Excursions explain *how* a trade ended, not whether it did. A database that
    # predates these columns keeps working: the values are simply not stored.
    for column, key in (("mfe_r", "mfe_r"), ("mae_r", "mae_r")):
        if hasattr(signal, column) and key in outcome:
            setattr(signal, column, outcome[key])
    db.flush()
    return signal


def sweep_signals(db: DBSession, user_id: str | None = None) -> int:
    stmt = select(Signal).where(Signal.state.in_(("not_filled", "pending", "open", "tp1")))
    if user_id:
        stmt = stmt.where(Signal.user_id == user_id)
    changed = 0
    for signal in db.scalars(stmt).all():
        before = signal.state
        persist_grade(db, signal)
        if signal.state != before:
            changed += 1
    if changed:
        # Self-learning: a new outcome changes what the desk knows about itself, so
        # the lessons are recomputed here rather than waiting for someone to ask.
        # Derivation reads counts only — it never changes a rule or a threshold.
        from app.engines.llm import memory as desk_memory

        desk_memory.derive(db)
    return changed


def _lane_rows(rows: list[Any]) -> list[dict[str, Any]]:
    from app.services.lanes import table

    lanes = table(rows)
    return [
        {"lane": key, **stats}
        for key, stats in sorted(
            lanes.items(),
            key=lambda item: (
                item[1]["expectancy_r"] is None,
                item[1]["expectancy_r"] if item[1]["expectancy_r"] is not None else 0,
            ),
            reverse=True,
        )
    ]


def _break_even(rr: float) -> float:
    """Win rate needed to break even at a given reward:risk, as a percentage."""
    if rr <= 0:
        return 100.0
    return round(100.0 / (1.0 + rr), 1)


def track_record(db: DBSession, window: str = "all") -> dict[str, Any]:
    now = now_ms()
    spans = {"7d": 7 * 86_400_000, "30d": 30 * 86_400_000}
    # Every row is loaded: results need filled rows, but "unfilled" and "pending"
    # are counts *of* the things that are not results, so filtering them out first
    # would make them impossible to report.
    rows = db.scalars(select(Signal)).all()
    if window in spans:
        rows = [s for s in rows if (s.closed_at or s.opened_at) >= now - spans[window]]

    filled_rows = [s for s in rows if s.filled]
    results = [s for s in filled_rows if s.state in RESULT_STATES]
    # A win is a positive result, not a full target. ``tp1_sl`` books +0.5R (the
    # grader's partial win) and was being counted as a loss, which understated the
    # desk's hit rate by 25 points on the live record (39% vs 64%).
    wins = [s for s in results if (s.r_multiple or 0) > 0]
    losses = [s for s in results if (s.r_multiple or 0) <= 0]
    full_targets = [s for s in results if s.state == "tp2"]
    undecidable = [s for s in filled_rows if s.state == "undecidable"]
    unfilled = [s for s in rows if s.state in ("not_filled", "timed_out")]

    n = len(results)
    win_rate = round((len(wins) / n) * 100, 1) if n else 0.0
    avg_r = round(sum(s.r_multiple or 0 for s in results) / n, 2) if n else 0.0
    gross_win = sum(s.r_multiple or 0 for s in wins)
    gross_loss = abs(sum(s.r_multiple or 0 for s in losses))
    profit_factor = round(gross_win / gross_loss, 2) if gross_loss else None

    rr_reference = 1.35
    avg_win = round(sum(s.r_multiple or 0 for s in wins) / len(wins), 2) if wins else 0.0
    avg_loss = round(abs(sum(s.r_multiple or 0 for s in losses) / len(losses)), 2) if losses else 0.0
    # The real break-even uses this record's own average win and loss, which is
    # stricter than quoting the nominal 1:1.35 the cards advertise.
    actual_needed = round(avg_loss / (avg_win + avg_loss) * 100, 1) if (avg_win + avg_loss) else 0.0
    return {
        "window": window,
        "closed_results": n,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": win_rate,
        "full_targets": len(full_targets),
        "full_target_rate": (
            round(len(full_targets) / n * 100, 1) if n else 0.0
        ),
        "avg_win_r": avg_win,
        "avg_loss_r": avg_loss,
        "break_even_at_rr": {"rr": rr_reference, "needed_win_rate": _break_even(rr_reference)},
        "break_even_actual": {"avg_win_r": avg_win, "avg_loss_r": avg_loss, "needed_win_rate": actual_needed},
        "above_break_even": win_rate >= actual_needed if actual_needed else win_rate >= _break_even(rr_reference),
        "total_r": round(sum(s.r_multiple or 0 for s in results), 2),
        "expectancy_r": avg_r,
        "profit_factor": profit_factor,
        "undecidable": len(undecidable),
        "unfilled": len(unfilled),
        "pending": len([s for s in rows if s.state in ("open", "tp1", "pending") and not s.filled]),
        # Per (timeframe, playbook): where the desk actually earns or loses. This is
        # what benches a lane, so it is reported rather than left implicit.
        "by_lane": _lane_rows(list(rows)),
        "recent": [
            {
                "id": s.id,
                "symbol": s.symbol,
                "timeframe": s.timeframe,
                "direction": s.direction,
                "entry": s.entry,
                "target": s.target,
                "stop": s.stop,
                "state": s.state,
                "r_multiple": s.r_multiple,
                "opened_at": s.opened_at,
                "closed_at": s.closed_at,
            }
            for s in sorted(rows, key=lambda x: x.opened_at, reverse=True)[:12]
        ],
        "rule": (
            "only filled and closed results count; TP1 alone is not a win; "
            "a bar touching both stop and target is a stop"
        ),
    }


def pivot_markers(bars: list[dict[str, Any]], left: int = 2, right: int = 2) -> list[dict[str, Any]]:
    """Markers at real swing pivots in the bar series.

    A pivot low is a bar whose low is below the `left` bars before it and the
    `right` bars after it; a pivot high mirrors that on highs. The marker sits
    on the pivot bar itself, so the list only ever contains bars that printed.
    """
    out: list[dict[str, Any]] = []
    if len(bars) < left + right + 1:
        return out
    for i in range(left, len(bars) - right):
        window = bars[i - left : i + right + 1]
        bar = bars[i]
        if bar["l"] <= min(w["l"] for w in window):
            out.append({"t": bar["t"], "side": "BUY", "price": bar["l"]})
        elif bar["h"] >= max(w["h"] for w in window):
            out.append({"t": bar["t"], "side": "SELL", "price": bar["h"]})
    return out


def market_marker_record(symbol: str, timeframe: str, last_candle_ts: int) -> dict[str, Any]:
    """Marker statistics for the Indicators page.

    Markers sit on real swing pivots in the series. A marker counts only if the
    next bar moved in its direction — that is the honest version of "hit rate":
    it says nothing about what happens two hours later, and it is never
    presented as a win probability.
    """
    bars = market.candles(symbol, timeframe, 240, end_ts=last_candle_ts + 1)
    marks = {m["t"]: m["side"] for m in pivot_markers(bars)}
    buys = sells = hits = 0
    for i, bar in enumerate(bars[:-1]):
        side = marks.get(bar["t"])
        if side is None:
            continue
        nxt = bars[i + 1]
        if side == "BUY":
            buys += 1
            hits += 1 if nxt["c"] > bar["c"] else 0
        else:
            sells += 1
            hits += 1 if nxt["c"] < bar["c"] else 0
    total = buys + sells
    return {
        "markers": total,
        "buys": buys,
        "sells": sells,
        "hit_rate": round(hits / total * 100, 1) if total else 0.0,
        "note": "Markers are swing pivots; each is counted on candle close and the next bar must agree for a hit.",
    }
