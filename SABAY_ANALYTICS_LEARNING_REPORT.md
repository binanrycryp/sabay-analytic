# SABAY ANALYTICS — LEARNING & PERFORMANCE REPORT

This report covers (a) how learning/memory now connects to real outcomes and (b) what the real-data performance runs actually showed. It separates facts from claims and states sample sizes explicitly.

---

## 1. Learning pipeline (what is wired now)

### 1.1 Outcome → investigation
- `grading.persist_grade` finalizes a desk `Signal` (`tp2`, `tp1`, `tp1_sl`, `sl`, `timed_out`) and then calls `learning.record_from_desk_signal(db, signal)`.
- `learning.record_from_desk_signal` (new in `backend/app/engines/learning.py`):
  - idempotent: reuses an existing `EngineSignal` matched by `symbol + timeframe + side + published_at`;
  - builds the `EngineSignal` via `record_signal`, writes the outcome via `record_outcome`, then runs `investigate()` (EngineReview) using only the stored publication context in `why_json` (engine/tier/tp2/family/promoted flags) — no hindsight data;
  - returns `engine_signal_id`, `outcome`, `r_multiple`, `verdict`, `findings`, `candidate_lessons`; returns `None` on any error so grading is never broken.
- Before this pass `engine_signals` / `engine_reviews` had 0 rows and the investigation function was never called from the live lifecycle.

### 1.2 Memory corrections (`engines/llm/memory.py`)
- `_closed_signals` now includes `source IS NULL` rows (Terminal/card signals never set `source`) and excludes only `source = 'seed'` demo rows — via `or_(Signal.source.is_(None), Signal.source != "seed")`. Previously `source IS NOT NULL` hid every card/terminal signal from memory.
- Win/loss definition: **win = realised `r_multiple > 0`**; `hit_rate` remains TP1-or-better (`tp1`, `tp2`, `tp1_sl`) and is worded accordingly. Lesson text is now: “X of Y closed reads were winners (win rate, r>0), Z reached TP1 or better, mean ±R”.
- Stale lessons: `derive()` tracks fresh keys and deletes derived `EngineLesson` rows whose key is no longer produced; `_upsert` refreshes `created_at`; `lessons()` ignores rows older than 120 days (`LESSON_MAX_AGE_MS`).
- Chart Analyzer now receives memory: `chart_read.desk_memory(db, symbol, timeframe)` → `memory.prompt_block` is passed into both `six_agents.analyze_six` calls (image and live paths).

### 1.3 Reliability into live publication
- `desk_broadcast.publish_from_scan` computes measured family reliability from closed non-demo outcomes (via `engines/strategies/reliability.py`, `from_signals`, `compute`, `ranking_weight`) and skips publication when the family's sample is sufficient (`>= 20`) and its weight is below 0.30. Signals keep their existing gate-ladder structure.
- `api/strategies.py` continues to pass `_family_reliability(db, user)` into `run_cycle`; the same reliability semantics now also apply to the live broadcaster.
- Demo rows are ignored by `reliability.from_signals` (tested).

### 1.4 Improvement proposals
- `learning.evaluate_strategy_change` remains a research guardrail: returns `applied: false`, requires `sample_size >= 30` and out-of-sample validation, and never modifies production rules automatically.
- No threshold/rule auto-change was added.

### 1.5 Provenance and consensus
- `llm_consensus.vote` + `safe_confidence` record per-provider votes and require `SPT_LLM_VOTE_MIN_SAMPLES >= 2` agreeing providers before a decision is accepted; otherwise the mode is recorded as `single` and the response says no ensemble ran.
- Provenance is stored in `FinalReport.validation["provenance"]` (and in `desk_llm.best_setup`'s result for the LLM path), including models, votes and winner count.

---

## 2. Track-record definitions (current DB state, read-only note)

- The live `backend/data/desk.db` had its legacy/demo rows removed earlier in this mission (backups in `backups/`); after cleanup and the earlier fixes the DB held only gate-era rows, with 0 closed live/plan/since-gate trades at audit time.
- Because no closed live trade exists yet (as of the earlier read-only queries), the desk's own live win rate/expectancy is **not yet measurable**; `grading.track_record` reports `live`, `plans`, `demo`, `since_gate` separately and product gating should show “insufficient sample (n/30)” until enough closed gated trades exist.
- I did not write to or re-query the DB during this implementation pass beyond the test suite (which uses its own temporary SQLite file), so no new live numbers are claimed here.

---

## 3. Real-data performance runs (actual results)

Environment: `SPT_ENV=dev`, live provider history (read-only, no DB writes). Rules from `backtest.py` (v2.0.0, shared indicators, friction normalised by risk). Spread/slippage: defaults (1 pip + 0.5 pip per fill), commission 0.

| Symbol | Tf | Rule | Trades | Wins | Losses | Win rate | Total R | Profit factor | Expectancy (R) | Max DD (R) | Friction/trade (R) | Bars avail. | Sample ≥30? |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BTCUSDT | 1h | ema_pullback | 21 | 10 | 11 | 47.6 % | +4.95 | 1.45 | +0.24 | 4.00 | 0.0024 | 499 | no |
| BTCUSDT | 1h | box_breakout | 7 | 2 | 5 | 28.6 % | −1.82 | 0.64 | −0.26 | 4.01 | 0.0025 | 499 | no |
| BTCUSDT | 1h | macd_continue | 16 | 8 | 8 | 50.0 % | +3.74 | 1.47 | +0.23 | 5.01 | 0.0025 | 499 | no |
| EURUSD | 1h | ema_pullback | 31 | 9 | 22 | 29.0 % | −11.72 | 0.53 | −0.38 | 15.33 | 0.1329 | 620 | **yes** |
| EURUSD | 1h | box_breakout | 12 | 6 | 6 | 50.0 % | +1.99 | 1.29 | +0.17 | 5.33 | 0.1346 | 620 | no |
| EURUSD | 1h | macd_continue | 23 | 13 | 10 | 56.5 % | +8.48 | 1.80 | +0.37 | 3.04 | 0.1343 | 620 | no |
| BTCUSDT | 4h | ema_pullback | 22 | 15 | 7 | 68.2 % | +16.28 | 3.32 | +0.74 | 2.00 | 0.0012 | 499 | no |
| BTCUSDT | 4h | box_breakout | 6 | 5 | 1 | 83.3 % | +6.99 | 7.99 | +1.17 | 1.00 | 0.0013 | 499 | no |
| BTCUSDT | 4h | macd_continue | 17 | 12 | 5 | 70.6 % | +13.28 | 3.65 | +0.78 | 2.00 | 0.0012 | 499 | no |
| XAUUSD | 15m | ema_pullback | 0 | — | — | — | 0.00 | — | — | — | — | 193 (`window_limited=true`) | no (insufficient history for 400-bar request) |

**Interpretation (strict):**
- Only one cell (EURUSD 1h `ema_pullback`, n=31) reaches the ≥ 30 closed-trade threshold, and it is negative (−11.72 R, PF 0.53, win rate 29%).
- All other cells are under 30 trades and cannot support conclusions; the positive BTCUSDT 4h numbers are small-sample and not evidence of an edge.
- Friction per trade is ~4× higher on EURUSD (0.13R) than BTCUSDT (0.002R) because the default 1-pip spread + 0.5-pip slippage is a large fraction of a tight FX ATR stop; this is now correctly normalised by risk rather than by the trade result (the old bug made winners subsidise costs).
- XAUUSD 15m could not be backtested over 400 bars because the provider only returns 193 bars; the desk reports `window_limited: true` and 0 trades rather than fabricating the missing history.

### 3.1 Strategy replay runs (`strategy_backtest.run`)
Command sample: BTCUSDT 1h, 400 bars, 60 samples, first three catalog strategies (`levels.confluence`, `levels.psychological`, `levels.role_reversal`).
- Data source actually returned: `provider: binance`, `provider_symbol: BTCUSDT`, `complete: true`, `quality: {invalid: 0, duplicates: 0, gaps: 0, sorted: true, closed_only: true}`, `source: provider_history`.
- Filled setups: 0 for those three sampled level strategies at 60 samples → win rate/expectancy `null`, total R 0.0.
- This confirms replays now run on real provider history (previously the deterministic tape); a larger sample or different strategy families is needed for any performance claim.

---

## 4. Breakdowns required by the brief — status

| Metric / breakdown | Status |
| --- | --- |
| Win rate, expectancy, total R, profit factor, max DD, avg win/loss R, R:R, breakeven win rate | Implemented in grading/backtest/reliability; computed in the runs above where trades exist |
| By symbol / timeframe / family / regime | Implemented (`reliability.group_by`, lane/track-record cohorts); family/regime breakdown is empty until closed live signals accumulate in the DB |
| Real OHLCV / realistic costs / no look-ahead | Done (provider history, costs in R, closed-only + forward-bar grading) |
| Chronological splits / walk-forward | Implemented in `backtest.run(walk_forward=True)` and `strategy_backtest` (chronological halves); not populated with ≥30-trade samples in this pass |
| Separate demo / sim / live | Done (`source='seed'` excluded; track-record cohorts `demo`, `plans`, `live`, `since_gate`) |
| Engine + config versioning | `BACKTEST_VERSION 2.0.0`, `pipeline/1.0.0`, `market-intel/1.0.0`, strategy `VERSION 1.0.0`, provenance blocks |
| ≥ 30 closed trades before conclusions | Enforced in product logic (`sample_sufficient`, `MIN_SAMPLE=20` in reliability, 30 in improvement proposals); live DB currently has 0 closed live trades |

---

## 5. Remaining learning limitations

1. **No closed live trades yet** → the desk's own post-gate record is still empty; live reliability weights are neutral until outcomes accumulate.
2. **Investigation findings are bounded** by what is stored in `Signal.why_json` at publication (engine/tier/tp2/family/promoted flags). Richer snapshot context (structure/ICT summary at publication) would let `investigate()` evaluate counter-trend / discount-premium findings for desk signals; the engine currently stores minimum metadata for signals published from cards.
3. **LLM multi-provider voting is implemented but not exercised live** (no paid provider calls made). Default config is single-model with honest provenance.
4. **`family_reliability` filter in the live broadcaster** uses the gate/playbook family label; until signals carry richer family attribution, many gate-ladder signals resolve to no measured family and stay unaffected.
5. **Stale-lesson pruning** only removes derived (`dedupe_key` not null) lessons; manually added lessons rely on the 120-day age cutoff.

---

## 6. Addendum: XAUUSD now measurable after archive + live-fill

After adding the persistent archive and filling short live windows from real history, the same real-provider `backtest.run` tests on XAUUSD (SPT_ENV=dev, default costs) produced:

| Symbol | Tf | Rule | Trades | Wins | Win rate | Total R | Profit factor | Bars avail. | Sample ≥30? |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| XAUUSD | 15m | ema_pullback | 30 | 14 | 46.7 % | +5.95 | 1.37 | 606 | **yes** |
| XAUUSD | 15m | box_breakout | 11 | 6 | 54.5 % | +3.24 | 1.64 | 606 | no |
| XAUUSD | 1h | ema_pullback | 23 | 5 | 21.7 % | −10.15 | 0.44 | 546 | no |
| XAUUSD | 1h | box_breakout | 6 | 1 | 16.7 % | −3.43 | 0.32 | 546 | no |

Interpretation stays strict: only XAUUSD 15m `ema_pullback` clears n=30 and shows a positive tilt (+0.20R expectancy, 1.37 PF); the 1h samples are small and negative; the earlier EURUSD 1h `ema_pullback` n=31 remains negative (−11.72R). This is rule-backtest evidence, not live edge — live closed gated trades are still 0 in the desk record.

---

## 7. Addendum: engine strength replay (before/after on identical real bars)

Harness: `backend/scripts/gate_replay.py` — 5 symbols (BTCUSDT, ETHUSDT, EURUSD,
XAUUSD, GBPUSD) × 15m/1h/4h real provider history saved to one JSON file; every 2nd
bar after the warm-up (120 bars) and only closed base + closed higher-timeframe bars
at each cut; `grading.grade_signal` on forward bars with costs; chronological split.

| Cohort | n | Win rate | Expectancy | Total R | PF | Max DD |
| --- | --- | --- | --- | --- | --- | --- |
| Gated before filter | 183 | 61.7 % | +0.41 R | +75.18 | 2.62 | 10.41 R |
| Gated after filter (published) | 91 | **64.8 %** | **+0.58 R** | +52.41 | **3.46** | **5.29 R** |
| Published — first half | 45 | 60.0 % | +0.54 R | +24.52 | 3.48 | — |
| Published — second half | 46 | 69.6 % | +0.61 R | +27.89 | 3.44 | — |
| Published breakouts | 27 | 63.0 % | +0.75 R | +20.25 | 4.88 | 1.42 R |
| Published rejections | 64 | 65.6 % | +0.50 R | +32.16 | 3.00 | 2.93 R |

By timeframe after filter: 15m n=27 +0.57 R (66.7 % win), 1h n=24 +0.75 R (75.0 %),
4h n=40 +0.48 R (57.5 %). By symbol: BTCUSDT +0.66 R (n=36), ETHUSDT +0.62 R (n=22),
EURUSD +0.57 R (n=9), GBPUSD +0.52 R (n=14), XAUUSD +0.26 R (n=10).

The filter removes setups where entry is > 2.2×ATR from the 20 EMA or RSI(14) is
beyond 75/25 against the continuation. It is a timing filter: rejected setups remain
priced plans on the analyzer, labelled with warnings, never published as trades.
The confluence score/grade added to cards is descriptive and was **not** monotonic
with expectancy in this sample, so it is not used as a gate.


---

## 8. Addendum (scale-out exit measurement)

The measured exit-policy sweep on the 91 filled gated real-replay trades is
recorded in `SABAY_ANALYTICS_IMPLEMENTATION_REPORT.md` §10.1. Chosen policy:
bank half at TP1 2.0R, move stop to entry, runner TP2 3.5R. Real replay with
costs: +0.69R expectancy, PF 3.60, max DD 3.19R, chronological halves +0.68R /
+0.71R. Feature filters (ADX, HTF gap, ATR ratio, RSI band, structure, stop
distance, hour) were tested and rejected because none improved both halves
consistently; they stay descriptive, not gating.

## 9. Real closed-trade learning verification

Running `memory.derive` and `learning.record_from_desk_signal` on the real desk database exposed three wiring bugs (swallowed by defensive `try/except`): wrong `SignalProposal` import, lowercase/unsupported outcome names, and an unsupported `r_multiple` keyword; required proposal fields were also missing. After fixing them:

- **27 closed non-seed desk signals** now map into `EngineSignal`: `TP2=12, TP1=5, EXPIRED=2, SL=8`.
- Learning performance: **66.67% win rate, +0.566R expectancy, PF 2.79, total +15.28R, max DD -3.14R**.
- Memory lessons are freshly derived; stale lessons are now pruned when a symbol/pair/mistake bucket falls below its minimum sample instead of lingering from older data.
- Replay remains the tuning reference: **91 trades, 62.6% win, +0.69R, PF 3.60, DD 3.19R**.
