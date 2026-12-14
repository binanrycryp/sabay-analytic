"""Build a canonical /engines/analysis payload from real SMDI bars.

Usage:
    .venv/Scripts/python.exe scripts/build_analysis_payload.py BTCUSDT 15m 300 out.json

Why this exists: the analyse endpoint takes the engine candle contract
(`open_time` as datetime, Decimal-safe), while the SMDI gateway publishes the
chart contract (`t` as epoch ms). This converter is the bridge a real caller
needs, and it is kept here instead of in the request path so nothing is
converted twice.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from app.smdi.gateway import get_service
from app.smdi.schemas import Timeframe


async def main(symbol: str, timeframe: str, limit: int, out: Path) -> None:
    service = get_service()
    result = await service.candles(symbol, Timeframe(timeframe), limit=limit)
    if not result.candles:
        raise SystemExit("no closed bars returned; check the provider status first")

    payload = {
        "symbol": symbol,
        "asset_class": result.candles[0].asset_class.value,
        "timeframe": timeframe,
        "candles": [candle.to_wire() for candle in result.candles],
        "contract": {
            "digits": 2,
            "tick_size": float(1 / (10 ** 2)),
            "provider": result.provider,
            "status": result.status.value,
        },
    }
    out.write_text(json.dumps(payload), encoding="utf-8")
    print(
        f"{symbol} {timeframe}: {len(result.candles)} bars from {result.provider} "
        f"(status {result.status.value}) -> {out}"
    )


if __name__ == "__main__":
    symbol = sys.argv[1] if len(sys.argv) > 1 else "BTCUSDT"
    timeframe = sys.argv[2] if len(sys.argv) > 2 else "15m"
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else 300
    target = Path(sys.argv[4]) if len(sys.argv) > 4 else Path("analysis-payload.json")
    asyncio.run(main(symbol, timeframe, limit, target))
