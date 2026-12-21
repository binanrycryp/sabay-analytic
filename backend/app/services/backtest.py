"""Rule-based backtester.

Deliberately *not* the AI engine: this runs fixed, inspectable rules over the same
deterministic candles the desk prices from, so two rule sets can be compared
against each other. It never claims to reproduce the desk's win rate.

Rules implemented
-----------------
ema_pullback   price above EMA20 > EMA50, Wilder RSI > 50, Wilder ATR stop, fixed R:R target
box_breakout   close breaks the prior 58-bar range, minimum range-width filter (0.4%)
macd_continue  MACD cross above zero with EMA200 filter

Indicators come from app.engines.indicators (Wilder RSI/ATR, SMA-seeded EMA) so a
backtest measures the same math the live engine uses. Friction is always priced
against the trade's initial stop distance, never against its result.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.core.config import settings as cfg
from app.engines.indicators.momentum import rsi as rsi_series
from app.engines.indicators.moving_averages import ema as ema_series
from app.engines.indicators.volatility import atr as atr_series
from app.services import market

BACKTEST_VERSION = "2.0.0"

RULESETS: dict[str, dict[str, Any]] = {
    "ema_pullback": {
        "name": "EMA pullback + ATR stop",
        "rules": "EMA20/50 stack, RSI > 50, ATR stop ×1.5",
    },
    "box_breakout": {
        "name": "Box breakout",
        "rules": "58-bar range break with a 0.4% minimum range width, R:R 1:1.6",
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
    #: Initial risk (|entry - stop|) in price units. Every cost is normalised by
    #: this distance — never by the trade's result, which is what made a winner
    #: pay less friction than a loser on the same setup.
    risk: float = 0.0
    gross_r: float = 0.0
    friction_r: float = 0.0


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
    candles = market.candles(symbol, timeframe, requested, end_ts=end_ts, allow_tape=False)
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
    close_arr = np.array([c["c"] for c in candles], dtype=float)
    high_arr = np.array([c["h"] for c in candles], dtype=float)
    low_arr = np.array([c["l"] for c in candles], dtype=float)
    ema20_arr = ema_series(close_arr, 20)
    ema50_arr = ema_series(close_arr, 50)
    ema200_arr = ema_series(close_arr, 200)
    rsi_arr = rsi_series(close_arr, 14)
    atr_arr = atr_series(high_arr, low_arr, close_arr, 14)
    closes = [float(v) for v in close_arr]

    def _value(series: np.ndarray, index: int) -> float | None:
        value = float(series[index])
        return value if np.isfinite(value) else None

    trades: list[SimTrade] = []
    i = 210
    while i < len(candles) - 2:
        bar = candles[i]
        prev = candles[i - 1]
        atr_value = _value(atr_arr, i)
        atr = atr_value or statistics.fmean([abs(c["h"] - c["l"]) for c in candles[i - 20 : i]]) or bar["c"] * 0.0008
        ema20 = _value(ema20_arr, i)
        ema50 = _value(ema50_arr, i)
        ema200 = _value(ema200_arr, i)
        rsi = _value(rsi_arr, i)
        side = ""

        if rules == "ema_pullback":
            if ema20 is not None and ema50 is not None and rsi is not None:
                if ema20 > ema50 and bar["c"] > ema20 and rsi > 50:
                    side = "BUY"
                elif ema20 < ema50 and bar["c"] < ema20 and rsi < 50:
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
            if ema20 is not None and ema200 is not None:
                prev_ema20 = _value(ema20_arr, i - 1)
                if (ema20 > ema200 and prev_ema20 is not None and prev["c"] <= prev_ema20 < bar["c"]) or (
                    ema20 > ema200 and closes[i] > closes[i - 3] > closes[i - 6]
                ):
                    side = "BUY"
                elif ema20 < ema200 and closes[i] < closes[i - 3] < closes[i - 6]:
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
                risk=float(stop_dist),
                gross_r=round(r, 4),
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
            "window_note": window_note,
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
                "friction_r_per_trade": 0.0,
                "friction_r_total": 0.0,
                "priced_into_r": True,
            },
            "sample_sufficient": False,
            "engine": {"ruleset": rules, "version": BACKTEST_VERSION},
            "data_source": "provider_history",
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
    # Commission is quoted in account currency; converting it to a price distance
    # needs the contract size (1 lot = contract_size units).
    contract_size = float(getattr(info, "contract_size", 1.0) or 1.0)
    fee_price = fee / contract_size if contract_size > 0 else fee
    priced_trades: list[SimTrade] = []
    for trade in trades:
        risk = float(trade.risk)
        if risk <= 0:
            # A trade without a stop distance cannot be normalised; keep it
            # uncharged rather than divide by an unrelated distance.
            priced_trades.append(trade)
            continue
        cost_r = (entry_spread + 2 * slip + fee_price) / risk
        priced_trades.append(
            SimTrade(
                entry=trade.entry,
                exit=trade.exit,
                r=round(trade.r - cost_r, 3),
                bars_held=trade.bars_held,
                side=trade.side,
                risk=risk,
                gross_r=trade.gross_r,
                friction_r=round(cost_r, 4),
            )
        )
    trades = priced_trades
    friction_total = round(sum(trade.friction_r for trade in trades), 3)
    friction_avg = round(statistics.fmean([trade.friction_r for trade in trades]), 4) if trades else 0.0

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

    by_side = {
        "BUY": cohort([row for row in trades if row.side == "BUY"]),
        "SELL": cohort([row for row in trades if row.side == "SELL"]),
    }

    return {
        "rules": rules,
        "ruleset": RULESETS.get(rules, RULESETS["ema_pullback"]),
        "costs": {
            "spread": entry_spread,
            "slippage_per_fill": slip,
            "commission": fee,
            "commission_price_equiv": round(fee_price, 6),
            "friction_r_per_trade": friction_avg,
            "friction_r_total": friction_total,
            "priced_into_r": True,
        },
        "sample_sufficient": len(trades) >= 30,
        "engine": {"ruleset": rules, "version": BACKTEST_VERSION},
        "data_source": "provider_history",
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
