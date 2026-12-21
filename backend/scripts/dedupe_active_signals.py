"""Merge already-stored active duplicate PLAN/RESTING signals.

The old engine appended a new feed row every time the same setup was analysed
again, leaving several active rows for one pair/timeframe/direction. This script
keeps the newest active PLAN/RESTING row per (owner, symbol, timeframe, direction)
and removes older duplicates, after writing the removed rows to a JSON backup.

Closed history and real TRADE_NOW/signal rows are never touched.

Usage:
    .venv/Scripts/python.exe scripts/dedupe_active_signals.py --dry-run
    .venv/Scripts/python.exe scripts/dedupe_active_signals.py --apply
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.core.db import SessionLocal, init_db
from app.models import Signal

ACTIVE = ("not_filled", "pending", "open", "tp1")
PLAN_KINDS = ("PLAN", "RESTING")


def _row_dict(row: Signal) -> dict:
    return {
        "id": row.id,
        "card_id": row.card_id,
        "user_id": row.user_id,
        "symbol": row.symbol,
        "timeframe": row.timeframe,
        "kind": row.kind,
        "direction": row.direction,
        "entry": row.entry,
        "target": row.target,
        "stop": row.stop,
        "conviction": row.conviction,
        "state": row.state,
        "filled": row.filled,
        "opened_at": row.opened_at,
        "r_multiple": row.r_multiple,
        "why_json": row.why_json,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="delete duplicates (default is dry-run)")
    parser.add_argument("--dry-run", action="store_true", help="only report duplicates")
    args = parser.parse_args()
    apply = bool(args.apply and not args.dry_run)

    init_db()
    with SessionLocal() as db:
        rows = db.scalars(
            select(Signal).where(
                Signal.kind.in_(PLAN_KINDS),
                Signal.state.in_(ACTIVE),
            )
        ).all()
        groups: dict[tuple, list[Signal]] = defaultdict(list)
        for row in rows:
            if row.source == "seed":
                continue
            groups[(row.user_id, row.symbol, row.timeframe, row.direction)].append(row)

        removed: list[Signal] = []
        summary: list[dict] = []
        for key, bucket in groups.items():
            if len(bucket) < 2:
                continue
            ordered = sorted(bucket, key=lambda r: (int(r.opened_at or 0), r.id))
            keep = ordered[-1]
            drop = ordered[:-1]
            removed.extend(drop)
            summary.append(
                {
                    "scope": list(key),
                    "kept": keep.id,
                    "removed": [{"id": r.id, "state": r.state, "entry": r.entry} for r in drop],
                }
            )

        backup_path = None
        if removed and apply:
            backup_dir = Path(__file__).resolve().parents[2] / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(tz=UTC).strftime("%Y%m%d-%H%M%S")
            backup_path = backup_dir / f"active-signal-dedupe-{stamp}.json"
            backup_path.write_text(
                json.dumps([_row_dict(r) for r in removed], indent=1, default=str),
                encoding="utf-8",
            )
            for row in removed:
                db.delete(row)
            db.commit()

    print(
        json.dumps(
            {
                "mode": "apply" if apply else "dry-run",
                "groups": len(summary),
                "removed": len(removed),
                "backup": str(backup_path) if backup_path else None,
                "details": summary,
            },
            indent=1,
            default=str,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
