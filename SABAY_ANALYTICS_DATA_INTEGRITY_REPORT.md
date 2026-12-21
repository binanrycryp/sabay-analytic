# SABAY ANALYTICS — DATA INTEGRITY REPORT

Purpose: state exactly what data the desk now reads, what it validates, where synthetic data remains, and what is still limited. Every statement below is backed by source and/or a read-only live probe.

---

## 1. Data sources (authoritative)

| Layer | File | Role |
| --- | --- | --- |
| Ranged history | `backend/app/services/feed.py` (`history_candles`) | Real provider OHLCV for any requested start/end, paginated (Binance 1000/page up to 14 pages; Yahoo chunked 1d/5d/1mo spans with 15m/30m/60m caps; Biquote timeframes with provider window) |
| History facade | `backend/app/services/market.py` (`history`) | Metadata envelope; never returns tape |
| Live candles | `backend/app/services/market.py` (`candles`) | Live feed cache first; tape only when `SPT_ENV=test` + `test_tape=true` (or explicit `allow_tape=True`); otherwise real history via `history()` |
| Symbols | `backend/app/services/market.py` | `SYMBOL_ALIASES` + `canonical_symbol()` resolves GOLD/XAU, US100/NASDAQ, USOIL/WTI/CL/CRUDE etc. to desk ids |
| Spread | `backend/app/services/market.py` (`spread`) | Read from the live quote (`spread` or `ask-bid`); returns `None` when absent (never invents) |

**Tape policy (enforced and tested):**
- Allowed only when `settings.env == "test"` and `settings.test_tape` is true, or caller explicitly passes `allow_tape=True`.
- Explicit test/demo helper: `market.tape_candles()`.
- Evaluation paths call `allow_tape=False`:
  - `grading._bars` (signal grading)
  - `backtest.run`
  - `strategy_backtest.run`
  - `scripts/measure_signal_quality.py`
  - `chart_read` extra-history backfill for screenshot reads
- Verified by `tests/test_integrity_p0_p2.py::test_history_never_falls_back_to_the_tape` (`market.candles(..., allow_tape=False)` returns `[]` when no real history).

---

## 2. History validation & metadata

`feed._validate_history_bars` and `decision.assess` validate real bars before they are used:

| Check | Where | Blocks publication? |
| --- | --- | --- |
| Chronological order (sorted ascending) | `feed._validate_history_bars`, `decision._bar_problems` | yes (`out_of_order`) |
| Duplicate timestamps | both | yes (`duplicates`) |
| OHLC integrity / non-positive prices | both | yes (`invalid`) |
| Future bars (bar end > now) | both | yes (`future`) |
| Missing bars (gaps) | both (counted; gap size reported) | reported as warning/quality metric |
| Closed bars only | `snapshot.closed_bars`, engine `completed_only=True` | forming candle never analysed |
| Stale feed while session open | `decision.assess` | yes (`reasons` + `publication_gate` block) |
| Blocking quote states | `decision.assess` | yes (`OFFLINE/UNAVAILABLE/STALE/CLOSED`) |
| Missing live quote (non-test env) | `decision.assess` | yes |
| Market closed (weekend session for non-24/7) | `decision.assess` / `market_session` | yes (unless `SPT_ENV=test`) |

Metadata returned by `market.history()` / `feed.history_candles()`:
`bars`, `provider`, `provider_symbol`, `basis`, `source="history"`, `complete`, `requested_start`, `requested_end`, `earliest`, `latest`, `count`, `quality` (`invalid`, `duplicates`, `gaps`, `sorted`, `closed_only`), `fetched_at`, `error` / `attempt_errors`.

Cache: in-memory, keyed by symbol/timeframe/basis/range, TTL `history_cache_ttl_seconds = 300`, max 128 entries, failure TTL 20 s, lock-protected. No disk archive (limitation below).

---

## 3. Live provider verification (read-only, `SPT_ENV=dev`)

| Instrument | Tf | Requested | Returned | Provider | Complete | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| XAUUSD | 15m | 500 | 191 | biquote | false | provider publishes a bounded window |
| XAUUSD | 1h | 500 | 167 | biquote | false | same cap |
| EURUSD | 1h | 500 | 354 | yahoo | true | 15m/1h/4h caps: provider limits span per call |
| BTCUSDT | 1h | 500 | 500 | binance | true | paginated |
| BTCUSDT | 4h | 500 | 500 | binance | true | paginated |

Real bars flow into the live decision path:
- `structural.evaluate_any` on XAUUSD 15m (193 bars + 1h 140 HTF bars) → found, `pullback_limit` SELL/LIMIT.
- XAUUSD 1h (169 bars + 4h 100 HTF) → found, `pullback_limit`.
- EURUSD 1h (260 requested from feed cache / history) → found, `pullback_limit`.
- BTCUSDT 4h (260 + 1d HTF 140) → found, `pullback_limit`.
- `analysis.analyze("XAUUSD","15m")` → `data_quality.usable = true`, `technical_validation.lookahead_free = true`, `ict.raw.bos = "bearish BOS"`, `ict.raw.source = "market-intel/1.0.0"`.

---

## 4. Look-ahead protection

- Every indicator/engine in `market_intel.validate()` receives closed bars only; `BaseEngine.run(completed_only=True)` is used and bar dicts are first filtered through `snapshot.closed_bars`.
- Structure swings are confirmed pivots with `confirm_index`/`confirm_time` (engine-level `pivot_confirmation_delay_bars`); BOS/CHoCH require a close beyond the level (`break_requires_close: true`).
- SMC zones are created at the displacement close and are not relabelled historically (`validation_rules.repainting` from the engine).
- ICT sweeps/displacement/FVG are computed on the same closed series and reported with creation/confirmation timestamps.
- Grading forward bars are restricted to `t + step > opened_at` and `t + step <= window_end` (`grading._forward_bars`); no bar from before publication can fill a signal.
- Backtests (`backtest.run`, `strategy_backtest.run`) use closed provider bars only and grade forward on the same series (no refetch inside grading when `forward_bars` is supplied).
- `market_intel.validate()` reports `lookahead_free` (closed-only plus engine statuses).

---

## 5. Data quality gate wiring

`decision.assess` / `decision.publication_gate` is now the single gate used by:
- `plans.create_card` — blocked data → the read is `REFUSED` with `data_quality:<reason>`, no Signal row, no credit consumed for a signal.
- `plans.recheck` — promotion requires an allowed gate.
- `desk_broadcast._wrap` / `publish_from_scan` — no publication when blocked.
- `chart_read` — `quality.unified` in the ledger; blocked reads mark `signal.publication_blocked` and downgrade published quality to `low`.
- `analysis` — `data_quality` block in payload; unusable data downgrades decision quality to `low`.
- `pipeline.evaluate_card` — data stage + publication stage in the decision trace.

Test-env relaxation (documented, not hidden): `SPT_ENV=test` skips the live-quote requirement and session-closed block so CI is independent of weekday/time; production keeps them strict.

---

## 6. Known data-integrity limitations (remaining)

1. **XAUUSD history depth is provider-capped** (Biquote ~191 15m / ~167 1h bars). Ranged pagination cannot exceed what the provider publishes; `complete=false` is reported honestly, and XAUUSD backtests with `requested > available` are `window_limited` (and may return 0 trades if the warm-up window needs more bars than exist).
2. **No local historical archive yet.** History cache is memory-only (TTL 300 s); a restart re-fetches from the provider. Persisting validated bars to disk/SQLite would remove the cap for evaluation.
3. **Yahoo per-request span limits** mean very old intraday history is chunked but may still be incomplete for delisted/limited instruments; completeness is reported.
4. **Market calendar** is weekday/UTC-session based, not a holiday calendar.
5. **Gap detection** reports gaps in quality metadata but does not itself reject a publication for small historical gaps (only staleness/invalid/future/duplicates/order block publication).
6. **Spread** is only available when the provider quote publishes bid/ask (Biquote does); for providers without it, the risk validator reports `missing_spread` (`CONDITIONAL`) rather than inventing a value.
7. **Screenshot-based analyzer reads** still build the series from transcribed candles plus real history backfill; if the transcription is > 1 % away from live price the plan is built from live bars instead, labelled in the payload (`image_block`), as before.

---

## 7. Addendum: persistent local history archive

- New additive table `history_bars` (`models.HistoryBar`) stores only validated real provider bars: `symbol, timeframe, t` PK, OHLCV, provider, provider_symbol, basis (truncated safely to column widths), fetched_at. Tape never enters it.
- `history_archive.read/upsert/counts` handle SQLite and PostgreSQL; any DB error returns empty/writes 0 so market reads never fail.
- `feed.history_candles` order of resolution:
  1. memory cache;
  2. local archive if it spans the requested range (`provider="local_archive"`, `complete=true`, no network);
  3. provider fetch (primary, then labelled fallback), merged with archive bars (fetched bars win overlapping timestamps), revalidated (`invalid/duplicates/gaps/sorted/closed_only`), then fetched bars upserted into the archive;
  4. provider-down fallback: return archived bars honestly (`complete` computed, `error` present) instead of empty if archive has any.
- `market.candles` live path now fills a short live cache from `market.history` outside tests (`_merge_live_with_history`), so a 260-bar engine or 400-bar backtest on XAUUSD is no longer silently truncated to Biquote's ~190 bars.
- Backfill tool: `backend/scripts/backfill_history.py` (default symbols/timeframes, `--bars`). Archive snapshot after warming: 2,347 bars (XAUUSD 297 15m / 307 1h / 86 4h; EURUSD 303/354; BTCUSDT 500/500).
- Coverage limitation remains: the provider still only exposes its recent window per fresh symbol/frame; archive growth is time-accumulated. XAUUSD 15m now returns 606 bars and 1h 546 bars through live+history merge, which clears the warm-up window and lets backtests produce trades; requests above what providers + archive hold are still reported `window_limited=true`.
- Notable fix found while warming: Yahoo's XAUUSD basis note is longer than the 24-char column; archive now truncates metadata fields safely instead of silently dropping those rows (validated by test and archive counts).

## 8. Archive backfill and session/portfolio guards

- Full archive backfill completed: **42/42 symbol/timeframe series OK, 17,912 validated real provider bars** stored; no synthetic tape used.
- Market sessions now include an explicit exchange-holiday guard (`market_hours.py`) shared by data quality, publication session state and `GET /markets/session`.
- Risk validation now checks correlated-cluster and total-book exposure (`portfolio.py`) against open published signals, with same-symbol handling left to the one-active-trade guard.
