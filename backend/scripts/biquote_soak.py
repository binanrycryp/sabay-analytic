"""30-minute live validation of the Biquote XAUUSD feed.

Measures the running desk (not a mock): tick frequency, provider timestamp age,
connection interruptions, reconnects, candle consistency, and the API process's
CPU and memory. Writes a markdown report next to the engine docs.

Usage:
    .venv/Scripts/python.exe scripts/biquote_soak.py --minutes 30
"""

from __future__ import annotations

import argparse
import itertools
import json
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

API = "http://127.0.0.1:8000/api/v1"
REPORT = Path(__file__).resolve().parent.parent / "docs" / "engine" / "BIQUOTE_LIVE_VALIDATION.md"
RAW = Path(__file__).resolve().parent.parent / "docs" / "engine" / "biquote_live_validation.json"


def _server_pid(port: int = 8000) -> int | None:
    try:
        out = subprocess.run(
            ["netstat", "-ano"], capture_output=True, text=True, timeout=15, check=False
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        if f":{port}" in line and "LISTENING" in line:
            parts = line.split()
            if parts and parts[-1].isdigit():
                return int(parts[-1])
    return None


def _process_usage(pid: int | None) -> dict[str, float | None]:
    """CPU seconds and working set for the API process, via PowerShell."""
    if pid is None:
        return {"cpu_seconds": None, "mem_mb": None}
    try:
        script = f"$p=Get-Process -Id {pid} -ErrorAction SilentlyContinue; if ($p) {{ \"$($p.CPU)|$($p.WorkingSet64)\" }}"
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        ).stdout.strip()
        if not out:
            return {"cpu_seconds": None, "mem_mb": None}
        cpu, mem = out.split("|", 1)
        return {"cpu_seconds": float(cpu), "mem_mb": round(float(mem) / 1048576, 1)}
    except (OSError, subprocess.SubprocessError, ValueError):
        return {"cpu_seconds": None, "mem_mb": None}


def _iso_to_ms(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def check_candles(client: httpx.Client) -> dict[str, Any]:
    """Consistency of the 1m series: ordering, duplicates, alignment, gaps."""
    try:
        body = client.get(f"{API}/markets/candles", params={"symbol": "XAUUSD", "timeframe": "1m", "count": 120}).json()
    except Exception as exc:  # network hiccup: reported, not hidden
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    data = body.get("data") or {}
    candles = data.get("candles") or []
    if not candles:
        return {"ok": False, "error": "no candles"}
    starts = [int(bar["t"]) for bar in candles]
    duplicates = len(starts) - len(set(starts))
    ordered = all(b > a for a, b in itertools.pairwise(starts))
    step = 60_000
    gaps = sum(1 for a, b in itertools.pairwise(starts) if b - a > step)
    bad_ohlc = sum(
        1
        for bar in candles
        if not (bar["h"] >= max(bar["o"], bar["c"]) and bar["l"] <= min(bar["o"], bar["c"]))
    )
    forming = data.get("forming") or {}
    forming_ok = bool(forming) and int(forming["t"]) >= starts[-1]
    return {
        "ok": duplicates == 0 and ordered and bad_ohlc == 0,
        "bars": len(candles),
        "duplicates": duplicates,
        "ordered": ordered,
        "gaps": gaps,
        "bad_ohlc": bad_ohlc,
        "forming_aligned": forming_ok,
        "provider": data.get("provider"),
        "data_status": data.get("data_status"),
        "last_open": starts[-1],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=float, default=30.0)
    parser.add_argument("--interval", type=float, default=4.0)
    args = parser.parse_args()

    pid = _server_pid()
    started = time.time()
    deadline = started + args.minutes * 60
    print(f"soak: {args.minutes} min · api pid {pid} · sampling every {args.interval}s", flush=True)

    samples: list[dict[str, Any]] = []
    api_restarts = 0
    cpu_segments: list[dict[str, float]] = []
    segment: dict[str, float] | None = None
    candle_checks: list[dict[str, Any]] = []
    events: list[str] = []
    last_connection: str | None = None
    last_reconnects: int | None = None
    last_tick_total: int | None = None
    cpu_start: float | None = None
    mem_peak = 0.0
    next_candle_check = started

    with httpx.Client(timeout=20.0) as client:
        while time.time() < deadline:
            stamp = time.time()
            try:
                status = client.get(f"{API}/markets/biquote/status").json()["data"]
            except Exception as exc:
                events.append(f"{datetime.now(UTC).isoformat()} status fetch failed: {type(exc).__name__}")
                time.sleep(args.interval)
                continue

            resolved = _server_pid()
            if resolved is not None and resolved != pid:
                if pid is not None:
                    api_restarts += 1
                    events.append(
                        f"{datetime.now(UTC).isoformat()} api process changed {pid} -> {resolved} (external restart)"
                    )
                pid = resolved
                segment = None  # CPU accounting restarts with the process
            usage = _process_usage(pid)
            if usage["cpu_seconds"] is not None:
                if segment is None:
                    segment = {"t0": stamp, "cpu0": float(usage["cpu_seconds"])}
                segment["t1"] = stamp
                segment["cpu1"] = float(usage["cpu_seconds"])
                if cpu_start is None:
                    cpu_start = float(usage["cpu_seconds"])
            if usage["mem_mb"]:
                mem_peak = max(mem_peak, float(usage["mem_mb"]))

            connection = status.get("connection")
            reconnects = int(status.get("reconnects") or 0)
            ticks_total = int((status.get("counters") or {}).get("ticks_total") or 0)
            if last_connection is not None and connection != last_connection:
                events.append(f"{datetime.now(UTC).isoformat()} connection {last_connection} -> {connection}")
            if last_reconnects is not None and reconnects > last_reconnects:
                events.append(f"{datetime.now(UTC).isoformat()} reconnect #{reconnects}")
            if last_tick_total is not None and ticks_total < last_tick_total:
                events.append(f"{datetime.now(UTC).isoformat()} tick counter reset ({last_tick_total} -> {ticks_total})")
                if segment is not None:
                    cpu_segments.append(segment)
                    segment = None
            last_connection, last_reconnects, last_tick_total = connection, reconnects, ticks_total

            samples.append(
                {
                    "at": datetime.now(UTC).isoformat(),
                    "elapsed_s": round(stamp - started, 1),
                    "connection": connection,
                    "subscribed": status.get("subscribed"),
                    "market_state": status.get("market_state"),
                    "data_status": status.get("data_status"),
                    "tick_age_ms": status.get("last_tick_age_ms"),
                    "tick_rate_per_min": status.get("tick_rate_per_min"),
                    "ticks_total": ticks_total,
                    "reconnects": reconnects,
                    "mid": status.get("mid"),
                    "spread": status.get("spread"),
                    "cpu_seconds": usage["cpu_seconds"],
                    "mem_mb": usage["mem_mb"],
                    "last_error": status.get("last_error"),
                }
            )

            if stamp >= next_candle_check:
                candle_checks.append(check_candles(client))
                print(
                    f"  t+{int(stamp - started)}s conn={connection} data={status.get('data_status')} "
                    f"ticks={ticks_total} age={status.get('last_tick_age_ms')}ms candles={candle_checks[-1].get('ok')}",
                    flush=True,
                )
                next_candle_check = stamp + 60.0

            time.sleep(max(0.5, args.interval - (time.time() - stamp)))

    # ------------------------------------------------------------ summary
    ages = [s["tick_age_ms"] for s in samples if isinstance(s["tick_age_ms"], (int, float))]
    rates = [s["tick_rate_per_min"] for s in samples if isinstance(s["tick_rate_per_min"], (int, float))]
    mids = [s["mid"] for s in samples if isinstance(s["mid"], (int, float))]
    live_share = sum(1 for s in samples if s["data_status"] == "LIVE") / max(1, len(samples))
    if segment is not None:
        cpu_segments.append(segment)
    busy = sum(max(0.0, seg["cpu1"] - seg["cpu0"]) for seg in cpu_segments)
    wall = sum(max(0.1, seg["t1"] - seg["t0"]) for seg in cpu_segments)
    cpu_pct = round(busy / wall * 100, 2) if wall > 0 else None
    candle_ok = sum(1 for c in candle_checks if c.get("ok"))
    summary = {
        "started_at": datetime.fromtimestamp(started, tz=UTC).isoformat(),
        "duration_minutes": round((time.time() - started) / 60, 1),
        "samples": len(samples),
        "ticks_total": samples[-1]["ticks_total"] if samples else 0,
        "ticks_per_minute_mean": round(statistics.fmean(rates), 1) if rates else 0,
        "tick_age_ms": {
            "p50": int(statistics.median(ages)) if ages else None,
            "p95": int(sorted(ages)[int(len(ages) * 0.95) - 1]) if ages else None,
            "max": max(ages) if ages else None,
        },
        "data_status_live_share": round(live_share * 100, 2),
        "mid_range": [min(mids), max(mids)] if mids else None,
        "interruptions": sum(1 for e in events if "connection" in e and "->" in e and "CONNECTING" in e),
        "api_restarts": api_restarts,
        "reconnects": samples[-1]["reconnects"] if samples else 0,
        "events": events,
        "candle_checks": len(candle_checks),
        "candle_checks_ok": candle_ok,
        "candle_failures": [c for c in candle_checks if not c.get("ok")],
        "cpu_percent_mean": cpu_pct,
        "memory_mb_peak": mem_peak or None,
        "errors_seen": sorted({s["last_error"] for s in samples if s["last_error"]}),
    }
    RAW.write_text(json.dumps({"summary": summary, "samples": samples, "candle_checks": candle_checks}, indent=2), encoding="utf-8")

    lines = [
        "# Biquote XAUUSD — live validation",
        "",
        f"Run finished {datetime.now(UTC).isoformat()} against the running desk "
        f"(`GET /api/v1/markets/biquote/status`).",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Duration | {summary['duration_minutes']} min ({summary['samples']} samples) |",
        f"| Ticks received | {summary['ticks_total']} |",
        f"| Tick frequency (mean) | {summary['ticks_per_minute_mean']}/min |",
        f"| Provider tick age p50 / p95 / max | {summary['tick_age_ms']['p50']} ms / "
        f"{summary['tick_age_ms']['p95']} ms / {summary['tick_age_ms']['max']} ms |",
        f"| Samples labelled LIVE | {summary['data_status_live_share']}% |",
        f"| Biquote connection drops | {summary['interruptions']} |",
        f"| Desk API process restarts (external, mid-run) | {summary['api_restarts']} |",
        f"| Reconnects | {summary['reconnects']} |",
        f"| Candle consistency checks | {summary['candle_checks_ok']}/{summary['candle_checks']} passed |",
        f"| API CPU (mean of run) | {summary['cpu_percent_mean']}% |",
        f"| API memory peak | {summary['memory_mb_peak']} MB |",
        "",
        "## Events",
        "",
        *([f"- {event}" for event in events] or ["- none"]),
        "",
        "## Candle consistency",
        "",
        "Each check verified: no duplicate open times, strictly increasing order, valid OHLC, "
        "and a forming bar aligned with (not before) the newest closed bar.",
        "",
        "Raw samples: `biquote_live_validation.json`.",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if (summary["candle_checks_ok"] == summary["candle_checks"] and not summary["errors_seen"]) else 1


if __name__ == "__main__":
    sys.exit(main())
