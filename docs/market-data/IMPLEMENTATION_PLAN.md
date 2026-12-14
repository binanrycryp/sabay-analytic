# Implementation plan — market data infrastructure

Derived from the Phase 1 audit (`docs/market-data/PROGRESS.md` holds results).

| # | Work | Status |
|---|---|---|
| 1 | Shared keep-alive HTTP client, clean shutdown | planned |
| 2 | Force-refresh path that bypasses read TTL | planned |
| 3 | Per-key single flight + per-symbol circuit breaker + jittered backoff | planned |
| 4 | Unified candle contract (closed + forming, provider/received timestamps, status) | planned |
| 5 | UTC-aligned aggregation for 1m…1mo (fixes 4h index bug) | planned |
| 6 | Consistent forming-bar rule for Binance and Yahoo | planned |
| 7 | API payloads: forming, freshness, diagnostics endpoint | planned |
| 8 | Chart: incremental `series.update`, no `fitContent` per poll, zoom preserved | planned |
| 9 | Frontend types + status surfacing (`LIVE/DELAYED/STALE/OFFLINE`) | planned |
| 10 | Tests: aggregation, cadence, dedupe, backoff, forming transitions, API contract | planned |
| 11 | Live 10-minute validation, before/after comparison | planned |
| 12 | Operations guide: startup, supervision, recovery, power settings | planned |
| 13 | SMDI streaming with authenticated clients | blocked (needs auth integration decision) |
| 14 | Broker FX/metals live feed | blocked (needs provider credentials) |

Order matters: 1–3 before 4–6 (the refresh engine feeds the contract), 7 before 8
(the chart consumes the new payload), 10 after 9.
