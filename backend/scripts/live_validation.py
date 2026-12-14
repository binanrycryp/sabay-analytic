"""10-minute live validation of the market data path.

Measures, per symbol: quote refresh cadence, provider event age, data status,
candle series refresh cadence, and whether the forming bar actually changes.
Writes docs/market-data/live-validation-post-biquote.json and prints a summary.
"""
from __future__ import annotations

import json
import pathlib
import time
import urllib.request

API = "http://127.0.0.1:8000/api/v1/markets"
OUT = pathlib.Path(__file__).resolve().parents[2] / "docs" / "market-data" / "live-validation-post-biquote.json"
DURATION = 180
SYMBOLS = ("XAUUSD", "BTCUSDT", "ETHUSDT", "EURUSD", "GBPUSD", "NAS100")
TF = {"XAUUSD": "15m", "BTCUSDT": "15m", "ETHUSDT": "15m", "EURUSD": "15m", "GBPUSD": "15m", "NAS100": "15m"}


def get(path: str) -> dict:
    with urllib.request.urlopen(f"{API}{path}", timeout=25) as response:
        return json.loads(response.read().decode())["data"]


def main() -> None:
    started = time.time()
    quote_state: dict[str, dict] = {}
    quote_seen: dict[str, int] = dict.fromkeys(SYMBOLS, 0)
    candle_state: dict[str, dict] = {}
    candle_seen: dict[str, int] = dict.fromkeys(SYMBOLS, 0)
    provider_age: dict[str, list[int]] = {s: [] for s in SYMBOLS}
    statuses: dict[str, dict[str, int]] = {s: {} for s in SYMBOLS}
    forming_changes: dict[str, int] = dict.fromkeys(SYMBOLS, 0)
    errors: list[str] = []

    while time.time() - started < DURATION:
        try:
            quotes = {q["symbol"]: q for q in get("/quotes")["quotes"]}
            now = int(time.time() * 1000)
            for symbol in SYMBOLS:
                quote = quotes.get(symbol)
                if not quote:
                    statuses[symbol]["OFFLINE"] = statuses[symbol].get("OFFLINE", 0) + 1
                    continue
                statuses[symbol][quote["data_status"]] = statuses[symbol].get(quote["data_status"], 0) + 1
                provider_age[symbol].append(now - int(quote["ts"]))
                previous = quote_state.get(symbol)
                if previous and previous["fetched_at"] != quote["fetched_at"]:
                    quote_seen[symbol] += 1
                quote_state[symbol] = quote

            for symbol in SYMBOLS:
                chart = get(f"/candles?symbol={symbol}&timeframe={TF[symbol]}&count=300")
                forming = chart.get("forming")
                key = (chart["received_at"], forming["c"] if forming else None)
                previous = candle_state.get(symbol)
                if previous and previous != key:
                    candle_seen[symbol] += 1
                    if previous[1] is not None and key[1] is not None and previous[1] != key[1]:
                        forming_changes[symbol] += 1
                candle_state[symbol] = key
        except Exception as error:  # keep validating the rest
            errors.append(f"{time.strftime('%H:%M:%S')} {type(error).__name__}: {error}"[:200])
        time.sleep(1.0)

    elapsed = time.time() - started
    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "duration_s": round(elapsed, 1),
        "targets": {"quote_refresh_s": 2.0, "candle_refresh_s": 6.0},
        "symbols": {},
        "errors": errors,
    }
    for symbol in SYMBOLS:
        ages = sorted(provider_age[symbol])
        report["symbols"][symbol] = {
            "quote_refresh_s": round(elapsed / max(1, quote_seen[symbol]), 2),
            "candle_refresh_s": round(elapsed / max(1, candle_seen[symbol]), 2),
            "provider_age_median_s": round(ages[len(ages) // 2] / 1000, 1) if ages else None,
            "provider_age_max_s": round(ages[-1] / 1000, 1) if ages else None,
            "status_counts": statuses[symbol],
            "forming_bar_changes": forming_changes[symbol],
        }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
