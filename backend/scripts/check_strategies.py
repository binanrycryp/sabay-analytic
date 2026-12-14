"""Run every registered strategy through the live API and report what it said.

This is the honesty check for the Terminal's Playbook picker: each id in
``/strategies`` is sent to ``/markets/analysis?playbook=`` over real bars, and the
script prints the engine's own status, bias, evidence count and runtime. An
engine that errors is printed as ``calculation_error`` — never swallowed.

    PYTHONPATH=. .venv/Scripts/python.exe scripts/check_strategies.py
    PYTHONPATH=. .venv/Scripts/python.exe scripts/check_strategies.py --symbol BTCUSDT --timeframe 1h
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8000/api/v1"


def get(path: str) -> dict:
    with urllib.request.urlopen(f"{BASE}{path}", timeout=45) as response:
        return json.loads(response.read().decode())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default="XAUUSD")
    parser.add_argument("--timeframe", default="15m")
    parser.add_argument("--risk", default="Medium")
    args = parser.parse_args()

    catalog = get("/strategies")["data"]
    print(f"{catalog['count']} strategies registered, Auto = {catalog['auto']['name']!r}")
    print(f"instrument {args.symbol} {args.timeframe} · risk {args.risk}\n")
    header = f"{'strategy':<28} {'status':<18} {'bias':<6} {'ev':>3} {'ms':>5}  evidence[0]"
    print(header)
    print("-" * len(header))

    bad: list[str] = []
    total = 0
    for row in catalog["strategies"]:
        query = urllib.parse.urlencode(
            {"symbol": args.symbol, "timeframe": args.timeframe, "risk": args.risk, "playbook": row["id"]}
        )
        started = time.perf_counter()
        try:
            payload = get(f"/markets/analysis?{query}")["data"]
        except Exception as exc:  # the point of the loop is to report the failure
            bad.append(f"{row['id']}: request failed ({type(exc).__name__}: {exc})")
            print(f"{row['id']:<28} {'REQUEST FAILED':<18} {type(exc).__name__!s}")
            continue
        elapsed = int((time.perf_counter() - started) * 1000)
        strategy = payload.get("strategy") or {}
        total += 1
        status = str(strategy.get("status") or "missing")
        evidence = strategy.get("evidence") or []
        first = str(evidence[0].get("statement") if evidence else "—")[:64]
        print(
            f"{row['id']:<28} {status:<18} {strategy.get('bias') or '—'!s:<6} "
            f"{len(evidence):>3} {elapsed:>5}  {first}"
        )
        if strategy.get("id") != row["id"]:
            bad.append(f"{row['id']}: API answered with strategy {strategy.get('id')!r}")
        elif status != "success":
            detail = "; ".join(strategy.get("warnings") or []) or "no warnings given"
            bad.append(f"{row['id']}: status {status} — {detail}")

    print(f"\n{total}/{catalog['count']} strategies ran and answered for {args.symbol} {args.timeframe}")
    if bad:
        print(f"{len(bad)} problem(s):")
        for line in bad:
            print(f"  - {line}")
        return 1
    print("every strategy reported a real result")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
