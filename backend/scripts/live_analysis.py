"""Run one real multi-agent analysis against the configured providers.

.venv/Scripts/python.exe scripts/live_analysis.py
"""

from __future__ import annotations

import asyncio
import json
import os
import pathlib
import sys
from datetime import UTC, datetime, timedelta

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SPT_ENV", "dev")

import numpy as np  # noqa: E402

from app.engines.bootstrap import ENGINE_REGISTRY  # noqa: E402
from app.engines.llm.agents import AnalysisRequest, Orchestrator  # noqa: E402
from app.engines.llm.providers import router_from_env  # noqa: E402
from app.engines.llm.tools import EngineToolCatalog  # noqa: E402
from app.engines.schemas import Candle, MarketData  # noqa: E402


def synthetic_market(bars: int = 400, seed: int = 11) -> MarketData:
    rng = np.random.default_rng(seed)
    closes = 2400.0 + np.cumsum(rng.normal(0.05, 3.0, bars))
    start = datetime(2026, 1, 5, tzinfo=UTC)
    candles = []
    previous = float(closes[0])
    for index, close in enumerate(closes):
        close = float(close)
        high = max(previous, close) + abs(close - previous) * 0.5 + 0.01
        low = min(previous, close) - abs(close - previous) * 0.5 - 0.01
        candles.append(
            Candle(
                open_time=start + timedelta(minutes=15 * index),
                open=round(previous, 4),
                high=round(high, 4),
                low=round(low, 4),
                close=round(close, 4),
                volume=1000.0 + index,
            )
        )
        previous = close
    return MarketData(symbol="XAUUSD", asset_class="metals", timeframe="15m", candles=candles, provider="synthetic")


async def main() -> int:
    router = router_from_env(force=True)
    if router is None:
        print("no provider configured")
        return 1
    orchestrator = Orchestrator(EngineToolCatalog(ENGINE_REGISTRY), router=router)
    market = synthetic_market()
    request = AnalysisRequest(
        symbol=market.symbol,
        asset_class=market.asset_class,
        timeframe=market.timeframe,
        candles=[candle.model_dump(mode="json") for candle in market.candles],
        question=("Assess current bias and, if justified, propose one plan with entry, stop, TP1 and TP2."),
    )
    outcome = await orchestrator.analyze(request)
    await router.aclose()

    print(f"status: {outcome.status}")
    print(f"engines with evidence: {len(outcome.evidence)}")
    for finding in outcome.findings:
        print(
            f"  {finding.role:22s} {finding.status:12s} {finding.direction:8s} "
            f"conf={finding.confidence:.2f} {finding.summary[:70]}"
        )
    if outcome.critique:
        print(f"critic: {outcome.critique.summary[:140]}")
    if outcome.proposal:
        print("proposal:", json.dumps(outcome.proposal.model_dump(), indent=2)[:900])
    if outcome.decision:
        print("decision:", outcome.decision.status, "| issues:", [i["code"] for i in outcome.decision.issues])
        if outcome.decision.plan_validation:
            print("plan metrics:", outcome.decision.plan_validation.get("metrics"))
    print("notes:", outcome.notes[:3])
    return 0 if outcome.status == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
