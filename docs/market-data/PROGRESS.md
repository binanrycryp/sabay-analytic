# Progress log

## Phase 1 audit (complete, read-only)
| # | Finding | Measured before |
|---|---|---|
| 1 | Warm loop clamped by the read TTL | quotes every 11.6 s, candles 24–47 s |
| 2 | Chart showed closed bars only, never the forming bar | last bar up to 15 min old; bar closes revised retroactively |
| 3 | New TLS handshake per provider call | 627/589/649 ms vs 341/183/104 ms with keep-alive |
| 4 | 4h aggregation grouped by array index | gold 4h last bar 138.9 min old, 04:00/08:00 bars missing |
| 5 | Binance included forming bars, Yahoo dropped them | BTC bar "age" −11 min (future-stamped) |
| 6 | Chart `setData` + `fitContent` on every poll | zoom reset every 5 s |
| 7 | SMDI had no metals/FX adapter, gateway 403 for anon | `409 no_provider`; handshake 403 |

## Completed stages

### Stage 2 — backend refresh engine (`backend/app/services/feed.py`, rewritten)
- Shared keep-alive `httpx.Client` (`_client`, `close_client`), pool 8, 60 s expiry,
  explicit connect/read/write/pool timeouts. Closed on application shutdown.
- `refresh_quote()` / `refresh_candles()` bypass the read TTL: the warm loop now runs
  at its configured cadence (2 s / 6 s) instead of being clamped to 10 s / 30 s.
- Per-key non-blocking single flight (`_flight`): a second refresh for the same key
  returns the cached value instead of repeating the provider call.
- Exponential backoff with jitter (0.5 s → 30 s) plus a per-symbol circuit breaker
  (opens after 4 consecutive failures, holds ≤ 60 s, resets on first success).
- One failing symbol no longer affects the others (no global lock, no fan-out).
- Removed the per-request thread-pool fan-out in `quotes()`; the cache is kept hot.
- **Measured after:** quotes refresh every **1.5–1.9 s**, candle series every **4.3 s**.

### Stage 3 — candle contract + UTC aggregation
- `feed.bucket_start_ms/bucket_end_ms` for 1m, 5m, 15m, 30m, 1h, 4h, 1d, 1w, 1mo.
  Weekly buckets start Monday 00:00 UTC, monthly on the 1st 00:00 UTC.
- `_aggregate()` groups by **bucket time**, never by array position: the 4h bug is
  gone and gaps stay gaps (nothing is fabricated).
- `_normalise()` is the single forming/closed rule for both providers: a bar is
  closed when its bucket ended, the newest open bucket is the forming bar, future
  bars are dropped. Each bar carries `symbol`, `timeframe`, `provider`,
  `provider_ts`, `received_at`, `is_closed`.
- `candles()` returns closed bars only (engines), `chart_bars()` adds `forming`.
- Per-symbol freshness expectations: crypto 8 s, FX 3 min, index 5 min, gold 60 s
  live threshold with a 40 min stale window (its venue is delayed by design).

### Stage 4 — API surface (`backend/app/api/markets.py`, `backend/app/services/market.py`)
- `/markets/candles`: `candles` (closed), `forming`, `data_status`, `provider`,
  `provider_symbol`, `received_at`, `provider_ts`, `age_ms`, `cache_age_ms`,
  `closed_count`. Backward compatible — old fields unchanged.
- `/markets/quotes`: every quote now carries `data_status`, `provider_age_ms`,
  `cache_age_ms` while keeping `ts`, `provider`, `digest`.
- `/markets/diagnostics`: refresh targets, cache sizes, per-symbol quote/candle
  freshness and breaker state. No secrets, no payload dumps.
- Timeframes widened to 1m…1mo in `market.TIMEFRAMES`.

### Stage 5 — chart (`homepage/src/components/app/candles-chart.tsx`)
- `forming` prop drawn last and never counted as closed.
- Incremental painting: full `setData` only when `seriesKey` (symbol:timeframe:provider)
  changes or on first paint; afterwards only changed bars are `series.update()`-ed.
- `fitContent()` runs once per series identity, so user zoom/scroll survives polls.
- Duplicate timestamps are collapsed before painting; markers/levels are re-applied
  per paint and removed before re-creation (no leak).
- Terminal and workspace pass the forming bar; terminal toolbar shows both the quote
  freshness (`LIVE/DELAYED/STALE · Ns old`) and the candle feed status.

### Stage 9 — SMDI path hygiene + docs
- `desk-chart.tsx` no longer asks SMDI for symbols it cannot serve (crypto only),
  removing a guaranteed 409 round trip on every poll for metals/FX/indices/energy.
- As-built dual path documented in `ARCHITECTURE.md`; SMDI streaming limitation and
  provider gaps documented in `KNOWN_LIMITATIONS.md`.

## Tests
- `backend/tests/test_market_data_feed.py` — 17 tests: UTC bucket alignment (4h, 1w,
  1mo), aggregation correctness, gaps, duplicates/late rows, forming/closed split,
  future-bar drop, both-provider consistency, TTL bypass, single-flight dedupe,
  breaker/backoff/recovery, per-symbol isolation, shared client, per-symbol status.
- `backend/tests/test_markets_contract.py` — 3 tests: API contract and diagnostics.
- Full suite: **416 passed, 0 failed** (was 413 + 3 new contract tests).
- Root-cause fix during testing: the feed warmer no longer starts in the test env
  (it was making real network calls mid-suite and causing order-dependent flakes).


## Post-change live validation (3 min, after the Biquote gold adapter)

| Symbol | Quote refresh | Candle refresh | Provider age median | Status |
|---|---|---|---|---|
| XAUUSD | 1.2 s | 1.2 s | 0.2 s | LIVE 155 |
| BTCUSDT | 2.2 s | 6.21 s | 0.6 s | LIVE 155 |
| ETHUSDT | 2.2 s | 6.93 s | 0.6 s | LIVE 155 |
| EURUSD | 2.17 s | 6.93 s | 32.4 s | LIVE 155 |
| GBPUSD | 2.2 s | 6.93 s | 35.2 s | LIVE 155 |
| NAS100 | 2.2 s | 7.21 s | 52728.3 s | STALE 155 |

Raw data: `live-validation-post-biquote.json`, `live-validation.json`. Errors: 0.

## Live validation
See `live-validation.json` and the final report.
