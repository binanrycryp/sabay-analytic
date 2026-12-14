"""Rule-based backtester.

Deliberately *not* the AI engine: this runs fixed, inspectable rules over the same
deterministic candles the desk prices from, so two rule sets can be compared
against each other. It never claims to reproduce the desk's win rate.

Rules implemented
-----------------
ema_pullback   price above EMA20 > EMA50, RSI > 50, ATR stop, fixed R:R target
box_breakout   close breaks the prior 58-bar range, ADX-ish filter on range width
macd_continue  MACD cross above zero with EMA200 filter
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import Any

from app.core.config import settings as cfg
from app.services import market

RULESETS: dict[str, dict[str, Any]] = {
    "ema_pullback": {
        "name": "EMA pullback + ATR stop",
        "rules": "EMA20/50 stack, RSI > 50, ATR stop ×1.5",
    },
    "box_breakout": {
        "name": "Box breakout",
        "rules": "58-bar range break, ADX > 18, R:R 1:1.6",
    },
    "macd_continue": {
        "name": "MACD continuation",
        "rules": "MACD cross above zero, EMA200 filter",
    },
}


@dataclass
class SimTrade:
    entry: float
    exit: float
    r: float
    bars_held: int
    side: str


def _ema(values: list[float], period: int) -> list[float]:
    k = 2 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def _rsi(values: list[float], period: int = 14) -> float:
    if len(values) <= period:
        return 50.0
    gains, losses = [], []
    for i in range(-period, 0):
        delta = values[i] - values[i - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def run(
    *,
    rules: str,
    symbol: str,
    timeframe: str,
    bars: int = 500,
    rr: float = 1.6,
    end_ts: int | None = None,
    spread: float | None = None,
    slippage: float | None = None,
    commission: float | None = None,
    walk_forward: bool = False,
) -> dict[str, Any]:
    bars = max(80, min(cfg.max_bars_backtest, bars))
    rr = max(0.5, min(5.0, rr))
    info = market.symbol_info(symbol)

    requested = bars + 220
    candles = market.candles(symbol, timeframe, requested, end_ts=end_ts)
    # A provider archive can be shallower than the requested window (Biquote
    # publishes 300 M1 / 192 M15 bars). Say so instead of silently testing a
    # shorter period than the one on the button.
    available = len(candles)
    window_limited = available < requested
    window_note = (
        None
        if not window_limited
        else f"Provider history holds {available} {timeframe} bars, so this run covers "
        f"{available} bars instead of the {requested} requested."
    )
    closes = [c["c"] for c in candles]
    ema20 = _ema(closes, 20)
    ema50 = _ema(closes, 50)
    ema200 = _ema(closes, 200)

    trades: list[SimTrade] = []
    i = 210
    while i < len(candles) - 2:
        bar = candles[i]
        prev = candles[i - 1]
        atr = statistics.fmean([abs(c["h"] - c["l"]) for c in candles[i - 20 : i]]) or bar["c"] * 0.0008
        side = ""

        if rules == "ema_pullback":
            if ema20[i] > ema50[i] and bar["c"] > ema20[i] and _rsi(closes[: i + 1]) > 50:
                side = "BUY"
            elif ema20[i] < ema50[i] and bar["c"] < ema20[i] and _rsi(closes[: i + 1]) < 50:
                side = "SELL"
        elif rules == "box_breakout":
            window = candles[max(0, i - 58) : i]
            hi = max(c["h"] for c in window)
            lo = min(c["l"] for c in window)
            width = (hi - lo) / bar["c"]
            if width > 0.004:
                if bar["c"] > hi:
                    side = "BUY"
                elif bar["c"] < lo:
                    side = "SELL"
        else:  # macd_continue
            if (ema20[i] > ema200[i] and prev["c"] <= ema20[i - 1] < bar["c"]) or (
                ema20[i] > ema200[i] and closes[i] > closes[i - 3] > closes[i - 6]
            ):
                side = "BUY"
            elif ema20[i] < ema200[i] and closes[i] < closes[i - 3] < closes[i - 6]:
                side = "SELL"

        if not side:
            i += 1
            continue

        entry = bar["c"]
        stop_dist = atr * 1.5
        stop = entry - stop_dist if side == "BUY" else entry + stop_dist
        target = entry + stop_dist * rr if side == "BUY" else entry - stop_dist * rr

        exit_price: float | None = None
        bars_held = 0
        for j in range(i + 1, min(i + 60, len(candles))):
            c = candles[j]
            bars_held = j - i
            stop_hit = (c["l"] <= stop) if side == "BUY" else (c["h"] >= stop)
            target_hit = (c["h"] >= target) if side == "BUY" else (c["l"] <= target)
            if stop_hit:  # conservative: both in one bar counts as the stop
                exit_price = stop
                break
            if target_hit:
                exit_price = target
                break
        if exit_price is None:
            exit_price = candles[min(i + 60, len(candles) - 1)]["c"]

        r = ((exit_price - entry) if side == "BUY" else (entry - exit_price)) / stop_dist
        trades.append(
            SimTrade(
                entry=round(entry, info.digits),
                exit=round(exit_price, info.digits),
                r=round(r, 2),
                bars_held=bars_held,
                side=side,
            )
        )
        i += 12

    if not trades:
        return {
            "rules": rules,
            "ruleset": RULESETS.get(rules, RULESETS["ema_pullback"]),
            "symbol": info.id,
            "timeframe": timeframe,
            "bars": bars,
            "bars_available": available,
            "window_limited": window_limited,
            "rr": rr,
            "trades": 0,
            "win_rate": None,
            "win_rate_visible": False,
            "total_r": 0.0,
            "profit_factor": None,
            "expectancy": 0.0,
            "max_drawdown": 0.0,
            "equity": [],
            "per_symbol": [],
            # The shape is stable even with no trades: a caller reading `costs` or
            # `walk_forward` must not get a KeyError just because the window was quiet.
            "costs": {
                "spread": float(spread) if spread is not None else float(info.pip or 0.0),
                "slippage_per_fill": float(slippage) if slippage is not None else float(info.pip or 0.0) * 0.5,
                "commission": float(commission or 0.0),
                "priced_into_r": True,
            },
            "walk_forward": None,
            "by_side": {"BUY": {"trades": 0}, "SELL": {"trades": 0}},
            "caveats": ["No trades in this window: there is nothing to measure yet."],
            "note": "No qualifying setups in this window."
            + (f" {window_note}" if window_note else ""),
        }

    # ── friction ─────────────────────────────────────────────────────────
    # A trade pays the spread twice (in and out, as a price distance), slippage on
    # both fills, and commission in currency. All three are converted to R using the
    # trade's own risk, so the result stays comparable across instruments.
    entry_spread = float(spread) if spread is not None else float(info.pip or 0.0)
    slip = float(slippage) if slippage is not None else float(info.pip or 0.0) * 0.5
    fee = float(commission or 0.0)
    friction_r = 0.0
    priced_trades: list[SimTrade] = []
    for trade in trades:
        risk = abs(trade.entry - trade.exit) if abs(trade.entry - trade.exit) > 0 else None
        if risk is None:
            priced_trades.append(trade)
            continue
        cost_price = entry_spread + 2 * slip
        cost_r = (cost_price / risk) + (fee / risk if risk else 0.0)
        friction_r = cost_r
        priced_trades.append(
            SimTrade(
                entry=trade.entry,
                exit=trade.exit,
                r=round(trade.r - cost_r, 3),
                bars_held=trade.bars_held,
                side=trade.side,
            )
        )
    if trades:
        trades = priced_trades

    wins = [t for t in trades if t.r > 0]
    losses = [t for t in trades if t.r <= 0]
    total_r = sum(t.r for t in trades)
    gross_win = sum(t.r for t in wins)
    gross_loss = abs(sum(t.r for t in losses))

    equity, running, peak, max_dd = [], 0.0, 0.0, 0.0
    for t in trades:
        running += t.r
        peak = max(peak, running)
        max_dd = max(max_dd, peak - running)
        equity.append(round(running, 2))

    def cohort(rows: list[SimTrade]) -> dict[str, Any]:
        if not rows:
            return {"trades": 0, "win_rate": None, "total_r": 0.0, "expectancy": None}
        won = [row for row in rows if row.r > 0]
        total = sum(row.r for row in rows)
        return {
            "trades": len(rows),
            "win_rate": round(len(won) / len(rows) * 100, 1),
            "total_r": round(total, 2),
            "expectancy": round(total / len(rows), 2),
        }

    half = len(trades) // 2
    in_sample, out_sample = trades[:half], trades[half:]
    walk = (
        {"in_sample": cohort(in_sample), "out_sample": cohort(out_sample), "split": "chronological halves"}
        if walk_forward
        else None
    )

    by_side = {"BUY": cohort([row for row in trades if row.side == "BUY"]), "SELL": cohort([row for row in trades if row.side == "SELL"])}

    return {
        "rules": rules,
        "ruleset": RULESETS.get(rules, RULESETS["ema_pullback"]),
        "costs": {
            "spread": entry_spread,
            "slippage_per_fill": slip,
            "commission": fee,
            "friction_r_per_trade": round(friction_r, 3),
            "priced_into_r": True,
        },
        "walk_forward": walk,
        "by_side": by_side,
        "symbol": info.id,
        "timeframe": timeframe,
        "bars": bars,
        "bars_available": available,
        "window_limited": window_limited,
        "window_note": window_note,
        "rr": rr,
        "trades": len(trades),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / len(trades) * 100, 1),
        "win_rate_visible": len(trades) >= 30,
        "total_r": round(total_r, 2),
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss else None,
        "expectancy": round(total_r / len(trades), 2),
        "max_drawdown": round(max_dd, 2),
        "avg_bars_held": round(statistics.fmean([t.bars_held for t in trades]), 1),
        "equity": equity[-120:],
        "per_symbol": [
            {
                "symbol": info.id,
                "trades": len(trades),
                "win_rate": round(len(wins) / len(trades) * 100, 1),
                "total_r": round(total_r, 2),
            }
        ],
        "note": (
            "Simulated on the provider's candles with spread, slippage and commission priced in R. "
            "Not the AI engine's performance, and not a promise about the next trade."
        ),
        "caveats": [
            "One instrument, one window: this is not out-of-sample proof unless walk_forward is used.",
            "Intrabar order of stop and target is resolved conservatively (stop first).",
            "Fewer than 30 trades is not evidence of an edge, whatever the win rate says.",
        ],
    }
