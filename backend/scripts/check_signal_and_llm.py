"""Live check of the signal engine and the LLM panel, over HTTP.

Run with the backend on 127.0.0.1:8000:
    PYTHONPATH=. .venv/Scripts/python.exe scripts/check_signal_and_llm.py
"""

from __future__ import annotations

import json
import sys
from typing import Any

import httpx

BASE = "http://127.0.0.1:8000/api/v1"
# Seeded demo desk (VIP): 250 signals/day, 10k credits, analyzer enabled.
SYMBOL = "BTCUSDT"
TIMEFRAME = "1h"

DEMO_EMAIL = "demo@desk.local"
DEMO_PASSWORD = "demo1234"


def login(client: httpx.Client) -> dict[str, str]:
    response = client.post(f"{BASE}/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
    if response.status_code >= 400:
        print("login failed", response.status_code, response.text[:200])
        sys.exit(1)
    token = response.cookies.get("spt_session")
    if not token:
        raw = response.headers.get("set-cookie", "")
        for part in raw.split(";"):
            if part.strip().startswith("spt_session="):
                token = part.strip().split("=", 1)[1]
    if not token:
        print("no session cookie")
        sys.exit(1)
    return {"Cookie": f"spt_session={token}"}


def _iso(ts_ms: int) -> str:
    from datetime import UTC, datetime

    return datetime.fromtimestamp(ts_ms / 1000, UTC).isoformat()


def show(label: str, payload: Any) -> None:
    print(f"\n== {label}")
    print(json.dumps(payload, indent=2, default=str)[:1400])


def main() -> None:
    with httpx.Client(timeout=90.0) as client:
        headers = login(client)
        client.headers.update(headers)

        # ── signal engine ────────────────────────────────────────────────
        quote = client.get(f"{BASE}/markets/status").json()
        show("market status", {"live": quote["data"].get("live"), "providers": quote["data"].get("providers")})

        candles = client.get(f"{BASE}/markets/candles?symbol={SYMBOL}&timeframe={TIMEFRAME}&count=200").json()["data"]
        print(f"\ncandles: {len(candles['candles'])} from {candles['source']['provider']} live={candles['live']}")

        analyzed = client.post(f"{BASE}/cards/analyze", json={"symbol": SYMBOL, "timeframe": TIMEFRAME})
        card = analyzed.json()
        if not card.get("ok"):
            show("analyze refused", card)
        else:
            data = card["data"]
            inner = data.get("card", data)
            print("\n== analyze")
            print(
                "kind={kind} dir={direction} entry={entry} stop={stop} tp1={tp1} tp2={tp2} rr={rr}".format(
                    kind=inner.get("kind"),
                    direction=inner.get("direction"),
                    entry=inner.get("entry"),
                    stop=inner.get("stop"),
                    tp1=inner.get("tp1"),
                    tp2=inner.get("tp2"),
                    rr=inner.get("rr"),
                )
            )
            print("refused:", inner.get("refused"), inner.get("refusal_reason"))
            print("factors:", inner.get("factors_met"), "/", inner.get("factors_total"), "cached:", data.get("cached"))
            card_id = inner.get("id")

            recheck = client.post(f"{BASE}/cards/{card_id}/recheck").json()
            print("\n== recheck:", recheck.get("data", recheck))

        signals = client.get(f"{BASE}/signals").json()["data"]
        print(f"\n== signals: {signals['count']} rows")
        for row in signals["signals"][:4]:
            print(
                f"  {row['symbol']:8} {row['timeframe']:4} {row['direction']:4} {row['state']:10} "
                f"entry={row['entry']} stop={row['stop']} target={row['target']}"
            )

        record = client.get(f"{BASE}/track-record").json()["data"]
        print(
            "\n== track record: closed={closed} wins={wins} losses={losses} win_rate={win_rate} "
            "expectancy={expectancy} max_dd={max_dd}".format(
                closed=record.get("closed"),
                wins=record.get("wins"),
                losses=record.get("losses"),
                win_rate=record.get("win_rate"),
                expectancy=record.get("expectancy_r"),
                max_dd=record.get("max_drawdown_r"),
            )
        )

        # ── LLM panel ────────────────────────────────────────────────────
        providers = client.get(f"{BASE}/engines/llm/providers").json()
        show("llm providers", providers.get("data", providers))

        health = client.get(f"{BASE}/engines/llm/health?probe=true").json()
        hdata = health.get("data", health)
        print()
        print("== llm health (probe)")
        for row in hdata.get("health", []):
            print(
                "  {id:11} status={s:12} latency_ms={l!s:8} detail={d}".format(
                    id=row.get("id") or row.get("provider"),
                    s=str(row.get("status")),
                    l=row.get("latency_ms"),
                    d=str(row.get("detail") or row.get("error") or "")[:120],
                )
            )

        bars = [
            {
                "open_time": _iso(bar["t"]),
                "open": bar["o"],
                "high": bar["h"],
                "low": bar["l"],
                "close": bar["c"],
                "volume": float(bar.get("v", 1)),
            }
            for bar in candles["candles"]
        ]
        analysis = client.post(
            f"{BASE}/engines/analysis",
            json={
                "symbol": SYMBOL,
                "asset_class": "metals",
                "timeframe": TIMEFRAME,
                "candles": bars,
                "question": "Is there a clean long here?",
                "options": {"use_llm": True},
                "account": {"balance": 10000.0, "risk_percent": 1.0, "currency": "USD"},
                "contract": {
                    "symbol": SYMBOL,
                    "asset_class": "metals",
                    "contract_size": 100.0,
                    "tick_size": 0.1,
                    "tick_value": 10.0,
                    "min_lot": 0.01,
                    "lot_step": 0.01,
                    "account_currency": "USD",
                },
                "spread": 0.2,
            },
        )
        print()
        print("== analysis http", analysis.status_code)
        if analysis.status_code >= 400 or not analysis.text.strip().startswith("{"):
            print(analysis.text[:600])
            return
        payload = analysis.json()
        if not payload.get("ok"):
            show("analysis failed", payload)
            return
        data = payload["data"]
        print("\n== llm analysis")
        print("status:", data.get("status"), "| providers:", data.get("providers"), "| latency_ms:", data.get("latency_ms"))
        print("keys:", sorted(data.keys()))
        print("errors:", json.dumps(data.get("errors"), default=str)[:600])
        print("providers:", json.dumps(data.get("providers"), default=str)[:300])
        findings = data.get("findings", [])
        ok_roles = [f["role"] for f in findings if f.get("status") == "ok"]
        print(f"specialists ok: {len(ok_roles)}/{len(findings)} -> {', '.join(ok_roles) or 'none'}")
        for finding in findings:
            if finding.get("status") != "ok":
                print(
                    "  missing:",
                    finding.get("role"),
                    "|",
                    finding.get("status"),
                    "|",
                    str(finding.get("error") or finding.get("message") or finding.get("rationale"))[:200],
                )
        proposal = data.get("proposal")
        print("proposal:", json.dumps(proposal, default=str)[:400] if proposal else None)
        gate = data.get("gate") or {}
        print("gate accepted:", gate.get("accepted"), "| reasons:", gate.get("reasons"))
        print("decision:", json.dumps(data.get("decision"), default=str)[:400])


if __name__ == "__main__":
    main()
