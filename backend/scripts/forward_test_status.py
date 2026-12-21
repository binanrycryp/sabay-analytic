"""Forward-test readiness report for the live gate-era record.

The replay harness measures the engine on history; this script measures what the
live desk has actually done since publication moved to the shared gate ladder. It
never changes a rule and never fills in a missing outcome — it reports exactly how
many closed live gated trades exist and whether the 30-trade validation sample has
arrived yet.

Usage:
    .venv/Scripts/python.exe scripts/forward_test_status.py [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.core.db import SessionLocal, init_db
from app.models import Signal
from app.services import grading
from app.services.lanes import is_demo

TARGET_CLOSED = 30
PLAN_KINDS = {"PLAN", "RESTING"}


def report() -> dict:
    init_db()
    with SessionLocal() as db:
        rows = db.scalars(select(Signal)).all()
    live = [row for row in rows if not is_demo(row)]
    published = [row for row in live if row.kind not in PLAN_KINDS]
    gated = [row for row in published if grading._is_gated_row(row)]
    closed = [
        row
        for row in gated
        if row.filled and row.state in grading.RESULT_STATES
    ]
    wins = [row for row in closed if float(row.r_multiple or 0.0) > 0]
    losses = [row for row in closed if float(row.r_multiple or 0.0) <= 0]
    rs = [float(row.r_multiple or 0.0) for row in closed]
    total_r = round(sum(rs), 2)
    gross_win = sum(r for r in rs if r > 0)
    gross_loss = abs(sum(r for r in rs if r < 0))
    open_rows = [row for row in gated if row.state in {"open", "pending", "tp1"}]
    unfilled = [row for row in gated if row.state in {"not_filled", "timed_out"}]

    by_symbol: dict[str, dict] = {}
    for row in closed:
        bucket = by_symbol.setdefault(
            row.symbol, {"symbol": row.symbol, "trades": 0, "wins": 0, "total_r": 0.0}
        )
        bucket["trades"] += 1
        bucket["wins"] += 1 if float(row.r_multiple or 0.0) > 0 else 0
        bucket["total_r"] = round(bucket["total_r"] + float(row.r_multiple or 0.0), 2)
    for bucket in by_symbol.values():
        bucket["win_rate"] = (
            round(bucket["wins"] / bucket["trades"] * 100, 1) if bucket["trades"] else 0.0
        )

    return {
        "target_closed_trades": TARGET_CLOSED,
        "ready_to_validate": len(closed) >= TARGET_CLOSED,
        "remaining": max(0, TARGET_CLOSED - len(closed)),
        "closed_gated_live": len(closed),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / len(closed) * 100, 1) if closed else 0.0,
        "total_r": total_r,
        "expectancy_r": round(total_r / len(closed), 3) if closed else 0.0,
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss else None,
        "open_or_pending": len(open_rows),
        "unfilled_or_timed_out": len(unfilled),
        "gated_published": len(gated),
        "by_symbol": sorted(by_symbol.values(), key=lambda item: item["trades"], reverse=True),
        "note": (
            "Validation sample complete: compare live win rate/expectancy with the "
            "replay baseline before changing any rule."
            if len(closed) >= TARGET_CLOSED
            else "Collecting: do not tune on fewer than 30 closed live gated trades."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Report live forward-test progress for the gate ladder.")
    parser.add_argument("--json", action="store_true", help="print raw JSON only")
    args = parser.parse_args()
    data = report()
    if args.json:
        print(json.dumps(data, default=str))
        return 0
    print(json.dumps(data, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
