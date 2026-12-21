"""Measure signal quality on real history, walk-forward, no look-ahead.

For every pair and several cut points in the past this script:

1. builds the analysis context from bars **strictly before** the cut point
   (`market.candles(..., end_ts=cut)`, closed bars only);
2. runs the real unified cycle and takes the proposal it would have made;
3. grades that proposal forward with ``grading.grade_signal`` — the same grader that
   scores published signals, so the numbers here mean what they mean everywhere else.

It then reports the same cohort through a set of candidate gates, so a gate is kept
only when it lifts the record instead of shrinking it.

Usage::

    PYTHONPATH=. .venv/Scripts/python.exe scripts/measure_signal_quality.py
"""

from __future__ import annotations

import statistics
import sys
from dataclasses import dataclass
from typing import Any

from app.core.timeutil import now_ms
from app.engines.strategies.integration import candidate_summary
from app.engines.strategies.orchestrator import DEFAULT_BUDGET_SECONDS, run_cycle
from app.services import grading, market
from app.services.engine import _asset_class

SYMBOLS = ("XAUUSD", "BTCUSDT", "ETHUSDT", "EURUSD", "GBPUSD", "NAS100", "USO")
TIMEFRAMES = ("15m", "1h", "4h")
#: How far back to sample, and how many cut points per pair/timeframe.
#: (cut points, bars back, spacing in bars). Spacing keeps windows from being the same
#: market seen 30 times in a row.
WINDOWS = {"15m": (20, 60, 3), "1h": (20, 60, 3), "4h": (16, 40, 2)}
COUNT = 300


@dataclass
class Row:
    symbol: str
    timeframe: str
    decision: str
    side: str
    score: float
    rr: float
    rr_tp2: float
    votes_up: int
    votes_down: int
    independent: int
    confirmations: int
    families: int
    regime: str
    aligned: bool  # side agrees with the regime
    stop_atr: float | None
    validated: bool
    fill_r: str
    filled: bool
    state: str
    r: float | None


def _context(symbol: str, timeframe: str, cut_ms: int) -> dict[str, Any] | None:
    bars = market.candles(symbol, timeframe, COUNT, end_ts=cut_ms, allow_tape=False)
    if not bars:
        return None
    closed = [bar for bar in bars if int(bar["t"]) < cut_ms]
    if len(closed) < 60:
        return None
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "asset_class": str(_asset_class(symbol)),
        "bars": closed,
        "spread": None,
        # The cycle refuses HISTORICAL data on purpose (an offline feed must not be
        # analysed as if it were live). A walk-forward slice is the opposite case:
        # the bars *were* live at the cut point and every one of them is closed, so
        # the slice is labelled the way that moment looked.
        "data_status": "LIVE",
        "as_of_ms": closed[-1]["t"],
    }


def _collect() -> list[Row]:
    rows: list[Row] = []
    now = now_ms()
    for symbol in SYMBOLS:
        for timeframe in TIMEFRAMES:
            steps, back, spacing = WINDOWS[timeframe]
            minutes = market.TIMEFRAME_MINUTES[timeframe]
            for index in range(steps):
                cut = now - (back - index * spacing) * minutes * 60_000
                ctx = _context(symbol, timeframe, cut)
                if ctx is None:
                    continue
                try:
                    outcome = run_cycle(ctx, budget_seconds=DEFAULT_BUDGET_SECONDS)
                except Exception as exc:  # a bad slice must not stop the measurement
                    print(f"  ! {symbol} {timeframe}: {exc}", file=sys.stderr)
                    continue
                top = (candidate_summary(outcome, limit=1) or [None])[0]
                if outcome.decision not in ("BUY", "SELL") or not top:
                    rows.append(
                        Row(
                            symbol=symbol,
                            timeframe=timeframe,
                            decision=outcome.decision,
                            side="-",
                            score=0.0,
                            rr=0.0,
                            rr_tp2=0.0,
                            votes_up=0,
                            votes_down=0,
                            independent=0,
                            confirmations=0,
                            families=0,
                            regime=str(getattr(outcome.regime, "regime", "-")),
                            aligned=False,
                            stop_atr=None,
                            validated=False,
                            fill_r="-",
                            filled=False,
                            state="no_setup",
                            r=None,
                        )
                    )
                    continue
                signal = grading.Signal(
                    id="probe",
                    symbol=symbol,
                    timeframe=timeframe,
                    kind="TRADE_NOW",
                    direction=top["side"],
                    entry=float(top["entry"]),
                    stop=float(top["stop_loss"]),
                    target=float(top["tp2"] or top["tp1"]),
                    opened_at=int(ctx["bars"][-1]["t"]),
                    state="pending",
                    filled=False,
                )
                cut = int(ctx["bars"][-1]["t"])
                horizon = grading.horizon_ms(timeframe)
                forward = market.candles(
                    symbol,
                    timeframe,
                    max(40, grading.HORIZON_BARS + 10),
                    end_ts=cut + horizon,
                    allow_tape=False,
                )
                grade = grading.grade_signal(
                    signal,
                    at_ms=cut + horizon,
                    forward_bars=[bar for bar in forward if int(bar["t"]) > cut],
                    order_type="MARKET",
                )
                regime = str(getattr(outcome.regime, "regime", "-"))
                aligned = (regime == "TRENDING_UP" and top["side"] == "BUY") or (
                    regime == "TRENDING_DOWN" and top["side"] == "SELL"
                )
                atr = top.get("atr")
                stop_atr = abs(float(top["entry"]) - float(top["stop_loss"])) / atr if atr else None
                rows.append(
                    Row(
                        symbol=symbol,
                        timeframe=timeframe,
                        decision=outcome.decision,
                        side=str(top["side"]),
                        score=float(top.get("score") or 0),
                        rr=float(top.get("reward_risk") or 0),
                        rr_tp2=(
                            abs(float(top["tp2"]) - float(top["entry"]))
                            / max(abs(float(top["entry"]) - float(top["stop_loss"])), 1e-12)
                            if top.get("tp2")
                            else 0.0
                        ),
                        votes_up=int((getattr(outcome.confluence, "votes", {}) or {}).get("BULLISH", 0)),
                        votes_down=int((getattr(outcome.confluence, "votes", {}) or {}).get("BEARISH", 0)),
                        independent=len(getattr(outcome.confluence, "independent", []) or []),
                        confirmations=len(top.get("confirmations") or []),
                        families=abs(
                            int((getattr(outcome.confluence, "votes", {}) or {}).get("BULLISH", 0))
                            - int((getattr(outcome.confluence, "votes", {}) or {}).get("BEARISH", 0))
                        ),
                        regime=regime,
                        aligned=aligned,
                        stop_atr=stop_atr,
                        validated=bool(top.get("validated")),
                        fill_r=grade["state"],
                        filled=bool(grade["filled"]),
                        state=grade["state"],
                        r=grade["r_multiple"],
                    )
                )
    return rows


def _report(label: str, rows: list[Row]) -> None:
    filled = [row for row in rows if row.filled]
    graded = [row for row in filled if row.r is not None]
    wins = [row for row in graded if row.r and row.r > 0]
    if not filled:
        print(f"{label:<34} n={len(rows):>3}  filled   0")
        return
    rate = (len(wins) / len(graded) * 100) if graded else float("nan")
    exp = statistics.fmean(row.r for row in graded) if graded else float("nan")
    print(
        f"{label:<34} n={len(rows):>3}  filled {len(filled):>3}  graded {len(graded):>3}"
        f"  win {rate:5.1f}%  E[R] {exp:+.2f}"
    )


def main() -> None:
    rows = _collect()
    setups = [row for row in rows if row.decision in ("BUY", "SELL")]
    print(f"\ncut points: {len(rows)}  setups: {len(setups)}\n")
    _report("all setups", setups)

    gates: list[tuple[str, Any]] = [
        ("baseline (all proposals)", lambda r: True),
        ("what ships now (validated+0.70)", lambda r: r.validated and r.score >= 0.70),
        ("score >= 0.65", lambda r: r.score >= 0.65),
        ("score >= 0.68", lambda r: r.score >= 0.68),
        ("score >= 0.70", lambda r: r.score >= 0.70),
        ("score >= 0.72", lambda r: r.score >= 0.72),
        ("score >= 0.74", lambda r: r.score >= 0.74),
        ("rr(tp2) >= 2.5", lambda r: r.rr_tp2 >= 2.5),
        ("vote margin >= 3", lambda r: r.families >= 3),
        ("independent >= 5", lambda r: r.independent >= 5),
        ("regime aligned", lambda r: r.aligned),
        ("stop_atr <= 2.0", lambda r: r.stop_atr is not None and r.stop_atr <= 2.0),
        ("conf >= 2", lambda r: r.confirmations >= 2),
        ("score>=0.68 & margin>=3", lambda r: r.score >= 0.68 and r.families >= 3),
        ("score>=0.68 & aligned", lambda r: r.score >= 0.68 and r.aligned),
        ("0.68 & margin>=3 & aligned", lambda r: r.score >= 0.68 and r.families >= 3 and r.aligned),
        ("0.68 & indep>=5 & aligned", lambda r: r.score >= 0.68 and r.independent >= 5 and r.aligned),
    ]
    print()
    for label, keep in gates:
        _report(label, [row for row in setups if keep(row)])


if __name__ == "__main__":
    main()
