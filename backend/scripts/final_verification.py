"""End-to-end verification of the SABAY engine library.

Runs the whole stack through the API (no server needed) and checks the contract
points the specification demands. Exit code 1 on any failure.

    .venv/Scripts/python.exe scripts/final_verification.py
"""

from __future__ import annotations

import contextlib
import os
import pathlib
import sys
import uuid
from datetime import UTC, datetime, timedelta

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DB = ROOT / "tests" / ".verify-engine.db"
for suffix in ("", "-wal", "-shm"):
    path = pathlib.Path(str(DB) + suffix)
    if path.exists():
        path.unlink()
os.environ["SPT_ENV"] = "test"
os.environ["SPT_DATABASE_URL"] = f"sqlite:///{DB.as_posix()}"

import numpy as np  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.engines.bootstrap import ENGINE_CLASSES, ENGINE_REGISTRY  # noqa: E402
from app.engines.config import DEFAULT_CONFIG  # noqa: E402
from app.engines.data import align_series  # noqa: E402
from app.engines.fundamentals import research_registry  # noqa: E402
from app.engines.llm.tools import EngineToolCatalog  # noqa: E402
from app.engines.schemas import Candle, MarketData  # noqa: E402
from app.main import app  # noqa: E402

PASSED: list[str] = []
FAILED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASSED.append(name)
        print(f"  PASS  {name}")
    else:
        FAILED.append(f"{name} {detail}".strip())
        print(f"  FAIL  {name} {detail}".strip())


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


def main() -> int:
    print("\n== 1. Registry and configuration ==")
    registered = len(ENGINE_REGISTRY.ids())
    check(f"{registered} engines registered", registered == len(ENGINE_CLASSES), str(ENGINE_REGISTRY.ids()))
    check("all engines expose metadata", all(ENGINE_REGISTRY.metadata(i).version for i in ENGINE_REGISTRY.ids()))
    expected = {
        "rsi_period": 14,
        "atr_period": 14,
        "adx_period": 14,
        "macd_fast": 12,
        "macd_slow": 26,
        "macd_signal": 9,
        "bb_period": 20,
        "bb_std": 2.0,
        "stoch_k": 14,
        "swing_left": 2,
        "swing_right": 2,
        "correlation_window": 50,
    }
    check(
        "defaults match the specification",
        all(getattr(DEFAULT_CONFIG, key) == value for key, value in expected.items()),
    )

    print("\n== 2. Uniform output contract ==")
    market = synthetic_market()
    trading_engines = [i for i in ENGINE_REGISTRY.ids() if i not in ("risk.plan_validation", "correlation.cross_asset")]
    outputs = {engine_id: ENGINE_REGISTRY.run(engine_id, market) for engine_id in trading_engines}
    ok = True
    for engine_id, output in outputs.items():
        payload = output.model_dump(mode="json")
        required = {
            "engine_id",
            "engine_version",
            "status",
            "symbol",
            "timeframe",
            "config_version",
            "parameters",
            "results",
            "evidence",
            "warnings",
            "data_quality",
            "deterministic_key",
        }
        if not required <= set(payload):
            ok = False
        if output.status != "success":
            ok = False
            print(f"        {engine_id}: {output.status} {output.error}")
    check("every engine returns the full envelope with status=success", ok)

    print("\n== 3. Detection behaviour ==")
    structure = outputs["structure.market_structure"].results
    check(
        "pivots carry confirm_index = index + right",
        all(
            swing["confirm_index"] == swing["index"] + 2
            for swing in structure["external"]["swings"]["highs"] + structure["external"]["swings"]["lows"]
        ),
    )
    ict = outputs["ict.liquidity"].results
    check(
        "ICT publishes liquidity and dealing range", "buy_side" in ict["liquidity"] and "state" in ict["dealing_range"]
    )
    smc = outputs["smc.zones"].results
    check("SMC zones are scored in [0,1]", all(0 <= zone["strength"]["score"] <= 1 for zone in smc["order_blocks"]))
    check(
        "regime includes a non-forecast disclaimer",
        "not a forecast" in outputs["regime.market_regime"].results["disclaimer"],
    )

    print()
    print("== 4. No look-ahead ==")
    from app.engines.analyzers._swings import find_swings
    from app.engines.data import arrays_for

    cut = 300
    full_arrays = arrays_for(market)
    part_arrays = arrays_for(market.model_copy(update={"candles": market.candles[:cut]}))
    full_pivots = [
        (swing.kind, swing.index, swing.price)
        for swing in find_swings(full_arrays.high, full_arrays.low, 2, 2)
        if swing.confirm_index < cut
    ]
    part_pivots = [
        (swing.kind, swing.index, swing.price)
        for swing in find_swings(part_arrays.high, part_arrays.low, 2, 2)
        if swing.confirm_index < cut
    ]
    check("confirmed pivots are identical on truncated data", full_pivots == part_pivots)

    left, right, common = align_series(market, market)
    check("alignment keeps only identical timestamps", left.size == right.size == len(common) == len(market.candles))

    print("\n== 5. Risk and plan validation ==")
    valid_plan = ENGINE_REGISTRY.run(
        "risk.plan_validation",
        market,
        options={
            "plan": {
                "symbol": "XAUUSD",
                "asset_class": "metals",
                "timeframe": "15m",
                "side": "BUY",
                "entry": round(float(market.candles[-1].close), 2),
                "stop_loss": round(float(market.candles[-1].close) * 0.99, 2),
                "tp1": round(float(market.candles[-1].close) * 1.02, 2),
                "tp2": round(float(market.candles[-1].close) * 1.04, 2),
            },
            "contract": {
                "symbol": "XAUUSD",
                "asset_class": "metals",
                "contract_size": 100,
                "tick_size": 0.01,
                "tick_value": 1.0,
            },
            "account": {"balance": 10000, "risk_percent": 1.0},
        },
    )
    check("valid plan accepted", valid_plan.results["valid"] is True, str(valid_plan.results.get("issues")))
    check("sizing reported", valid_plan.results["metrics"]["position_size"]["status"] == "ok")

    invalid_plan = ENGINE_REGISTRY.run(
        "risk.plan_validation",
        market,
        options={
            "plan": {
                "symbol": "XAUUSD",
                "asset_class": "metals",
                "timeframe": "15m",
                "side": "BUY",
                "entry": 2400.0,
                "stop_loss": 2390.0,
                "tp1": 2420.0,
                "tp2": 2420.0,
            }
        },
    )
    codes = {issue["code"] for issue in invalid_plan.results["issues"]}
    check("duplicate TP1/TP2 rejected", invalid_plan.results["valid"] is False and "duplicate_targets" in codes)
    check("risk engine never executes orders", "never places orders" in invalid_plan.results["execution"])

    print("\n== 6. Providers are honestly unavailable ==")
    status = research_registry.status()
    news = research_registry.news(symbols=["XAUUSD"], since=datetime.now(tz=UTC))
    check("no research provider configured", status["available"] is False)
    check("news returns unavailable_data with no items", news.status == "unavailable_data" and news.items == [])

    print("\n== 7. LLM tool layer and publish gate ==")
    tools = EngineToolCatalog(ENGINE_REGISTRY)
    check("tool catalog lists every engine", len(tools.list_tools()) == len(ENGINE_CLASSES))
    tool_result = tools.execute(
        "technical.momentum",
        {
            "symbol": "XAUUSD",
            "asset_class": "metals",
            "timeframe": "15m",
            "candles": [c.model_dump(mode="json") for c in market.candles],
        },
    )
    check(
        "tool execution returns an output",
        tool_result.get("ok") is True and tool_result["output"]["status"] == "success",
    )
    blocked = tools.execute(
        "unknown.engine", {"symbol": "XAUUSD", "asset_class": "metals", "timeframe": "15m", "candles": []}
    )
    check("unknown tool blocked", blocked["ok"] is False)

    print("\n== 8. API integration ==")
    with TestClient(app) as client:
        catalog = client.get("/api/v1/engines/catalog")
        check(
            "catalog is public",
            catalog.status_code == 200 and catalog.json()["data"]["count"] == len(ENGINE_CLASSES),
        )

        email = f"verify-{uuid.uuid4().hex[:8]}@desk.test"
        register = client.post(
            "/api/v1/auth/register", json={"email": email, "name": "Verify", "password": "verify-pass-1234"}
        )
        check("account created", register.status_code == 201, register.text[:120])

        run = client.post(
            "/api/v1/engines/technical.trend/run",
            json={"data": market.model_dump(mode="json")},
        )
        check("engine run via API", run.status_code == 200 and run.json()["data"]["status"] == "success")

        analysis = client.post(
            "/api/v1/engines/analysis",
            json={
                "symbol": "XAUUSD",
                "asset_class": "metals",
                "timeframe": "15m",
                "candles": [c.model_dump(mode="json") for c in market.candles],
            },
        )
        analysis_data = analysis.json()["data"]
        check(
            "orchestrator returns evidence without an LLM",
            analysis_data["status"] == "unavailable" and len(analysis_data["evidence"]) >= 8,
        )

        proposal = {
            "symbol": "XAUUSD",
            "asset_class": "metals",
            "timeframe": "15m",
            "side": "BUY",
            "entry": 2400.0,
            "stop_loss": 2390.0,
            "tp1": 2420.0,
            "tp2": 2440.0,
            "confidence": 0.7,
            "rationale": ["structure"],
            "invalidation": ["close below 2390"],
            "evidence_refs": ["structure.market_structure", "technical.momentum"],
        }
        created = client.post(
            "/api/v1/engines/learning/signals",
            json={"proposal": proposal, "snapshot": {"atr": 8.0, "structure": {"external_trend": "bullish"}}},
        )
        signal_id = created.json()["data"]["id"]
        client.post(f"/api/v1/engines/learning/signals/{signal_id}/outcome", json={"outcome": "TP2"})
        performance = client.get("/api/v1/engines/learning/performance").json()["data"]["performance"]
        check(
            "learning lifecycle records a 4R outcome",
            performance["closed_signals"] >= 1 and performance["total_r"] >= 4.0,
        )

    print("\n== 9. Performance ==")
    slowest = max(outputs.values(), key=lambda item: item.duration_ms)
    print(f"  slowest engine: {slowest.engine_id} at {slowest.duration_ms} ms for {len(market.candles)} bars")
    check("all engines under 500 ms on 400 bars", slowest.duration_ms < 500, f"{slowest.duration_ms} ms")

    print(f"\n{len(PASSED)} checks passed, {len(FAILED)} failed")
    if FAILED:
        for failure in FAILED:
            print(f"  - {failure}")
        return 1
    return 0


if __name__ == "__main__":
    code = main()
    from app.core.db import engine as db_engine

    db_engine.dispose()
    for suffix in ("", "-wal", "-shm"):
        path = pathlib.Path(str(DB) + suffix)
        with contextlib.suppress(PermissionError):
            path.unlink(missing_ok=True)
    sys.exit(code)
