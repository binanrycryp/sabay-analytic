# SABAY ANALYTICS — Full System Technical Audit

**Audit date:** 2026-12-16
**Repository:** `C:\Users\ASUS\sabay` (backend `backend/app`, DB `backend/data/desk.db`)
**Scope:** Signal Engine · LLM Intelligence · Market Data · Signal Lifecycle · Performance · AI Learning
**Excluded:** Dashboard and UI/UX (as instructed)
**Mode:** Read-only audit. No code, database row, configuration or runtime state was modified by this audit.

---

## 0. Method & Evidence Sources

| Source | What was used |
| --- | --- |
| Source code | Full read of the execution paths listed in §2 (`services/structural.py`, `engine.py`, `analysis.py`, `plans.py`, `grading.py`, `desk_broadcast.py`, `market.py`, `feed.py`, `biquote.py`, `six_agents.py`, `desk_llm.py`, `engines/llm/*`, `engines/strategies/*`, `engines/learning.py`, `api/*`). Line numbers refer to the files as audited. |
| Live runtime (read-only) | `GET /api/v1/health`, `GET /api/v1/markets/diagnostics`, direct read-only Python probes against the running feed cache (no DB writes). |
| Database (read-only) | Opened with `sqlite3 file:data/desk.db?mode=ro`; counts only. |
| Logs | `ops/logs/api-20261216.log`. |
| Tests | Full backend suite executed: **1,119 tests collected, exit code 0, all passed**. |
| Configuration (non-secret) | Provider/role map from `app.engines.llm.providers.router_from_env()` (names/keys count only, no key material). |

Every finding below cites the exact code, log or measured value that supports it. Where a claim could not be verified without side effects (live LLM calls, Telegram sends, mutating endpoints), it is stated as a code-path reading, not as an observed runtime fact.

---

## 1. Executive Summary

The codebase has solid individual modules (Wilder-correct indicator library with warm-up handling, displacement-validated SMC detection, deterministic failover router with per-key rate-limit memory, honest demo-vs-live separation in track-record logic, and a gated structural setup module). **However, the end-to-end signal pipeline has integrity defects that (a) make every published performance number unreliable, (b) silently replace real history with a synthetic sine-wave generator on all historical paths, and (c) prevent the "gated" signal rung from firing on the desk's flagship instrument and on the entire Terminal card path.**

| # | Severity | Finding | Area |
| --- | --- | --- | --- |
| F-01 | **Critical** | `market.candles(end_ts=past)` returns the deterministic synthetic tape. It is used by the calibration script, the strategy backtester, the grader after the 24h horizon, screenshot history backfill and `high_low_between`. All historical calibration/backtest numbers are therefore synthetic. | Market Data / Performance |
| F-02 | **Critical** | Gated signals (`TIER_GATED`, the only rung allowed to publish a trade) are structurally unreachable for XAUUSD on 15m/30m/1h/4h (193/193/169/181 closed bars < 240 required) and for **every** symbol via `engine.analyze()` which requests only 200 bars. Terminal `create_card` can never emit `TRADE_NOW`. | Signal Engine |
| F-03 | **Critical** | Grading a market entry requires price to **trade back to the entry price** within 90 minutes; a `TRADE_NOW` that moves immediately in favour is scored `not_filled` (dropped), while a trade that dips to entry gets filled and risked. This is adverse selection that systematically distorts win rate, expectancy and profit factor. | Lifecycle / Performance |
| F-04 | **Critical** | Ruler friction in `services/backtest.py` is divided by `abs(entry − exit)` (the trade's *result*) instead of the stop distance, producing outcome-dependent fake R multiples. | Performance |
| F-05 | **High** | `plans.recheck()` promotes a PLAN to LIVE on a 55 % hash roll (`_unit(...) < 0.55`) rather than market confirmation, consumes a daily signal credit, and leaves the existing Signal row's `kind` as `PLAN` (never graded, never counted). | Signal Lifecycle |
| F-06 | **High** | No model voting exists. The "six agents" are four deterministic Python functions, a deterministic risk validator, and **one** LLM call. The router returns the first provider that answers; no consensus, no confidence aggregation, no model provenance stored with a signal. | LLM Intelligence |
| F-07 | **High** | Risk analyst never receives ATR (`EngineCard` has no `atr` attribute) and chart-analyzer paths pass no spread; the deterministic validator therefore only checks ordering and R:R and rubber-stamps "APPROVED". | LLM Intelligence |
| F-08 | **High** | Data freshness (`data_status`, `data_quality.usable`) is advisory only: it is never consulted by `plans.create_card`, `desk_broadcast._gated_setup`, `analysis.analyze` or `structural.evaluate_any`. The diagnostics endpoint reports candles as `LIVE` for NAS100 whose quote is 14.6 hours old. | Market Data / Lifecycle |
| F-09 | **High** | Multiple conflicting definitions of trend / higher-timeframe bias (gate folds 4× chart TF by array index; `engine_checks.higher_timeframe` uses the next standard TF with a different score; `analysis._frame_read`, `six_agents._timeframe_bias` use a third) and duplicated indicator implementations with different math (Wilder RSI vs simple-average RSI, SMA-seeded EMA vs first-value-seeded EMA). | Signal Engine |
| F-10 | **High** | The "self-learning" post-trade investigation subsystem (`engines/learning.py`) is not wired to the signal pipeline (`engine_signals` = 0, `engine_reviews` = 0 in the live DB); the active memory only learns from `source='desk'` broadcast rows (excludes all Terminal/card signals whose `source=NULL`); learned family reliability weights are only used by two API endpoints, never by the live scan/publisher. | AI Learning |
| F-11 | **Medium** | Chart Analyzer and Terminal can show two different plans for the same request: the LLM `card` is built from `engine.analyze()` (200 bars) while the published `signal` is built from `structural.evaluate_any()` on 260 bars / image bars. Nothing reconciles them before returning. | Signal Engine / LLM |
| F-12 | **Medium** | `desk_broadcast` publishes `Signal(kind="signal")` from arbitrary strategy scores ≥ 0.72 after re-running the gate with 260 bars; duplicate symbols across timeframes are published concurrently (live DB showed four EURUSD SELL signals open at once). | Lifecycle / Performance |
| F-13 | **Medium** | Lane benching (`lanes.verdict_for`) scans the entire `Signal` table, includes `PLAN`/`RESTING` rows (which are graded) in lane statistics, and is recomputed on every card publication. | Lifecycle / Performance |
| F-14 | **Medium** | `final_agent` does `confidence=float(raw.get("confidence"))` with no guard; a non-numeric confidence crashes the panel; confidence is not clamped. | LLM Intelligence |
| F-15 | **Medium** | Vision timeframe alias maps `30m → 15m`; model-proposed levels are checked with a different ATR source (live 60-bar feed) than the plan bars; vision cross-check only annotates and never vetoes. | LLM Intelligence |
| F-16 | **Medium** | A parallel, unused market-data stack exists in `app/smdi/*` (`smdi_autostart=False`), with its own providers, candle builder, and status; the trading engines never see it. Two provider layers to maintain and drift. | Market Data |
| F-17 | **Medium** | Alert evaluation uses a 0.05 % tolerance around the level on a 15 s poll — a wick through the level between polls never fires, and the alert fires only while price hovers inside tolerance. | Lifecycle |
| F-18 | **Medium** | Signals published by the Chart Analyzer are never persisted (no `Signal` row, no grade, no history), unlike Terminal and broadcast; quota is charged before work starts and is not refunded on failure. | Lifecycle |
| F-19 | **Medium** | Track record mechanics: `timed_out` (filled, flat) outcomes are excluded from result counts and mislabelled under `unfilled`; `tp1_sl` books `+0.4R` for a 1.6R target while comments/docstrings claim `+0.5R`; `metrics` computed after the fact can flip source once a signal crosses 24 h (real feed → tape). | Performance |
| F-20 | **Low** | `signal_from_setup()` sets `kind = "TRADE_NOW"` for every `order_type == "MARKET"` card regardless of tier, contradicting the desk rule that only gated rungs are trades. | Signal Engine |

**Cross-reference:** detail sections use area IDs (`S-` signal engine, `L-` LLM, `M-` market data, `C-` lifecycle, `P-` performance, `A-` AI learning). The executive index maps as: F-01→S-2, F-02→S-1, F-03→C-2, F-04→P-1, F-05→C-1, F-06→L-1, F-07→S-7, F-08→M-3+L-5, F-09→S-3, F-10→A-1/A-2/A-3, F-11→S-4, F-12→C-4, F-13→P-3, F-14→L-2, F-15→L-4, F-16→M-1, F-17→C-7, F-18→C-5, F-19→C-3, F-20→S-4. Additional lower-priority findings appear only in §3 (S-5, S-6, S-8, L-3, L-6–L-9, M-2, M-4–M-7, C-6, C-8, P-5, A-4–A-6).

**Net assessment:** The system cannot currently claim a measured edge. The gate logic that remains is reasonable in design, but (1) it cannot fire on XAUUSD or through the Terminal engine path, (2) the numbers used to calibrate it and the numbers used to grade it are partly generated by the synthetic tape, and (3) the market-entry fill rule biases the track record against the desk. Priority order for remediation is in §5.

---

## 2. System Map (as actually executed)

```
                        ┌───────────────────────────────────────────────┐
                        │  app/services/feed.py  (+ biquote.py)         │
  Provider HTTP/REST ──▶│  Binance / Yahoo / Biquote SignalR            │
                        │  in-memory cache only (quotes, bars per TF)   │
                        └───────────────┬───────────────────────────────┘
                                        │ closed bars / quote
                                        ▼
                    app/services/market.py ── candles(end_ts)
                     │ live window (±120 s) → feed.candles(...)
                     │ otherwise            → _tape_candles(...)  ← SYNTHETIC
                     ▼
      ┌──────────────────────────────┼──────────────────────────────────┐
      │                              │                                  │
      ▼                              ▼                                  ▼
 Surface A: Chart Analyzer     Surface B: Terminal/Chart        Surface C: background
 chart_read.run()              plans.create_card()               desk_broadcast.run_forever()
  vision.read_chart()           engine.analyze()                  strategies.scan() 28 combos
  six_agents.analyze_six()        engine._series(200 bars)         score ≥ 0.72
    technical (deterministic)     structural.evaluate_any()        structural.evaluate_any(260)
    fundamental/sentiment/news    → tier (≤ aligned: 200 < 240)    → requires TIER_GATED
    risk (deterministic)          strategy verdict / lane          Signal(source="desk",
    final_agent (1 LLM call)      _publish_signal()                  kind="signal")
  structural.evaluate_any()         → Signal (kind PLAN/RESTING)        │
  candidate_audit                     notified_at pre-set            broadcast.sweep_once()
  returns payload only (no Signal row)                                Telegram
                                                                  grading.sweep_signals() every 60 s
                                                                       │
                    ┌──────────────────────────────────────────────────┘
                    ▼
  grading.grade_signal()  ── bars via market.candles(end_ts=window_end)
        │                        (live feed while age < 24 h; TAPE after 24 h)
        ▼
  track_record() · lanes.verdict_for() · llm/memory.derive() · engines/learning.py (NOT WIRED)
```

**LLM path:** `desk_llm.router()` → `OpenAICompatibleRouter` (6 providers: google/groq/nvidia/xkiro/cloudflare/blaze, 10 keys total, per-key 429 parking, provider cooldown, EWMA latency ordering, single-provider failover, no voting). Vision uses `role="chart_analyst"` with image payloads on providers that declare vision (`google`, `nvidia`, `cloudflare`).

**Market data:** Two independent stacks exist: `services/feed.py + services/market.py + services/biquote.py` (used by every trading engine) and `app/smdi/*` (REST `/api/v1/market-data/*` + WebSocket, `smdi_autostart=False` in this deployment).

**Persistence tables in live DB (read-only counts, 2026-12-16):**
`signals=10` (9 `source='desk'`, 1 `source=NULL` PLAN; states: 9 open, 1 tp1), `cards=55` (29 ARMED, 25 LIVE, 1 STILL), `trades=2`, `alerts=66`, `agent_reads=227`, `engine_lessons=32`, `engine_signals=0`, `engine_reviews=0`, `news_events=0`.

**Live feed probe (same session, via `/api/v1/markets/diagnostics`):**

| Symbol | Provider | Closed bars 15m / 1h / 4h | Quote status (age) |
| --- | --- | --- | --- |
| XAUUSD | biquote | **193 / 169 / 181** | LIVE (3.4 s) |
| BTCUSDT / ETHUSDT | binance | 499 / 499 / 499 | LIVE (2.4 s) |
| EURUSD / GBPUSD | yahoo | 2079 / 3117 / 805 | LIVE (12.4 s) |
| NAS100 | yahoo | 536 / 886 / 284 (forming=False) | **STALE (age 52,737,387 ms ≈ 14.6 h)** |
| USO | yahoo | 1881 / 2921 / 787 | DELAYED (611 s) |

**Live gate probe (same session):**

```
XAUUSD  15m  bars=193  htf=0  tier=aligned_trigger
XAUUSD  1h   bars=169  htf=0  tier=pullback_limit
XAUUSD  4h   bars=181  htf=0  tier=momentum
BTCUSDT 15m  bars=260  htf=-1 tier=gated
EURUSD  1h   bars=260  htf=-1 tier=gated
engine.analyze() BTCUSDT 15m · EURUSD 15m/1h · XAUUSD 15m/1h → kinds PLAN / RESTING only
  cautions[0]: "…higher timeframe undecided" / "trend pullback…" / "momentum fallback…"
```

---

## 3. Detailed Findings

### 3.1 Signal Engine (Indicators, ICT, SMC, Entry, SL, TP)

#### S-1 · **Critical** · The gated rung is unreachable on XAUUSD (and through the Terminal engine path)

**Where:** `backend/app/services/structural.py:50,127-152` · `backend/app/services/engine.py:389-435,723-736` · `backend/app/services/desk_broadcast.py:70-95` · `backend/app/services/biquote.py:66`

**Evidence**
- The gate's higher-timeframe read is refused unless the series has `60 * HTF_FACTOR = 240` bars: `structural.py:135  if len(bars) < 60 * factor: return 0` (with `HTF_FACTOR = 4`, `structural.py:50`).
- `engine._series()` always fetches **200** bars (`engine.py:412  market.candles(info.id, timeframe, 200, ...)`); after the closed-bar filter that is ≤ 200 < 240, so `htf_trend()` returns `0` ("undecided") for **every** symbol/timeframe on the engine path. `engine.analyze()` therefore never reaches `tier == TIER_GATED`:
  - `engine.py:723  if structural_found and tier == structural.TIER_GATED and structural_order != "LIMIT": kind = "TRADE_NOW"`
  - otherwise `PLAN` / `RESTING` (lines 725-736). `plans.create_card` only publishes a `TRADE_NOW` Signal when `card.kind == "TRADE_NOW"` (`plans.py:365-378`), so the Terminal/Chart card path can **never publish a trade signal**.
- `desk_broadcast._gated_setup` asks for 260 bars (`desk_broadcast.py:74`), but Biquote caps its history per timeframe: `biquote.py:66  HISTORY_LIMIT = {"1m": 300, "5m": 288, "15m": 192, "30m": 192, "1h": 168, "4h": 180, "1d": 500}`. Observed live: XAUUSD closed bars 15m=193, 30m=193, 1h=169, 4h=181 → `htf_trend = 0` → **no gated setup can ever exist for XAUUSD on 15m/30m/1h/4h** (the desk's flagship instrument).
- Live probe (session): `XAUUSD 15m bars=193 htf=0 tier=aligned_trigger`; `engine.analyze()` on BTCUSDT/EURUSD/XAUUSD returned only `PLAN`/`RESTING` with `cautions[0]` = "…higher timeframe undecided".
- Live DB row (read-only): `XAUUSD 15m PLAN source=NULL open SELL cautions=["trend and trigger agree, higher timeframe undecided"]`, `why_json` has no `"tier"`.

**Root cause:** Three hard-coded windows that disagree: gate requirement (240 bars, `structural.py` + `chart_read.MIN_SERIES_BARS`), engine fetch (200, `engine.py`), provider history caps (`biquote.HISTORY_LIMIT`, 168–192 for intraday). `htf_trend` silently answers "undecided" instead of demanding more data.

**Impact:** The only rung allowed to publish a trade is limited to instruments/providers with ≥ 240 bars (Binance, Yahoo) and to the background broadcaster. The Terminal path cannot produce a tradable signal at all. XAUUSD — the main symbol — cannot be gated on the intraday timeframes the desk shows.

**Recommendation:** Define one `MIN_SERIES_BARS` contract (≥ 240 + warm-up) enforced at the feed layer; `engine._series` must request it. For providers that cap history, either fetch real deeper history (from a documented archive provider) or compute the HTF from explicit next-timeframe bars instead of folding. Fail closed with an explicit `insufficient_history` reason — never silently degrade. Add a test asserting the gated rung is reachable for every supported `(symbol, timeframe)` whose data status is LIVE.

---

#### S-2 · **Critical** · Historical data paths return the synthetic sine-wave tape instead of market history

**Where:** `backend/app/services/market.py:167-189,229-243` · callers `backend/scripts/measure_signal_quality.py:59,145` · `backend/app/services/strategy_backtest.py:78-91,115` · `backend/app/services/grading.py:30-34,37-40` · `backend/app/services/chart_read.py:585` · `backend/app/services/market.py:246-275`

**Evidence**
- `market.candles()`: `if end_ts is None or abs(end_ts - now_ms()) <= LIVE_WINDOW_MS:` (120 s) → live feed; `return _tape_candles(symbol, timeframe, count, end_ts)` otherwise (`market.py:174-187`). `_tape_candles` builds candles from `_tape_quote()`, a sum of sine waves around `_ANCHOR[symbol]` (`market.py:97-122,229-243`).
- The docstring states historical `end_ts` "is served by the deterministic tape, because that is the only series that exists for the past". This is false: Binance klines and Yahoo chart APIs return history; the code simply never requests it (`feed._binance_rows` uses `limit=HISTORY` without `startTime`/`endTime`, `feed.py:290-308`).
- **Calibration script:** `scripts/measure_signal_quality.py:59` builds each analysis context with `market.candles(symbol, timeframe, COUNT, end_ts=cut_ms)` where `cut_ms` is in the past → the *entire context* (bars, ATR, detections, proposals) comes from the tape; then `grading.grade_signal(..., at_ms=bar_ms + 24h)` grades on tape as well. The threshold `MIN_STRENGTH = 0.72` and gate tiers documented in `desk_broadcast.py:42-48` and `structural.py:1-35` cite these measurements.
- **Strategy backtest:** `strategy_backtest._grade()` (`strategy_backtest.py:78-91`) calls `grade_signal(..., at_ms=bar_ms + 24h)`; for every historical bar older than ~24 h from the real clock, `grading._bars` → `market.candles(..., end_ts=window_end)` → tape. The setup was computed from the real series slice (`strategy_backtest.py:115`) but the forward outcome is synthetic.
- **Grading after horizon:** `grading.grade_signal` sets `window_end = min(now, opened_at + 24h)` (`grading.py:40`). While a signal is < 24 h old and the sweep runs live, `now` is current → `end_ts` is inside the live window → feed bars. Once a signal crosses 24 h (sweep skipped, server down, or an older signal re-examined), `window_end = opened_at + 24h` is in the past → `_bars` → tape for the **whole window** → outcome can change.
- **Chart Analyzer backfill:** `chart_read.py:585` fills a screenshot's missing history with `market.candles(symbol, timeframe, wanted + 12, end_ts=first_t - step)` where `first_t` is the screenshot's first candle (historical) → tape. Those spliced bars then feed `six_agents.analyze_six(...)`, `engine.analyze(..., bars=...)` and `structural.evaluate_any(...)`, so gated/ungated decisions can be generated by synthetic sine bars. Comment at `chart_read.py:570-573` claims "Real feed bars first … deterministic tape is only a fallback", but the call returns the tape immediately for any past `end_ts`.
- **Other callers:** `market.high_low_between()` samples tape for non-recent windows (`market.py:259-274`).
- Live probe (same session): `market.candles("BTCUSDT","15m",5,end_ts=now-6h)` returned tape close `43219.72` vs live close `44211.75` (2.24 % away).

**Root cause:** `market.candles` conflates "historical replay" with "synthetic fallback generation"; no real history-by-time API exists in `feed.py`. Everything that needs history (backtests, calibration, grading beyond horizon, screenshot analysis) inherits the tape.

**Impact:** Every historical performance claim, backtest result, and the gate's own calibration evidence are measured against a deterministic sine wave, not the market. Screenshots with few candles are analysed with synthetic history. Signals that survive past 24 h can flip outcomes when re-graded.

**Recommendation:** (1) Remove the tape fallback from `market.candles` for anything except explicit demo/offline mode — raise/return `None` when live history is unavailable. (2) Add real history fetching with time ranges (Binance `startTime`/`endTime`, Yahoo `period1`/`period2`). (3) Quarantine `measure_signal_quality.py` / `strategy_backtest.py` results until re-measured on real history. (4) Add a regression test that `strategy_backtest`/`grade_signal` never call `_tape_candles` (monkeypatch guard).

---

#### S-3 · **High** · Four different "trend / higher timeframe" definitions and duplicated indicators

**Where:** `backend/app/services/structural.py:127-152` · `backend/app/services/engine_checks.py:27-37,139-191` · `backend/app/services/analysis.py:40-77,113-133` · `backend/app/services/six_agents.py:592-600` · `backend/app/engines/indicators/*`

**Evidence**
- Gate HTF (`structural.htf_trend`, `structural.py:127-152`): folds the same series by `factor=4` by **array index** (`range(factor-1, len(bars), factor)`, line 140), requires 240 bars, direction = sign of `EMA20−EMA50` gap ≥ `0.10×ATR` (line ~149).
- Display/HTF confirmation (`engine_checks.higher_timeframe`, `engine_checks.py:139-191`): fetches the *next standard* timeframe via `HIGHER_TF` (5m→15m, 15m→1h, 1h→4h, 4h→1d, lines 27-37), 220 bars, bias from score `±1.4` (close vs EMA20) `±1.6` (EMA20 vs EMA50) `+ (RSI−50)/22`, threshold `|score| > 0.8`.
- Terminal read `analysis._frame_read` (`analysis.py:113-133`): 220 bars, same 0.8 score rule, but EMA seeded from the first close (`analysis.py:40-46`) instead of the SMA seed used in the indicator library (`indicators/numeric.py:29-42`). RSI is a simple average of the last 14 deltas (`analysis.py:56-68`) vs Wilder's RSI in `indicators/momentum.py:16-49`; ATR is a simple mean of the last 14 true ranges (`analysis.py:70-75`) vs Wilder ATR (`indicators/volatility.py:33-35`).
- `six_agents._timeframe_bias` (`six_agents.py:592-600`): 200 bars, EMA20 vs EMA50 only.
- ICT/SMC are duplicated too: `analysis._ict` (`analysis.py:136-210`) implements approximate BOS/CHoCH/FVG/OB heuristics while the rigorous confirmed-swing implementation lives in `engines/analyzers/ict.py` and `smc.py` (uses `_swings.find_swings` with `confirm_index`, displacement filter).

**Root cause:** Multiple generations of analysis code evolved in parallel without a shared contract.

**Impact:** The same bar can show "HTF confirms" in `engine_checks`/chart payload while the gate says "higher timeframe undecided/conflict". Confidence numbers on the Terminal are computed from a different indicator math than the engine card. Tooling and tests prove consistency only where both sides call `structural`; the narrative/HTF fields do not.

**Recommendation:** Single HTF function tied to real next-timeframe bars; single indicator implementation (the `engines/indicators` library) used by `analysis.py`, `six_agents.py` and `engine.py`; delete duplicated `_ema/_rsi/_atr/_ict` helpers or make them thin wrappers.

---

#### S-4 · **High** · Chart Analyzer returns two plans that can contradict each other; "TRADE_NOW" label applied to weak tiers

**Where:** `backend/app/services/chart_read.py:265-316,625-660,738-830,897-1000,1182-1195` · `backend/app/services/six_agents.py:686-694`

**Evidence**
- `card_payload` is built from the LLM/six-agent verdict (`chart_read.py:628-650`): `"kind": "TRADE_NOW" if final.decision in {"BUY","SELL"} else "REFUSED"`, `refused = final.decision == "NO_SETUP"`. The plan the LLM was gated against comes from `technical_agent`'s `engine.analyze(...)` (`six_agents.py:686-694`) using either image bars or a **200-bar** feed series (S-1).
- The published `signal_block` is built independently from `structural.evaluate_any(...)` on `signal_bars` (`chart_read.py:738-780`), where `signal_bars` = `live_snapshot.bars` (260 requested; 193 for XAUUSD 15m) or image bars spliced with synthetic history (S-2).
- `signal_from_setup` sets `"kind": "TRADE_NOW" if order_type == "MARKET" else "WAIT_FOR_ENTRY"` for **any** tier (`chart_read.py:290`), including `momentum`, `counter_htf`, `aligned_trigger`.
- Nothing reconciles `final.decision` vs `signal_block["direction"]`, or `plan` levels vs `signal_block` levels; both are returned in the same response (`chart_read.py:1182-1186`) and no evidence item records the conflict.
- Observed live: `engine.analyze()` returns `PLAN`/`RESTING` for the same symbols where `structural.evaluate_any()` on 260 bars returns `gated` (probe above).

**Root cause:** The Chart Analyzer keeps two decision systems side by side ("the LLM verdict card" and "the structural plan"), both derived from different bar windows; the card vocabularies were never unified after the gate work.

**Impact:** A user can see "Verdict: NO_SETUP" next to a BUY plan, or two different sides; low-tier fallback plans are labelled `TRADE_NOW`; the plan that looks "published" on the analyzer is not the one the desk would publish from Terminal/broadcast.

**Recommendation:** Make `structural.evaluate_any()` the single decider for the analyzer (as it already is for `signal_block`); derive `card.kind` from `tier` (+ order type) instead of from the LLM decision; show the LLM verdict as commentary with an explicit conflict flag when `final.decision` disagrees with the structural side/plan.

---

#### S-5 · **Medium** · The higher-timeframe fold is index-based (not clock-aligned) and uses non-standard multiples

**Where:** `backend/app/services/structural.py:50,127-152`

**Evidence**
- `structural.py:140  for end in range(factor - 1, len(bars), factor)` folds the series in groups of 4 counted from the oldest element of whatever slice was passed. Because feed series lengths vary (193 vs 260, or a trimmed snapshot), the grouping boundaries shift relative to the clock (for 15m, the 1h boundary depends on `len(bars) % 4`). The same 15m bars can yield a different "higher timeframe" trend depending on how many bars the provider returned.
- `HTF_FACTOR = 4` is applied to every timeframe: 15m→1h and 1h→4h are standard, but 1m→4m, 5m→20m, 30m→2h, 4h→16h, 1d→4d are not; `engine_checks.HIGHER_TF` uses the standard next timeframe instead, so the two "HTF" concepts disagree by construction.

**Root cause:** Folding implemented by array position, not epoch bucket; single constant used for all timeframes.

**Impact:** Non-deterministic HTF classification across refresh counts; mismatch between gate and UI HTF; "gated" can flip when the provider returns one more/less bar.

**Recommendation:** Bucket by `floor(t / (factor*step))` or (better) fetch/vote on actual next-timeframe candles; use `HIGHER_TF` mapping consistently; add a test where the same integer bars with shifted array padding produce identical HTF results.

---

#### S-6 · **Medium** · Trigger is validated at the last close but the entry is the live quote; repair/audit constants disagree

**Where:** `backend/app/services/structural.py:445-480,598-650` · `backend/app/services/engine_checks.py:297-354`

**Evidence**
- `evaluate_any` calls `_trigger_for(..., price=last_close, ...)` but constructs the card with `entry=price` (the live quote passed by callers) (`structural.py:445-470`). When `price` (quote) differs from `last_close`, a "breakout" trigger (close above the 20-bar high) can be reported with an entry on the opposite side of the trigger level; there is no check that the anchor stays within the trigger's validity.
- `repair()` (`structural.py:611-650`) moves a MARKET entry to the live price when it is > 0.5×ATR away and clamps risk `[0.8, 3.4]×ATR` without re-checking that the stop still clears the 40-bar swing; `audit_levels` (`engine_checks.py:297-354`) then applies different limits (rr ≥ 1.5 default, stop ≥ 0.35×ATR, ≤ 3.5×ATR, entry within 1.0×ATR) than the generator (`STOP_MIN_ATR=1.8`, `STOP_MAX_ATR=3.2`, `TP1_R=1.6`).
- Chart Analyzer handles an audit objection by keeping the plan and downgrading quality (`chart_read.py:979-1003`), while the broadcast publisher requires the audit to pass (`candidates.py` logic) — two different publication standards for "gated".

**Root cause:** Geometry is assembled across three modules (`_card`, `repair`, `audit_levels`) with separate constant sets.

**Impact:** Published entries can be disconnected from the trigger evidence or the swing the stop claims to sit behind; the same setup can be "gated" on one surface and "low quality" on another.

**Recommendation:** Use one constant table; run the audit inside `evaluate_any` before returning `TIER_GATED`; verify entry↔trigger consistency and re-check swing placement after any repair.

---

#### S-7 · **Medium** · Risk-validator agent runs without ATR and spread on most paths

**Where:** `backend/app/services/six_agents.py:1089-1110,1178-1205` · `backend/app/engines/risk.py:112-215`

**Evidence**
- `six_agents.risk_agent` line 1105: `atr_value = float(getattr(card, "atr", 0.0) or 0.0)`. `EngineCard` (`engine.py:81-124`) has **no `atr` field**, so `atr_value` is always `None`.
- `analyze_six` is called from `chart_read.py:619-624` and `desk_llm.py:596` without `spread`, `account` or `contract`, so `spread` is `None`.
- `engines/risk.validate_trading_plan` (`risk.py:112-215`) only runs the ATR-proximity and spread checks when those inputs are not None (`if atr_value is not None:` line 183; `if spread is not None:` line 197). With both absent, the only failing checks are ordering and `rr_tp1 < 1.35`; the ladder always provides ordering and 1.6R.
- Result on these paths: `status="APPROVED"` with `missing=["No spread supplied…", "No account/contract specification…"]`; `confidence=0.9`.

**Root cause:** The validator depends on inputs the panel never supplies with the card.

**Impact:** The "Risk Analyst" adds no volatility, spread or sizing protection to the LLM decision gate; "APPROVED" means only "arithmetic coherent".

**Recommendation:** Add `atr` (and `stop_atr`) to `EngineCard`; pass the live spread from the same quote used for entry; treat missing ATR/spread as `CONDITIONAL`, not `APPROVED`; test that a 5×ATR stop or a spread > 0.2×ATR is rejected/flagged.

---

#### S-8 · **Low/Medium** · Duplicated, simplified ICT/SMC implementation in `analysis.py`

**Where:** `backend/app/services/analysis.py:136-210` vs `backend/app/engines/analyzers/ict.py` (534 lines) and `smc.py` (438 lines)

**Evidence**
- `analysis._ict` derives BOS from the last confirmed 2-bar pivot (`_swings`, `analysis.py:86-101`), CHoCH from comparing the last two swing highs/lows (lines 145-155), FVG with a simple 3-candle gap scan including the current bar (lines 157-176), order block as the first opposite candle in the last 30 bars (lines 178-197), premium/discount from the last 40 bars (lines 199-204).
- The library analyzers use confirmed pivots with `confirm_index`, displacement-validated order blocks, zone invalidation and strength scoring (`smc.py:1-80,86-180`).
- `analysis._ict` outputs feed the analysis narrative, votes and `range_position` (used by candidates zone logic), even though direction now comes from `structural`.

**Impact:** Divergent "ICT/SMC" statements for the same bars between the terminal read and the engine library/strategies; extra maintenance surface.

**Recommendation:** Replace `analysis._ict` with a thin adapter over `engines.analyzers.ict`/`smc` outputs.

---

### 3.2 LLM Intelligence (Model Routing, Vision, Reasoning, Voting, Decisions)

#### L-1 · **High** · No voting or ensemble exists; one LLM call per decision, first-success provider

**Where:** `backend/app/services/six_agents.py:1753-1840,1556-1750,1218-1257` · `backend/app/engines/llm/providers.py:396-455,559-736`

**Evidence**
- `six_agents.analyze_six` runs four deterministic Python agents (`technical_agent:643`, `fundamental_agent:812`, `sentiment_agent:904`, `news_agent:1015`), one deterministic `risk_agent:1089`, then **one** `final_agent` LLM call (`1556-1750`). There is no multi-sample or multi-model vote; the only "vote" in the system is the deterministic confluence counter in `engines/strategies/confluence.py` (`QUORUM=2`), which is a strategy quorum, not an LLM vote.
- `OpenAICompatibleRouter.complete` (`providers.py:559-736`) orders candidate providers (`_order_for_role`, line 510: quality tier then EWMA latency for decision roles; latency for specialists), tries models and keys, and **returns the first response** (`line 713`). No consensus, no cross-check of model outputs, no confidence aggregation across providers.
- `validate_final_decision` (`six_agents.py:1397-1449`) is a deterministic gate over the single model answer: it enforces side == plan side, ordering, R:R ≥ 1.0 and data-status checks — it does not verify the decision against evidence.
- Deterministic "confidence" values are rule counts, not probabilities: e.g. technical confidence `round(min(0.95, 0.4 + 0.05*(buys+sells) + (0.1 if supporting else 0.0)), 2)` (`six_agents.py:705`), `fundamental` `min(0.55, 0.2+0.1*|score|)` (line 876), `sentiment` 0.15/0.3 (line 974), `news` 0.2 (line 1048).

**Root cause:** The "six-agent panel" is a deterministic-evidence pipeline + single LLM adjudicator; the docstrings still describe a multi-specialist panel.

**Impact:** Decision variance depends on whichever provider is first available at that moment; no self-consistency or cross-model consensus; the user's "Voting" requirement is unmet.

**Recommendation:** If voting is required, implement k-sample self-consistency or a multi-provider vote on `decision_maker` with explicit aggregation and tie policy; store per-vote outputs. Otherwise, rename the interface and document that the panel is one model over deterministic evidence.

---

#### L-2 · **High** · Unhandled exception on non-numeric `confidence` from the model

**Where:** `backend/app/services/six_agents.py:1690`

**Evidence**
- `confidence=float((raw or {}).get("confidence") or 0.0)` — no try/except, no clamp. If the model returns `"confidence": "high"` or `"0.8/1"`, `float()` raises `ValueError`, which propagates out of `final_agent` → `analyze_six`. `chart_read.run` calls `analyze_six` without a surrounding try (`chart_read.py:619-624`) → the analyzer job fails (`desk.py:_run_analyzer_job` catches and marks failed after quota was consumed). `desk_llm.ai_read` deep path wraps `_deep_payload` in try/except (line 857-859) and falls back to deterministic read — different behaviour per surface.
- Confidence is not clamped to `[0,1]`: `FinalReport.confidence` is an unconstrained float; `AgentStatus.confidence` is unconstrained too (`six_agents.py:77`).

**Root cause:** Model output parsed with bare casts in a couple of places while other fields use defensive parsing (`_proposed_level` catches ValueError).

**Impact:** Provider/model variability can crash the analyzer request or create absurd confidence values downstream.

**Recommendation:** Centralize numeric coercion/clamping for all LLM fields; wrap `final_agent` in a guard that converts parse failures into `NO_SETUP` with a reason; add a unit test with string confidences.

---

#### L-3 · **Medium** · Silent provider failover; published signals carry no model provenance

**Where:** `backend/app/engines/llm/providers.py:559-736` · `backend/app/services/plans.py:437-475` · `backend/app/services/desk_broadcast.py:170-205` · `backend/app/services/chart_read.py:1156-1163`

**Evidence**
- Router can switch provider/model per request based on cooldowns, key parking, latency and role preferences (`providers.py:510-531,559-736`). No record is stored on the decision object of which providers failed; `FinalReport.models_used` only carries the one that answered (`six_agents.py:1597,1715`).
- `plans._publish_signal` writes `why_json=json.dumps({"engine": structural.GATE_ENGINE, "tp2": card.tp2})` (`plans.py:467-470`) — no model/provider/confidence/tier.
- `desk_broadcast` writes `why_json` with engine/tier/score/family/tp2 (`desk_broadcast.py:181-199`) — still no LLM provenance or vote.
- `agent_reads` (`services/agent_history.py:152+`) stores the six-agent outcome per analyzer/agents call, but it is not linked to a Signal row (`card_id=None` in `chart_read.py:1157-1163`).

**Root cause:** The signal schema was designed around the deterministic engine; LLM layers were added beside it.

**Impact:** No post-hoc attribution of outcomes to model/prompt/version; cannot answer "which model produced this trade"; failover can silently change decision character.

**Recommendation:** Persist a compact provenance block with every published signal: decider (`structural` vs `llm`), tier, model/provider, prompt version hash, vote summary, confidence, and whether a failover occurred. Link `AgentRead` to the Signal/card when applicable.

---

#### L-4 · **Medium** · Vision pipeline: wrong timeframe alias, weak transcription validation, synthetic splicing, advisory-only cross-check

**Where:** `backend/app/engines/llm/vision.py:118-200,202-236,264-330,330-420` · `backend/app/engines/llm/vision_cross.py` · `backend/app/services/chart_read.py:505-611,1096-1112`

**Evidence**
- `vision.py:169` maps `"30m": "15m"` in `_TF_ALIASES` (a 30-minute chart is relabelled as 15m); also `"1m": "5m"` (may be intentional UI normalisation, but the function is named "canonical").
- `read_chart` (`vision.py:118-200`): on JSON/validation failure it calls `router.complete(request)` a second time in the loop (line 145) — a full retry against the provider chain, not a new sample.
- Candle transcription (`CANDLE_PROMPT`, `read_candles` 330-398) allows vertical positions 0-1000 when price axis is unreadable; `_clean_candles`/`_candles_are_prices` (`264-330`) only check ordering/continuity/range. Then `chart_read` rescales to the live price if within 0.3 % (`chart_read.py:505-553`), rejects purely by offset ≥ 1 % (`chart_read.py:700-716`), and fills history with tape (S-2).
- Vision cross-check (`vision_cross.py`, called `chart_read.py:1072-1112`) compares model-reported support/resistance/bias to measured zones and returns a score; the result is added as evidence (`"confirmed"` vs `"uncertain"`) but never blocks publication.
- `image_block["agrees"]` (`chart_read.py:652-660`) only compares final direction to vision bias; it does not check the vision levels against the published structural levels.

**Root cause:** Vision is used as a source of candles/levels without hard validation, because the product wants a plan from any screenshot.

**Impact:** Plans can be anchored to hallucinated/approximated candles; the 1 % offset gate is the only hard test; wrong timeframe labels propagate to analysis and UI.

**Recommendation:** Fix the alias; reject transcription when price axis is unreadable; never splice synthetic history; demote vision to context unless a cross-check passes; require a minimum number of coherent transcribed candles before using them as an input series.

---

#### L-5 · **Medium** · Data-quality status is computed but not enforced by decision gates

**Where:** `backend/app/services/snapshot.py:157-214` · `backend/app/services/six_agents.py:1404-1412` · `backend/app/services/analysis.py:382-393` · `backend/app/services/plans.py:148-382` · `backend/app/services/desk_broadcast.py:70-95`

**Evidence**
- `snapshot.data_quality` (`snapshot.py:169-214`) computes `usable = not stale and data_status not in {"OFFLINE","UNAVAILABLE"}`. Note `STALE`/`DELAYED` pass `usable` if the last bar passes the bar-age test; `_session_closed` only treats UTC Saturday/Sunday as closed (`snapshot.py:157-167`), ignoring holidays, exchange sessions and Friday after-close.
- `validate_final_decision` blocks only `data_status in {"STALE","OFFLINE","UNAVAILABLE"}` (`six_agents.py:1415-1416`); `DELAYED` and `None` pass. It receives `data_status` from `market.chart()` (`analyze_six` line 1838), not from a full `MarketSnapshot`.
- `plans.create_card` never calls `data_quality` or checks `data_status`; `desk_broadcast._gated_setup` never checks it; `analysis.analyze` reports staleness by appending a conflict and downgrading quality, but still publishes direction/levels (`analysis.py:382-393,425-433`); `structural.evaluate_any` has no quality input.
- Observed live: NAS100 quote `STALE` with `provider_age_ms = 52,737,387` (14.6 h) while all NAS100 candle series in diagnostics were marked `LIVE` (see M-3).

**Root cause:** Freshness/quality was built as reporting metadata; the publication gates never adopted it.

**Impact:** Plans/signals can be published from closed or stale markets (weekends, exchange holidays, dead feeds) at untradeable prices; "TRADE_NOW" on a stale quote.

**Recommendation:** Make `data_quality` a single mandatory precondition inside `plans.create_card`, `_publish_signal`, `desk_broadcast` and `chart_read`'s signal builder; treat STALE/DELAYED per instrument expectation; add exchange calendars or session status from the provider; block market entries when `market_closed`.

---

#### L-6 · **Medium** · Learning memory is only injected into two of the three surfaces

**Where:** `backend/app/api/markets.py:275,339` · `backend/app/api/agents.py:120` · `backend/app/services/chart_read.py` (no `memory` usage) · `backend/app/services/six_agents.py:1589-1602`

**Evidence**
- `desk_memory.prompt_block(db, symbol, timeframe)` is called from `markets.py` (`/markets/analysis` + analyzer job at lines 275/339) and `agents.py` (`/agents/six` at 120). `chart_read.run()` has no memory parameter and never imports `desk_memory`; the `analyze_six(..., memory: str | None = None)` parameter exists (`six_agents.py:1777`) and `final_agent` appends it to the prompt (`1589-1600`), but `chart_read` calls `analyze_six` without `memory` (`chart_read.py:619-624`).
- Live DB: `engine_lessons = 32` rows exist, so lessons are generated (from broadcast signals, see A-2) but never reach the Chart Analyzer prompt.

**Root cause:** The Chart Analyzer path predates the memory feature and was not updated when memory was added to the markets/agents endpoints.

**Impact:** The flagship screenshot surface never benefits from measured history; two LLM paths receive different system context for the same question.

**Recommendation:** Pass `prompt_block` into `chart_read` → `analyze_six`; add a test asserting the memory block appears in the analyzer prompt when lessons exist.

---

#### L-7 · **Medium** · LLM outage semantics differ across surfaces

**Where:** `backend/app/services/six_agents.py:1608-1630` · `backend/app/services/desk_llm.py:843-900,541-557`

**Evidence**
- If the router is `None`, times out, or the reply has no parseable JSON, `final_agent` sets `raw = None` → `requested = "NO_SETUP"` (`six_agents.py:1612-1620`) → final decision NO_SETUP even when a valid deterministic plan exists. `desk_llm.ai_read` (non-panel) on the same failure returns `_fallback_read(read, reason)` (`desk_llm.py:541-557`) using the deterministic `analysis.analyze` side — i.e. a plan is still shown. In panel mode (`deep=True`), if all providers are cooling it returns `_fallback_read` (line 845-853), but if a provider answers with an unusable reply inside `_deep_payload` it may still become `outcome.status == "unavailable"` → fallback (lines 738-748). `chart_read` returns the structural `signal` regardless, next to a `card` whose decision is NO_SETUP.
- When `ai_read` (synthesis) overrides a model side that disagrees with deterministic side, it keeps the model's `confidence`, `thesis`, `news_read`, `macro_read` fields but replaces `side` (`desk_llm.py:891-902`) — the prose may still argue the opposite side of the recorded side.

**Root cause:** Three independent fallback implementations.

**Impact:** During provider outages, the Terminal AI read, the deep panel and the Chart Analyzer tell the user different things about the same market, and a NO_SETUP can mean "no model" rather than "no setup".

**Recommendation:** One fallback policy: always publish the deterministic structural plan (tier-labelled) and label the LLM section "unavailable"; never turn provider failure into a market verdict; add `fallback_reason` field and test across surfaces.

---

#### L-8 · **Low** · Misc LLM code issues

- `six_agents._repair_truncated_json` (`1366-1394`) builds a duplicate candidate (`head + '"}' * 0 + "}" * opens` equals `head + "}" * opens`) — dead expression, no functional harm.
- `desk_llm._panel_cache` (`_PANEL_CACHE`, lines 933-957) is a module-level dict storing API payloads for 180 s, keyed by `(symbol, timeframe, bar_key)` — per-process only, lost on restart (single worker only).
- `vision._extract_json` (`vision.py:106-116`) uses a greedy `{...}` regex; nested JSON keys or prose braces can capture the wrong object.
- `role_providers` configuration (observed via `router_from_env()`) maps nine analyst roles (`technical_analyst`, `ict_analyst`, `structure_analyst`, `macro_analyst`, `fundamental_analyst`, `sentiment_analyst`, `risk_analyst`, `critic`) that are no longer requested by any LLM call (analysts are deterministic). Configured providers observed: google (3 keys, vision), groq (2), nvidia (1, vision), xkiro (1), cloudflare (1, vision), blaze (2) — 6 providers, 10 keys.
- `FINAL_SYSTEM` asks the model to "Weigh evidence quality, not counts" but no rubric/scale is given; confidence is free-form 0..1.

---

#### L-9 · **Medium** · Terminal AI read can publish a non-ladder level geometry

**Where:** `backend/app/services/desk_llm.py:511-540,755-820,886-902`

**Evidence**
- In `ai_read` synthesis mode, `levels = desk_levels(read, payload["side"])` (`desk_llm.py:886`) whenever the payload is not from the panel; `desk_levels` (`desk_llm.py:511-540`) constructs its own geometry: stop = 1.5×ATR, tp1 = 1.5×ATR (1R), tp2 = 3.0×ATR (2R), `source: "desk (ATR 1.5x stop, 1R/2R targets)"`.
- The deterministic read `analysis.analyze` now quotes the structural ladder geometry (stop 1.8–3.2×ATR, TP1 1.6R, TP2 3.0R) in `read["decision"]` (`analysis.py:396-460`). So the same Terminal read returns ladder levels in `read` and 1.5×ATR/1R/2R levels in the AI payload `levels`. In panel mode, `levels` come from `final.entry/stop/tp1/tp2` (engine plan, 200-bar window) and `ai_read` applies the deterministic-side override **only when `panel is None`** (`desk_llm.py:893`) → the deep panel can show a side/plan that differs from `analysis.analyze`.

**Root cause:** `desk_levels` is a legacy pre-gate ATR calculator retained for the LLM synthesis path.

**Impact:** The Terminal "AI read" can show two different price plans in the same response object and contradicts the "one engine" rule in the AI section.

**Recommendation:** Derive `levels` in `ai_read` only from `structural.evaluate_any` (the same ladder as `analysis.analyze`, `chart_read`, `engine.analyze`); make the LLM read purely narrative; apply the deterministic side check to panel payloads too or remove it in favour of tier labelling.

---

### 3.3 Market Data (Real-time Accuracy, OHLCV, Latency, Data Quality)

*(S-2, the synthetic tape on historical paths, is also a Market Data finding and is not repeated here.)*

#### M-1 · **High** · Two parallel market-data stacks; the robust one is disabled and unused

**Where:** `backend/app/smdi/*` (`service.py`, `gateway.py`, `candles.py`, `quality.py`, `providers/*`) · `backend/app/main.py:37,94-99,187` · `backend/app/core/config.py:73-76`

**Evidence**
- `main.py:37` imports `app.smdi.gateway as market_data` and mounts it as a separate router (`main.py:187`); `main.py:94` starts the service only if `settings.smdi_autostart` is true; observed value `False`. No trading engine imports `app.smdi`.
- The actual trading data layer is `services/feed.py` + `services/market.py` + `services/biquote.py`, with its own provider adapters, cache, status logic and thresholds.
- SMDI has protections the trading stack does not use: late-event drop counting, gap counting, explicit `is_closed` candle contract, a quality module (`app/smdi/candles.py:1-30`, `app/smdi/quality.py`).

**Root cause:** Market-data infrastructure was rewritten once (`smdi`) and the desk engines were never migrated; the old `feed.py` remains the live path.

**Impact:** Two sources of truth for quotes/candles/status in one repository; engineers can "fix" data quality in SMDI without affecting a single signal; provider adapters duplicated (binance/yahoo/biquote exist in both stacks).

**Recommendation:** Pick one stack (migrate `market.py` to SMDI or remove SMDI from the shipped app); until then document which is authoritative and ensure the other cannot be silently used.

---

#### M-2 · **High** · History depth is provider-capped and the cache is memory-only

**Where:** `backend/app/services/biquote.py:63-73` · `backend/app/services/feed.py:44-58,919-975` · `backend/app/services/market.py:167-189`

**Evidence**
- Biquote `HISTORY_LIMIT` (line 66) caps intraday bars: 1m 300, 5m 288, 15m 192, 30m 192, 1h 168, 4h 180, 1d 500. Live probe confirms XAUUSD 15m/30m/1h/4h = 193/193/169/181 closed bars.
- Binance/Yahoo history is fetched with fixed latest-N parameters (`feed.HISTORY = 500`, `feed.py:44-64`; Yahoo uses `range` windows only, `feed.py:118`), not on demand for the window a calculation needs; `_binance_rows` ignores any requested count (`limit=HISTORY`).
- Bars and quotes live only in module-level dicts `_quotes`, `_candles` (`feed.py`), no persistence; after a restart the warmer must refill 49 symbol×timeframe series (`WARM_SYMBOLS` × `WARM_TIMEFRAMES`, `feed.py:915-950`).
- The gate needs 240 bars (S-1) but XAUUSD intraday provides fewer.

**Impact:** Gate unreachable for flagship symbol; cold start after every restart; no ability to backtest or grade on real history (S-2).

**Recommendation:** Fetch real history with explicit ranges; persist a local OHLC store (SQLite/Parquet) for grading/backtesting; ensure ≥ `MIN_SERIES_BARS` for every enabled instrument or expose the limitation to the gate.

---

#### M-3 · **High** · Candle status is marked LIVE based on fetch time, not bar time; diagnostics misleading

**Where:** `backend/app/services/feed.py:465-478,665-740,849-885,1019-1067`

**Evidence**
- `_candle_status` (`feed.py:465-478`) returns `LIVE` whenever `now − entry.received_at <= 60s` — i.e. whenever we fetched recently, regardless of how old the newest bar is. `diagnostics` reports every NAS100 timeframe as `LIVE` while the NAS100 quote is `STALE` with `provider_age_ms = 52,737,387` (14.6 h) (live probe).
- `refresh_candles` creates entries with `"data_status": "LIVE"` unconditionally (`feed.py:665-740`); delayed provider data is never labelled.
- Only `_cached_chart` (the chart display path) applies a bar-lag check (`feed.py:871-880`) that reclassifies as DELAYED/STALE; `diagnostics` calls `_candle_status` instead (`feed.py:1040-1055`), so diagnostics and the chart header can disagree for the same series.
- `market.candles` returns plain bar lists without any status, so every engine consumer is blind to it.

**Root cause:** Two different freshness metrics (fetch time vs bar time), no single status source, and no status propagation into engine inputs.

**Impact:** Stale or closed markets look healthy in diagnostics; engines publish from series whose bars may be hours old (see L-5).

**Recommendation:** Compute status from `newest bar start + timeframe` vs now and provider-specific expectations; one function used by diagnostics, chart and trading engines; return a typed series object (bars + status + provider) to engine callers; label closed sessions explicitly.

---

#### M-4 · **Medium** · Quote semantics and tape anchor can create synthetic prices far from market

**Where:** `backend/app/services/market.py:32-40,78-122`

**Evidence**
- `market.quote(symbol, at_ms)` returns the live feed quote only when `at_ms is None` or within 120 s of now *and* `feed.quote` returns something; otherwise `_tape_quote` (sine wave around `_ANCHOR`). `_ANCHOR` is the first live price seen in that process, or the static `SymbolInfo.base` (`XAUUSD 4150.50`, `BTCUSDT 85030`, `EURUSD 1.08221`, `market.py:32-40`) if the feed is down.
- Historical `quote()` calls (`grading`, `backtest`, `high_low_between`, `candle_close`) therefore return synthetic prices with no relation to the actual historical price except the anchor.
- The returned value carries no `synthetic` marker (only `market.source()` reports "desk tape" for quotes).

**Impact:** Any consumer that uses `market.quote` without checking `feed_status` can price/grade an order on a sine wave; after a cold restart with a dead feed the static base can be thousands of points away from the market.

**Recommendation:** Return explicit `synthetic=True` metadata (or raise) from `market.quote`/`candles`; never use the tape for anything that reaches a published signal or grade; do not derive the tape anchor from process-start state.

---

#### M-5 · **Medium** · Refresh cadence, bandwidth and CPU cost

**Where:** `backend/app/services/feed.py:54-64,118-138,606-740,744-900,915-975` · `backend/app/services/desk_broadcast.py:36,264-275`

**Evidence**
- Quote refresh target 2 s for 7 symbols; candle refresh target 6 s with `WARM_BUDGET = 8` over 49 symbol×timeframe combos → full matrix sweep takes ≈ 49/8 × 6 s ≈ 37 s; `CANDLE_TTL = 6 s` is shorter than that → requests for a non-recent series trigger background refreshes more often than the warmer (`feed.py:54-64,915-950`).
- Yahoo requests download whole ranges: interval `5m` with `range=1mo` → 6,233 bars per symbol per fetch (live diagnostics: 5m EURUSD 6233, 15m EURUSD 2079); `1m` 7d → 9,316 bars. Each refresh parses and re-normalises the full payload (`_aggregate`, `_normalise`).
- `chart_bars` for biquote bypasses `_cached_chart` and calls `_biquote_chart` on each read (`feed.py:827-847`); quotes for biquote similarly call the adapter each read (`feed.py:744-764`).
- `desk_broadcast.publish_once` runs `sweep.scan(...)` with `budget_seconds=20.0` every 60 s (`desk_broadcast.py:36,264-275`) — up to ~20 s of CPU-bound Python strategy work per minute continuously, plus `grading.sweep_signals` every minute; on a single-process uvicorn the GIL impacts API latency.

**Impact:** Sustained CPU usage, memory churn from parsing thousands of bars, provider rate-limit risk, latency spikes during scans.

**Recommendation:** Request only the bars needed (choose Yahoo range per timeframe; add count clamps), refresh on bar close rather than fixed TTL, cache at the adapter boundary for all paths, move the scan to a worker process or extend the interval, and benchmark CPU/API latency under the 60 s loop.

---

#### M-6 · **Low/Medium** · Session/calendar and aggregation assumptions

**Where:** `backend/app/services/snapshot.py:157-167` · `backend/app/services/feed.py:389-463`

**Evidence**
- `_session_closed` only checks `weekday >= 5` in UTC; it treats Friday 22:00 UTC → Monday 00:00 UTC as open, ignores exchange holidays, ignores exchange-specific sessions (NAS100/USO/FX) and DST; `data_quality` bypasses staleness when `_session_closed` is true ("market_closed").
- `_aggregate` buckets by UTC boundary and only emits buckets present in provider rows (gaps preserved — good); weekly/monthly Biquote aggregates from daily (`feed.py:535-604`); Yahoo weekly uses Yahoo's "1wk" interval.
- `INTERVALS` declares a third `factor` element that `refresh_candles` only uses in the Yahoo < 40-row fallback (`feed.py:692-700`); `_normalise` always aggregates by timeframe. Configuration is dead/partially used.

**Impact:** Weekend/holiday signals possible; holiday calendars absent; session semantics differ between status and snapshot quality.

**Recommendation:** Adopt an explicit market calendar per instrument/session; unify session logic in one place used by `data_quality` and feed status; remove unused config fields.

---

#### M-7 · **Low** · Provider outage/backoff state partially hidden

**Where:** `backend/app/services/feed.py:239-289,606-740,1019-1067`

**Evidence**
- `diagnostics`'s `breaker.open` reads only `_next_attempt_at(f"quote:{symbol}")` (`feed.py:1052-1057`); candle failures and the biquote adapter use different keys (`candles:SYM:tf`, `biquote:...`) and are not reported.
- When a refresh fails, `refresh_candles` returns the older cached entry with `data_status: "STALE"` (`feed.py:727-731`), but that mutated copy is not written back to `_candles`, so the next read recomputes status from `_candle_status` (which may be LIVE because of fetch age — M-3).
- `feed.status()` reports per-symbol `last_error` only at aggregate level (observed `"last_error": null`); per-symbol provider state is only in `diagnostics`.

**Impact:** Operators cannot see candle-side outages; degraded state partially invisible.

**Recommendation:** Track breaker/cooldown per (provider, kind, symbol/timeframe) and expose them; persist stale status on cached entries.

---

### 3.4 Signal Lifecycle (Generation, Validation, Execution, SL/TP Tracking)

#### C-1 · **High** · Plan re-check promotes to LIVE on a 55 % hash roll and charges a credit without changing the Signal row

**Where:** `backend/app/services/plans.py:479-531` (recheck) · `plans.py:437-475` (`_publish_signal`) · `plans.py:365-400` (create_card)

**Evidence**
- `recheck()` computes `price = market.quote(...)`, checks proximity to `card.entry` (`at_level`, line 499-502), then `roll = _unit(card.id, card.rechecks_used, now // 60_000)` and promotes only `if at_level and roll < 0.55:` (lines 507-509). The decision is a deterministic pseudo-random hash of the card id and minute bucket — **not** a price-action confirmation of the re-check, contradicting the docstring "A re-check confirmed it".
- On promotion, `_publish_signal(db, user, card)` returns the **existing** Signal row (created earlier by `create_card` for plans with `kind=card.kind` = `PLAN`/`RESTING`; `_publish_signal` lines 439-442 `existing = ... where card_id == card.id`), so the row's `kind` remains `PLAN`/`RESTING`; then `usage.consume_signal(db, user)` (line 513) charges one daily signal credit.
- `grading.track_record` excludes `plan_kinds = {"PLAN", "RESTING"}` from the live record (`grading.py:262-265`), so the promoted trade never appears in the track record, even though the user paid a credit.
- Cards created by `create_card` for plans start `state="ARMED"`, Signal rows for them are created immediately with `notified_at=now_ms()` (so they are never announced, `plans.py:473`), and `recheck` is only reachable via the API endpoint.

**Root cause:** The recheck path predates the PLAN/TRADE_NOW split; it was not updated when `_publish_signal` became idempotent-by-card and when PLAN rows began being written to `signals`.

**Impact:** Paid-for signals that are not counted; LIVE card state can be shown to the user while the row stays a `PLAN` with no tracked outcome; promotion is random rather than evidence-based.

**Recommendation:** On promotion, upgrade the existing row (`kind = "TRADE_NOW"`, reset state, set `notified_at=None`, store promotion provenance) and only then consume a credit; replace the hash roll with a deterministic re-validation (e.g. re-run `structural.evaluate_any` on the latest closed bar and require the same tier/side); add a test that a promoted card's Signal row is graded.

---

#### C-2 · **Critical** · Market entries are graded only if price trades back to the entry price — adverse selection

**Where:** `backend/app/services/grading.py:56-77` · publishers `desk_broadcast.py:170-205`, `plans.py:437-475`

**Evidence**
- `grade_signal` fill loop (`grading.py:61-69`) marks filled only when a bar in the first `plan_ttl_minutes` (90 min, `config.py:40`) touches the exact entry: `touched = (bar["l"] <= entry) if buy else (bar["h"] >= entry)`. If not filled in that window, the result is `not_filled` with `r_multiple=None` (`grading.py:71-75`), and it is permanently excluded from result counts (`RESULT_STATES = ("tp2","tp1_sl","sl")`, line 29).
- For a `TRADE_NOW`/market card the entry is the live quote at publication (structural `evaluate_any(..., price=quote)`, `desk_broadcast._gated_setup` passes `market.quote(symbol, now_ms())`, `desk_broadcast.py:76-78`; `engine.analyze` anchors `market.quote(...)` for the current bar, `engine.py:628-633`). A real market order fills at the quote regardless of whether the next bars come back to that price. Under the grader's rule, a trade that immediately moves in favour (the best trades) may be scored `not_filled` and dropped, while a trade that dips back to entry gets filled and exposed to the stop.
- For limit/resting entries the touch rule is correct; the same grader is used for both kinds without distinguishing them.
- The live DB rows at audit time were `kind="signal"` (broadcast) / `PLAN`; broadcast entries are set to `market.quote(symbol, now_ms())` at publication (`desk_broadcast.py:76-78,173-178`), and `engine.analyze` anchors the structural entry to `market.quote` for the current bar (`engine.py:631`). So the fill test compares future bars against the publication quote.

**Root cause:** One fill rule is applied to both market and limit orders; the grader has no notion of `order_type` or fill-at-publish.

**Impact:** Systematic survival bias in the track record: winners that run without looking back are removed, losers that touch entry are kept. Win rate, expectancy, profit factor and lane benching are all distorted in an unknown direction (likely downward for trend entries).

**Recommendation:** Fill market entries at the first bar's open (or the publication quote) with a stated slippage assumption; keep `entry touch` only for LIMIT/RESTING signals. Include a `fill_mode` on the signal and backfill tests for both. Re-grade history with the corrected rule once the tape/real-history issue (S-2) is fixed.

---

#### C-3 · **High** · Grading horizon and outcome buckets distort the record

**Where:** `backend/app/services/grading.py:26-29,78-160,242-340`

**Evidence**
- `HORIZON_MS` is fixed at 24 h for every timeframe (`grading.py:26`). A filled trade that neither hits stop nor the full target by 24 h: if it touched the half-target, it is booked `state="tp1_sl"`, `r = tp1_r * 0.5`. With `target = TP1 = 1.6R`, the internal `tp1 = entry + (target-entry)*0.5` is 0.8R (`grading.py:50`), so `tp1_sl` books **+0.4R**, not the "+0.5R" claimed in comments (`grading.py:263-267`; `track_record` comment line 269 "tp1_sl books +0.5R").
- If it never touched the half-target, it becomes `state="timed_out"`, `r_multiple=None` (`grading.py:142-151`). `RESULT_STATES` excludes `timed_out`, so filled flat/timeout trades are **not** counted as results (neither win nor loss) — the win rate is computed on the subset that resolved; `track_record` then lists `timed_out` inside `unfilled` (`grading.py:275  unfilled = [s for s in rows if s.state in ("not_filled", "timed_out")]`), although the trade did fill.
- `tp1_sl` at horizon books +0.4R even though the stop was never hit (`grading.py:142-149`) — a "stop-to-entry after partial" assumption not enforced by price.
- `tp2` state means the stored target (TP1=1.6R) was hit (`RESULT_STATES`), naming legacy; `full_targets`/`full_target_rate` count that state.
- Grading is recomputed from scratch on every sweep (`persist_grade` overwrites state/r/mfe/mae, `grading.py:160-174`), so a signal's outcome can change between sweeps when bars change (and flip source after 24 h, S-2).
- `sweep_signals` (`grading.py:177-196`) runs on every `GET /signals` (`api/trading.py:81`) and `/track-record` (`api/trading.py:364`) and every 60 s via `desk_broadcast`.

**Root cause:** The grader models partial profit as a synthetic +0.5×half-target and treats timeouts as non-results; horizon is not timeframe-aware.

**Impact:** Win rate/expectancy/profit factor are not comparable to a real execution model; flat trades vanish; a timeout can be silently converted to +0.4R; outcome instability.

**Recommendation:** Define explicit outcome rules (e.g. timeout at mark-to-market R, or a stated policy) and include them in result counts; make horizon timeframe-aware; store the outcome once finalized (monotonic state machine) or version it; rename states to avoid TP1/TP2 ambiguity.

---

#### C-4 · **Medium** · Correlated concurrent signals across timeframes are published without exposure control

**Where:** `backend/app/services/desk_broadcast.py:96-210` · live DB

**Evidence**
- `publish_from_scan` only dedupes `(symbol, timeframe, side, bar_ms)` and applies a 20-minute pair cooldown per `(symbol, timeframe)` (`desk_broadcast.py:108-135`); there is no cross-timeframe/per-symbol cap or correlation grouping. Live DB at audit time: four `EURUSD` SELL signals open simultaneously (15m, 1h, 4h, plus an earlier 4h/GBPUSD row) from the same quote (`entry 1.0708`).
- `plans.create_card` allows a card per `(symbol, timeframe)` candle; each is published as its own Signal row.

**Impact:** A single USD move can hit multiple "independent" signals at once; track-record per-trade expectancy assumes independence and overstates diversification; users see several "signals" for one macro idea.

**Recommendation:** Add correlation/exposure grouping in publishing and track-record (one signal per symbol cluster or mark correlated siblings); report performance by cluster.

---

#### C-5 · **Medium** · Chart Analyzer plans are never persisted; quota is charged before work and not refunded on failure

**Where:** `backend/app/services/chart_read.py:330-1210` (no `Signal`/`Card` persistence except the fallback branch at line 662) · `backend/app/api/desk.py:198-306` · `backend/app/services/usage.py:159-173`

**Evidence**
- `chart_read.run()` returns the structural plan in `signal_block` but creates no `Signal`/`Card` row (no `Signal(`, `Card(`, `_publish_signal` anywhere in `chart_read.py`; `grep` confirms). Only `agent_history.from_outcome` stores the LLM outcome (`chart_read.py:1156-1163`), with `card_id=None`.
- `desk.py:204` (`/desk/analyze`) and `desk.py:292` (`/chart-analyzer/jobs`) call `chart_read.consume_quota(db, user)` **before** the work starts; `consume_quota` charges screenshot, analyzer read and credits (`chart_read.py:1210-1214`). If the job fails (e.g. L-2 crash) or the LLM returns nothing, nothing refunds the credits/analyzer count; user sees a failed read after being charged.
- Analyzer jobs are stored in an in-process dict `_ANALYZER_JOBS` (`desk.py:221-260`) with 15-minute TTL; restart loses running/finished jobs; `analyzer_job` does not verify job ownership.

**Impact:** The Chart Analyzer's "published" signal is not in the Signals feed, never graded and produces no track-record evidence — the three surfaces do not share one lifecycle. Failed reads cost quota.

**Recommendation:** Persist the analyzer's structural plan (as a Card + Signal with `source="chart_analyzer"`, or explicitly document it as "analysis only"); charge after success or refund on failure; persist jobs or accept single-worker semantics and add ownership check.

---

#### C-6 · **Medium** · `/signals` GET returns every user's personal signals and triggers a global sweep

**Where:** `backend/app/api/trading.py:71-108`

**Evidence**
- `list_signals` selects `Signal` with no `user_id` filter and no ownership filter (`select(Signal)`, lines 82-101): rows created by a user's Terminal card (`Signal.user_id = that user`) are returned to every caller (auth optional `OptionalUser`).
- The endpoint calls `grading.sweep_signals(db)` (`trading.py:81`) on every GET, i.e. a read has write side effects (grade updates, `memory.derive`, `db.commit` from `get_db`) and can become slow with many open signals.
- `GET /track-record` also calls `grading.sweep_signals(db)` (`trading.py:364`).

**Impact:** Cross-account leakage of personal signals; unexpected DB write load from read traffic; race with the background broadcaster's sweep.

**Recommendation:** Filter by `user_id IS NULL OR user_id = current_user.id` (or explicitly define the feed as public-only); move grading to a single background worker and make GETs pure.

---

#### C-7 · **Medium** · Alert evaluation only fires while price hovers inside a 0.05 % band

**Where:** `backend/app/services/alerts.py:35-58`

**Evidence**
- `evaluate_once` computes `reached = abs(price - alert.level) / max(alert.level, 1e-9) <= 0.0005` (line 44) on a 15 s poll (`CHECK_SECONDS = 15.0`, line 21). If price trades through the level between polls (or gaps), the alert never fires; if price stops just outside the band after a fast move, it never fires either. There is no stored reference price / crossing detection.
- A "Plan level" alert is armed for every non-trade plan (`plans.py:396-413`) at `card.alert_at`, a level derived from the entry by a tiny offset (`alert_offset` in `engine.py:754-756`).
- `NewsEvent` table is always empty: `seed._ensure_content` deletes all rows on boot (`seed.py:58-74`) and nothing inserts them; `news_events = 0` in live DB. `plans.active_news_event` (`plans.py:62-73`) can therefore never match, so the news-blackout refusal in `create_card` (`plans.py:274-282`) is dead code. Similarly `recent_stop_outs` (`plans.py:44-59`) counts the user's manual `Trade` rows (journal trades), not graded `Signal` stop-outs → the "3 stop-outs in 2 h" cooldown never triggers from desk signals.

**Impact:** Alerts miss fast moves; news blackout and stop-out cooldown protections are effectively inactive.

**Recommendation:** Store the reference price at alert creation and fire on crossing; use the provider calendar for blackout windows; derive stop-out cooldown from graded `Signal` rows (or explicitly from user trades).

---

#### C-8 · **Medium** · Card expiry only runs when a user opens a desk endpoint

**Where:** `backend/app/services/plans.py:533-548` (`expire_due`) · `backend/app/api/desk.py:115`

**Evidence**
- `expire_due(db, user)` is called only from `desk.py:115` for the requesting user; there is no background task for card expiry (background tasks in `main.py:100-125` are alerts and desk_broadcast).
- Live DB: `cards` counts are 29 `ARMED`, 25 `LIVE`, 1 `STILL` — i.e. 29 cards are still `ARMED` although `valid_until` is typically 90 min (`cfg.plan_ttl_minutes`, `engine.py:744-746`).

**Impact:** Stale ARMED cards persist indefinitely and are served/serialized as active until someone hits the desk endpoint; recheck/recheck quota and any "active plans" logic see expired plans.

**Recommendation:** Add card expiry to the background sweeper (per user) and verify `valid_until` in serialization; add a periodic cleanup.

---

### 3.5 Performance (Win Rate, Expectancy, Profit Factor, Drawdown, Backtesting)

#### P-1 · **Critical** · Backtest friction is computed against the trade's result, not its risk

**Where:** `backend/app/services/backtest.py:213-245`

**Evidence**
- In the friction loop: `risk = abs(trade.entry - trade.exit) if abs(trade.entry - trade.exit) > 0 else None` (line 219); `cost_price = entry_spread + 2*slip`; `cost_r = (cost_price / risk) + (fee / risk if risk else 0.0)` (lines 221-223); `r = round(trade.r - cost_r, 3)` (line 232).
- `trade.r` was computed with `stop_dist` (line 174-178), but cost is divided by `|entry − exit|`. For a stopped trade `|entry − exit| = stop_dist` (about right), for a winner that runs to +1.6R the denominator is 1.6× larger (cost understated), for a breakeven/small result the denominator is tiny (cost explodes), and for a zero-distance exit the trade is left **without any cost** (line 220-222).
- `friction_r` is overwritten on each iteration (line 224) and returned as `friction_r_per_trade` — the value of the last trade only (line ~283).
- `box_breakout` ruleset is advertised as "close breaks the prior 58-bar range, ADX-ish filter on range width" / `rules: "… ADX > 18, R:R 1:1.6"` (`backtest.py:24-33`) but the implementation only checks `width = (hi-lo)/bar.c > 0.004` (`backtest.py:135-138`) — no ADX computation.
- `_ema` seeds with `values[0]` (not SMA) and `_rsi` recomputes on the whole prefix for every bar (`_rsi(closes[: i + 1])`, line 118/120) → O(n²); `i += 12` after each trade (line 188) forces a 12-bar cool-down that is not part of any strategy and biases the sampled trades.
- `end_ts=None` path uses the live feed only (up to ~500 bars for Binance, ~2000–9000 for Yahoo); `end_ts` in the past switches the whole series to the synthetic tape (S-2).

**Root cause:** Cost model written by dividing currency costs by price distance without storing the stop distance on the trade.

**Impact:** Every backtest expectancy/profit-factor/equity curve produced by `services/backtest.py` is arithmetically wrong (coupling cost to outcome), and the `box_breakout` label overstates what was tested.

**Recommendation:** Store `risk=stop_dist` in `SimTrade` and divide costs by it; report average friction R (not last-trade value); implement or remove the ADX claim; make trade spacing/cooldown explicit; add a unit test with known spread/stop/winner-loser cases.

---

#### P-2 · **Critical** · Strategy backtest and signal-quality calibration run on the synthetic tape

**Where:** `backend/app/services/strategy_backtest.py:78-91,115,143-210` · `backend/scripts/measure_signal_quality.py:59,145` · cross-ref S-2

**Evidence**
- `strategy_backtest.run` slices the real series (`series = market.candles(symbol, timeframe, bars)`, line 115) and runs the full cycle at cut points, then calls `_grade` which passes `at_ms = bar_ms + 24h` (`78-91`). `grading.grade_signal` → `_bars` → `market.candles(..., end_ts=window_end)`; for any cut older than (now − 24 h) this is the tape. With a 400-bar 15m window (~4 days) most samples are older than 24 h.
- `measure_signal_quality.py` (the source of the 0.72 score threshold and gate claims in `desk_broadcast.py:42-48`) uses `market.candles(..., end_ts=cut_ms)` for both the **context** and the grade → entirely synthetic.
- No test exercises the historical path end-to-end with a guard against `_tape_candles` (existing tests use frozen clocks and mock feed).

**Impact:** All published strategy replay numbers and the justification for the current thresholds are invalid; the 23 % win-rate era and its `-92R` record are the only real (ungated, pre-gate) evidence, and it came from a different pipeline.

**Recommendation:** Implement real historical candle fetch (M-2), make backtests fetch one real series once and pass slices/forward bars from it, forbid tape in backtest/grader via explicit mode flag, and re-run the calibration before relying on any threshold.

---

#### P-3 · **High** · Track-record and lane statistics are computed from a biased/incomplete population

**Where:** `backend/app/services/grading.py:242-340` · `backend/app/services/lanes.py:54-118`

**Evidence**
- Result filter excludes `timed_out` (filled but unresolved) from counts (`RESULT_STATES`), and the earlier fill rule drops unrealized winners (C-2); therefore `win_rate`, `expectancy_r`, `profit_factor` are computed on a survivor-selected subset.
- `profit_factor = round(gross_win/gross_loss, 2) if gross_loss else None` (`grading.py:288`) — undefined when no losses (common with small samples).
- `by_symbol`, `by_lane`, `equity` are unweighted per-row aggregations; there is no max drawdown field in `track_record` (only a cumulative `equity` list; max drawdown exists only in `backtest.run`, `backtest.py:254-260`).
- `track_record` loads **every** `Signal` row (`select(Signal)` with no filter, line 252), and `lanes.verdict_for(db)` also loads the entire Signal table on every publication (`lanes.py:112`). For the current DB (10 rows) fine; not scalable and it grades every open row via sweep on every GET.
- `by_lane` uses `lanes.table(rows)` over `rows` (published, non-plan) while `verdict_for` uses **all** non-demo rows including `PLAN`/`RESTING` (they are graded by `sweep_signals` because it selects all signals regardless of kind) → the lane shown to the user and the lane used for benching can disagree.

**Impact:** Performance metrics cannot be trusted for decisions; lan e benching can be driven by plans that were never trades; per-symbol aggregates don't account for correlated exposure.

**Recommendation:** Define the result population once (`kind='TRADE_NOW'` + filled + finalized), compute max drawdown, exclude plans from lanes, add SQL aggregation/indexes for track record, and align lane stats with track record.

---

#### P-4 · **High** · The current win-rate/expectancy record is not yet measurable

**Evidence (live DB, read-only)**
- DB at audit time: `signals = 10` (9 `source='desk'`, 1 `source=NULL` PLAN), states: 9 open, 1 tp1; `closed_results` (track_record) = 0 (as reported by the track-record function on the post-cleanup DB); before cleanup the record contained only pre-gate broadcast signals (win rate 23 % / −92R cited by the user) plus demo seed rows since deleted.
- All 7–10 current signals have `engine=gate-ladder` in `why_json`; none has closed yet. `since_gate` cohort closed results = 0.
- Therefore **no statistically meaningful win rate, expectancy or profit factor exists for the current gate design**; any claim would fail a minimum sample test (`reliability.MIN_SAMPLE = 20`, `reliability.py:24`; `BOOTSTRAP`/backtest note requires ≥ 30 trades, `backtest.py:298-302`).

**Impact:** Product messaging and lane benching must not quote a number until enough real gated signals close; the only valid statement now is "insufficient sample".

**Recommendation:** Show sample size and "insufficient sample" until `closed_results >= 30`; freeze thresholds/publish rate for the evaluation period; track cohort (gate era) separately (already implemented) and re-measure only after fixes in S-1/S-2/C-2.

---

#### P-5 · **Medium** · Indicator/backtest details with smaller performance effects

- `backtest.py:106-117` `_ema` seeded from `values[0]`, `_rsi` is a simple average of the last 14 changes (not Wilder), recomputed on the full prefix every bar → slow and not the same RSI the engine uses.
- `backtest.py` risk `stop_dist = atr * 1.5` with ATR = mean of high-low ranges over 20 bars (`statistics.fmean([abs(c['h'] - c['l']) ...])`, line 108) — ignores true-range gaps and is not Wilder ATR.
- `backtest.py` target hit/exit uses close at end if neither hit; trades with same-bar stop and target count stop first — conservative, documented.
- `market_marker_record` (`grading.py:397-416`) counts next-bar close direction only (documented) and `pivot_markers` uses `left=2,right=2` pivots that are only known 2 bars later yet counted from the pivot bar — the marker is not actionable until confirmed; documented as a marker statistic, not a signal.
- `strategy_backtest` uses global `_cache` (module dict, 900 s TTL, `strategy_backtest.py:35-37,127-131`) — grows unbounded with every (strategy, symbol, timeframe) key; no eviction of expired keys.

---

### 3.6 AI Learning (Trade Analysis, Error Detection, Feedback Improvement)

#### A-1 · **High** · The post-trade investigation subsystem is not wired into the live pipeline

**Where:** `backend/app/engines/learning.py` (record_signal:75, record_outcome:107, investigate:140, add_lesson:233, evaluate_strategy_change:343) · `backend/app/api/engines.py:190-290` · live DB

**Evidence**
- Only `api/engines.py` imports/calls `record_signal`, `record_outcome`, `investigate`, `evaluate_strategy_change`, `performance` (grep across `app/` shows no other caller). No code in `plans.py`, `desk_broadcast.py`, `grading.py` or `chart_read.py` records signals/outcomes there.
- Live DB: `engine_signals = 0`, `engine_reviews = 0` — no trade was ever recorded/investigated through this system, although the DB has 10 signals and 227 `agent_reads`.
- `investigate()` produces findings (stop distance ATR verdict, structure alignment, ICT dealing-range position) and candidate lessons, but only when called manually for a signal id that only exists if someone called `record_signal` manually.

**Root cause:** Two unrelated learning systems were built: `engines/learning.py` (structured DB, unused) and `engines/llm/memory.py` (derived text lessons, active). The first was never integrated.

**Impact:** No automatic post-trade analysis or error detection; no feedback from real outcomes into rule/threshold changes; `engine_lessons` only contains aggregate text from memory.

**Recommendation:** Either wire `record_signal`/`record_outcome` into `plans._publish_signal` + `grading.persist_grade` (snapshot at publication, outcome on close, auto-`investigate`), or delete the dead subsystem to avoid false assurance; add an automatic periodic review job.

---

#### A-2 · **High** · Memory lessons ignore every Terminal/card signal and the Chart Analyzer never receives them

**Where:** `backend/app/engines/llm/memory.py:38-50` · `backend/app/services/plans.py:437-475` · `chart_read.py` (no memory usage)

**Evidence**
- `memory._closed_signals` filters `Signal.source.is_not(None), Signal.source != "seed"` (`memory.py:38-45`). Signals created by `plans._publish_signal` have `source = NULL` (the model default is `None`, `models.py:213`; `_publish_signal` never sets `source`, `plans.py:437-475`) → all Terminal/card signals are excluded from lessons, while `desk_broadcast` signals (`source="desk"`, `desk_broadcast.py:162`) are included.
- `chart_read.run` never calls `desk_memory.prompt_block` (no `memory` usage in `chart_read.py`); memory is injected only in `api/markets.py:275,339` and `api/agents.py:120` (L-6).
- `memory.derive` is called only from `grading.sweep_signals` when any state changed (`grading.py:190-196`) and from `api/engines.py:216` — Lesson table has 32 rows in live DB, all derived from broadcast signals.
- `stats()` (`memory.py:54-71`) counts `hits = state in ("tp1","tp2","tp1_sl")` — a `tp1_sl` (hit internal 0.8R target then stopped) is reported as "reached TP1" in the lesson text even though the published target is 1.6R.

**Impact:** Learning is biased to one publisher; the screenshot analyzer never gets lessons; lesson wording overstates target hits.

**Recommendation:** Include all non-demo published signals (`source IS NULL OR source != 'seed'`), restrict to `kind='TRADE_NOW'` for outcome stats; pass memory to `chart_read`; use the same win/loss definition as track_record; rename "TP1" text to the actual level reached.

---

#### A-3 · **High** · Measured family reliability weights never influence the live decision

**Where:** `backend/app/api/strategies.py:390-412` (`_family_reliability`) · `app/engines/strategies/setups.py:344-410` · `app/engines/strategies/orchestrator.py:208,405` · `app/engines/strategies/scan.py` · `desk_broadcast.py`

**Evidence**
- `family_reliability` is an optional parameter of `run_cycle` (`orchestrator.py:208`) and threads into `setups.build(...)` (`405`) where `_reliability_for(table, family_id, regime)` defaults to `0.5` if no table (`setups.py:344-362`) and feeds 16 % of the score (`setups.py:371-407`).
- `_family_reliability(db)` exists only in `api/strategies.py` and is passed in two endpoints (`strategies.py:245,302`); `desk_broadcast` → `scan.scan(...)` → `run_cycle(ctx, min_score=..., budget_seconds=...)` does not pass it (no `family_reliability` in `scan.py`); `plans._strategy_verdict` → `strategy_context` also does not get it; neither do six_agents or analysis.
- `reliability.conditional_weights`/`from_signals` therefore only affect the strategies API UI responses, not live publication scores or lane decisions.

**Impact:** "Learned weights" are not learning anything in production; the score-based `MIN_STRENGTH = 0.72` threshold is computed with a constant 0.5 reliability; the training loop has no closed loop.

**Recommendation:** Compute and pass `family_reliability` in the live scan and in `strategy_context` (with caching), or remove the reliability component from scoring until it is wired; add a test that a family with a poor record gets a lower score in the live scan path.

---

#### A-4 · **Medium** · No feedback loop from outcomes to rules/thresholds; lessons are text only

**Where:** `backend/app/engines/llm/memory.py:88-186` · `backend/app/engines/learning.py:343-362`

**Evidence**
- `memory.derive()` writes `EngineLesson` rows with `statement`, `sample_size`, `validated = sample >= 8` (`memory.py:55,74-108`); nothing reads `EngineLesson` except `lessons()`/`prompt_block()` (`memory.py:190-272`), which only injects text into LLM prompts. No code adjusts `MIN_STRENGTH`, `TIER_QUALITY`, stop multiples, scoring weights or lanes from lesson content (lanes adjust publication only via separate `Signal` aggregates; `evaluate_strategy_change` in `learning.py:343` is API-only and returns a recommendation object).
- `memory.derive` skips per-bucket when there are fewer than 3 rows (`if len(bucket) < 3: continue`, `memory.py:133-175`); with live DB closed results = 0, the 32 existing `engine_lessons` rows predate the cleanup and now reference deleted broadcast outcomes (stale until next derive with rows).

**Impact:** "AI learning" is at most prompt-context summaries; no measured improvement mechanism; stale lessons remain until next derive.

**Recommendation:** Define a feedback contract (metric → threshold/weight change with versioning and approval) or explicitly label the memory as "context summary only"; purge/refresh lessons when their source signals are deleted; add an evaluation harness with out-of-sample validation.

---

#### A-5 · **Medium** · No link between analyzer reasoning (AgentRead) and signal outcomes

**Where:** `backend/app/services/agent_history.py:152-230` · `backend/app/services/chart_read.py:1156-1163` · `backend/app/services/plans.py:437-475`

**Evidence**
- `agent_history.from_outcome(..., card_id=None)` is called only from `chart_read.py` (line 1156-1163), for both screenshot and live analyzer runs; Terminal card creation (`plans.create_card`) does not write an `AgentRead`; `Signal.card_id` references `Card.id` (plans), not `AgentRead.id`.
- `agent_reads = 227` rows exist but none points at a `Signal` or a `Card`; there is no outcome join path from a graded signal back to the reasoning/models that produced its card.

**Impact:** Post-trade analysis cannot attribute wins/losses to agent reasoning, votes or models; "error detection" has no data model to work on.

**Recommendation:** Link `AgentRead` to `Card`/`Signal` (store `card_id` and later `signal_id`), and have `grading.persist_grade` update the linked record/outcome for investigation.

---

#### A-6 · **Low** · Data hygiene issues in the learning tables

- `memory.demo_stats` expects `source='seed'` rows, which were deleted from the live DB (per the user's cleanup) — it will report 0, fine; but `seed._ensure_record` will re-seed a demo history if the `signals` table ever becomes completely empty (`seed.py:76-80` `if db.scalar(select(func.count()).select_from(Signal)): return`), so a future cleanup could silently bring back 60 fabricated trades (they are excluded from stats by `source`, but they appear in the Signals list and `memory.demo_stats`).
- `engine_lessons` rows created before a signal deletion are never removed (`derive` upserts only when rows exist; no delete path for orphaned keys — `memory.derive` returns `[]` if `rows` is empty, leaving old lessons in place, `memory.py:92-95`).
- `measure_signal_quality` / `backtest` do not persist any run metadata (git sha, data source, sample), so findings cannot be reproduced.

---

## 4. What Is Solid (for balance)

- **Indicator library**: Wilder ATR with first-value = mean of TR[1..period], Wilder RSI with explicit flat/gain/loss edge cases, SMA-seeded EMA, NaN warm-up conventions, no input mutation (`app/engines/indicators/*`). Well-documented and correct.
- **SMC detection**: confirmed swings with `confirm_index`, displacement filter (body ≥ multiple×ATR), zone invalidation by close, deterministic de-duplication (`app/engines/analyzers/smc.py`, `_swings.py`). No look-ahead found in the sampled detectors (`confirm_index < index` checks).
- **Router hardening**: per-key 429 parking (key + account group), daily-quota 1 h cooldown, exponential provider cooldown, per-provider concurrency semaphores, latency EWMA ordering, role-miss memory, response pre-amble filter, truncated-reply token-budget doubling (`engines/llm/providers.py`).
- **Deterministic arithmetic checks**: `engine_checks.audit_levels` and `validate_trading_plan` reject ordering/stop-side/R:R violations; `candidates.evaluate` ranks four order types deterministically.
- **Honest reporting in places**: demo/seed exclusion from track record and lanes, `since_gate` cohort split, `insufficient data` / `data_quality` payloads, conservative same-bar stop-first grading in the grader and backtester.
- **Test suite**: 1,119 tests collected and passing (exit 0). New tests cover structural gating, chart-read plan guarantee, one-engine parity, terminal→signals, signal quality and broadcast gating.

---

## 5. Prioritized Remediation Plan

### P0 — Stop the bleeding (correctness of evidence & signal availability)

| ID | Action | Effort | Expected effect |
| --- | --- | --- | --- |
| S-2 / P-2 | Remove synthetic tape from `market.candles` for historical `end_ts`; add real ranged history fetch; guard backtest/calibration/grader against tape | M | Makes backtests, calibration and post-24 h grading real; unblocks meaningful thresholds |
| S-1 | Enforce a single `MIN_SERIES_BARS ≥ 240` contract at feed/market layer; fix `engine._series` (200 → contract); unblock XAUUSD history (fetch deeper from real provider or use explicit HTF bars) | S–M | Gated rung becomes reachable on XAUUSD and on Terminal `create_card` |
| C-2 | Grade market entries as filled at publication quote/first bar open (with slippage), keep touch rule only for LIMIT/RESTING | S | Removes survival bias; track record becomes meaningful |
| P-1 | Fix backtest friction denominator to stop distance; report mean friction | S | Backtest R/expectancy numbers become arithmetically correct |
| C-1 | On recheck promotion: upgrade Signal row to `TRADE_NOW`, reset state/notification, then consume credit; replace hash roll with structural re-validation | S | Stops billing for untracked plans; removes random promotion |

### P1 — Data & decision integrity

| ID | Action | Effort |
| --- | --- | --- |
| M-3 / L-5 | One status source (bar time + provider expectation + session calendar); make `data_quality` a hard precondition in `plans.create_card`, `_publish_signal`, `desk_broadcast`, chart signal builder | M |
| S-3 / S-5 | Single HTF (clock-aligned or next-timeframe bars) and single indicator implementation used by structural / analysis / six_agents / engine_checks; fix `_TF_ALIASES['30m']` | M |
| S-4 / L-9 | One decider per surface: analyzer `card.kind` derived from tier, LLM verdict as commentary; Terminal `ai_read` levels from structural ladder | S–M |
| S-7 | Pass ATR + spread into `risk_agent`; missing inputs → CONDITIONAL | S |
| M-1 | Remove or migrate the unused `smdi` stack; document authoritative data layer | M |
| C-3 / P-3 | Outcome rules: include filled timeouts, timeframe-aware horizon, finalized state, consistent lane/track-record populations | M |
| L-2 | Defensive numeric parsing/clamping of LLM fields; wrap `final_agent` | S |
| L-1 / L-3 | Decide on voting requirement; persist decision provenance (model/provider/votes/prompt hash) in Signal metadata | M |
| A-2 | Memory includes all non-demo published signals; pass memory to `chart_read`; fix lesson wording | S |
| A-1 / A-3 | Wire or delete `engines/learning` pipeline; pass `family_reliability` into live scan/strategy context | M |
| C-6 | Filter `/signals` by owner/global; move grading out of GET handlers | S |
| C-7 | Alert crossing semantics; populate news calendar or remove blackout branch; stop-out cooldown from `Signal` outcomes | S–M |

### P2 — Robustness, cost, hygiene

| ID | Action |
| --- | --- |
| C-4 | Correlation/exposure grouping across timeframes |
| C-5 | Persist analyzer plans or explicitly label "analysis only"; refund quota on failed reads; analyzer job ownership/durability |
| C-8 | Background card expiry |
| M-5 | Cheaper provider payloads (range per timeframe), bar-close refresh, cached biquote reads, move scan off the API process |
| M-6 | Real market calendar/session logic; remove dead config |
| A-4 / A-5 | Feedback contract with validation; link `AgentRead` ↔ `Card`/`Signal`; purge orphaned lessons |
| P-5 | Fix backtest implementation details (ADX claim, EMA/RSI reuse, cool-down, bounded cache) |
| L-4/L-8 | Vision hardening (retry control, strict JSON extraction, cross-check veto rule); remove stale role mapping; clean dead expressions |
| P-4 | Product gating on sample size: show "insufficient sample (n/30)" until enough closed gated trades |

---

## 6. Verification Log & Audit Constraints

**Commands / probes executed (all read-only with respect to code and DB)**

- `python -m pytest -o addopts='' --collect-only -q` → **1,119 tests collected**.
- `python -m pytest -q` → exit code 0 (all passed).
- `GET /api/v1/markets/diagnostics` → per-symbol closed bar counts and statuses (table in §2).
- Python probe: `structural.htf_trend` / `structural.evaluate_any` on live `market.candles(symbol, tf, 260)` → XAUUSD 15m/1h/4h `htf=0`, non-gated tiers; BTCUSDT/EURUSD gated available.
- Python probe: `engine.analyze(...)` on BTCUSDT/EURUSD/XAUUSD 15m/1h → all `PLAN`/`RESTING`.
- Python probe: `market.candles('BTCUSDT','15m',5,end_ts=now-6h)` vs live → 2.24 % difference (tape vs feed).
- SQLite read-only (`file:data/desk.db?mode=ro`) table counts and signal classification.
- `app.engines.llm.providers.router_from_env().describe()` → 6 providers / 10 keys / vision flags (no key material read).
- Log inspection: `ops/logs/api-20261216.log` — two `sqlite3.OperationalError: database is locked` tracebacks during a short period of an external maintenance write; after that no write errors; pool pragma `busy_timeout=30000` is configured (`app/core/db.py:25-31`). This is consistent with a single-writer SQLite plus concurrent external write, not a reproducible app-only deadlock.

**Constraints & what was not executed**

- No file in `backend/app`, `homepage/`, scripts or tests was edited; no DB row was modified; no API endpoint that mutates state was called. (The API process restart and the earlier cleanup of legacy rows happened in the session *before* this audit request; they are not part of this audit's actions.)
- No live LLM request was sent during the audit (to avoid consuming quotas/altering provider cooldown state); LLM findings are source-level and configuration-level.
- No live Telegram delivery was triggered.
- The running API process was started with the code as audited (restart at the beginning of the session); the DB snapshot was read read-only while the background broadcaster/sweeps were running, so row counts in §2 are a point-in-time snapshot (10 signals; growing as the broadcaster runs).
- Frontend/UI code was excluded per instruction, so any behavioural statement about presentation is avoided.

---

## 7. Appendix — Evidence Map

| Area | Primary files |
| --- | --- |
| Signal Engine | `services/structural.py`, `services/engine.py`, `services/analysis.py`, `services/engine_checks.py`, `services/candidates.py`, `engines/analyzers/{ict,smc,technical,...}.py`, `engines/indicators/*` |
| LLM Intelligence | `services/six_agents.py`, `services/desk_llm.py`, `services/desk_ai.py`, `services/agent.py`, `engines/llm/{providers,router,vision,vision_cross,memory,agents,skills,validation,json_repair,tools}.py` |
| Market Data | `services/feed.py`, `services/market.py`, `services/biquote.py`, `services/snapshot.py`, `app/smdi/*`, `api/markets.py` |
| Signal Lifecycle | `services/plans.py`, `services/desk_broadcast.py`, `services/broadcast.py`, `services/alerts.py`, `services/grading.py`, `services/usage.py`, `api/trading.py`, `api/desk.py` |
| Performance | `services/grading.py`, `services/lanes.py`, `services/backtest.py`, `services/strategy_backtest.py`, `scripts/measure_signal_quality.py`, `engines/strategies/reliability.py` |
| AI Learning | `engines/llm/memory.py`, `engines/learning.py`, `engines/learning_models.py`, `services/agent_history.py`, `api/engines.py`, `api/strategies.py` |
| Cross-cutting | `app/core/config.py`, `app/core/db.py`, `app/models.py`, `app/main.py`, `docs/HOW-SABAY-WORKS.md` |

*End of audit.*

