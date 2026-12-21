"""Replay the structural gate on real provider history and grade every signal.

Read-only measurement harness: fetches real provider history once, saves the series
to a JSON file so before/after comparisons use byte-identical bars, walks cut points
chronologically, calls ``structural.evaluate_any`` with only bars closed at the cut
and an explicit higher-timeframe slice closed at the cut, then grades each gated
signal with ``grading.grade_signal`` on forward bars with costs applied.

Usage:
    .venv/Scripts/python.exe scripts/gate_replay.py --fetch --series-file /tmp/gate_series.json
    .venv/Scripts/python.exe scripts/gate_replay.py --series-file /tmp/gate_series.json --out /tmp/base.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import grading, market, structural

SYMBOLS = ("BTCUSDT", "ETHUSDT", "EURUSD", "XAUUSD", "GBPUSD")
TIMEFRAMES = ("15m", "1h", "4h")
HTF = {"15m": "1h", "1h": "4h", "4h": "1d"}


def fetch_series(count: int = 500) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for symbol in SYMBOLS:
        for timeframe in TIMEFRAMES:
            meta = market.history(symbol, timeframe, count, allow_fallback=True)
            bars = meta.get("bars") or []
            if bars:
                out[f"{symbol}|{timeframe}"] = bars
            htf_tf = HTF[timeframe]
            hmeta = market.history(symbol, htf_tf, 300, allow_fallback=True)
            hbars = hmeta.get("bars") or []
            if hbars:
                out[f"{symbol}|{htf_tf}"] = hbars
    return out


def metrics(trades: list[dict]) -> dict:
    if not trades:
        return {
            "trades": 0,
            "wins": 0,
            "win_rate": None,
            "total_r": 0.0,
            "expectancy": None,
            "profit_factor": None,
            "max_drawdown": 0.0,
            "avg_win_r": None,
            "avg_loss_r": None,
            "states": {},
        }
    rs = [float(t["r"]) for t in trades]
    wins = [r for r in rs if r > 0]
    losses = [r for r in rs if r < 0]
    equity = peak = dd = 0.0
    for r in rs:
        equity += r
        peak = max(peak, equity)
        dd = max(dd, peak - equity)
    states: dict[str, int] = {}
    for t in trades:
        states[t["state"]] = states.get(t["state"], 0) + 1
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    return {
        "trades": len(rs),
        "wins": len(wins),
        "win_rate": round(100 * len(wins) / len(rs), 1),
        "total_r": round(sum(rs), 2),
        "expectancy": round(sum(rs) / len(rs), 2),
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss else None,
        "max_drawdown": round(dd, 2),
        "avg_win_r": round(sum(wins) / len(wins), 2) if wins else None,
        "avg_loss_r": round(sum(losses) / len(losses), 2) if losses else None,
        "states": states,
    }


def replay(series: dict[str, list[dict]], step_bars: int = 2) -> dict:
    trades: list[dict] = []
    scanned = 0
    tiers: dict[str, int] = {}
    per_series: dict[str, dict] = {}
    for symbol in SYMBOLS:
        for timeframe in TIMEFRAMES:
            key = f"{symbol}|{timeframe}"
            bars = series.get(key) or []
            htf_key = f"{symbol}|{HTF[timeframe]}"
            htf_bars = series.get(htf_key) or []
            if len(bars) < 140:
                continue
            step = market.TIMEFRAME_MINUTES[timeframe] * 60_000
            htf_step = market.TIMEFRAME_MINUTES[HTF[timeframe]] * 60_000
            digits = market.symbol_info(symbol).digits
            series_trades: list[dict] = []
            for index in range(120, len(bars) - 2, step_bars):
                history = bars[: index + 1]
                cut_time = int(history[-1]["t"]) + step
                htf_slice = [b for b in htf_bars if int(b["t"]) + htf_step <= cut_time]
                scanned += 1
                setup = structural.evaluate_any(
                    symbol=symbol,
                    timeframe=timeframe,
                    bars=history,
                    digits=digits,
                    price=float(history[-1]["c"]),
                    htf_bars=htf_slice,
                )
                tiers[setup.tier or "none"] = tiers.get(setup.tier or "none", 0) + 1
                if setup.tier != structural.TIER_GATED or not setup.found or setup.card is None:
                    continue
                card = setup.card
                if not card.get("trade_ready", True):
                    continue
                signal = grading.Signal(
                    id="replay",
                    symbol=symbol,
                    timeframe=timeframe,
                    kind="TRADE_NOW",
                    direction=card["direction"],
                    entry=float(card["entry"]),
                    stop=float(card["stop"]),
                    target=float(card["tp1"]),
                    opened_at=cut_time,
                    state="pending",
                    filled=False,
                )
                horizon = grading.horizon_ms(timeframe)
                forward = [
                    b for b in bars[index + 1 :] if int(b["t"]) + step <= cut_time + horizon + step
                ]
                result = grading.grade_signal(
                    signal,
                    at_ms=cut_time + horizon,
                    forward_bars=forward,
                    order_type=card.get("order_type") or "MARKET",
                    apply_costs=True,
                    target2=float(card["tp2"]),
                )
                if not result.get("filled"):
                    continue
                row = {
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "direction": card["direction"],
                    "trigger": card.get("trigger"),
                    "opened_at": cut_time,
                    "entry": card["entry"],
                    "stop": card["stop"],
                    "tp1": card["tp1"],
                    "state": result.get("state"),
                    "r": result.get("r_multiple"),
                    "strength": card.get("strength"),
                    "grade": card.get("grade"),
                    "bar_index": index,
                }
                series_trades.append(row)
                trades.append(row)
            if series_trades:
                per_series[key] = metrics(series_trades)
    overall = metrics(trades)
    by_trigger: dict[str, dict] = {}
    for trigger in sorted({t["trigger"] or "?" for t in trades}):
        by_trigger[trigger] = metrics([t for t in trades if (t["trigger"] or "?") == trigger])
    by_timeframe = {
        tf: metrics([t for t in trades if t["timeframe"] == tf]) for tf in sorted({t["timeframe"] for t in trades})
    }
    by_symbol = {
        sym: metrics([t for t in trades if t["symbol"] == sym]) for sym in sorted({t["symbol"] for t in trades})
    }
    return {
        "overall": overall,
        "by_trigger": by_trigger,
        "by_timeframe": by_timeframe,
        "by_symbol": by_symbol,
        "by_series": per_series,
        "scanned_cuts": scanned,
        "tiers": tiers,
        "trades": trades,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--series-file", default="/tmp/gate_series.json")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--out", default=None)
    parser.add_argument("--step-bars", type=int, default=2)
    args = parser.parse_args()

    path = Path(args.series_file)
    if args.fetch or not path.exists():
        series = fetch_series()
        path.write_text(json.dumps(series), encoding="utf-8")
    else:
        series = json.loads(path.read_text(encoding="utf-8"))
    result = replay(series, step_bars=args.step_bars)
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8")
    summary = {k: result[k] for k in ("overall", "by_trigger", "by_timeframe", "by_symbol", "scanned_cuts", "tiers")}
    print(json.dumps(summary, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
