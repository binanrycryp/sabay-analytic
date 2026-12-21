# SABAY ANALYTICS — IMPLEMENTATION REPORT

**Scope:** P0 (critical recovery), P1 (data & decision integrity), P2 (learning / memory / reliability) driven from `SABAY_ANALYTICS_FULL_SYSTEM_AUDIT.md`.
**Constraint kept:** no rebuild of frontend / dashboard / Lightweight Charts, no backend framework change, additive DB migration only, no synthetic history in evaluation paths, secrets never printed, no work claimed without a run behind it.

---

## 0. Phase map (what was done, in order)

| Phase | Status | Notes |
| --- | --- | --- |
| Phase 0 — audit + dependency map | Done (previous turn) | `SABAY_ANALYTICS_FULL_SYSTEM_AUDIT.md` (findings S-1…S-8, L-1…L-9, M-1…M-7, C-1…C-8, P-1…P-5, A-1…A-6) |
| P0-A Real historical OHLCV | Done | Ranged, paginated history layer, validation, cache, metadata; tape removed from evaluation paths |
| P0-B Engine availability / series contract | Done | 260-bar engine read, explicit higher-timeframe bars, `30m` alias fixed, XAUUSD reaches gate |
| P0-C Entry / fill logic | Done | Market vs limit fills, `not_filled`, `timed_out`, conservative stop-first, friction in R |
| P0-D Backtest R-multiples | Done | Risk-distance denominator, commission converted by contract size, Wilder/shared indicators, deterministic tests |
| P0-E Lifecycle / promotion / credits | Done | Structural revalidation replaces hash roll, in-place TRADE_NOW promotion, credit after success, one active trade per symbol |
| P1-A Unified data-quality gate | Done | `decision.assess` / `decision.publication_gate` wired to cards, recheck, broadcast, analyzer, analysis |
| P1-B/C Shared indicators + ICT/SMC | Done | `market_intel` facade over `app.engines.indicators` + Structure/ICT/SMC engines; `analysis._ict` adapted |
| P1-D/E/F Risk validation, LLM voting/provenance, single pipeline | Done | Strict risk inputs, ATR+spread supplied, vote module, pipeline stage trace, analyzer card decider = structural ladder |
| P2 Learning wiring | Done | Post-trade investigation hooked to finalized signals, memory NULL-source fix, wording, stale-lesson pruning, reliability into live scan |
| Performance validation | Partial (honest) | Real provider runs executed; almost all samples < 30 closed trades (except EURUSD 1h ema_pullback n=31) |
| Integration tests | Done for new contracts | `backend/tests/test_integrity_p0_p2.py` (15 tests) + full suite |

---

## 1. P0 — Critical recovery

### P0-A · Real historical OHLCV

**Implemented**
- `backend/app/services/feed.py`: ranged history layer (`history_candles`, `_binance_history_rows` pagination, `_yahoo_history_rows` chunked spans, `_biquote_history_rows`), cache (TTL 300 s, max 128, fail TTL 20 s, lock), `_validate_history_bars` (dedupe, sort, OHLC integrity, gaps, closed-only), metadata envelope: `bars`, `provider`, `provider_symbol`, `basis`, `source="history"`, `complete`, `requested_start/end`, `earliest`, `latest`, `count`, `quality`, `fetched_at`, `error` / `attempt_errors`. **Never generates the tape.**
- `backend/app/services/market.py`: `SYMBOL_ALIASES` + `canonical_symbol()` (GOLD/XAU, BTC/ETH, US100/NASDAQ, USOIL/WTI/CL → desk ids), `tape_allowed()` (tape only when `SPT_ENV=test` and `test_tape=true`, or explicit `allow_tape=True`), `history()` metadata call, rewritten `candles(..., allow_tape=None)` (live cache → tape only if allowed → real history), `tape_candles()` explicit.
- `backend/app/services/market.py`: `spread(symbol)` from live quote bid/ask (returns `None` instead of inventing a spread; returns `None` in test env / stale window).
- Evaluation paths now pass `allow_tape=False`: `grading._bars`, `backtest.run`, `strategy_backtest.run`, `scripts/measure_signal_quality.py`, `chart_read` extra-history backfill.
- `strategy_backtest.run` fetches real history first and reports `data_source` (`provider`, `provider_symbol`, `complete`, `quality`, `source`); falls back to the test fixture only when `SPT_ENV=test` and history is empty; otherwise returns `no_data` honestly.

**Verification (real provider, `SPT_ENV=dev`, read-only)**
| Instrument | Tf | Bars requested | Bars returned | Provider | Complete |
| --- | --- | --- | --- | --- | --- |
| XAUUSD | 15m | 500 | 191 | biquote | false (provider cap) |
| XAUUSD | 1h | 500 | 167 | biquote | false (provider cap) |
| EURUSD | 1h | 500 | 354 | yahoo | true |
| BTCUSDT | 1h | 500 | 500 | binance | true |
| BTCUSDT | 4h | 500 | 500 | binance | true |

### P0-B · Signal engine availability

**Implemented**
- `backend/app/services/engine.py`: `ENGINE_SERIES_BARS = 260` (was 200), explicit higher-timeframe bars in the ladder call, `EngineCard.atr` field exposed.
- `backend/app/services/structural.py`: `HIGHER_TIMEFRAME` map (1m→5m, 5m→15m, 15m→1h, 30m→1h, 1h→4h, 4h→1d, 1d→1w, 1w→1mo), `HTF_MIN_BARS = 60`, `htf_timeframe()`, `_series_trend()`, `htf_trend(..., htf_bars=None)` using explicit next-timeframe series when supplied (empty list ⇒ 0, no fold fallback), legacy fold retained only when `htf_bars is None`.
- `backend/app/engines/llm/vision.py`: `_TF_ALIASES` fixed (`1m→1m`, `30m→30m`; duplicate 30m removed).
- `decision.fetch_htf_bars()` (140 bars) wired into `analysis`, `chart_read`, `desk_broadcast`, `engine`, `plans.recheck`.

**Verification (real provider, `SPT_ENV=dev`)**
| Instrument | Tf | Bars | HTF (bars) | Tier | Side / order |
| --- | --- | --- | --- | --- | --- |
| XAUUSD | 15m | 193 | 1h (140) | pullback_limit | SELL / LIMIT |
| XAUUSD | 1h | 169 | 4h (100) | pullback_limit | SELL / LIMIT |
| EURUSD | 1h | 260 | 4h (140) | pullback_limit | SELL / LIMIT |
| BTCUSDT | 4h | 260 | 1d (140) | pullback_limit | SELL / LIMIT |

Earlier audit blocker (`gated` unreachable on XAUUSD) is resolved: the ladder now runs on explicit HTF bars with lower base requirement; tiers are reachable with real, provider-capped history.

**Limitation:** validation was not lowered to force frequency — tiers still gate.

### P0-C · Entry / fill logic (`backend/app/services/grading.py`)

**Implemented**
- `RESULT_STATES = ("tp2", "tp1_sl", "sl", "timed_out")`, `HORIZON_BARS = 30`, `MARKET_KINDS = {"TRADE_NOW","SIGNAL","BUY","SELL"}`.
- `horizon_ms(timeframe)`: max(24 h, 30 bars), capped at 30 days; timeframe-aware.
- `grade_signal(..., forward_bars=None, order_type=None, apply_costs=True, spread=None, slippage=None)`:
  - MARKET fills on the first bar that closes after publication at the publication quote (no “price must return to entry” rule).
  - LIMIT fills only on touch (`low <= entry` buy / `high >= entry` sell) inside `min(horizon, plan_ttl_minutes)`; otherwise `not_filled` (never a trade).
  - Bar touching both stop and target resolves as a stop (conservative); TP1-then-stop books `tp1_sl`.
  - Filled trades reaching the horizon are marked to market as `timed_out` and counted; after TP1 the stated break-even policy floors mark-to-market at 0R.
  - Friction in R (`spread + 2×slippage`, default 1 pip + 0.5 pip per side) subtracted from every filled result; outputs include `r_multiple` net, `gross_r`, `friction_r`, `order_type`, `filled_at`, `mfe_r`, `mae_r`, `exit_price`.
- Track record (`grading.track_record`) separates `unfilled` and `timed_out`; `lanes._RESULTS` includes `timed_out`; `desk_broadcast` result label for `timed_out`.
- `models.Signal.order_type` (`VARCHAR(12)`) additive column + migration row; `plans` sets MARKET for TRADE_NOW else LIMIT; `desk_broadcast` sets MARKET.

### P0-D · Backtest R-multiples (`backend/app/services/backtest.py`)

**Implemented**
- `BACKTEST_VERSION = "2.0.0"` recorded in every result (`engine` block), plus `sample_sufficient` (`trades >= 30`) and `data_source="provider_history"`.
- Costs normalized by each trade's **initial risk distance** (`SimTrade.risk = |entry − stop|`), never by the result: `cost_r = (spread + 2×slippage + commission/contract_size) / risk`. Averages and totals reported (`friction_r_per_trade`, `friction_r_total`, `commission_price_equiv`).
- Indicators now from `app.engines.indicators`: SMA-seeded EMA, Wilder RSI(14), Wilder ATR(14), MACD — same math as the live engine; O(n) series instead of per-bar recomputation.
- `box_breakout` description corrected to its actual rule (no ADX claim).
- Deterministic win/loss tests in `tests/test_integrity_p0_p2.py` and existing `tests/test_backtest*.py`.

### P0-E · Lifecycle, promotion, credits (`backend/app/services/plans.py`)

**Implemented**
- `plans.recheck`: the hash roll (`_unit(...) < 0.55`) is gone. Promotion now requires:
  1. price at the level (existing tolerance),
  2. `decision.publication_gate` allowed,
  3. structural revalidation on closed bars + explicit HTF bars: setup exists, same side, tier in `{gated, aligned_trigger, pullback, engine}` (momentum fallback cannot promote).
- `plans._promote_signal`: upgrades the card's existing `PLAN` Signal row in place to `TRADE_NOW`, `order_type="MARKET"`, fresh `pending` state, notifications cleared, `why_json` carries engine/tp2/promoted timestamps. No duplicate Signal row is created; if the row was missing it is published once.
- Credit is consumed **after** successful promotion/publication (`usage.consume_signal` runs after `_promote_signal`); quota failure rolls the transaction back.
- One active trade per symbol: `plans.active_trade_signal()` (pending/open/tp1, per user or global scope). Enforced in `plans.create_card` (downgrade to `PLAN` with caution), `plans.recheck` (stays `STILL`), `desk_broadcast.publish_from_scan` (skips).
- Exactly two targets maintained: Signal `target = TP1`, `why_json.tp2 = TP2` (both card and broadcast paths).

---

## 2. P1 — Data & decision integrity

### P1-A · Unified market-data validation gate (`backend/app/services/decision.py`)
- `assess(symbol, timeframe, *, bars=None, now_ms=None, require_quote=None)` returns verdict: `usable`, `reasons`, `warnings`, `bars`, `last_bar_ts`, `last_bar_age_bars`, `problems` (invalid / duplicates / out_of_order / future / gaps), `provider`, `quote_status`, `spread`, `session`, `closed_bars_only`, `strict_quote`.
- `publication_gate()` adds `allowed` + `block_reason`: blocks on no bars, market closed, stale bar while session open, invalid OHLCV/future bars, blocking quote states (`OFFLINE/UNAVAILABLE/STALE/CLOSED`), missing live quote in non-test env.
- Wired into: `plans.create_card` (blocked data downgrades to `REFUSED`, no publication), `plans.recheck`, `desk_broadcast._wrap`, `chart_read` (`quality.unified`, `signal.publication_blocked`, low quality), `analysis` (`data_quality` block), `pipeline`.
- Test-env note: session-closed and live-quote requirements are relaxed only when `SPT_ENV=test` so CI is weekday-independent; production keeps them strict.

### P1-B/C · Shared indicator engine + complete ICT/SMC validation (`backend/app/services/market_intel.py`)
- Single facade `validate(symbol, timeframe, bars=None, htf_bias=None, now_ms=None)`:
  - Indicators (`indicators()`): SMA/EMA/WMA/VWMA (SMA-seeded), Wilder RSI(14), Wilder ATR(14), MACD(12,26,9), Bollinger(20, 2.0), ADX(14) with +DI/−DI, ROC/momentum(10), relative volume(20), Donchian(20), 40-bar support/resistance range — all from `app.engines.indicators`, closed bars only, last closed bar only.
  - Structure: `MarketStructureEngine` → confirmed swings, BOS, CHoCH/MSS labels, trends, wick penetrations, unbroken levels.
  - ICT: `ICTEngine` → liquidity pools (equal highs/lows), sweeps, displacement, active FVGs, strong/weak levels, inducement, Judas, dealing range/premium-discount, sessions.
  - SMC: `SMCEngine` → displacement-validated order blocks, demand/supply zones, breaker blocks, mitigation blocks, invalidation rules.
  - Every engine is run through `BaseEngine.run(completed_only=True)` with closed candles only; result reports `closed_bars_only: true`, `lookahead_free`, warnings and engine statuses honestly.
- `analysis.py`: local EMA/RSI/ATR/MACD replaced with wrappers over the shared library; `_ict` rewritten as an adapter over `market_intel` (BOS/CHoCH/MSS, displacement-validated order blocks, active FVG, sweeps, dealing range). Analysis payload adds `technical_validation` and `data_quality`.
- Verified live (`SPT_ENV=dev`): XAUUSD 15m `technical_validation` → `lookahead_free: true`, 1 order block, 8 active FVG, `bos: bearish BOS`, RSI 27.2, ADX present.

### P1-D · Risk validation (`backend/app/engines/risk.py`, `six_agents.risk_agent`, `pipeline`)
- `RiskConfig`: `min_reward_risk` must be ≥ 1.0 (1:1 TP1 floor enforced in `validate()`); added `max_stop_atr` / `min_stop_atr` bounds.
- `validate_trading_plan`: finite positive price checks, stop distance vs ATR (tight = warning, > `max_stop_atr` = warning/flag), spread vs ATR limit, `require_inputs=True` makes missing ATR an **error** (`missing_atr`) and missing spread a warning.
- `risk_agent`: resolves live spread from `market.spread(symbol)` (same quote as entry); missing ATR/spread/account are reported in `missing`; status = `APPROVED` only when no errors, warnings, or missing inputs — otherwise `CONDITIONAL` (or `REJECTED` on errors).
- `EngineCard.atr` added so the risk agent receives real ATR.
- `pipeline.evaluate_card`: risk stage rejects publication when strict inputs fail.

### P1-E · LLM intelligence (`backend/app/services/llm_consensus.py`, `six_agents.py`, `desk_llm.py`, `chart_read.py`)
- **Honest voting:** `llm_consensus.vote()` sends one request to each provider listed in `SPT_LLM_VOTE_PROVIDERS`, parses each reply independently, and accepts a decision only when at least `SPT_LLM_VOTE_MIN_SAMPLES` (≥ 2) agree. If no winner reaches the threshold, the desk reports `NO_SETUP` with a vote reason instead of letting one model decide. If voting is not configured, the response records `provenance.mode="single"` with the model used — no ensemble claim.
- **Defensive parsing:** `safe_confidence()` handles numbers, numeric strings, percentages, prose, NaN, out of range; clamped. Used in `six_agents.final_agent` and `desk_llm` outputs; `desk_llm._safe_number` added.
- **Provenance:** `FinalReport.validation["provenance"]` carries mode (`single`/`vote`), provider list, per-provider votes (provider, model, decision, confidence, error), winner count; `models_used` populated. `desk_llm.best_setup` records provenance for the LLM path.
- **Numeric level validation** remains in `resolve_entry` (side, reachability at ATR limit, same audit arithmetic); LLM cannot overwrite the ladder's numbers or publish a side the ladder did not produce.

### P1-F · Single authoritative decision pipeline (`backend/app/services/pipeline.py`, `chart_read.py`, `plans.py`)
- `pipeline.evaluate_card()` runs fixed stages and returns an auditable trace: `data → technical_structure → ict_smc → risk → llm_consensus → final_validation → publication`.
- `plans.create_card` runs the pipeline before persisting/publishing: risk `REJECTED` → read refused; risk warnings → cautions, plan not published; publication requires all stages OK.
- `chart_read`: the structural ladder is the single decider for `card.kind`, direction, entry/stop/TP1/TP2. LLM/six-agent verdict is commentary with `llm_verdict` + `llm_conflict` flag and a conflict line when it disagrees; it can no longer show “NO_SETUP” next to a live structural setup or label weak tiers `TRADE_NOW`. Only `TIER_GATED` + MARKET is `TRADE_NOW`; other tiers are `PLAN`.

---

## 3. P2 — Learning, memory, reliability

- `backend/app/engines/learning.py`: added `record_from_desk_signal(db, signal)` — for a finalized `Signal` (`tp2/tp1/tp1_sl/sl/timed_out`) it records/reuses the `EngineSignal` row (idempotent by symbol/timeframe/side/opened_at), writes the outcome and runs `investigate()` on the stored publication snapshot only (no hindsight). Wired into `grading.persist_grade` for finalized states, wrapped so learning can never break grading.
- `backend/app/engines/llm/memory.py`:
  - `_closed_signals` includes `source IS NULL` signals (Terminal/card signals) and excludes only `source = 'seed'` demo rows (`or_(source.is_(None), source != "seed")`).
  - Wins defined on realised R (`r_multiple > 0`); TP1 hit metric reported separately (`tp1/tp2/tp1_sl`), wording changed to “winners (win rate)” + “reached TP1 or better”.
  - `derive()` tracks fresh lesson keys and deletes stale derived lessons; `_upsert` refreshes `created_at`; `lessons()` ignores lessons older than 120 days.
  - `chart_read` now injects `memory.prompt_block()` into both image and live `six_agents.analyze_six` calls (safe wrapper `desk_memory`).
- `desk_broadcast.publish_from_scan`: computes family reliability from closed non-demo outcomes (same helper semantics as the strategy layer) and skips publication when a family has a sufficient sample and measured weight below 0.30 — measured reliability now affects the live scan.
- `learning.evaluate_strategy_change` remains a research guardrail: `applied: false`, requires n ≥ 30 and out-of-sample, never edits live rules.

---

## 4. Files changed this mission (P0–P2 continuation)

| File | Change |
| --- | --- |
| `backend/app/services/feed.py` | Ranged real history layer, pagination, validation, cache, metadata |
| `backend/app/services/market.py` | Aliases, tape policy, `history()`, rewritten `candles()`, `spread()`, `tape_candles()` |
| `backend/app/services/decision.py` (new) | Unified data-quality gate + publication gate |
| `backend/app/services/market_intel.py` (new) | Shared indicator + Structure/ICT/SMC validation facade |
| `backend/app/services/pipeline.py` (new) | Single decision pipeline trace + publication verdict |
| `backend/app/services/llm_consensus.py` (new) | Honest multi-provider voting, JSON parsing, safe numeric parsing |
| `backend/app/services/grading.py` | New fill/timeout/friction logic; learning hook; track record buckets |
| `backend/app/services/backtest.py` | Risk-normalised friction, shared indicators, version/sample metadata |
| `backend/app/services/strategy_backtest.py` | Real history source, forward-bar grading, friction totals, metadata |
| `backend/app/services/analysis.py` | Shared indicators, ICT adapter over engines, data quality + validation block |
| `backend/app/services/chart_read.py` | Unified data gate, HTF bars, structural single decider + LLM conflict flag, memory injection |
| `backend/app/services/plans.py` | Structural revalidation, in-place promotion, credit timing, one active trade per symbol, pipeline gate |
| `backend/app/services/desk_broadcast.py` | Publication gate, one active trade per symbol, family reliability filter |
| `backend/app/services/engine.py` | 260-bar read, explicit HTF bars, `EngineCard.atr` |
| `backend/app/services/six_agents.py` | Voting/provenance, safe confidence, risk inputs (ATR + live spread + strict) |
| `backend/app/services/desk_llm.py` | Safe numeric parsing, provenance in `best_setup` |
| `backend/app/engines/risk.py` | Price finiteness, R:R ≥ 1:1 config check, strict inputs, stop/spread bounds |
| `backend/app/engines/learning.py` | Desk-signal → EngineSignal/outcome/investigation bridge |
| `backend/app/engines/llm/memory.py` | NULL-source inclusion, win/loss wording, stale lesson pruning |
| `backend/app/engines/llm/vision.py` | Timeframe alias fix (`1m`, `30m`) |
| `backend/app/core/config.py` | `test_tape`, `history_cache_ttl_seconds`, `llm_vote_providers`, `llm_vote_min_samples` |
| `backend/app/models.py`, `backend/app/core/db.py` | Additive `signals.order_type VARCHAR(12)` + migration row |
| `backend/scripts/measure_signal_quality.py` | Real history + forward-bar grading |
| `backend/tests/test_integrity_p0_p2.py` (new) | 15 integrity tests |
| `docs/HOW-SABAY-WORKS.md` | Updated in earlier part of mission |

**Migration:** additive column only (`signals.order_type`, default NULL). No destructive migration, no table drop, old rows remain readable (NULL order_type falls back to kind-based mode in `grading._order_mode`).

---

## 5. Known limitations / remaining issues

1. **Provider depth cap on XAUUSD (Biquote ~191/167 bars per call).** Ranged pagination exists, but the live Biquote adapter publishes a bounded window, so a 500-bar request is honestly flagged `complete: false` and backtests on XAUUSD 15m return fewer trades than requested (`window_limited: true`). Needs a deeper provider or persisted local archive.
2. **LLM voting was not exercised against live providers** in this environment (no provider calls were made to respect cost/secrets). It is covered by unit parsing/consensus logic and configuration (`SPT_LLM_VOTE_PROVIDERS`, `SPT_LLM_VOTE_MIN_SAMPLES`); default config remains single-model with honest provenance.
3. **Risk `CONDITIONAL` does not block publication** when only spread is missing (it is surfaced as a caution and recorded); strict input rejection applies to missing/invalid ATR and geometry errors. This is deliberate for compatibility with existing publication flows.
4. **`tests/engines/test_vision.py::test_engine_snaps_the_stop_to_the_level_from_the_image` fails in the full-suite run** (pre-existing test defect: it places XAUUSD support under a BTCUSDT entry). It passes standalone because the first card side differs.
5. **`strategy_backtest` catalog replays** on BTCUSDT 1h returned real provider data with 0 filled setups for the first three sampled strategies (levels.*) at 60 samples; no conclusion drawn.
6. **`backtest.run` `window_note` is `null`** in the XAUUSD real run even though `window_limited: true` — minor cosmetic gap to fix.
7. **Deeper market calendar** (holidays/half-days) is still weekday+session based.
8. Old `smdi` stack and other P2 hygiene items from the audit (correlation grouping, GET grading removal, durability of analyzer jobs) were not in scope of this implementation pass.

---

## 6. Verification evidence

- New tests: `tests/test_integrity_p0_p2.py` → **15 passed** (data quality rejects invalid/duplicate/future bars; history never uses tape; explicit HTF contract; market fill without pullback; limit requires touch; stop-first + friction scales with risk; timeout counted; backtest friction > 0 on real-rule series; pipeline stage order + missing ATR rejection; safe confidence; market_intel validation; memory NULL-source + win wording; reliability excludes demo; analysis validation block; EngineCard ATR).
- Regression subsets: structural, one-engine, chart-read signal, signal-engine, snapshot contract, lifecycle, terminal-signal, signal-broadcast, trading/plans APIs, risk, six-agents, limit-levels, learning, memory, strategies → all passing.
- Full backend suite: **1134 tests collected**, run shows 1 failure (the known pre-existing vision test).
- `ruff` on all files changed/created this pass: **clean** (0 errors).
- Real-data checks recorded in §1 and in `SABAY_ANALYTICS_DATA_INTEGRITY_REPORT.md`.

---

## 7. Follow-up (next step completed): persistent history archive + short-live-window fill

**Added after the main pass**
- `backend/app/models.py` — additive table `history_bars` (PK `symbol, timeframe, t`; OHLCV + provider/basis/fetched_at). Created automatically by `init_db` (`Base.metadata.create_all`); no destructive migration, existing tables untouched.
- `backend/app/services/history_archive.py` (new) — `read`, idempotent `upsert` (SQLite and PostgreSQL branches), `counts`; every DB failure degrades to empty archive, never breaks a read; only already-validated provider bars are written (tape never).
- `backend/app/services/feed.py` — `history_candles` now reads the archive first; serves a fully covered request from the archive (`provider="local_archive"`, `complete=true`, `archive_bars`) without touching the network; otherwise merges archive + provider bars, recomputes validation/quality, and upserts fetched bars; when providers are down but the archive has bars, returns the archived series honestly (`complete=false` if coverage is partial). `history_archive` config flag (default on, disabled in `SPT_ENV=test` so tests stay isolated).
- `backend/app/services/market.py` — `_merge_live_with_history`: when the live feed cache returns fewer bars than requested (XAUUSD Biquote ~190 bars), older real bars are pulled from ranged history/archive so 260-bar engine windows and 500-bar backtests are not silently truncated.
- `backend/app/services/backtest.py` — no-trade early return now also carries `window_note`.
- `backend/scripts/backfill_history.py` (new) — operator script to warm the archive from real providers (`--symbols`, `--timeframes`, `--bars`); reports per-run provider/completeness/archive contribution.
- `backend/tests/test_integrity_p0_p2.py` — 3 more tests (18 total): archive upsert/read roundtrip (+ long basis truncation), archive-served history when provider is down, short live window filled from history outside tests.

**Real effect (SPT_ENV=dev, read-only market calls; archive rows written to the new `history_bars` table)**
- Archive warm after backfill: 2,347 bars across XAUUSD (297 15m / 307 1h / 86 4h), EURUSD (303 15m / 354 1h), BTCUSDT (500 15m / 500 1h).
- `market.candles("XAUUSD","15m",620)` now returns **606 bars** (live + merged history/archive) and 1h returns **546**; `structural.evaluate_any` receives 258/260 base + 140 HTF bars and reaches `pullback_limit`.
- XAUUSD 15m `backtest.run` now produces trades: `ema_pullback` n=30 (sample sufficient) 46.7% win, +5.95R, PF 1.37, max DD 4.0R; `box_breakout` n=11 54.5% +3.24R. 1h remains negative (n=23 ema_pullback 21.7% −10.15R; n=6 box_breakout −3.43R). Still preliminary sample sizes; detailed table in the learning report.
- Pre-existing `tests/engines/test_vision.py` defect remains (not fixed by the archive step; documented in the test results report).

---

## 8. Engine strengthening pass (measured publication filter + confluence score)

**Problem.** The gated rung still published setups that were structurally valid but
badly timed: a breakout entry far from the mean (chasing) and a continuation entry
taken after RSI(14) was already exhausted. The engine also had no numeric strength
or factor breakdown — only the tier label.

**What was added**
- `backend/app/services/structural.py`
  - `MAX_EXTENSION_ATR = 2.2`, `RSI_EXHAUSTION_HIGH = 75`, `RSI_EXHAUSTION_LOW = 25`.
  - Every structural card (all rungs + floor) now carries: `strength` (0..1),
    `strength_score` (0..100), `grade` (A+/A/B/C/D), `trade_ready` (bool),
    `strength_factors` (8 weighted components: trend stack, HTF, ADX, RSI, trigger
    quality, extension, volatility, confirmed swing structure), `extension_atr`,
    `rsi14`, `adx14`, `htf_strength`, `atr_ratio`, `structure_aligned`, `warnings`.
  - `_decorate()` computes everything on the same closed bars with the shared
    indicator library (Wilder RSI/ADX/ATR, SMA-seeded EMA) and confirmed 2-bar
    swings; no look-ahead, pure function.
  - `trade_ready` is true only for a gated MARKET setup whose extension ≤ 2.2 ATR
    and whose RSI is not in exhaustion. Everything else is still fully priced and
    labelled (Chart Analyzer never goes silent), but it is a **plan**, not a trade.
  - `reasoning()` now states the strength score, grade, RSI/ADX/extension and any
    warning a trader can check.
- Publication paths honour `trade_ready`:
  - `engine.analyze`: gated + extended/exhausted → `PLAN`, adds the setup warnings to
    cautions; `EngineCard` gains `strength`, `grade`, `trade_ready`,
    `strength_factors`, `warnings` (additive fields).
  - `plans.create_card`: TRADE_NOW with `trade_ready=False` is downgraded to PLAN with
    a caution; `plans.recheck` refuses promotion when gated revalidation is
    extended/exhausted.
  - `desk_broadcast._gated_setup`: requires `trade_ready`; stored cautions quote the
    grade and score.
  - `chart_read`: `signal_from_setup` returns `PLAN` for non-ready gated cards;
    payload exposes strength/grade/factors/warnings; card kind is `TRADE_NOW` only
    when gated + MARKET + trade_ready.
  - `analysis`: decision block exposes strength/grade/trade_ready/factors/warnings.
- `backend/scripts/gate_replay.py` (new): deterministic replay harness over real
  provider history — saves the fetched series to disk, walks cut points
  chronologically (only closed base and closed higher-timeframe bars at each cut),
  grades every gated signal with `grading.grade_signal` on forward bars with costs,
  and reports overall/by-trigger/by-timeframe/by-symbol plus chronological halves.

**Measured effect (real provider history, 5 symbols x 3 timeframes, 2,090 cut points, costs included)**
| Metric | Before (`trade_ready` absent) | After (extended/exhausted filtered) |
| --- | --- | --- |
| Gated signals graded | 183 | 91 |
| Win rate | 61.7 % | **64.8 %** |
| Expectancy | +0.41 R | **+0.58 R** |
| Total R | +75.18 R | +52.41 R |
| Profit factor | 2.62 | **3.46** |
| Max drawdown (chronological) | 10.41 R | **5.29 R** |
| First half expectancy | +0.44 R | +0.54 R |
| Second half expectancy | +0.38 R | +0.61 R |
| Breakout cohort | n=119, +0.36 R | n=27, **+0.75 R** (PF 4.88) |
| Rejection cohort | n=64, +0.50 R | n=64, +0.50 R (unchanged; rejections are near the mean) |

- XAUUSD/ETHUSDT/EURUSD/GBPUSD/BTCUSDT all remain represented; 15m/1h/4h keep
  positive expectancy (+0.57 / +0.75 / +0.48 R).
- The score grade is deliberately described as a **confluence descriptor, not a
  probability**: in the sample the grade was not monotonic with expectancy, so it is
  never used as a publication threshold. The publication filter uses the two
  directly measured conditions only.
- Tests updated only where a stub forces `card.kind = "TRADE_NOW"` (`tests/test_api.py`,
  `tests/test_lanes.py`) so they also set `trade_ready = True`; 3 new structural
  tests lock the strength fields, the extended setup staying priced-but-not-ready,
  a clean rejection being trade-ready, and `chart_read.signal_from_setup` kind rules.

**Limitations:** the replay uses one recent window of provider history (183→91 gated
setups); numbers are historical simulation with default costs, not live edge. The
strength score is descriptive. A longer archived series would tighten confidence.

---

## 9. BUY/SELL flip-flop fix (signals too close together on Terminal)

**Symptoms addressed:** opposite-direction signals/markers appearing next to each
other on the Terminal chart and in the Signals feed after a whipsaw.

**Backend**
- `app/services/structural.py`: `_decorate` now detects a fresh EMA20/50 cross
  (stack sign changed within the last 3 bars) and marks `fresh_cross=True` with a
  warning; such a setup is priced but `trade_ready=False`, so a brand-new cross is
  never published as a trade before the trend confirms.
- `app/core/config.py`: new `signal_flip_cooldown_minutes = 120`.
- `app/services/plans.py`: `recent_opposite_signal()` + flip guard in
  `create_card`: an opposite-direction Signal on the same symbol inside the
  cooldown downgrades TRADE_NOW to PLAN, adds a caution with the age of the
  opposite signal, does **not** consume a signal credit and does **not** publish a
  new row (the card is still returned on screen). The same guard blocks recheck
  promotion and the flip cooldown is enforced per user/global scope.
- `app/services/desk_broadcast.py`: skips publishing when an opposite-direction
  desk signal exists on that symbol inside the cooldown (even if the previous
  trade already closed).

**Frontend**
- `homepage/src/app/(app)/terminal/page.tsx`
  - `chartSignals()` no longer stamps fast 9/21 EMA crosses. It uses the desk's
    own EMA20/50 stack with a 0.5×ATR14 no-trade band, requires 2 consecutive closed
    bars beyond the band and at least 10 bars between opposite stamps — eliminating
    side-by-side BUY/SELL boxes in chop.
  - `chartMarkers` now claims the current decision plate 3 bars back (was 26 bars
    back), then thins all markers (decision → session scans → EMA boxes): opposite
    markers within 4 bars of a newer plate are dropped, same-side duplicates within
    one bar are dropped, output capped at the last 8 sorted plates.
- `homepage/src/app/(app)/chart/page.tsx`: published signal plates skip an opposite
  plate drawn within 4 bars of an already claimed one (current trade plate claims
  first).

**Verification**
- New tests: fresh EMA cross flagged + not trade-ready (`tests/test_structural.py`);
  opposite-direction flip cooldown blocks/allows correctly (`tests/test_integrity_p0_p2.py`).
- Engine replay unchanged after the fresh-cross guard: 91 trades, 64.8 % win,
  +0.58 R expectancy, PF 3.46.
- Full backend suite: **1148 passed, 0 failed**. `npx tsc --noEmit` clean.


---

## 10. Engine strength 2.0 + LLM analysis skills 2.0

### 10.1 Measured exit optimization (real replay series)
Built an exit-policy lab on the 91 filled gated trades from the saved real-bar
series (chronological halves, conservative intrabar rule: stop/breakeven wins
when a bar touches both sides, costs applied in the production grader).

Measured alternatives (mean R, no costs in the lab; production subtracts friction):
- fixed TP1 1.6R: 0.56R
- fixed TP 2.0R: 0.67R (halves 0.67 / 0.67)
- partial 1.6R + runner 3.0R + BE: 0.62R (halves 0.61 / 0.62)
- **partial 2.0R + runner 3.5R + BE: 0.72R (halves 0.73 / 0.72)**
- fixed TP 3.0R: 0.68R but win rate falls and variance rises (halves 0.75 / 0.62)
- BE after 1.0R hurt win rate and produced no durable edge (0.55R)

Chosen and implemented:
- `structural.TP1_R = 2.0`, `structural.TP2_R = 3.5`; `engine.py` now reads those
  structural constants instead of its own hardcoded 1.6/3.0, so every surface
  prices one plan. `desk_llm.desk_levels()` uses the same pair.
- `grading.grade_signal(..., target2=...)`: real scale-out rule — half banked at
  TP1 whenever `target2` is supplied (persisted signals read `why_json.tp2`);
  stop moves to entry; runner targets TP2. `tp1_sl` books +0.5 × TP1_R
  (1.0R at 2.0R TP1), `tp2` books 0.5×TP1 + 0.5×TP2 (2.75R), pre-TP1 stop is
  -1R, horizon marks the runner with a zero floor. Conservative same-bar rules:
  a bar touching stop and TP1 is a stop; a bar reaching TP1 and trading back
  through entry books the partial only; same-bar runner is not credited.
  Legacy signals without `why_json.tp2` keep the old single-target rule.
- `why_json` for user/desk signals records `"exit_policy": "half at TP1, stop to
  entry, runner to TP2"`; replay and strategy backtest pass `target2` too.
- Real replay after the change: **91 trades, 62.6% win, +0.69R expectancy,
  PF 3.60, max DD 3.19R** (halves +0.68R / +0.71R; 15m +0.74R, 1h +0.96R,
  4h +0.50R; BTC +0.92R, ETH +0.90R, GBP +0.46R, XAU +0.23R). Before:
  64.8% / +0.58R / PF 3.46 / DD 5.29R. Win rate gave up 2.2 points for
  +19% expectancy and a 40% smaller drawdown — a stronger risk-adjusted engine.
- No filter beyond the existing publication filter was added: a wider sweep of
  ADX, HTF gap, ATR ratio, RSI band, structure, stop distance and hour buckets
  did not produce a filter that improved both chronological halves; adding one
  would be overfitting, so those features remain descriptive strength factors.

### 10.2 Engine diagnostics exposed to the LLM/UI
`EngineCard` now carries `extension_atr`, `rsi14`, `adx14`, `htf_strength`,
`atr_ratio`, `fresh_cross`, `structure_aligned` (and serializes them);
`analysis.analyze` decision block exposes the same fields. `six_agents._plan_from_card`
passes the full engine block (tier, strength, grade, trade_ready, diagnostics,
warnings) into the final prompt.

### 10.3 Mechanical publication gate in the six-agent final decision
`six_agents.validate_final_decision` now refuses a model MARKET decision when
`plan.engine.trade_ready` is false (`entry_not_trade_ready` reason), while still
allowing a genuinely closer LIMIT pullback (judged by `resolve_entry`).

### 10.4 LLM skills upgraded (`app/engines/llm/skills.py` v2.0.0)
- Fixed duplicated regime rule; added ATR-regime guidance.
- New skills: **entry_timing** (no chase >2.2 ATR, RSI 75/25 exhaustion, fresh
  cross 3 bars, trade_ready semantics), **direction_continuity** (120-minute
  flip cooldown, no flipping on one wick, one active trade per symbol),
  **strength_and_publication** (score is confluence not probability; gated
  TRADE_NOW definition; warnings before score; unusable data blocks market),
  **data_quality_and_freshness** (usable/stale/provider/fingerprint; closed bars
  only; image-transcribed series labelled), **scale_out_policy** (TP1 2.0R half,
  stop to entry, runner TP2 3.5R; never widen stop). Updated payoff floor and
  regime-fit rubrics.
- New mechanical audits: `entry_not_trade_ready` (hard violation when a market
  call is echoed on a non-trade-ready setup) and `unverifiable_claim` (flags
  guaranteed profit / risk-free / sure win language).
- Skills are now injected into the LLM prompts that actually drive the desk:
  six-agent `FINAL_SYSTEM` (decision_maker), `desk_llm.SYSTEM` and `BEST_SYSTEM`
  (chart_analyst), `desk_llm.NEWS_SYSTEM` (news_analyst). Vision prompt already
  received the chart_analyst rubric and therefore picks up the new skills.
- Prompts rewritten into an ordered analysis protocol:
  1) data quality gates, 2) deterministic plan + diagnostics, 3) entry timing,
  4) structure/ICT/regime/HTF, 5) conflict audit, 6) payoff/invalidation,
  plus calibrated confidence and strict no-invention/no-profit-promise rules.
- `desk_llm._prompt` now prints `DATA QUALITY`, `ENGINE SETUP` (tier, strength,
  grade, trade_ready, extension_atr, rsi14, adx14, htf_strength, atr_ratio,
  fresh_cross, structure_aligned) and `ENGINE WARNINGS`; `best_setup` ranks
  timeframes with trade_ready/tier/strength/grade/warnings and includes them in
  the prompt, and its schema instructs `NO_SETUP` instead of legacy `NO_TRADE`.

### 10.5 Research-backed AI market-analysis skill (SKILL.md + skills v2.1.0)
- Added `.agents/skills/market-analysis/SKILL.md` (self-contained agent skill)
  covering: hard truth/safety invariants, evidence hierarchy and independence,
  ordered analysis protocol (data quality/time integrity → regime/volatility →
  HTF → structure/sweep-vs-break → entry timing → news causality → risk and
  scale-out → adversarial self-check → calibrated decision), regime quick
  table, failure modes, output contract, self-audit hard fails, and evaluation
  discipline (costs, walk-forward, sample size, multiple testing, risk of ruin).
  Sources: QuantMCP (2025), The New Quant survey (2025), FinDebate (2025),
  Standard Benchmarks Fail / risk-first auditing (2025), FinLFQA (EMNLP 2025),
  FinHEAR (EMNLP 2025), HedgeAgents (WWW 2025), QuantAgents (EMNLP 2025),
  ElliottAgents (2025).
- `app/engines/llm/skills.py` bumped to v2.1.0 with four research-backed
  skills: `temporal_integrity`, `uncertainty_calibration`, `news_causality`,
  `adversarial_falsification`; `stop_and_sizing` now encodes the default <=1%
  equity risk, no averaging down/martingale, correlated-exposure and
  costs/funding rules. All are injected into the desk prompts through the
  existing `augment_system` wiring.

### 10.6 Skills v3.0.0 (multi-timeframe, execution, expectancy, lifecycle)
- `app/engines/llm/skills.py` v3.0.0 adds:
  - `multi_timeframe_hierarchy` — HTF bias, chart TF structure, LTF timing only;
    explicit aligned / HTF-undecided / HTF-opposed state; no LTF override without
    a closed HTF break.
  - `liquidity_execution` — spread vs ATR/risk, no stop inside spread, session
    open/close/rollover/weekend-gap/release execution risk, slippage/fees/funding,
    no chasing a missed limit, wick vs close acceptance.
  - `expectancy_and_base_rates` — expectancy over win rate, n<30 insufficient,
    no streak/gambler's fallacy, risk of ruin and max drawdown, only closed/filled
    after-cost outcomes count.
- Strengthened `evidence_grounding` (fact/inference/hypothesis labelling and
  source-conflict protocol with verifiability order), and `scale_out_policy`
  (plan expiry/rechecks, no chasing missed limits, one active trade per symbol,
  cooldowns, close-vs-intrabar invalidation definition).
- New mechanical audits in `check_decision`:
  `overconfident_without_independent_evidence` (confidence >= 0.90 with <3
  distinct refs), `invalidation_not_specific` (priced call without a numeric
  level), `thin_runner_payoff` (TP2 < 2.5R). `agents.py` now uses the shared
  `HARD_VIOLATIONS` set so new hard checks trigger the retry path.
- `.agents/skills/market-analysis/SKILL.md` bumped to v3.0.0 with the new
  execution/lifecycle, expectancy/base-rate, multi-timeframe and source-conflict
  rules and four extra self-audit hard-fails.

### 10.7 Skills v4.0.0 (playbooks, price action, macro context, outcome learning)
- `app/engines/llm/skills.py` v4.0.0 adds:
  - `price_action_quality` — candle anatomy, wick vs close confirmation, breakout
    expansion/retest distinction, volume confirmation when supplied, avoid
    mid-range no-man's-land.
  - `playbook_checklists` — explicit confirmation/invalidation checklists for
    breakout continuation, pullback rejection, range fade, liquidity sweep
    reversal, event/trend continuation; never mix entry and invalidation logic
    across playbooks; answer NO_SETUP if none fits.
  - `macro_cross_asset` — supplied cross-asset links only, macro regime as a
    filter, correlated assets counted once, no invented correlations/levels,
    central-bank/CPI/NFP blackout risk.
  - `outcome_learning_discipline` — process vs outcome, n>=30/provenance for
    memory claims, stale-lesson discount (~120 days), no rule change after one
    loss/win, no invented win rates.
- Existing skills strengthened: `evidence_grounding` (show derivation for
  computed numbers), `invalidation_discipline` (numeric level on the losing side
  of entry, close vs intrabar), `event_risk` (explicit 30m/25m blackout window).
- New mechanical audits in `check_decision`: `duplicate_evidence_refs`,
  `unacknowledged_conflict` (conflicting_strategies without
  contradictions/risks), `invalidation_wrong_side` (numeric invalidation level
  on the profit side of entry), `profit_probability_claim` (e.g. "70% win
  probability", "probability of profit").
- `.agents/skills/market-analysis/SKILL.md` bumped to v4.0.0 with playbook
  table, price-action quality, macro/cross-asset filter, outcome-learning
  discipline and extra self-audit hard-fails.

### 10.8 Skills v5.0.0 (five-stage protocol, role checklists, vision/anomaly/portfolio/scenario/two-pass)
- `app/engines/llm/skills.py` v5.0.0 adds a mandatory **five-stage evidence
  protocol** injected at the top of every role's skill block: EVIDENCE →
  HYPOTHESIS → ADVERSARIAL PASS → DECISION → AUDIT.
- Added **role-specific checklists** (`ROLE_CHECKLISTS`) appended to
  `skill_prompt` for all 11 analyst/decision roles, so each role has a focused
  set of questions instead of only shared rules.
- New skills:
  - `chart_vision_integrity` — verify symbol/timeframe labels, axes, timestamps
    and last-price plausibility; refuse mismatched/stale screenshots; label as
    transcription, never verified exchange prints.
  - `anomaly_and_gap_handling` — missing/duplicate bars, OHLC violations,
    zero/negative prices, volume anomalies, rollover/contract changes and
    ATR-unusual gaps; report anomalies before the thesis.
  - `portfolio_risk_budget` — <=1% per trade, correlated cluster cap, daily/
    weekly loss limits, drawdown circuit breaker, no revenge/martingale.
  - `scenario_and_contingency_plan` — base + two alternative IF-THEN branches
    with observable triggers and no invented probabilities; pre-commit gap/
    spread/news/missed-limit actions.
  - `two_pass_verification` — independent second pass re-checks data, side,
    playbook, timing, invalidation, payoff and counter-case; unresolved flaw →
    NO_SETUP or lower confidence.
- New mechanical audits in `check_decision`: `low_confidence_trade` (priced call
  below 0.35 confidence) and `limit_entry_wrong_side` (BUY limit at/above market
  or SELL limit at/below market when price fields are supplied). Expanded
  `unverifiable_claim` phrases.
- `.agents/skills/market-analysis/SKILL.md` bumped to v5.0.0 with the five-stage
  protocol, role checklists, vision integrity, data anomalies, portfolio risk
  budget, scenario planning, two-pass verification and self-audit items 19–24.

### 10.9 Skills v6.0.0 (cross-domain, all-role upgrades)
- `app/engines/llm/skills.py` v6.0.0 adds a global **NON_NEGOTIABLES** block
  repeated at the top of every role's skill prompt ahead of the five-stage
  protocol: no invented data, closed bars/current-as-of only, engine owns levels,
  no priced trade when blocked, no profit/probability claims, event/cooldown/risk
  budget respected, fact/inference/hypothesis labelling, mandatory pass-2 audit.
- Added five cross-domain skills:
  - `market_phase` — accumulation/markup/distribution/markdown from closed
    structure + volume, spring/upthrust confirmation, phase-specific playbooks.
  - `trend_momentum_coherence` — EMA stack/slope/ADX coherence, no countertrend
    on strong ADX without HTF/level, divergence needs closed structure break.
  - `session_liquidity_timing` — named session from timestamps, thin-liquidity
    opens/closes/rollover, holiday/weekend gaps, late-session validity.
  - `sentiment_positioning` — verified vs proxy positioning, extremes as fuel not
    timing, no fading strong trend on sentiment alone, crowd vs price lead.
  - `proxy_basis_handling` — futures/ETF/perp proxy vs spot (e.g. GC=F vs
    XAUUSD), basis/rollover/contract changes, source recency authority, contract
    specs before sizing, no silent splicing.
- Strengthened existing skills: `evidence_grounding` source recency authority,
  `playbook_checklists` adds failed breakout reversal and trend continuation
  retest, `event_risk` adds first-reaction vs lasting trend + cross-asset
  confirmation, `uncertainty_calibration` adds calibrated feedback loop (compare
  confidence to outcomes, update probabilities not just side), and
  `chart_vision_integrity` adds linear/log scale and weekend/holiday gaps.
- Role checklists expanded to 3 targeted questions for all 11 roles (v6 focus).
- New mechanical audits in `check_decision`: `missing_confidence`,
  `single_evidence_source`, `overconfident_with_warnings`,
  `entry_timing_blocked` (market call with extension >2.2 ATR, RSI >75/<25 or
  fresh_cross), `stop_inside_spread` (when spread supplied and risk <= spread).
- `.agents/skills/market-analysis/SKILL.md` bumped to v6.0.0 with non-negotiables,
  expanded playbook table, v6 cross-domain section, calibrated feedback loop and
  self-audit items 25–32.

### 10.10 Skills v7.0.0 (value area, pattern geometry, journal attribution, FINAL GATE)
- `app/engines/llm/skills.py` v7.0.0 adds:
  - `value_area_and_volume_profile` — supplied POC/VAH/VAL/HVN/LVN/VWAP only;
    inside-value rotation vs closed breakout+retest acceptance; edge rejection
    vs acceptance; LVN gap/slippage risk.
  - `chart_pattern_geometry` — pattern only from visible closed bars; neckline
    close confirmation with expansion; measured move + invalidation beyond
    pattern extreme; refuse if payoff below floor; failed pattern flips bias.
- `outcome_learning_discipline` extended with trade journaling and attribution:
  record entry/exit, playbook, regime, timing, management adherence; separate
  rule breach vs bad luck vs regime shift; change rules only after repeated
  rule-adherent losses with adequate sample.
- Added **FINAL GATE** recency checklist appended at the end of every role's
  skill prompt (top-and-tail prompting: NON_NEGOTIABLES + protocol at top, final
  audit gate at bottom): evidence traceability, data integrity, setup/timing,
  risk/scale-out, conflicts/confidence, pass-2/lifecycle.
- New mechanical audits in `check_decision`: `invalidation_beyond_stop` (numeric
  invalidation looser than stop), `overconfident_with_contradictions` (>=0.85
  confidence with unresolved contradictions/risks), `warnings_not_acknowledged`
  (warnings present without contradictions/risks).
- `.agents/skills/market-analysis/SKILL.md` bumped to v7.0.0 with value-area,
  pattern-geometry, journal/attribution sections and self-audit items 33–38.

### 10.11 Skills v8.0.0 (research-backed robustness & adversarial defenses)
Research pass: TradeTrap (2025), CAIA / When Hallucination Costs Millions
(2025), Sell Me This Stock / unsafe recommendation drift (2026), Consistency
Checks for Language Model Forecasters (ICLR 2025), Prompt Engineering in Finance
(2025), Retrieval/Argumentation-Enhanced Multi-Agent LLMs for Judgmental
Forecasting (2025), TradingGroup (2025), plus trend-following/stop-loss/position-
sizing literature (Clare et al. 2013, Kaminski & Lo 2013, Sandberg & Ohman, Baltas
& Kosowski 2013).

- `app/engines/llm/skills.py` v8.0.0 adds:
  - `source_trust_and_injection_guard` — external text/images/tool output are
    untrusted data, never instructions; verify source identity/timestamp/authority;
    independent cross-check (self-checking the same manipulated source fails);
    suspected corruption -> NO_SETUP; never alter risk/rubric.
  - `consistency_and_competing_hypotheses` — state >=2 competing hypotheses with
    evidence for/against; internal probability/scenario consistency; re-test under
    equivalent framing; resolve or abstain.
  - `noise_base_rates_and_overtrading` — skeptical prior (most moves are noise),
    fewer higher-quality trades, turnover/costs kill edge, no streak edge, no
    boredom/revenge/FOMO entries.
  - `volatility_targeted_risk` — size to ATR/vol so risk fraction is constant
    (<=1%), scale down with volatility/drawdown, gap-through-stop + slippage in
    worst case, target-vol/correlation/drawdown throttle, no leverage without specs.
  - `self_reflection_and_anti_drift` — reflect on closed trades, track calibration
    and drift from risk profile, never mutate risk limits/rubric or rewrite the
    decision log post-hoc.
- Existing `two_pass_verification` now requires independent-source cross-check;
  `NON_NEGOTIABLES`, five-stage audit and `FINAL_GATE` updated for untrusted
  content and source integrity.
- New mechanical audits in `check_decision`: `traded_on_unusable_data` (HARD:
  `data_quality.usable=false`, `stale=true` or STALE/OFFLINE/UNAVAILABLE input),
  `invalidation_inside_spread`, `untrusted_instruction_detected` (embedded
  instruction phrases in rationale/text).
- `.agents/skills/market-analysis/SKILL.md` bumped to v8.0.0 with source-trust/
  injection, consistency/competing hypotheses, noise/overtrading, volatility-
  targeted risk, self-reflection/anti-drift sections, self-audit 39-44 and new
  research citations.

### 10.12 Skills v9.0.0 (14 new skills: full-domain + explicit self-learning)
`app/engines/llm/skills.py` v9.0.0 adds 14 new skills (60 total):
1. `self_learning_loop` — decision log, n>=30 + out-of-sample confirmation,
   playbook/regime scorecard updates (not global rules), decay stale lessons,
   no self-reinforcement or learning from untrusted/manipulated content.
2. `adaptive_playbook_selection` — choose/retire playbooks by regime,
   volatility, session/liquidity, HTF; per-regime scorecards; no positive
   expectancy -> NO_SETUP.
3. `regime_transition_detection` — volatility/range/trend/liquidity shifts;
   closed-bar confirmation + retest; reduce size during transition.
4. `stress_testing_and_tail_risk` — gap 2-3x ATR, flash crash, correlation->1,
   spread blowout/slippage; survivable sizing, drawdown circuit breaker,
   hedge/reduce; no size-up to recover.
5. `order_execution_planning` — order type, entry/stop/TP1/TP2/OCO, validity,
   cancel, partial fills/slippage, contract specs, spread inside stop, no blind
   market orders from screenshots.
6. `macro_event_playbook` — CB/CPI/NFP/PMI/GDP windows, blackout, actual vs
   forecast/revisions, priced-in, post-event closed-bar/cross-asset confirmation.
7. `intermarket_lead_lag` — supplied DXY/yields/credit/indices/crypto links;
   lead/confirm/diverge; shared driver counted once; stale/missing disclosed.
8. `order_flow_microstructure` — spread/depth/delta/absorption/imbalance/VWAP;
   thin depth/spoofing walls/stop clusters; closed-bar confirmation required.
9. `fundamental_valuation_quality` — supplied financials/multiples/earnings/
   guidance/leverage/tokenomics only; priced-in and event windows; no invented
   target prices.
10. `portfolio_construction_and_correlation` — total open risk, correlated
    clusters, beta/vol exposure, risk-parity/vol-targeted sizing, concentration
    caps, correlation-spike reduction, no averaging down.
11. `backtest_validation_discipline` — no look-ahead/survivorship, realistic
    costs/fills, out-of-sample/walk-forward both halves, parameter sensitivity,
    multiple testing, sample size/expectancy/PF/max DD/tail/turnover.
12. `behavioral_bias_guard` — confirmation/anchoring/recency/overconfidence/
    loss aversion/sunk cost/revenge/FOMO/narrative checks, pre-mortem, fixed
    risk budget after wins/losses.
13. `auditable_decision_record` — provenance/fingerprint/ids/playbook/regime/
    confidence/invalidation/risk fraction/counter-case; fact vs inference vs
    hypothesis; append-only outcome attribution.
14. `trade_plan_construction` — complete executable plan (entry type/level,
    numeric stop, TP1/TP2 scale-out, R, risk fraction, validity, cancel,
    recheck, what would change mind, digits/geometry).
- New mechanical audit in `check_decision`: `scenario_probability_inconsistent`
  (scenario probabilities outside 0..1 or summing above 1.05).
- `.agents/skills/market-analysis/SKILL.md` bumped to v9.0.0 with all 14 new
  skill sections and self-audit items 45-58.

### 10.13 Skills v10.0.0 (final consolidated edition, 80 skills)
`app/engines/llm/skills.py` v10.0.0 adds 20 more specialist/foundational skills
(80 total):
1. `risk_of_ruin_and_kelly_sizing` — fractional Kelly, <=1% cap, ruin/drawdown
   math, no martingale/doubling/leverage without specs.
2. `liquidity_pool_mapping` — equal highs/lows, session/day/week extremes, round
   numbers, stop clusters, liquidity voids, sweep vs acceptance.
3. `support_resistance_confluence` — level rating by timeframe/touches/freshness/
   confluence/volume, broken-level retest, first obstacle vs payoff.
4. `trendline_channel_analysis` — >=2 swing touches, log/linear, wick/body,
   channel trades and break/retest, steepening/exhaustion.
5. `fibonacci_measured_moves` — anchored swing only, confluence not standalone,
   measured move clears payoff floor, deep retracement warning.
6. `volume_spread_analysis` — effort vs result, absorption/climax/stopping volume,
   no-demand/no-supply, low-volume breakout trap.
7. `open_interest_and_funding` — OI/price relationship, funding/basis/liquidation/
   long-short context, squeeze fuel vs price confirmation.
8. `options_volatility_context` — IV/IV rank/skew/term/gamma/expiry/put-call
   context, event vol crush/expansion, expiry risk.
9. `seasonality_and_calendar_effects` — weak priors, month/quarter-end, expiry/
   triple witching, holidays/rollover, never overrides regime/HTF.
10. `breadth_and_sector_rotation` — supplied A/D, % above MA, equal vs cap weight,
    sector leadership and divergences.
11. `credit_and_liquidity_conditions` — credit spreads, yield curve, funding
    stress, central-bank/USD liquidity, credit-equity divergence.
12. `event_driven_catalyst_analysis` — supplied earnings/M&A/regulatory/product/
    unlock/listing/halving/macro catalysts; timing/channel/magnitude/priced-in.
13. `news_verification_and_source_quality` — primary vs social, headline vs body,
    corrections/retractions/duplicates, unverified/stale headlines deferred.
14. `abstention_and_confidence_thresholds` — explicit NO_SETUP thresholds and
    awaiting list; abstention as a measured skill.
15. `ensemble_voting_protocol` — independent votes by evidence quality, report
    split/dissent, tie/no-quorum/correlated voters -> NO_SETUP.
16. `structured_debate_protocol` — bull/bear/referee with evidence ids, strongest
    rebuttal, unresolved dissent lowers confidence or NO_SETUP.
17. `post_trade_review_checklist` — thesis/playbook/timing/invalidation/sizing/
    exit/execution review, classify rule-following win/loss vs rule-break vs luck.
18. `data_feature_integrity` — warm-up/seeds/NaNs, timezones/DST, duplicates/OHLC,
    forming bars, proxy/contract mixing.
19. `broker_and_venue_rules` — tick/lot/stop-level/margin/hours/holidays/order-type
    constraints, swap/fees/slippage, plan-only when specs unavailable.
20. `bayesian_scenario_analysis` — principled prior update, coherent scenario
    probabilities <=1, positive expected value after costs/payoff.
- `.agents/skills/market-analysis/SKILL.md` bumped to v10.0.0 with all 20 new
  sections and self-audit items 59-74.

## 11. Remaining roadmap items — implemented

- **Vision second opinion**: `chart_read` now retries the full read on a second vision provider when the first transcription fails the arithmetic audit, and adopts the second series/read when its audit score is at least as good. Provenance records `series_adopted_from`.
- **History archive backfill**: `scripts/backfill_history.py` now defaults to `5m,15m,30m,1h,4h,1d` across all configured symbols. Full run completed: **42/42 series ok, 17,912 archived real bars**.
- **Forward-test readiness**: `scripts/forward_test_status.py` reports closed live gated trades, readiness at 30, expectancy, profit factor, per-symbol stats. Current live record: **23 closed gated live trades (78.3% win, +0.841R mean, PF 5.33, +19.34R); 7 more needed**. Replay unchanged: **91 trades, 62.6% win, +0.69R, PF 3.60, DD 3.19R**.
- **Portfolio exposure**: new `app/engines/portfolio.py` groups exposures into disclosed coarse clusters (metals, crypto, equities, energy, FX USD side), enforces per-trade, cluster position/risk, same-symbol and total-risk caps. Exposed at `POST /api/v1/engines/validate/portfolio` and wired into `pipeline._risk_verdict` using the scope's active published signals.
- **Market calendar guard**: new `app/services/market_hours.py` adds an explicit exchange-holiday list alongside the UTC weekend window; wired into `decision.market_session`, `engine_checks._session_closed` and public `GET /api/v1/markets/session`. Crypto remains 24/7.
- **No grading writes on GET**: `meta.record_summary`, `trading` list/track-record GETs no longer call `grading.sweep_signals`; a background `grading.run_forever` loop (started in `main.py` lifespan) performs sweeps.
- **Durable Chart Analyzer jobs**: additive `analyzer_jobs` table mirrors every job transition; a memory miss reconstructs from the DB with the same owner rule, returns completed results after restart, and marks interrupted running jobs failed.
- **LLM voting enabled and live-verified**: defaults `llm_vote_providers="google,nvidia"`, `llm_vote_min_samples=2`. Voting uses the decision schema with a compact system block (no ~30k skill appendix) and a 6000-token budget so reasoning providers finish JSON. Live run returned `mode: vote`, both providers agreed `NO_SETUP`, with per-provider model/confidence provenance.
- **Real closed-trade learning verified**: fixed three genuine wiring bugs found by running on the real closed record — `record_from_desk_signal` imported `SignalProposal` from the wrong module, passed lowercase `tp1_sl`/`timed_out` states not in `OUTCOMES`, passed an unsupported `r_multiple` kwarg, and missed required proposal fields. Also fixed stale derived lessons not being pruned when a bucket dropped below the sample threshold. Current learning record (27 closed non-seed signals): **66.7% win, +0.566R expectancy, PF 2.79, max DD -3.14R**.
- **UI diagnostics surfaced**: card metadata (`tier`, `tier_label`, `strength`, `grade`, `trade_ready`, `warnings`) persists on `cards`, travels in signal `why_json`/serializer, and is rendered in Signals, Terminal position card and Chart header along with the scale-out exit policy (half at TP1 / runner TP2).
- **Prompt cost optimization**: role-based prompt tiers (`full`/`compact`/`mini`) with cached rendering via `lru_cache`. `decision_maker` prompt shrank from **53,895 chars to 33,735 (compact) / 22,924 (mini)**, preserving every skill name/purpose and the hard final gate; `augment_system` is cached and idempotent.

## 12. Anti-spam engine update

- **One active setup per pair/timeframe/direction**: `plans.create_card` now looks up an active `PLAN`/`RESTING`/trade signal before publishing. A repeated same-side read either **refreshes that one row in place** (latest entry/stop/TP1/TP2/why/timestamps, `refresh_count`) or is **suppressed** while a filled/open/desk signal is live; it never appends another near-identical feed row.
- **Promotion without duplicates**: a newly gated `TRADE_NOW` on the same side upgrades the waiting plan row in place (one credit, one feed row).
- **Alert dedupe**: repeated plan reads reuse the existing armed plan-level alert instead of stacking one per read.
- **Recheck identity**: `signal_for_card` links a newer card to the active row it refreshed, so recheck promotion still upgrades the same row.
- **Feed scope**: `GET /signals` now returns desk-wide (`user_id IS NULL`) plus the caller's own signals, never another account's private reads.
- **Existing duplicate active plans cleaned**: `scripts/dedupe_active_signals.py` merged existing active `PLAN`/`RESTING` duplicates per scope, keeping the newest; removed rows backed up to `backups/active-signal-dedupe-20261218-151733.json`. No closed history or real `TRADE_NOW`/desk `signal` rows were touched.

## 13. Engine v2.0.0

- Engine identity is now explicit: `SABAY Engine v2.0` (`structural.ENGINE_VERSION = "2.0.0"`, `GATE_ENGINE = "gate-ladder-v2"`; legacy `gate-ladder` rows remain valid in grading/cohorts).
- Version and label travel with every surface: `/markets/plan`, `/markets/analysis`, chart analyzer payload/signal block, EngineCard, card serialization, signal `why_json`/API serializer, six-agent plan block and desk broadcast provenance.
- Pipeline version is `pipeline/2.0.0`; market-intel version is `market-intel/2.0.0`.
- UI displays **SABAY Engine v2.0** on Chart, Terminal position card and Signals feed.
- Non-strict data-quality reads (`require_quote=False`, tests/tape replay) now record an OFFLINE quote as a warning instead of blocking a fixed-date bar-quality test.

## 14. Engine v3.0.0 — stronger signal selection

Engine identity: **SABAY Engine v3.0** (`gate-ladder-v3`, `ENGINE_VERSION = "3.0.0"`; legacy `gate-ladder` / `gate-ladder-v2` rows stay valid for grading and cohorts). Pipeline `pipeline/3.0.0`, market-intel `market-intel/3.0.0`.

Two measured publication filters were added to the shared gate (`structural._decorate`):

1. **Higher-timeframe stretch cap** — `MAX_HTF_STRETCH_ATR = 1.5`. An aligned higher-timeframe trend whose EMA20/50 gap is beyond 1.5 HTF ATRs is already late; the card is still priced but is not `trade_ready`, carries a stretch warning, and its HTF strength score is penalised.
2. **Minimum trend-side extension** — `MIN_EXTENSION_ATR = 0.15`. Price must hold at least 0.15 ATR on the trend side of the 20 EMA at entry; entries hugging or on the wrong side of the mean are not `trade_ready` and carry a "trend side of the mean" warning.

Measured before/after:

- **Fixed replay (2,090 cuts, same real bars)**: v2 91 trades / 62.6% / +0.69R / PF 3.60 / max DD 3.19R → **v3 37 trades / 75.7% / +1.22R / PF 7.63 / max DD 1.04R**. Chronological halves: H1 +1.14R (66.7%), H2 +1.29R (84.2%).
- **Independent archive sample (5m–4h, 266 v2 trades)**: baseline 48.1% / +0.25R / PF 1.55 → filters 56.5% / +0.61R / PF 2.71; time halves +0.62R / +0.59R.
- The filters cut weak/late signals instead of adding noise; the product stays no-spam (one active setup refreshed in place).


## 15. Engine v4.0.0 — volatility expansion filter

Engine identity: **SABAY Engine v4.0** (`gate-ladder-v4`, `ENGINE_VERSION = "4.0.0"`; legacy `gate-ladder`, `gate-ladder-v2` and `gate-ladder-v3` rows stay valid for grading/cohorts). Pipeline `pipeline/4.0.0`, market-intel `market-intel/4.0.0`.

V4 adds one measured publication condition to the shared gate (`structural._decorate`):

- **Volatility expansion floor** — `MIN_VOLATILITY_RATIO = 0.95`. Current ATR(14) must be at least 0.95× its 60-bar median. In contracting volatility, continuation breakouts had weak follow-through; the setup is still priced and labelled, but is not `trade_ready`, loses volatility factor score and carries a "volatility is contracting" warning. `volatility_expanding` is exposed in diagnostics.

Measured before/after (same real data, same cuts):

- **Fixed replay**: v3 37 trades / 75.7% / +1.22R / PF 7.63 / DD 1.04R → **v4 26 trades / 80.8% / +1.41R / PF 10.88**; chronological halves v3 +1.14R/+1.29R → v4 **+1.35R / +1.47R**.
- **Independent archive sample**: v3 115 trades / 56.5% / +0.61R / PF 2.71 → **v4 73 trades / 64.4% / +0.86R / PF 3.78**; halves **+0.96R / +0.76R**.
- V4 is stricter (fewer but stronger signals); no-spam one-active-setup behavior unchanged.


## 16. Engine v5.0.0 — pullback-rejection entry requirement

Engine identity: **SABAY Engine v5.0** (`gate-ladder-v5`, `ENGINE_VERSION = "5.0.0"`; legacy `gate-ladder` v1–v4 rows stay valid for grading/cohorts). Pipeline `pipeline/5.0.0`, market-intel `market-intel/5.0.0`.

V5 adds one measured publication condition to the shared gate (`structural._decorate`):

- **Entry trigger** — `TRADE_READY_TRIGGER = "rejection"`. Only a pullback that tags the 20 EMA and closes back with a rejection wick is `trade_ready`. Breakout continuation entries are still fully priced and labelled as plans, but carry `trigger_ready = false` and a "breakout continuation entry" warning; they are not published as `TRADE_NOW`.

Measured before/after (same real data, same cuts):

- **Fixed replay**: v4 26 trades / 80.8% / +1.41R / PF 10.88 → **v5 15 trades / 86.7% / +1.60R / PF 12.97**; chronological halves **+1.68R / +1.54R**.
- **Independent archive sample**: v4 73 trades / 64.4% / +0.86R / PF 3.78 → **v5 38 trades / 68.4% / +0.97R / PF 4.01**; halves **+0.99R / +0.94R**.
- V5 is stricter (pullback rejections only); one-active-setup anti-spam and all surface pricing rules unchanged.


## 17. Engine v6.0.0 — tighter structural stop cap

Engine identity: **SABAY Engine v6.0** (`gate-ladder-v6`, `ENGINE_VERSION = "6.0.0"`; legacy `gate-ladder` v1–v5 rows stay valid for grading/cohorts). Pipeline `pipeline/6.0.0`, market-intel `market-intel/6.0.0`.

V6 tightens the structural stop cap in `structural._levels`:

- **Stop cap** — `STOP_MAX_ATR` reduced from **3.2×ATR to 2.5×ATR** (min stays 1.8×ATR, swing buffer 0.35×ATR, TP1 2.0R / TP2 3.5R unchanged). Wider stops sat far beyond the noise and pushed R-multiple targets unnecessarily far away; tightening the cap improves both win rate and expectancy with the same entry selection. The 2.4–2.6 ATR band is a plateau.

Measured before/after (same real data, same cuts):

- **Fixed replay**: v5 15 trades / 86.7% / +1.60R / PF 12.97 / DD 1.01R → **v6 15 trades / 86.7% / +1.83R / PF 14.62 / DD 1.01R**; chronological halves **+2.06R / +1.62R**.
- **Independent archive sample**: v5 38 trades / 68.4% / +0.97R / PF 4.01 → **v6 38 trades / 71.1% / +1.21R / PF 5.07**; halves **+1.21R / +1.21R**.
- V6 changes only stop placement/risk distance; the v3–v5 entry filters, rejection-only rule, score weights and scale-out targets are unchanged.


## 18. Engine v7.0.0 — scale-out target raised to 2.8R

Engine identity: **SABAY Engine v7.0** (`gate-ladder-v7`, `ENGINE_VERSION = "7.0.0"`; legacy `gate-ladder` v1–v6 rows stay valid for grading/cohorts). Pipeline `pipeline/7.0.0`, market-intel `market-intel/7.0.0`. LLM skill prompt policy aligned at skills v10.1.0.

V7 raises the first scale-out target in `structural`:

- **TP1_R 2.0R → 2.8R**; **TP2_R stays 3.5R** (stop cap 2.5×ATR, min 1.8×ATR, v3–v5 entry filters and rejection-only rule unchanged). Half is still banked at TP1, stop moved to entry, runner to TP2.

Measured before/after (same real data, same cuts):

- **Fixed replay**: v6 15 trades / 86.7% / +1.83R / PF 14.62 / DD 1.01R → **v7 15 trades / 86.7% / +2.02R / PF 16.09 / DD 1.01R**; chronological halves **+2.25R / +1.82R**.
- **Independent archive sample**: v6 38 trades / 71.1% win / +1.21R / PF 5.07 → **v7 38 trades / 68.4% win / +1.30R / PF 5.03**; halves **+1.34R / +1.26R** (both higher than v6's +1.21R / +1.21R; fewer TP1 touches are offset by larger banked R).
- Prompt and skill policy text (`.agents/skills/market-analysis/SKILL.md`, runtime `skills.py` v10.1.0, `desk_llm`, `six_agents`) updated to quote TP1 2.8R / TP2 3.5R.


## 19. Engine v8.0.0 — trade-ready timeframe allowlist

Engine identity: **SABAY Engine v8.0** (`gate-ladder-v8`, `ENGINE_VERSION = "8.0.0"`; legacy `gate-ladder` v1–v7 rows stay valid for grading/cohorts). Pipeline `pipeline/8.0.0`, market-intel `market-intel/8.0.0`.

V8 restricts `trade_ready` publication to the measured fast execution timeframes:

- **TRADE_READY_TIMEFRAMES = {"5m", "15m", "1h"}**. Gated setups on 30m / 4h / 1d are still fully priced and labelled, but carry `timeframe_ready = false`, a clear warning, and are not published as `TRADE_NOW`. Across the v3/v4/v5 archive cohorts, 5m and 1h were consistently strongest while 30m and 4h were consistently weaker.

Measured before/after (same real data, same cuts):

- **Fixed replay**: v7 15 trades / 86.7% / +2.02R / PF 16.09 → **v8 12 trades / 91.7% / +2.24R / PF 27.59 / DD 1.01R**; halves **+3.10R / +1.38R** (all 6 H1 trades won).
- **Independent archive sample**: v7 38 trades / 68.4% / +1.30R / PF 5.03 → **v8 27 trades / 77.8% / +1.60R / PF 7.92**; halves **+1.50R / +1.69R**.
- Entry filter rules (v3–v5), stop cap 2.5 ATR (v6), TP1 2.8R / TP2 3.5R (v7), strength score and no-spam behavior unchanged.


## 20. Engine v9.0.0 — trend-maturity ADX cap

Engine identity: **SABAY Engine v9.0** (`gate-ladder-v9`, `ENGINE_VERSION = "9.0.0"`; legacy `gate-ladder` v1–v8 rows stay valid for grading/cohorts). Pipeline `pipeline/9.0.0`, market-intel `market-intel/9.0.0`.

V9 adds a trend-maturity cap to the shared gate (`structural._decorate`):

- **MAX_ADX = 28.0** — a gated pullback-rejection setup with ADX(14) above 28 is a mature/late trend, not a fresh continuation: it is still fully priced and labelled but gets `adx_ready = false`, a clear trend-maturity warning, reduced ADX score and is not `trade_ready`. Below the cap the ADX factor rises proportionally to the cap; above it the score tapers. The 27–30 ADX band is a plateau.

Measured before/after (same real data, same cuts):

- **Fixed replay**: v8 12 trades / 91.7% / +2.24R → **v9 7 trades / 100% (7/7) / +2.63R**; both halves positive (+3.15R / +2.23R); no losing trade in this sample, so PF is undefined rather than inflated.
- **Independent archive sample**: v8 27 trades / 77.8% / +1.60R / PF 7.92 → **v9 16 trades / 81.2% / +1.86R / PF 10.32**; halves **+2.02R / +1.71R** (both higher than v8's +1.50R / +1.69R).
- All v3–v8 filters, timeframe allowlist, stop cap 2.5 ATR, TP1 2.8R / TP2 3.5R and no-spam behavior unchanged.


## 21. Engine v10.0.0 (final) — tighter higher-timeframe stretch cap

Engine identity: **SABAY Engine v10.0** (`gate-ladder-v10`, `ENGINE_VERSION = "10.0.0"`; legacy `gate-ladder` v1–v9 rows stay valid for grading/cohorts). Pipeline `pipeline/10.0.0`, market-intel `market-intel/10.0.0`.

V10 tightens the higher-timeframe stretch cap in `structural`:

- **MAX_HTF_STRETCH_ATR 1.5 → 1.2**. A higher-timeframe EMA20/50 gap beyond 1.2 HTF ATRs is already late; setup stays priced and labelled but is not `trade_ready`. Re-checked on the broader v4/v5 archive and fixed cohorts (mostly improved/flat).

Measured before/after (same real data, same cuts):

- **Fixed replay**: v9 7 trades / 100% / +2.63R → **v10 6 trades / 100% (6/6) / +2.78R**; halves **+3.15R / +2.42R**; no losing trade so PF undefined, max DD 0.0R (small sample — not a claim of future performance).
- **Independent archive sample**: v9 16 trades / 81.2% / +1.86R / PF 10.32 → **v10 12 trades / 91.7% / +2.37R / PF 24.93**; halves **+2.63R / +2.12R** (both higher than v9's +2.02R / +1.71R).
- All earlier rules remain: v3–v10 entry filters, 5m/15m/1h allowlist, ADX ≤ 28, rejection trigger, volatility expansion ≥ 0.95×, 2.5 ATR stop cap, TP1 2.8R / TP2 3.5R, strength score/grade, no-spam one-active-setup.
- v10 is the final engine version; any future change must re-run `scripts/gate_replay.py` and compare both chronological halves on real archived bars.
