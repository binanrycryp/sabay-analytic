"""End-to-end HTTP check of the LLM layer against a running API."""

from __future__ import annotations

import json
import sys
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import numpy as np

BASE = "http://127.0.0.1:8000/api/v1"


def market(bars: int = 400, seed: int = 11) -> dict:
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
            {
                "open_time": (start + timedelta(minutes=15 * index)).isoformat(),
                "open": round(previous, 4),
                "high": round(high, 4),
                "low": round(low, 4),
                "close": round(close, 4),
                "volume": 1000.0 + index,
            }
        )
        previous = close
    return {"symbol": "XAUUSD", "asset_class": "metals", "timeframe": "15m", "candles": candles}


def main() -> int:
    with httpx.Client(base_url=BASE, timeout=180.0) as client:
        email = f"llm-{uuid.uuid4().hex[:8]}@desk.test"
        register = client.post("/auth/register", json={"email": email, "name": "LLM", "password": "llm-pass-1234"})
        print("register:", register.status_code)

        providers = client.get("/engines/llm/providers").json()["data"]
        print("providers enabled:", providers["enabled"], "| order:", providers["order"])
        assert "nvapi" not in json.dumps(providers) and "cfut" not in json.dumps(providers)

        health = client.get("/engines/llm/health", params={"probe": "true"}).json()["data"]
        for entry in health.get("health", []):
            print(f"  health {entry['id']:10s} {entry['status']:12s} http={entry.get('http_status')} models={entry.get('models')}")

        data = market()
        analysis = client.post(
            "/engines/analysis",
            json={
                "symbol": "XAUUSD",
                "asset_class": "metals",
                "timeframe": "15m",
                "candles": data["candles"],
                "question": "Assess bias and propose one plan if justified.",
            },
        )
        payload = analysis.json()["data"]
        print("analysis status:", payload["status"], "| evidence engines:", len(payload["evidence"]))
        for finding in payload["findings"]:
            print(f"  {finding['role']:22s} {finding['status']:10s} {finding['direction']:8s} {finding['confidence']}")
        if payload.get("proposal"):
            plan = payload["proposal"]
            print(f"proposal: {plan['side']} entry={plan['entry']} stop={plan['stop_loss']} tp1={plan['tp1']} tp2={plan['tp2']}")
        if payload.get("decision"):
            print("decision:", payload["decision"]["status"], [issue["code"] for issue in payload["decision"]["issues"]])
        return 0 if payload["status"] == "completed" else 2


if __name__ == "__main__":
    sys.exit(main())
