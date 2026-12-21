"""Warm the local history archive from real providers.

Usage:
    .venv/Scripts/python.exe scripts/backfill_history.py [--bars 500]
        [--symbols XAUUSD,EURUSD,GBPUSD,BTCUSDT,ETHUSDT,NAS100,USO]
        [--timeframes 5m,15m,30m,1h,4h,1d]

Only validated real provider bars are written to the additive ``history_bars``
table; the synthetic tape is never used. Each request is reported honestly
(provider, bars, complete, archive contribution), and the final summary shows
what the archive now holds.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.db import init_db
from app.services import history_archive, market

DEFAULT_SYMBOLS = "XAUUSD,EURUSD,GBPUSD,BTCUSDT,ETHUSDT,NAS100,USO"
DEFAULT_TIMEFRAMES = "5m,15m,30m,1h,4h,1d"


def main() -> int:
    parser = argparse.ArgumentParser(description="Backfill the local validated history archive.")
    parser.add_argument("--symbols", default=DEFAULT_SYMBOLS)
    parser.add_argument("--timeframes", default=DEFAULT_TIMEFRAMES)
    parser.add_argument("--bars", type=int, default=500)
    args = parser.parse_args()

    init_db()
    rows = []
    for symbol in [part.strip().upper() for part in args.symbols.split(",") if part.strip()]:
        for timeframe in [part.strip() for part in args.timeframes.split(",") if part.strip()]:
            try:
                meta = market.history(symbol, timeframe, args.bars, allow_fallback=True)
            except Exception as exc:
                rows.append(
                    {
                        "symbol": symbol,
                        "timeframe": timeframe,
                        "ok": False,
                        "error": f"{type(exc).__name__}: {exc}"[:160],
                    }
                )
                continue
            rows.append(
                {
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "ok": bool(meta.get("bars")),
                    "bars": meta.get("count"),
                    "provider": meta.get("provider"),
                    "providers": meta.get("providers"),
                    "complete": meta.get("complete"),
                    "archive_bars": meta.get("archive_bars"),
                    "quality": meta.get("quality"),
                    "error": meta.get("error"),
                }
            )
    summary = history_archive.counts()
    print(json.dumps({"runs": rows, "archive": summary}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
