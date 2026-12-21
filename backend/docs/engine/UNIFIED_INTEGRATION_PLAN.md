# Unified 38-Component Integration — Phase 1 Audit & Plan

Status: audit complete. Written from **verified source code**, not from prior docs.
Audit basis: 648 passed / 1 pre-existing failure (see §6), 22 engines exercised live,
99 catalogued strategies enumerated, 0 git history (no VCS — see §7).

---

## 1. What actually exists (verified)

### 1.1 Market data — one source of truth (GOOD, reuse as-is)

| File | Lines | Role |
|---|---|---|
| `app/services/feed.py` | 1048 | The only provider router. `chart_bars()` returns `{candles, forming, ...}`; `candles()` returns **closed bars only**. TTL caches, per-provider backoff. |
| `app/services/biquote.py` | 1010 | Live XAUUSD tick + SignalR. |
| `app/smdi/` | — | Streaming adapters, WS gateway (`SPT_SMDI_AUTOSTART=1`). |

**Verified closed-candle guarantee:** `chart_bars()` separates `candles` (closed) from
`forming`. Every engine path uses `candles`. This is the `MarketSnapshot` source — no
new data provider will be introduced.

### 1.2 Engine layer — 22 engines, real and registered

`app/engines/`: `base.py`, `registry.py`, `bootstrap.py` (22 classes), `config.py`
(70+ centrally declared params), `schemas.py`, `data.py`, `risk.py`, `analyzers/` (16 files).
Live check: `ENGINE_REGISTRY.catalog()` → **22**, 17 categories. These are **analytical
evidence producers** and are preserved unchanged.

### 1.3 Strategy intelligence layer — EXISTS, 99 strategies, **NOT WIRED**

| File | Lines | State |
|---|---|---|
| `app/engines/strategies/catalog.py` | 1584 | 99 `StrategyDef` in 12 categories. Status: 55 IMPLEMENTED, 15 PARTIALLY_IMPLEMENTED, 18 RESEARCH_ONLY, 6 UNAVAILABLE_DATA, 5 NOT_IMPLEMENTED. |
| `app/engines/strategies/detection.py` | 687 | 22 engine extractors, `scan()`, `evaluate()`, `default_runner()` → `engine_service.run_strategy_output`. |
| `app/engines/strategies/concepts.py` | 377 | Canonical concepts + `dedupe_findings()` (independent / related / duplicate). |

**Critical finding:** `grep` for `app.engines.strategies` outside the package returns **zero hits**.
This layer is a **dead island** — no API, no orchestrator, no LLM path imports it.

**Critical finding 2:** `app/engines/strategies/__init__.py` documents 5 modules that do not
exist: `regime`, `retrieval`, `discovery`, `confluence`, `reliability`.

**Critical finding 3 (the duplication the brief warns about):** strategy knowledge is
defined **twice**:
- `app/services/six_agents.py::STRATEGY_SPECS` — **22** entries keyed by *engine id*. Wired into the panel.
- `app/engines/strategies/catalog.py::_RAW` — **99** `StrategyDef`. Not wired.

And engine-evidence extraction is computed in **three** places:
`six_agents._confirmation/_invalidated/_direction_from`, `detection.EXTRACTORS`,
`desk_llm.engine_evidence`. This is the competing-signal-authority problem.

### 1.4 Decision layer — wired today (preserve contracts)

| File | Lines | Role |
|---|---|---|
| `app/engines/llm/agents.py` | 871 | `Orchestrator` — **11 agents verified**: 9 specialists (`chart, technical, ict, structure, macro, news, fundamental, sentiment, risk`) + `critic` + `decision_maker`. |
| `app/engines/llm/providers.py` | 808 | Provider failover (Cloudflare → xKiro → NVIDIA → Blaze → Groq). |
| `app/engines/llm/validation.py` | 288 | `PublishGate` — LLM cannot bypass schema/evidence/R:R. |
| `app/services/six_agents.py` | 1699 | Desk panel + `validate_final_decision`. |
| `app/services/desk_llm.py` | 1288 | Desk read (`engine_evidence`, `desk_levels`). |
| `app/services/engine.py` | 743 | **Trade Card Engine**: `analyze()`, `resolve_strategy()`, `run_strategy()`, `stop_band()`. |
| `app/services/plans.py` | 429 | Lifecycle: `create_card`, `_publish_signal`, `recheck`, `expire_due`. News blackout gates. |
| `app/services/grading.py` | 258 | Outcome replay, one bar touching both SL/TP = stop. |
| `app/engines/risk.py` | 327 | `RiskEngine` + `validate_trading_plan()` — **the authoritative validator**. |

### 1.5 Persistence

`app/models.py`: `Card` (unique `uq_card_candle` on user+symbol+timeframe+candle+source),
`CardEvent`, `Trade`, `Signal` (graded plans only), `AgentRead` (holds `NO_SETUP`).

---

## 2. Target architecture (one pipeline, no parallel authority)

```
                    feed.chart_bars()  ← single market source (closed bars only)
                              │
                    MarketSnapshot  (immutable, hashable, one per cycle)
                              │
        ┌─────────────────────┴─────────────────────┐
        │      UNIFIED ORCHESTRATOR (one only)      │
        │  execution_id · timeouts · error isolation│
        └─────────────────────┬─────────────────────┘
                              │
        22 ENGINES (evidence producers, unchanged)
                              │  Evidence contract (app/engines/strategies/evidence.py)
        16 STRATEGY FAMILIES (consume evidence, evaluate setups)
                              │  catalog.py = canonical identity (99 → 16 families)
                    confluence  → dedupe concepts, resolve conflicts
                              │
                    qualified candidates (ranked, deterministic)
                              │
              11-AGENT LLM PANEL (existing, unchanged providers)
                              │  may veto; may NOT fabricate or overwrite prices
                    Trade Card Engine (existing)  →  risk.validate_trading_plan (existing)
                              │
                        ONE active signal
```

**Invariants enforced by this plan**
1. One market snapshot per cycle; every component reads it.
2. One evidence schema for engines and strategies.
3. One orchestrator; strategies cannot publish without it.
4. One registry (`catalog.py`); `six_agents.STRATEGY_SPECS` will be **derived** from it, not duplicated.
5. One risk authority (`risk.validate_trading_plan`); setup models propose, never validate.
6. One card engine (`engine.analyze`); no second generator.
7. Exactly two TPs; LLM may veto, not rewrite protected levels.

---

## 3. Family mapping — 16 families over the existing 12 catalog categories

The brief's 16 families do not match the catalog's 12 categories. Rather than
re-taxonomise 99 definitions (risking regressions), a **family layer** maps catalog
strategies into the 16 required families. Families with no catalog coverage become
explicit `GAP` entries, never silently dropped.

| # | Family | Catalog source | Coverage after this work |
|---|---|---|---|
| 1 | Trend Following | `trend_following`, `indicator` | full |
| 2 | Trend Reversal | `reversal` | full |
| 3 | Breakout | `breakout` | full |
| 4 | ICT | `ict` | full |
| 5 | SMC | `smc` | full |
| 6 | Price Action | `price_action` | full |
| 7 | SNR | `support_resistance` | full |
| 8 | Liquidity-Based | `ict` (sweep/liquidity subset) | **new subset** |
| 9 | Range / Mean Reversion | `reversal` + `indicator` (range subset) | **new subset** |
| 10 | Momentum | `indicator` (momentum subset) | full |
| 11 | Volatility | `indicator` (volatility subset) | full |
| 12 | Volume & Order Flow | `volume_orderflow` | full |
| 13 | Session-Based | — | **GAP → new setups** |
| 14 | Harmonic & Chart Patterns | `fibonacci`, `price_action` (harmonic) | full |
| 15 | Quantitative / Statistical | `quantitative` | full |
| 16 | Advanced SNR Setups | `support_resistance` (confluence subset) | **new subset** |

---

## 4. Phases

| Phase | Deliverable | Done when |
|---|---|---|
| 1 | This document | audit verified against code |
| 2 | `evidence.py`, `families.py`, `regime.py`, `retrieval.py`, `confluence.py`, `reliability.py`, `discovery.py` | 16 families registered, contracts import |
| 3 | `orchestrator.py` | one pipeline, execution_id, timeouts, error isolation |
| 4 | `setups.py` | 16 families emit entry/SL/TP1/TP2/expiry/rejections |
| 5 | API + LLM handoff | candidates reach the 11-agent panel; risk authority unchanged |
| 6 | `reliability.py` + backtest hooks | recorded outcomes by strategy/family/regime |
| 7 | `tests/strategies/` | new tests pass, 648 baseline preserved |

---

## 5. Reuse decisions (what will NOT be rebuilt)

- Market data: `feed.py` (no new provider).
- Analytical engines: all 22, untouched.
- Risk: `risk.validate_trading_plan` + `RiskEngine` (setup models only *propose*).
- Cards: `engine.analyze()` (no second generator).
- Panel: `llm/agents.py::Orchestrator`, 11 agents (no new agent framework).
- Concepts/dedupe: `concepts.py` (extended, not replaced).
- Lifecycle: `plans.py` (one-active-signal, recheck quota, news blackout).

---

## 6. Pre-existing failure (NOT introduced by this work)

`tests/test_market_data_feed.py::test_chart_bars_separates_forming_from_closed`
fails **only in the full suite**, passes alone. Cause: module-level `feed._candles`
cache is populated by an earlier test, so the test's `monkeypatch` of
`feed._binance_rows` is bypassed. This is **test isolation pollution**, not a
closed-candle logic bug. Fix: an autouse cache-clearing fixture in that test module.
This matters because "closed-candle-only" is an acceptance criterion.

---

## 7. Risk note — no version control

`git status` → not a repository. There is **no rollback path**. A timestamped backup
of the touched tree is taken before the first edit (`backups/pre-unified-*.tar`).

---

## 8. As-built results (verified, not claimed)

Test suite: **733 passed**, in ~70 s (one infra flake described below). Baseline was
648 passed + 1 failed: 77 tests added, 2 real bugs fixed in our own maths, whole backend
now passes `ruff check app tests` without ignores beyond a documented data-table entry.
Run: `.venv/Scripts/python.exe -m pytest -q`

| Phase | State | Evidence |
|---|---|---|
| 1 Audit | **done** | this document, verified against source |
| 2 Contracts + registry | **done** | `evidence.py` (MarketSnapshot + Evidence), `families.py` → 16 families, 99/99 catalog strategies mapped, 0 orphans/ghosts |
| 3 Orchestrator | **done** | `orchestrator.py`, one pipeline, execution_id, timings, error isolation, stage trace |
| 4 16 family setups | **done** | `setups.py`, one `SetupSpec` per family, exactly 2 TPs, stop clamped by existing `engine.stop_band`, validated by `risk.validate_trading_plan` |
| 5 Panel + card handoff | **done** | `integration.py` bridge; `analyze_six(strategy_context=...)`; panel consumes the cycle **by default** from cached bars only, one cycle per closed bar |
| 6 Performance | **done** | `reliability.py` + `from_signals()` loader; `/strategies/reliability` reads the live `signals` table (56 graded rows, 64.29% win, PF 1.978) |
| 7 Tests | **done** | `tests/strategies/test_unified.py` (65 tests) |

### Measured behaviour on real feed

`POST /api/v1/strategies/cycle` on XAUUSD 15m, Saturday (market closed):
193 real closed bars, feed `OFFLINE` → `decision: BLOCKED`, `candidates: 0`,
`publishable: false`, reasons `["market data is OFFLINE", ...]`, cycle in 204 ms.
That is the required safety behaviour: an offline feed cannot produce a signal.

### Closed since the first as-built pass

1. **Panel is default-on.** `include_strategy_cycle` defaults to `true`, but the
   context is built **only from already-cached closed bars** (`_cached_snapshot_context`).
   A cold cache returns `None` and the panel behaves exactly as before, so no
   provider call and no added latency is introduced by the integration itself.
2. **Cycle cached per closed bar** (`_CYCLE_CACHE`), so repeated panel presses inside
   one bar do not re-run 60+ detectors. This also restored suite time to baseline.
3. **Per-detector timeout is enforced** (`discovery._guarded_runner`, 5 s per engine,
   20 s sweep). Proven: 20 detectors that each sleep 0.4 s (8 s natural) are cut off
   and the cycle finishes in 1.2 s, recording `detectors_failed: 20` instead of hanging.
4. **`reliability.py` is connected** to graded `Signal` rows via `from_signals()`;
   `GET /strategies/reliability?scope=all|mine` serves real numbers.
5. **Canonical setup identity is implemented** (`setups.dedupe_proposals`): same side
   with entries within 25% of the tighter stop is one trade; the best-scoring family
   survives and keeps the absorbed family's confirmations as corroboration.

### Known limitations (honest, current)

1. **A timed-out detector keeps running.** Python cannot kill a thread, so the
   abandoned engine finishes in the background and its result is discarded. Bounded
   by a shared 8-worker pool; correct but not free.
2. **`regime` is unknown for historical signals.** `Signal` has no regime column and
   we do not invent one, so per-regime performance stays empty until new records
   carry it.
3. **Position sizing is not part of a proposal.** Setup models price levels only;
   sizing still requires the contract specs the risk path already demands.
4. **Pre-existing lint debt in `catalog.py`** (E501 line length only, 17 lines) is
   untouched. `detection.py` was cleaned while being edited. Every new file and
   every changed file passes `ruff check`.

### Bugs found in our own code during this build (fixed)

* `reliability._WINS` used `{"tp2","tp1"}`, but the desk's graded states are
  `{"tp2","tp1_sl","sl"}` — a partial win (`tp1_sl`, +0.5R) was being booked as a
  **loss**. Now win/loss is decided by the graded R's sign, with tests.
* `regime.classify` returned `INSUFFICIENT_DATA` for a flat series, which blocked
  every family on a legitimately range-bound tape. A flat series with no directional
  movement is now read as `RANGE` (ADX is undefined there, and that is a range, not
  missing data).

### Test-stability fixes (pre-existing flakes, not product bugs)

The suite had order/timing-dependent failures that appeared and disappeared with
load. All three are now deterministic:

* `tests/test_market_data_feed.py` — per-key locks held by a still-running refresh
  thread made `_flight()` return `None`, so the provider was skipped. The fixture now
  replaces the lock table and disables background refresh.
* `tests/test_desk_llm.py` — the panel cache is keyed by the closed bar, so a feed
  refresh between two calls was "a new read by design". The read is memoised per test.
* `tests/smdi/test_gateway.py` — the websocket cleanup wait was 5 s, too short on a
  loaded machine; it is now 20 s (still bounded).

### Schema change: `signals.regime` (Phase 6, added after the first pass)

Why: per-strategy performance can be measured, but per-**regime** performance is the
question a trader actually asks ("does trend following work in this tape?"), and it
was unanswerable because a signal never recorded the market state it was published in.

**Migration** — follows the project's existing additive pattern in
`app/core/db.py::_ADDED_COLUMNS` (no Alembic, no new infrastructure):

```python
("signals", "regime", "VARCHAR(24)"),
```

`init_db()` runs `PRAGMA table_info` and only issues `ALTER TABLE ... ADD COLUMN`
when the column is absent, so it is idempotent and safe on an existing database. Verified
by calling `init_db()` twice in the test suite.

**Population** — `plans._publish_signal` records the regime at publication via
`plans._regime_for`, which uses `feed.cached_candles()` (cache-only, never a provider
call). A cold cache stores `NULL`. Publication can never fail or slow down because of
this.

**No backfill, deliberately.** The 56 signals that predate the column keep `NULL` and
report under `by_regime.unknown`. Back-filling them would mean computing a regime from
hindsight bars (or from the deterministic local tape) and presenting it as the state at
publication — which is exactly the fabrication the desk's rules forbid.

**Rollback** — the column is nullable and additive, so rollback is non-destructive:
stop writing it (revert `_publish_signal`) and remove the tuple entry. The column may
stay in place; nothing reads it unless present. Dropping it is optional
(`ALTER TABLE signals DROP COLUMN regime` on SQLite ≥ 3.35, available here).

Verified live after restart: `by_family = {breakout: 29, trend_following: 27}`,
`by_regime = {unknown: 56}` (correct, all rows predate the column), and a new
publication stores `TRENDING_UP` (end-to-end test).

### Publish path (Phase 5 completion)

`POST /api/v1/strategies/publish` is now the only route from the strategy layer to a
signal, and it publishes nothing itself:

```
run_cycle -> publication_gate -> card_request -> plans.create_card   (existing authority)
```

It refuses with `not_publishable` (and the exact reasons) when the cycle is blocked,
stale or has no validated candidate, and `create_card` is **never called** in that case
(asserted by test). When it does publish, the card runs the *same detector* the strategy
layer used, so the card and the strategy cannot disagree about the same bars. Quotas,
the news blackout, one-card-per-candle and the signal lifecycle all remain inside
`plans.create_card`.

### Position sizing (Phase 4 completion)

`setups.size_proposal` sizes a proposal with the existing `risk.position_size` whenever
the caller supplies `account` + `contract` (`POST /strategies/cycle` accepts both). With
no specs the proposal carries `sizing: null` — a lot size invented from a default
balance would be a fabricated number. A size below the minimum lot is returned as
`status: "unavailable"` with its reason, never rounded up into a pretend trade.

### Remaining known flake (pre-existing, outside the strategy layer)

`tests/smdi/test_gateway.py` — the websocket tests pass **3/3 when `tests/smdi` runs
alone**, and can fail inside a full-suite run. The traceback is not an assertion about
the gateway: it is a `TimeoutError` raised while `TestClient.__exit__` shuts down the
anyio **portal future** (library teardown), i.e. the test harness, not the streaming
endpoint.

What was already done to reduce it: the cleanup wait was raised to 30 s with a second
"pump" connection, and the tick test re-publishes its tick so a dropped bus wake-up is
not mistaken for a product bug. What remains is inside Starlette's TestClient teardown
under CPU saturation, and cannot be fixed from test code without changing how the suite
drives websockets. It is left documented rather than papered over with a skip.

### Rollback

No git repository exists. Snapshot taken before the first edit:
`backups/pre-unified-20261212-204950.tar.gz` (15 MB) covering `backend/app`,
`backend/tests`, `backend/docs/engine`. Restore with
`tar -xzf backups/pre-unified-20261212-204950.tar.gz -C .` from the repo root.

No database migration was required: no model was added or changed. The strategy
layer is additive and stores nothing.

---

## 9. Signal-engine strength + LLM routing (2026-12-12, second pass)

### What was measured first

`scripts/llm_check.py` against the live keys showed **3 of 6 providers actually
completing a chat**: groq, cloudflare, xkiro. Google reported `KeyError`, NVIDIA
returned `DEGRADED function` on its configured model, Blaze timed out.

Root causes, verified by calling the providers directly:

| Symptom | Real cause |
|---|---|
| google "chat failed (KeyError)" | The probe asked for 8 tokens. gemini-3 is a **thinking** model: it spent all 8 on reasoning, returned a message with **no `content` key** at all, and the probe indexed it blindly. With 300 tokens it answers `OK` in 1.4 s. |
| nvidia HTTP 400 | Its pinned model `minimaxai/minimax-m3.1-flash` is **DEGRADED**, and the previous default `meta/llama-3.3-70b` is **410 EOL**. `nvidia/nemotron-3-ultra-550b-a55b` answers normally. |
| blaze unreachable | Read timeout; it now sits last and fails over, it is not a blocker. |

### LLM changes

1. **An empty reply is now a failure.** `_call` raises when the body has no content,
   naming `finish_reason=length` as a token-budget problem rather than accepting
   blank text as a read. This is the bug that let a thinking model look like it
   had answered.
2. **Capability tiers.** `ProviderConfig.quality` (1–3) is set per provider.
   `decision_maker` and `critic` are ordered by **quality first, latency second**;
   specialists stay latency-first because nine of them set the panel's wall clock.
   An explicit `role_providers` entry still overrides both.
3. **Models and roles repointed** (`.env` + in-code defaults): nvidia →
   `nemotron-3-ultra-550b-a55b` (+ fallbacks), google/groq fallback lists added,
   decision → google, critic → nvidia, and the nine specialists spread across
   four *working* providers (google, groq, nvidia, cloudflare).
4. **Probe fixed** (`scripts/llm_check.py`): 300-token budget and honest reporting
   of an empty body with its `finish_reason`.

Live result: **5 of 6 providers answer**; `decision_maker` routes to
`google/gemini-3-flash-preview` in ~1.6 s returning clean JSON, specialists to
`groq/qwen3.8-27b` in ~250 ms.

### The decision that was being thrown away

With the router fixed, the panel still reported `the model reply contained no JSON
object` while `models_used: ['google/gemini-3-flash-preview']` — the best model was
answering and its answer was being discarded. Two fixes:

* the decision call gets the full 4000-token budget (a reasoning model spends most
  of it thinking before writing JSON);
* `_parse_final` now strips ``` fences and **repairs a truncated object** by trimming
  to the last complete field and closing the braces. Only a dict that actually
  parses is returned — nothing is filled in.

Verified live twice: `decision: NO_SETUP, confidence: 0.9` with the model's own
rationale, and a second run at confidence 0.0 — real decisions instead of a parse error.

### Signal-engine strength

| Change | Rule | Why |
|---|---|---|
| Regime-adaptive quorum | 2 confirmations in a trend, **3** in RANGE / TRANSITIONAL / unknown | Two correlated readings are noise inside a range |
| Structural requirement | A setup needs structure/SMC/ICT/levels evidence — *or* `min_confirmations + 1` independent confirmations | "Two oscillators agree" is not a setup |
| Higher-timeframe veto | Continuation families are refused when the HTF bias opposes the side | The most common way a good LTF setup fails |
| Reliability-weighted score | 0.38·evidence + 0.22·data quality + 0.20·**measured family edge** + 0.10·structure + 0.10·payoff | A family that has actually worked outranks one that merely produced more signals |
| Sizing | `account` + `contract` → `risk.position_size`; otherwise `null` | Never invent a lot size |

Live behaviour on real feeds (no ambiguity was traded):

| Instrument | Regime | Quorum | Votes | Result |
|---|---|---|---|---|
| EURUSD 4h | TRENDING_DOWN | 2 | 3 B / 7 S | **SELL** `trend_following` score 0.676 |
| NAS100 1h | RANGE | 3 | 3 B / 4 S | CONFLICT → refused |
| BTCUSDT 4h | RANGE | 3 | 3 B / 4 S | CONFLICT → refused |
| BTCUSDT 1h | TRANSITIONAL | 3 | 5 B / 2 S | NO_SETUP (evidence split across families) |
| XAUUSD 4h | RANGE | 3 | 5 B / 3 S | BLOCKED (feed offline, market closed) |

Tests: **747 passed**, `ruff check app tests scripts` clean.

---

## 10. Panel skills (2026-12-13)

### What a "skill" is here

Two things that must stay together, or the skill is decoration:

1. a **prompt rubric** written in the desk's vocabulary, injected into the role's
   system prompt (`app/engines/llm/skills.py::skill_prompt`), and
2. a **mechanical check** a program runs on the reply
   (`skills.check_decision`), so a model that ignores its rubric is caught rather
   than trusted.

### The 13 skills

| Skill | Attached to | Mechanical check |
|---|---|---|
| Evidence grounding | all directional roles | cited ids must exist in the supplied evidence |
| Invalidation discipline | all directional roles | a priced call must name its invalidation |
| Regime fit | chart/technical/ICT/structure/critic/decision | — (prompt) |
| Independent confluence | technical/structure/critic/decision | — (prompt) |
| Sweep versus break | ICT/structure/critic | — (prompt) |
| Zone quality | ICT/structure/chart | — (prompt) |
| Momentum versus exhaustion | technical/chart/sentiment | — (prompt) |
| Stop and sizing | risk/decision | levels ordered, stop inside the band |
| Payoff floor | risk/decision | R:R ≥ 1.35 to TP1 |
| Event risk | news/risk/decision | — (prompt) |
| Timeframe alignment | technical/structure/critic/decision | — (prompt) |
| No-trade discipline | all roles | NO_SETUP must state what is missing |
| Context honesty | macro/news/fundamental/risk | — (prompt) |

`GET /api/v1/engines/llm/skills` returns the registry grouped by role.

### How it is enforced

`Orchestrator._ask_decision` audits every parsed decision:

* **hard** violations (`ungrounded_evidence`, `missing_invalidation`, `bad_levels`,
  `payoff_below_floor`) make the attempt retry on a **different model**;
* on the last attempt the payload is still handed to `PublishGate` — the gate stays
  the authority, so the failure is reported as `rejected` rather than being silently
  converted into `unavailable`;
* softer violations are recorded as notes instead of discarding a usable answer.

Director budget was also raised (specialist 900→1100, critic 650→900 tokens) because
the rubric makes replies longer.

### Verified live

`POST /agents/analyze` on EURUSD 4h: `models_used: ['google/gemini-3-flash-preview']`,
`decision: NO_SETUP`, `confidence: 0.9`, and the invalidation text references the
actual price it was given (1.0791) instead of an invented level.

Tests: `tests/engines/test_llm_skills.py` (15 tests). Suite: **762 passed**.

---

## 11. Chart analyzer hardening (2026-12-13)

### The failure it fixes

A vision model returns a symbol, a price and two levels in confident prose. Nothing
in the old path checked whether those three numbers could be true **together**:
support above resistance, a last price outside its own axis, candles whose close
disagrees with the quoted price, or a price "remembered" rather than read off the
chart. All of it would flow into the card.

### What was added

**1. A reading rubric in the prompt** (`vision.READING_SYSTEM`, +1.1 KB): read the
price off the right axis, verify the symbol/timeframe labels, support must be *below*
resistance (else return null for both), a level only counts if it was touched and
rejected, name a pattern only when the swing structure is visible, drop confidence
below 0.35 when the right-hand side is obscured.

**2. A vision quality audit** (`app/engines/llm/vision_audit.py`) — arithmetic, not
another model:

| Check | Blocks |
|---|---|
| `support_above_resistance` | level use |
| `price_missing` | level use |
| `levels_beyond_price_axis` | level use |
| `candles_disagree_with_price` (>2%) | series use |
| `candles_missing` | series use |
| `price_beyond_price_axis`, `price_between_levels` | warn |
| `confidence_floor` (<0.35) | warn |
| `live_price_distance` | warn (stale screenshot) |
| `symbol_matches_hint`, `timeframe_matches_hint` | warn |

`usable_levels` / `usable_series` gate what downstream is allowed to use, and the
audit is returned to the UI as `image.quality` with every check named.

**3. An adaptive second opinion.** When the first read is weak (`score < 0.75` or the
levels are unusable) the analyzer asks a **different** vision provider and compares
the two symbol/timeframe/trend labels plus the price within 1%. Agreement is recorded
as a pass; disagreement as a warning — which is the honest outcome when the image
itself is ambiguous. It is not always-on: a clean read costs one call.

**4. Downstream safety.** When the audit fails, support/resistance are set to `null`
and the series is dropped (`levels_ignored` / `series_ignored` explain why) instead of
quietly feeding a bad level into the card.

### Verified end-to-end (real call, synthetic chart)

A 60-candle XAUUSD M15 chart was rendered with a printed axis (last close 3692.62) and
posted to `POST /chart-analyzer/analyze`:

```
read: True | provider: nvidia
symbol: XAUUSD        timeframe: 15m
last_price: 3692.62   <- exactly the price drawn on the chart
quality: 0.833 | usable_levels: True | usable_series: True | failures: []
warnings: ['levels_present', 'confidence_floor', 'live_price_distance']
```

The `live_price_distance` warning is correct: the synthetic screenshot is not at the
live gold price. `consensus` was skipped because the audit already scored 0.833 — the
second opinion is adaptive, as designed.

Tests: `tests/engines/test_vision_audit.py` (13). Suite: **775 passed**.

---

## 12. Engine / strategy / analysis / LLM update (2026-12-13)

### The duplication this removed

Four places computed "what do the engines say": `analysis.analyze` (its own
EMA/RSI/MACD read), `desk_llm.engine_evidence`, `six_agents._strategy_reports` and
`strategies.detection`. They agreed by luck, not by construction.

### One facade

`app/engines/strategies/analysis.py`:

* `strategy_context(symbol, timeframe, bars=...)` runs the **same** `run_cycle`
  pipeline as `/strategies/cycle` — not a second implementation — with an 8-second
  budget so a page read never waits on a slow engine;
* it is cached per closed bar (120 s), so the card, the read and the panel share one
  verdict instead of three;
* it is failure-isolated: a broken strategy layer returns
  `{"available": false, "error": ...}` and every caller behaves as before.

### Where the verdict now goes

| Consumer | Change |
|---|---|
| `desk_llm.build_context` / `build_context_async` | adds `context["strategy"]` |
| `desk_llm._prompt` | appends the `STRATEGY CYCLE` block, so the read and the panel argue about **one** verdict |
| `desk_llm.ai_read` result | exposes `"strategy"` next to the parsed read |
| `POST /markets/analyze` | returns it under `ai.strategy` |
| `POST /agents/analyze` | already received it via `strategy_context` (opt-in flag kept) |

The card engine (`services/engine.py`) and the risk validator are **untouched**: this
update changes what the analysis *knows*, not who prices or approves a trade.

### Verified live

`POST /markets/analyze` on EURUSD 4h:

```
ai.provider: groq
ai.strategy.available: true
ai.strategy.decision: SELL
ai.strategy.regime: TRENDING_DOWN
ai.strategy.qualified_families: [trend_following, breakout, smc, snr, momentum, session]
```

Tests: 8 new (facade shape, no-bars, failure isolation, per-bar cache, prompt block,
desk prompt wiring). Suite: **781 passed** (one pre-existing SMdi websocket flake,
documented in §8).

---

## 13. ICT/SMC chart annotations (2026-12-13)

The terminal can now draw the ICT/SMC structure that the engines already compute,
and an LLM can narrate it. Geometry is deterministic; the model never invents a box.

### Why this shape

`ict.liquidity` was already producing fair value gaps (plus inverse FVGs, sweeps,
dealing range and previous day/week/month levels) and `smc.zones` was already
producing displacement-validated order blocks, breakers and mitigation blocks.
None of it was visible on the chart, so a trader read numbers in a panel while
looking at bare candles. This adds a *drawing* layer over those results — no new
detection logic, no second opinion about where a zone is.

### Backend

- `app/services/annotations.py`
  - `build(symbol, timeframe, bars=None, limit, include_invalidated)` converts engine
    output into `zones[]` (`id, group, kind, direction, low, high, from_ms, to_ms,
    label, strength, invalidated, meta`) and `lines[]` (`id, kind, price, at_ms,
    label, side`), plus `last_price`, `as_of_ms` and a `summary`.
  - Groups: `fvg`, `inverse_fvg`, `order_block`, `breaker`, `mitigation`.
  - Filters: gaps narrower than `0.05 ATR` are dropped as noise; invalidated zones
    are hidden unless asked for; a zone whose timestamp cannot be parsed is dropped
    rather than guessed at.
  - An unrecognised `strength` (SMC publishes a score *breakdown*, ICT a width) is
    reduced to its `score` or reported as `null`.
- `async explain(payload, router, ...)` — optional narration. The prompt carries the
  last price and the zone list; the reply is cleaned of instruction-echo and every
  cited id is checked against the payload. An invented id lands in
  `unsupported_citations` and flips `grounded` to false instead of reaching the
  trader as fact.
- `GET /api/v1/charts/annotations?symbol&timeframe&limit&invalidated&explain`
  (`app/api/charts.py`), authenticated, mounted beside `/strategies`.

### Frontend

- `candles-chart.tsx` gained `zones` and `zoneLines` props and an SVG layer.
- Pixel geometry is recomputed on `subscribeVisibleLogicalRangeChange` and after
  every series update: price→`series.priceToCoordinate`, time→
  `timeScale().timeToCoordinate`. Nothing is cached in price space, so panning,
  zooming and resizing stay correct, and the plot width comes from
  `timeScale().width()` so boxes never cover the price axis.
- The terminal page has an **ICT** toggle (default on) and polls the endpoint every
  30 s for the current symbol/timeframe. A failed fetch leaves the chart untouched.

### Live verification

```
GET /api/v1/charts/annotations?symbol=BTCUSDT&timeframe=1h
  available: true  zones: 37  lines: 7
  groups: {order_block: 5, mitigation: 3, fvg: 11, inverse_fvg: 12, breaker: 6}
  last_price: 48104.95
GET ...?explain=true
  explanation.grounded: true   unsupported_citations: []
```

Terminal (browser, XAUUSD): `svg[data-zones]` = 33 rectangles, boxes end at the
price axis, dashed sweep/dealing lines drawn, candles and BUY/SELL plates readable
through the fill. Screenshot: `homepage/shots/ict-overlay.png`.

### Tests

`tests/test_chart_annotations.py` (8): engine geometry is drawable, no bars →
unavailable, timestamp parsing, instruction-echo cleaning, invented citation is
reported and not grounded, grounded narration passes, no zones → no model call,
provider failure is contained. Suite: **790 passed**.

---

## 14. Overlay everywhere, narration on demand (2026-12-13)

### One hook, two charts

`homepage/src/lib/use-ict-annotations.ts` is now the only place the frontend asks
for zone geometry. It polls `/charts/annotations` every 30 s while enabled, clears
when the layer is off, and never throws into the page. Consumers:

- `app/(app)/terminal/page.tsx` — ICT toggle, filtered to what the chart draws
  (FVGs, order blocks, BOS/CHoCH); everything else stays in the payload.
- `components/app/desk-chart.tsx` — the workspace chart, same endpoint.
- `app/workspace/page.tsx` — its direct `CandleChart`.

The workspace used to be the one surface where the engines' structure was invisible
while the terminal showed it; both now read the same source.

### Narration is a separate call

A 30 s chart poll must not spend a model call. The sparkle button beside **ICT**
calls `explain()`, which re-fetches with `explain=true` and shows a **Zone read**
panel: the text, a `grounded`/`ungrounded` chip, and any invented ids the guard
rejected. Clicking it again re-asks; the panel is dismissible and never blocks the
chart. The panel sits bottom-right inset by 80 px so it does not cover the price
axis.

### Verified in the browser

```
/terminal  zones 16 rendered · 11 structure lines · explain button present
          click → ZONE READ · GROUNDED · cites fvg-0, brk-0, ob-0, inv-fvg-7
          panel 290×197 at x=594 (axis starts ~900) — axis labels visible
/workspace zones 33 rendered from the same endpoint
```

Screenshots: `homepage/shots/ict-zone-read2.png`, `ict-zone-read3.png`.
Suite: **790 passed**; `tsc --noEmit` clean.

---

## 15. Signal strength: entry quality and cost (2026-12-13)

### What was actually wrong

Measured over 7 live symbol/timeframe samples, every published candidate scored
**exactly 0.709**, and TP1 was pure arithmetic (`1.5 × stop`). The score could not
separate a good entry from a bad one, and nothing in the path knew what the spread
cost or whether the entry was already extended. Ranking between instruments was
arbitrary.

### Gates added (`app/engines/strategies/setups.py`)

| Gate | Rule | Why |
|---|---|---|
| `volatility_spike` | ATR ≤ 2.5× its own 120-bar median | A cascade triples ATR for a few bars; stops and targets sized on it are fiction, and every oscillator screams at once — the desk's worst trades |
| `spread_dominates_risk` | spread ≤ 12% of the risked distance | Above it the edge is being paid to the broker |
| `overextended_entry` | continuation entry ≤ 4 ATR from the 20-EMA | Chasing a move that already happened. Reversion families are exempt — distance from the mean is their thesis |
| `below_quality_floor` | score ≥ 0.55 | "Least bad of a weak set" is not a signal |

The score now also carries **cost** (0.09) and **entry distance from the mean**
(0.09), trimmed from evidence/quality/reliability, and reliability is looked up
per regime first.

### Regime-conditional reliability (`app/engines/strategies/reliability.py`)

`conditional_weights()` returns `{family: {"all": w, REGIME: w_regime}}`. A regime
weight is admitted only after `MIN_REGIME_SAMPLE = 10` closed outcomes **in that
regime**; below it the family's overall weight (itself shrunk toward 0.5) stands.
`setups._reliability_for` accepts the nested shape and still accepts the old flat
one, so no caller breaks. `api/strategies._family_reliability` now returns nested.

A breakout family that works in TRENDING_UP and fails in RANGE no longer carries
its aggregate weight into both.

### Tried and reverted — stated plainly

A **room-to-target** gate (a prior high/low inside the first 50% of the entry→TP1
distance ⇒ reject) was implemented, measured, and **deleted**. On real data the
nearest 20-bar extreme sits 0.1–0.19 ATR from entry in a trend, so it rejected all
4 genuine trend-continuation signals. A trend's path *contains* its own recent
extremes; treating them as barriers is wrong. It is not in the code.

### Measured effect

```
before: 4/7 samples → candidate, every score 0.709 (identical)
after:  4/7 samples → candidate, scores 0.710 / 0.716 / 0.720 / 0.732
```

Same signals today; they are now *rankable*, and a spike, a wide spread or a
chased entry will no longer produce one. This is a selection/quality change, not a
volume change.

### Live

```
POST /strategies/cycle  BTCUSDT 15m → BUY, trend_following, score 0.716, rr 1.5, LIVE
POST /strategies/cycle  EURUSD  1h  → BLOCKED, market data is STALE (weekend)
```

### Tests

`tests/strategies/test_signal_strength.py` (11): spike measurement, extension
measurement, flat/nested reliability lookup, regime split admitted only at sample,
unlabelled regimes ignored, cascade refused, spread refused, floor refused,
regime-reliability reaches the score. Suite: **801 passed**.

---

## 16. Signal density: why there were so few, and the dial (2026-12-13)

### The measurement that started it

18 scans (6 symbols × 15m/1h/4h): **5 signals, all `trend_following`**. The
rejections were not spread across the new quality gates — the proposal stage was
never reached in 13 of 18 cases.

### The real cause

Confluence was working. On BTCUSDT 1h it produced **7 independent bullish votes**
and met its quorum. Then every family was refused:

- votes were spread thin — `trend_following` 2, `breakout` 2, and *one each* for
  `smc`, `session`, `momentum`, `harmonic`, `trend_reversal`;
- every family demanded **2 or 3 confirmations of its own**.

The quorum had already established that several independent readings agree. Asking
each family for two confirmations *on top of that* asked the same question twice,
and only families with many unrelated detectors (`trend_following`) could answer.

### The rule now

```
reliable tape  = votes for the side >= quorum + 2
earned         = the family's confirmation includes a CONFIRMED status, not DETECTED
allowance      = reliable tape AND earned AND structure present
required       = spec.min_confirmations - 1   (never below 1)
```

Plus: `TRANSITIONAL_TOLERANT = {trend_following, smc, breakout}` may act on a
TRANSITIONAL tape, but only under the same strong-tape rule. A bare quorum buys
nothing; an indicator-only reading buys nothing.

### Measured on identical bars (A/B, same process)

```
strict  (allowance disabled): 2/18 scans produced a signal
relaxed (this change):       11/18 scans produced a signal
```

Families now: `smc` and `trend_following` share the flow instead of
`trend_following` alone.

### Density is now a dial, not a hard-coded trade-off

`POST /strategies/cycle` accepts `min_score` (0.40–0.95):

| `min_score` | Meaning |
|---|---|
| 0.55 (default) | balanced — what the desk shows |
| 0.62 | fewer, stronger; drops single-confirmation setups |
| 0.68 | only the best of a scan |

Live: `NAS100 4h` → SELL `smc` 0.58 at default; `NO_SETUP` at `min_score: 0.62`.

### Honest limits

- The added signals are **single-confirmation**. Their scores (0.56–0.63) sit below
  the two-confirmation trend signals (0.66–0.73), which is the score doing its job.
- Coverage depends on the tape: at quorum it is ~1 in 3, at a weak tape it is zero.
  A quiet Saturday FX tape still produces nothing — correctly, on stale data.

### Tests

`tests/strategies/test_signal_strength.py` grew to 16: strong tape allows one
confirmed structural reading, bare quorum does not, unconfirmed readings do not,
an indicator alone still cannot trade, `min_score` moves the dial. Suite:
**806 passed**.

---

## 17. Risk profiles and trading styles (2026-12-13)

Two independent axes, both real presets — not labels on the same plan.

### `app/engines/strategies/profiles.py`

**Risk profile** (how much and how strict):

| | low | medium | high |
|---|---|---|---|
| risk % / trade | 0.35 | 0.75 | 1.5 |
| min score (density) | 0.62 | 0.55 | 0.50 |
| min R:R | 1.5 | 1.35 | 1.25 |
| max stop (ATR) | 2.0 | 2.5 | 3.5 |
| spread share ceiling | 6% | 12% | 18% |
| extension ceiling (ATR) | 2.0 | 4.0 | 5.0 |
| volatility ceiling (×median ATR) | 2.0 | 2.5 | 3.5 |

**Trading style** (how long the trade lives):

| | scalper | intraday | swing |
|---|---|---|---|
| timeframes | 1m/5m/15m | 5m/15m/1h/4h | 1h/4h/1d |
| stop scale | 0.8 | 1.0 | 1.3 |
| target scale (R) | 1.0 | 1.0 | 1.4 |
| expiry (bars) | 3 | 8 | 20 |
| max hold (bars) | 24 | 48 | 160 |

A style that does not trade the requested timeframe refuses with a blocker
(`"Swing does not trade 15m; it trades 1h, 4h, 1d"`) instead of quietly producing
a plan on the wrong horizon.

### What the presets actually change

- **Stop width**: `atr × family.stop_atr × style.stop_scale`, judged against the
  profile's ceiling **before** the venue band clamp (a symbol's minimum distance is
  a mechanical constraint, not a risk decision).
- **Targets**: TP1/TP2 scale by the style's R multiple — swing produced rr 2.10–2.24
  where intraday produced 1.50–1.60 on the same tape.
- **Sizing**: the profile's risk % is used when the account payload omits
  `risk_percent`. Measured, same $10k and contract: medium 0.342 lots ($75 risk),
  high 0.685 lots ($150 risk).
- **Density**: low asks for 0.62 and refuses single-confirmation setups that high
  (0.50) accepts.

### API

- `GET /strategies/profiles` → catalogue + defaults.
- `POST /strategies/cycle` and `POST /agents/analyze` accept
  `profile=low|medium|high`, `style=scalper|intraday|swing`.
- The cycle payload carries `profiles: {profile, style, resolved_from}` and
  `/agents/analyze` now returns the `strategy` block it reasoned over.

### UI

Two compact selects in the terminal toolbar (right side, next to ICT/Focus), wired
into the analyze request. First placement overlapped the symbol/price block on
narrow widths — caught in a screenshot and moved to the toolbar.

### Tests

`tests/strategies/test_profiles.py` (10): catalogue shape, risk ordering,
unknown-id fallback, swing refuses 15m with a reason, scalper expiry, style scales
targets/R, stricter profile refuses a chase, profile supplies risk % to sizing,
payload carries the resolved pair, API serves the catalogue. Suite: **816 passed**.

---

## 18. The 39% was a miscount; the 4h lane was real (2026-12-13)

### What the record actually said

60 stored signals, 56 closed:

```
tp2     22  (+1.55R)
tp1_sl  14  (+0.39R after costs)   <- partial win, graded +0.5R
sl      20  (-1.00R)
```

`grading.track_record` classified wins as `state == "tp2"` and treated `tp1_sl`
as a **loss**. That reported a 39% hit rate while the same rows produced
**+0.35R average and a 1.98 profit factor**. The break-even test was also wrong as
a result: it compared 39% against a 47.6% requirement and said the desk was losing.

Fixed: a win is now a positive result (`r_multiple > 0`), the full-target rate is
reported separately as `full_target_rate`, and `by_lane` ships in the same payload.

```
closed 56 · wins 36 · losses 20 · win_rate 64.3% · full_target_rate 39.3%
avg win 1.10R · avg loss 1.00R · break-even 47.6% · expectancy +0.35R · PF 1.98
```

### The real loss was one lane

Split by (timeframe, playbook):

| lane | n | expectancy | hit rate |
|---|---|---|---|
| 15m Breakdown | 12 | **+0.97R** | 100% |
| 15m Trending | 12 | +0.62R | 75% |
| 1h Breakdown | 5 | +0.62R | 100% |
| 5m Breakdown | 6 | +0.51R | 67% |
| 1h Trending | 6 | +0.28R | 50% |
| 5m Trending | 3 | −0.15R | 33% |
| **4h Breakdown** | 6 | **−0.15R** | 33% |
| **4h Trending** | 6 | **−1.00R** | **0%** |

4h + Trending was six trades and six stops. Not variance.

### `app/services/lanes.py`

A lane is benched when it has ≥ 6 closed outcomes, expectancy ≤ −0.10R **and** a
hit rate ≤ 40%. Nothing is stored: the verdict is recomputed from history on every
publication, so a lane returns the moment its record clears.

Benching stops **publication**, not analysis — `plans.create_card` still builds and
returns the card, adds a persisted caution (`"Lane benched — 4h Trending: 6 closed
trades at -1.00R …"`), exposes `lane_bench` in the response, and skips
`_publish_signal`, so no Signal row exists and no signal credit is spent.

With the live record this benches **both 4h lanes** (12 trades, −0.58R) and leaves
15m/1h/5m untouched.

### Tests

`tests/test_lanes.py` (11): lane key, bench needs sample, profitable lane never
benched, bench lifts when the record clears, partial wins keep a lane alive, the
documented thresholds, a high hit rate with negative expectancy is judged on
expectancy, unknown/broken sources are permissive, partials count as wins in
`track_record`, and an end-to-end publish test that forces a TRADE_NOW card on a
benched lane and asserts no Signal row is written while the card carries the
bench. Suite: **827 passed**.

---

## 19. The record was demo data — provenance, and a gate that needs no history (2026-12-13)

### What I found before tuning

Per-trade inspection of the 56 "closed" signals showed impossible durations
(−0.2h, −1.0h, −4.0h) and identical durations within a lane. `services/seed.py`
generates 60 signals over 30 days and grades them against historical quotes: the
record is **demo history**, not live trading.

That matters more than it looks: §18's lane bench and the family reliability weights
were computed on it. A synthetic record benching a real lane is worse than no record.

### Provenance

- `signals.source` added (`_ADDED_COLUMNS`, so it migrates in place).
- `seed.py` writes `source="seed"`.
- Startup backfill marks every legacy row with no card and no user as `seed`.
- `lanes.is_demo()` matches only that explicit marker — no guessing, so test and
  imported rows are never mislabelled.
- Demo rows are excluded from **lane benching** and from **family reliability**.
  Nothing else changes: the demo account still sees its own history.

Consequence: with the seed rows excluded, **no lane is benched** — the 4h bench from
§18 was fiction and is gone. The lane mechanism stays in place for real outcomes.

### The gate that does not need history

Two systems price this desk: the card engine (structure/levels) and the unified
strategy cycle (families/evidence). They ran in parallel and could disagree.

`plans.create_card` now reads the cycle verdict from **cached bars only** and:

- `TRADE_NOW` + cycle says `NO_SETUP` / `CONFLICT` / `BLOCKED` → degrade to `PLAN`,
  persist the caution, expose `strategy_check`;
- `TRADE_NOW` + cycle reads the opposite side → same degrade;
- cycle agrees, or is unavailable → unchanged behaviour.

A cold cache returns `None`, so nothing is invented and no provider call is added.

### Verified live

```
card: BTCUSDT 15m Trending → TRADE_NOW BUY, strategy_check: None
cycle: BTCUSDT 15m         → BUY (1 candidate)
```

Agreement keeps the signal. The disagreement path is covered by tests (degrades to
PLAN, caution persisted, `strategy_check` reported).

### Honest limit

Win rate, expectancy and lane records cannot be improved by tuning on seed data.
Until ~20 real graded outcomes exist, the desk's statistics are a demo, and the
lane bench (6 closed, −0.10R, 40%) will correctly refuse to fire.

### Tests

`tests/test_lanes.py` (13): provenance exclusion, the agreement gate both ways, and
the existing lane/bench cases. Suite: **829 passed**.

---

## 20. Why no buy/sell limit ever appeared (2026-12-13)

### Two separate faults

**1. `RESTING` was unreachable.** In `engine.analyze`:

```python
market_entry = ... or seed3 < 0.25
resting = (not market_entry) and tp2_mult < 1.9   # tp2_mult < 1.9 needs seed3 < 0.23
```

`seed3 < 0.25` already forced a market entry, and `resting` needed `seed3 < 0.23`.
The two conditions excluded each other: a limit card could never be produced. A
census of 432 analyse calls returned `TRADE_NOW: 244, PLAN: 188, RESTING: 0`.

Now the entry style is decided by the *entry's distance from price*, not by a seed:

```
market_entry or at_level        -> TRADE_NOW
pull <= 1.25 ATR away           -> RESTING (armed limit, with entry_band)
otherwise                       -> PLAN
```

Census after the fix: `TRADE_NOW: 53, RESTING: 43`. Live card:
`BTCUSDT 1h Trending → RESTING, entry 48006.12, zone [47996.52, 48015.72]`.

**2. The read never carried the kind.** `/markets/analyze` returned a decision with
`direction/entry/stop/tp1/tp2/rr/atr` and nothing about *how* the card would be
entered, so the terminal had no limit to show even when the card engine armed one.
`engine.preview_execution()` now returns `kind`, `direction`, `entry`, `entry_zone`,
`stop`, `tp1`, `tp2`, `rr`, `conviction` — computed by the same card engine, writing
nothing and publishing nothing. The read exposes it as `execution`.

The terminal:
- renders `LIMIT` in the plan card header and shows the band as **limit entry**;
- when the analysis read says `NO TRADE` but the card engine has a `RESTING` /
  `TRADE_NOW` plan, it shows that plan instead of "no position" — the two systems
  are independent, and hiding the engine's own limit was the actual complaint.

### Also fixed

The cached-card refresh updated levels and `kind` but not `entry_low`/`entry_high`,
so switching playbook inside one candle left a market card advertising the previous
limit band. The zone is now refreshed with the rest.

### Tests

`tests/engines/test_execution_preview.py` (3): the preview reports an entry style,
a resting entry carries a band and full levels, a market entry has no band.
Suite: **832 passed** (the SMdi websocket flake was seen once and passes alone).

---

## 21. Desk rule: a model runs only when the trader asks (2026-12-13)

**Rule:** no LLM call happens because a page opened, a poll fired or an instrument
changed. Only an explicit **Analyze** or **Best Setup** (or an explicit per-release
"Research now") may spend a model call.

### Audit

Every model entry point and its trigger:

| call | trigger | verdict |
|---|---|---|
| `desk_llm.ai_read` (`POST /markets/analyze`) | Analyze click | allowed |
| `six_agents.analyze_six` (`POST /agents/analyze`) | Analyze click | allowed |
| `chart_read.run` (`POST /chart-analyzer/*`) | upload + click | allowed |
| `agent.answer` (`POST /ai/*`) | chat message | allowed |
| `Orchestrator.analyze` (`POST /engines/analyze`) | explicit | allowed |
| `event_desk.read` via `board()` | **page load / poll** | **violation — removed** |
| `workspace` `analyzeMarket()` | **on open + on symbol change** | **violation — split** |

### Fixes

1. `event_desk.board()` no longer schedules a background read. An unread release
   returns `read: null, reading: false`; the only way to read it is
   `GET /events/{id}/read` from the "Research now" button. The list copy that
   promised "the desk starts reading N minutes before the print" now says
   "Not read yet — the desk runs a model only when you ask".
2. `app/workspace/page.tsx` split into `loadRead()` (deterministic
   `/markets/analysis`, still automatic) and `analyzeMarket()` (the model call, now
   only from the button). The auto-effect runs `loadRead()` and clears the old
   narrative.

### Verified in the running app

```
workspace page load        → POST /markets/analyze count unchanged (10)
clicking Analyze           → count increases
```

Backend log evidence: the load produced only `GET /markets/analysis`, `/quotes`,
`/candles` — no model endpoint.

### Tests

`tests/test_event_desk.py` (+2): the release list never starts or awaits a read
(the model is replaced by a recorder and must stay silent), and `wait=True` still
reads for tests/probes. Suite: **834 passed** (one SMdi websocket flake seen
under load; `tests/smdi` alone is green).

---

## 22. New page: Trade → Chart (2026-12-13)

A chart-only surface under **Trade**, at `/chart`. It is the terminal's chart with
nothing else on it: symbol, timeframe, candles.

- `src/app/(app)/chart/page.tsx`
- Symbol strip from `SYMBOLS`, timeframe row from `TIMEFRAMES`, both `aria-pressed`
  so the active choice is announceable.
- Candles from the same `/markets/candles` route the terminal uses, polled every
  15 s with the terminal's own backoff (5→60 s) and the last good bars kept on a
  failed poll.
- The same `CandleChart` component, so theme, drawing and axis behaviour cannot
  drift from the terminal.
- No analyze button, no signal card, no model call. The page cannot spend an LLM —
  consistent with §21.
- Empty state distinguishes "loading" from "no bars for this symbol", so an offline
  instrument (weekend XAUUSD) no longer looks like a permanent spinner.
- Colours use the app's theme tokens, so light and dark both work (the first
  version hardcoded the terminal's dark surface and looked wrong in light mode).

Nav: `Trade → Chart` (`lucide` `CandlestickChart`), plus a section label.

Verified in the browser: `/chart` renders the symbol row, the timeframe row, the
status chip and a 300-bar candle chart; switching to BTCUSDT and 1h refetches and
redraws; no model endpoint is called by any interaction on this page.

---

## 23. Chart page redesigned to the terminal look (2026-12-13)

The first version of `/chart` used the app's light theme tokens and a horizontal
symbol strip. That is not the terminal, and the user said so. Rebuilt:

- **Left rail (190px):** instruments as a vertical list, each row `SYMBOL / name`
  on the left and `price / change %` on the right, live from `useLiveMarket`.
  The active row gets a 2px gold bar and a gold wash.
- **Above the chart:** the instrument header (id, name, price, change), the
  provider/status chip, then the timeframe group — 5m / 15m / 1h / 4h.
- **Below:** the chart, full bleed, same `CandleChart` as the terminal.
- Footer of the rail: `charts only · no model`.

### Why the colours are inline

`bg-[#0c0d0c]` was generated by Tailwind but **overridden on this route**: the
computed background came back as the light surface (`rgb(244,243,238)`) while the
same class renders correctly on the terminal. Rather than fight cascade order, the
palette lives in one `C` object and is applied with inline `style`, so the chart
page cannot be repainted by a theme rule:

```
root  → rgb(12,13,12)  (#0c0d0c)
rail  → rgb(10,11,10)  (#0a0b0a)
```

Tailwind is still used for layout, spacing and the chart itself.

### Verified

- SSR HTML carries the palette (`background-color:#0a0b0a`, `#0c0d0c`) and the
  `markets` rail.
- In the browser: root and rail computed to the dark values above, chart rendered
  (7 canvases), symbol switch to BTCUSDT refetched and redrew.
- No model endpoint is touched by any interaction on this page.

The browser session dropped while capturing the final screenshot; the markup and
computed styles above are the evidence, not a claim.

## 24. The chart page runs on its own (2026-12-13)

The `/chart` page is now the terminal's chart surface with the desk attached, and it
needs no button presses. Three loops, each independent, each backing off on its own:

| layer | source | cadence | cost |
|---|---|---|---|
| bars | `GET /markets/candles` | 15 s (5 s → 60 s backoff) | free |
| strategy | `POST /strategies/cycle` | 45 s | free — engines only |
| desk read | `POST /markets/analyze` | 5 min default (1 / 5 / 15) | 15 credits |

**The strategy layer is the whole engine set**, not a summary: `run_cycle` runs the 22
engines and 16 families on the last closed bar and returns the decision, regime,
quorum, qualified families and the candidate list with entry/stop/tp1/tp2. It never
calls a model, so a 45 s cadence costs nothing.

**The read layer is the model**, refreshed on a timer instead of on a click — the
opposite of the §21 rule and a deliberate exception, because this page is a wall
display. Guard rails: it does not fire while the tab is hidden, one read is in flight
at a time, a refusal doubles the interval up to 30 min, and the whole loop stops when
`auto` is switched off. The panel states the cadence, the countdown to the next read
and the credit cost, because 15 credits per read against `PLAN_LIMITS` (free 25,
plus 150, pro 1 000, premium unlimited) means only premium can sustain a 5-minute
loop for a full day (288 reads ≈ 4 320 credits); the backoff is what keeps a smaller
plan from burning its day in an hour.

Layout: symbol rail 178 px on the left with live quotes, chart in the middle with the
timeframe group in its header, and a 320 px intel column on the right — strategy block
pinned, read prose in its own scroll area, cadence controls pinned at the bottom.

### The bug this work exposed

The page rendered empty and the console filled with *Maximum update depth exceeded*.
The cause was not the page. `CandleChart` defaulted `markers`, `levels`, `events`,
`zones` and `zoneLines` to `[]` **in the parameter list** — a new array on every render,
so its paint effect re-ran, set overlay state, re-rendered, and re-ran. Any caller that
did not pass those props looped; the terminal passed real arrays and never showed it.
Fixed with module-level `NO_MARKERS` / `NO_LEVELS` / `NO_EVENTS` / `NO_ZONES` /
`NO_ZONE_LINES`. That is a real defect in shared code, not a chart-page workaround.

### Verified

- computed: rail 178 px, intel 320 px, 7 canvases, `0` depth errors, `0` console errors
- strategy timestamp advanced 06:21:19 → 06:22:49 (45 s loop) and the read advanced
  06:21:22 → 06:24:07 after switching the cadence to 1 m
- `paused` stopped both loops for 50 s and resumed correctly on the next click
- `/terminal` still renders with the fixed chart defaults
- `tsc --noEmit` clean

## 25. The chart is a chart; the sweep does the work (2026-12-13)

The page had grown a control strip and a text column. Both are gone: `/chart` is now
the symbol rail, the timeframes and the candles. Everything the desk knows reaches the
glass as **geometry**, not prose.

### `POST /strategies/scan`

One call sweeps **every symbol × timeframe** (default 7 × the four chart timeframes =
28 pairs) and returns, per pair, the decision plus the trade a chart can draw: side,
entry, stop, tp1, tp2, rr, score, family, regime, the closed bar it came from.

Three rules make an unattended page affordable:

* **Cached by closed bar.** A pair is analysed once per bar, so a 1 m pair is 60 cycles
  an hour and a 4 h pair six a day. Polling adds nothing.
* **Budgeted and rotating.** A call spends at most `budget_seconds` (6 s) on pairs that
  are not warm; the rest are reported `pending` and the cursor rotates, so a slow feed
  cannot starve the last symbol forever.
* **Never invents a label.** `drawable` is true only for a BUY/SELL decision with a
  proposal carrying entry, stop and tp1. CONFLICT, NO_SETUP, PLAN and BLOCKED are all
  reported and none is painted.

Measured on the live desk: **28 pairs, 11.4 s cold, 0.00 s warm**, 10–12 drawable
labels depending on the hour.

### What is drawn

The chart's existing position tool, unchanged: the reward band, the risk band, a solid
entry line, dashed SL/TP rulers, and five right-edge plates — `SHORT`/`LONG`, `ENTRY`,
`SL`, `TP1`, `TP2`. Two fixes were needed to make it legible on a wide scale:

* the stop had no ruler line (only a tag) — added, so SL is a level like the targets;
* the side plate sat 8 px above the stop plate and was covered by it — moved to 22 px.

### Verified

- DOM: 2 asides (shell + rail), 0 `paused`/`auto` text, 5 position tags drawn, 0 console errors
- scan from the page: `200`, 28 rows, `pending 0`, 10 drawable pairs
- cold sweep 11.4 s / warm sweep 0.00 s (measured in-process)
- `pytest`: **872 passed** (including 5 new scan tests)
- `ruff` clean on the new modules; `tsc --noEmit` clean

### A test-order bug this exposed

`tests/test_lifecycle.py::test_only_a_live_card_can_be_traded` failed: the recheck test
before it promotes its own PLAN card to LIVE, the desk returns the cached card for a
pair, and the next test then received a PLAN-kind card that was already live — and the
trade was correctly accepted. `_analyze_until` now takes a `state`, so each test asks
for the card it actually means to exercise. The production rule is unchanged: only a
LIVE card may be traded.

## 26. Old and new signals stamped on the chart (2026-12-13)

The chart now carries the pair's whole record, not only the trade that is live:

| mark | source | drawn as |
|---|---|---|
| the trade on screen | `/strategies/scan` | bands + `SHORT`/`LONG`, `ENTRY`, `SL`, `TP1`, `TP2` |
| published signals | `/signals?symbol&timeframe` | a green `BUY` / red `SELL` plate on the bar it was published |
| seeded demo history | same, `source == "seed"` | an amber `DEMO` circle, never a BUY/SELL plate |

`GET /api/v1/signals` gained a `timeframe` filter and now returns `source`, so the page
can tell the desk's own record from the demo rows that shipped with it. That was the
whole reason the provenance column exists (§19): a chart is a claim about the past.

Two ordering details, both learned from a screenshot:

* **The current side is stamped first.** The canvas skips a plate that would land on
  one already drawn, so when a signal from an hour ago and the live trade sit on the
  same bar, the live one must claim the spot — otherwise the chart shows a `BUY` plate
  next to a `SHORT` tag.
* Markers are snapped to the nearest bar (`timeToCoordinate` needs a real bar time) and
  deduplicated per `(bar, side, provenance)`.

History is fetched once per pair and every 60 s, independent of the 20 s sweep, so a
chart that has been open for hours still picks up a signal published while it slept.

### Verified

- BTCUSDT 15m: 2 live `BUY` rows → 1 plate drawn (the second collided, skipped by design)
  plus the live `SHORT` trade; XAUUSD and BTCUSDT 1h show `DEMO` circles from seeded rows
- `pytest`: **888 passed** (2 new: provenance exposure and the timeframe filter)
- `ruff` clean; `tsc --noEmit` clean

### A dev-environment note

Mid-verification the page went dead — no canvases, no interactivity, no console error.
The cause was a corrupted `.next` dev cache after a long edit session (`Fast Refresh`
looping), not the code: `rm -rf .next` and a restart restored it. Worth remembering
before debugging a "missing" frontend change: a stale bundle looks exactly like a bug.

## 27. No demo marks, and a label has to be strong (2026-12-13)

Two corrections to §26, both from the desk owner reading the chart:

**DEMO is gone.** Those amber circles were the 60 seeded rows that shipped with the
database — filler, not a record. A chart is a claim about the past, so filler has no
business on it. `source == "seed"` rows are now skipped before they reach the canvas.

**A plate means "strong", not "published".** Two gates, because they act on different
things:

* history — a published signal earns a `BUY`/`SELL` plate only when its `conviction`
  is `High`;
* the live trade — the sweep is asked for `min_score = 0.65` **and** the page drops
  anything under it.

### The finding behind the second gate

`min_score` does not filter inside the cycle. Measured on the live desk, a scan asking
for `0.78` still returned proposals at `0.58`, `0.60`, `0.62` — the dial reweights and
gates families, but a surviving proposal keeps its own score. A chart that trusted the
dial would have labelled weak setups as signals.

So `scan()` enforces the floor itself: a row below it is still reported (decision,
regime, score) but carries `drawable: False` and `refused: "below_strength_floor"`.
The decision is analysis; the label is a promise, and only the promise is withheld.

Measured after the change: **4 of 28 pairs drawable** (BTCUSDT 15m 0.71, ETHUSDT 1h
0.75, EURUSD 4h 0.69, GBPUSD 4h 0.67) where 10 were drawn before.

### Verified

- BTCUSDT 15m: `SELL` plate + `SHORT`, `ENTRY`, `SL`, `TP1`, `TP2`; no DEMO anywhere
- `pytest`: **889 passed** (1 new: the strength floor, including the "reported but not
  labelled" case) · ruff clean · `tsc --noEmit` clean

## 28. Full screen on the chart page (2026-12-13)

An expand button in the chart header puts the page over the whole window: the shell's
sidebar, top bar and ticker stop existing for as long as it is on, and the candles take
the full height and width. The state is remembered (`sabay.chart.full`), Escape leaves,
and the icon flips to a minimize glyph so the exit is where the entry was.

It is CSS (`position: fixed; inset: 0; z-index: 60`), not the Fullscreen API:

* the shell keeps its state, scroll position and any open panel behind the overlay;
* no browser permission prompt on every visit;
* the same code path works in a normal tab and in an installed window.

The flag is read in an effect, never in `useState`, so the server HTML and the first
client render agree — a hydration mismatch here would blank the chart.

### Verified

- toggled: root rect `1264×625` = viewport, `position: fixed`, `z-index: 60`,
  `localStorage = "1"`; the nav is behind the overlay (`elementFromPoint` at the nav
  area hits the watchlist, not the shell)
- reload: still full screen, 7 canvases drawn
- Escape: `position: static`, `localStorage = "0"`
- `tsc --noEmit` clean

### Dev-cache note, again

The first measurements reported a 962×409 page and zero canvases. That was a stale
`.next` bundle (the same failure mode as §26), not the code — after `rm -rf .next` the
same clicks measured correctly. A `ReferenceError: modelVerdict is not defined` in the
log was likewise from the stale build; the fresh build renders `/terminal` with 0
console errors.

## 29. Signals leave the desk for Telegram (2026-12-13)

`app/services/broadcast.py` — a background loop, started with the API lifespan beside
the alert sweep, that pushes **published signals** to every linked Telegram chat.

### The rules, and why each exists

| rule | reason |
|---|---|
| only `source != "seed"` | demo history never leaves the building; a chat message is a claim |
| `notified_at` stamped per row | a restart or a second worker cannot send the same setup twice |
| older than 15 min → skipped | a two-hour-old BUY presented as live is a lie about the market |
| `notify_telegram` must be on | the account's own switch decides, not the desk's enthusiasm |
| owner's signal → owner's chat; desk signal → every opted-in chat | no cross-account spam |
| delivery fails → row stays pending | nothing reports a delivery that never happened |
| plain ASCII separators | the message must read the same in a chat, a log and a Windows console |

### The message

```
SABAY | BUY BTCUSDT 15m
entry 48,244.87
stop  48,093.37
TP1   48,514.17
TP2   48,770.04
standard | trending_down | resting | 2.8R
not financial advice
```

TP1/TP2 come from the **card**, not the signal row: the signal carries a single
target, the card carries both, and the chat should show the same two levels the chart
draws. Without a card the message honestly prints one target.

### Endpoint

`POST /api/v1/telegram/signal?symbol=BTCUSDT` pushes the newest published signal now.
It refuses with `409` when no chat is linked and `404` when nothing has been published —
it never invents a setup to fill the gap.

### Wiring a bot

1. `SPT_TELEGRAM_BOT_TOKEN` in `backend/.env` (not present in this checkout).
2. `POST /api/v1/telegram/link {"chat_id": "..."}` — the chat is verified with Telegram
   before it is saved.
3. `POST /api/v1/telegram/test` to prove delivery.

### Verified

- 7 tests (`tests/test_signal_broadcast.py`): demo excluded, sent exactly once, stale
  skipped, opt-out respected, card levels used, 409/404 paths
- live DB proof with a stubbed sender: message formatted from a real published signal,
  `notified_at` stamped, second call silent — then the probe was undone (no fake chat
  id, no false delivery stamp left behind)
- `pytest`: **903 passed** · ruff clean

**Not verified:** an actual Telegram delivery — there is no bot token in this checkout,
so the network call itself is untested here. It is the same `notify.send_telegram` the
price alerts already use.

## 30. Any pair, any timeframe → the chat (2026-12-13)

`app/services/desk_broadcast.py` widens §29 from "a card was published" to "the desk
found a setup anywhere". One loop, every 60 s:

1. `scan.scan(SYMBOLS, TIMEFRAMES, min_score=0.65)` — the same cached sweep the chart
   uses (7 × 4 = 28 pairs, free when warm);
2. every drawable row at or above the floor becomes a `Signal` with `source="desk"`;
3. `grading.sweep_signals` grades them with the **same** grader as card signals;
4. entries are delivered (`broadcast.sweep_once`), then results.

### Two messages per setup, never a stream

```
SABAY | SELL BTCUSDT 15m
entry 47,775.00
stop  47,989.99
TP1   47,452.52
TP2   47,130.07
why: trend.adx_strength | trend.ichimoku | trend.mtf_alignment
standard | trending_down | trend_following | 1.5R
not financial advice
```

```
SABAY RESULT | SELL GBPUSD 4h
stopped out
entry 1.29179 | stop 1.29329 | target 1.28954
-1.00R
```

`why` is the cycle's own confirmation list — never a model's prose. The result is the
grader's verdict (`tp1`, `tp2`, `tp1_sl`, `sl`, `timed_out`, `not_filled`) with the R
multiple, so the chat shows the record, not an opinion.

### The bug the first live run exposed

Desk signals were stamped with the **bar** time. A 4 h bar is up to four hours old, so
the freshness rule (§29: older than 15 min is skipped as stale) silently threw away
every 1 h and 4 h entry message — the desk "sending" results for signals whose entry
was never announced. `opened_at` is now the **publication** moment, the bar identity
lives in `why_json["bar_ms"]` and is what dedupe compares. Grading also becomes
honest: the outcome window starts when the desk spoke, not inside the bar it spoke on.

### Guard rails

| rail | value | why |
|---|---|---|
| strength floor | `0.65` | the chart's own dial |
| pair cooldown | 20 min | a 1 m pair cannot flood the chat |
| posts per sweep | 3 | a quiet hour arriving at once stays readable |
| dedupe | same bar + side | one message per setup |
| result stamp | `result_notified_at` | one outcome message per signal |

`_conviction` never says "low" for something it posted: clearing the floor is
"standard", 0.78+ is "high" — a message must not contradict its own label.

### Verified

- live run with a stubbed sender against the real feed: **3 entries** (BTCUSDT 15m,
  EURUSD 4h, GBPUSD 4h) with why/levels/strength, **2 results** graded from real
  candles; probe chat removed afterwards
- 6 new tests: stored as gradable signal, weak scores skipped, same bar not repeated,
  pair cooldown, message contents, result text
- `pytest`: **929 passed** · ruff clean

**Not verified:** a real Telegram delivery (no bot token in this checkout).

## 31. Every milestone gets its own message (2026-12-13)

§30 sent one result per signal, which quietly broke the case that matters most: a
trade that hits **TP1 and then TP2**. The TP1 message stamped `result_notified_at`,
so the TP2 message was never sent — the chat showed a half-win and went silent.

The fix is a state, not a boolean: `signals.result_state` records *which* milestone was
announced, and a message goes out whenever the graded state differs from it.

```
tp1     TP1 hit - take half, stop to entry     +0.50R
tp2     TP2 hit - full target                  +1.50R
tp1_sl  TP1 hit, then stopped at entry         +0.00R
sl      stopped out                            -1.00R
timed_out / not_filled                         (one message, then silence)
```

Coverage also widened from desk signals to **all non-demo signals**, so a card signal
that stops out is announced too — a stop is a stop whatever published it.

### Verified

- live run on the real DB with a stubbed sender: `tp1 → 1 message`, `tp2 → 1 message`,
  repeat `tp2 → 0 messages`; probe chat removed and stamps reset afterwards
- 2 new tests (TP1→TP2 both arrive and do not repeat; a stop is announced with its R)
- `pytest`: **943 passed** · ruff clean

ASCII-only labels (`-` not `—`) so the same text reads correctly in a chat, a log and a
Windows console.

## 32. Signal strength, measured instead of asserted (2026-12-13)

"Make the signals stronger" is not a code change, it is a measurement question. So
first a harness, then a floor.

### The harness

`scripts/measure_signal_quality.py` walks forward: for every pair and a spread of cut
points in the past it builds the context from bars **strictly before** the cut, runs the
real cycle, and grades the resulting proposal with `grading.grade_signal` — the same
grader that scores published signals. No look-ahead, no second opinion.

The cycle refuses `data_status="HISTORICAL"` by design (an offline feed must not be
analysed as live). A walk-forward slice is the opposite case — those bars *were* live at
the cut and all of them are closed — so the slice is labelled the way that moment looked.

### What it found (three samples, ~390 cut points, 200+ proposals each)

| cohort | win rate | E[R] |
|---|---|---|
| all proposals | 26–28% | −0.27 … −0.30 |
| score ≥ 0.65 | 29–31% | −0.22 … −0.28 |
| score ≥ 0.68 | 36–40% | −0.10 … 0.00 |
| **score ≥ 0.70** | 41–51% | −0.03 … +0.22 |
| **score ≥ 0.72** | **58–65%** | **+0.44 … +0.56** |

Every other gate I tried was noise by comparison: vote margin, independent-detector
count, regime alignment, `stop_atr`, tp2 R multiple — none of them separated winners
from losers, and several were constant in the sample. Score was the only monotone dial.

Caveats stated plainly: the windows overlap (20 cuts per pair), the sample is one market
period, and n at 0.72 is 26–31. This is directional evidence, not proof.

### What shipped

| surface | floor | why |
|---|---|---|
| profile `low` | 0.72 | cautious profile keeps margin above break-even |
| profile `medium` (default) | 0.70 | measured break-even |
| profile `high` | 0.66 | aggressive still clears the losing band |
| chart labels | 0.70 | a screen you are already watching |
| **Telegram posts** | **0.72** | notifications interrupt, so they take the strongest cohort |

### Two bugs the work exposed

1. **`/strategies/publish` analysed with different inputs than `/cycle`.** Publishing
   silently dropped `min_score`, `profile`, `style` and the measured family reliability,
   so the two routes could disagree about the same bar — `/cycle` reports a setup that
   clears your floor, `/publish` refuses it. Publish now runs exactly the cycle the
   caller asked for.
2. **A rejected proposal could still be drawn.** `scan._row` marked a row `drawable`
   whenever the decision was BUY/SELL and the prices existed — including proposals the
   engine had refused (`validated: false`) for being below its own floor. `drawable` now
   requires `validated is True`; the engine's verdict is not outvoted by a chart.

### Verified

- `pytest`: **951 passed** (3 new/updated: rejected proposals never drawable, desk-post
  floor, publish inputs)
- measurement reproducible: `PYTHONPATH=. .venv/Scripts/python.exe scripts/measure_signal_quality.py`
- live effect at the time of writing: 28 pairs → **0 drawable at 0.70**, 2 at 0.66, 5 at
  0.62. The floor is doing what it was measured to do; a quiet market now means a quiet
  desk rather than a stream of break-even setups.

**Open:** the sample is small and overlapping, so the exact floor is a judgement inside a
measured range (0.70–0.72), not a fact. It should be re-measured once a few hundred graded
live signals exist — `grading.track_record` can rank the same cohorts on real outcomes.

## 33. The backtest lab works, and replays all 99 strategies (2026-12-13)

Three separate faults made the page useless, and only one of them was the page.

### 1. The page sent prose where the API wanted an id

The rule-set `<Select>` was wired to `preset.rules` — the *description* line, e.g.
"EMA20/50 stack, RSI > 50, ATR stop ×1.5" — where the API's schema accepts exactly
`ema_pullback | box_breakout | macd_continue`. Every run answered
`400 Input should be 'ema_pullback', ...`. Selection is now keyed by `id`.

### 2. A signed-out session was shown a paywall

`/me` answers `401` and the plan hook turns that into an error, which `PlanGate`
treated as "no entitlement" — so a visitor who simply was not logged in was told
"Backtest lab is not in your plan" and pushed to a pricing page. `PlanGate` now
distinguishes the two: a 401 gets **"Sign in to open the …"**.

### 3. The lab only knew three hand-written rule sets

`services/strategy_backtest.py` replays the desk's real layer instead:

* **all 99 catalog strategies**, grouped by their 17 families (`GET /backtest/strategies`);
* for each sampled cut point it builds the context from bars closed **before** the cut,
  runs the unified cycle, and keeps the proposal this strategy argued for
  (`proposal.strategies` carries the voters) — the cycle is run whole because the
  confluence quorum needs every detector to vote, so isolating one would manufacture
  NO_SETUP instead of measuring the strategy;
* the proposal is graded by `grading.grade_signal`, the same grader that scores
  published signals;
* results are cached per `(strategy, symbol, timeframe, bars, samples, last closed bar)`
  for 15 minutes, so pressing Run twice costs nothing and a new candle invalidates it.

Reported: samples, filled setups, trades, wins/losses, total R, expectancy, max
drawdown, equity curve, the last ten setups, and a note naming the sampling step. A win
rate under ten graded trades is withheld rather than rounded up.

`run_cycle` gained `strategy_ids` on the way (threaded into `discover`, which already
supported it), so a future single-detector replay does not need a second pipeline.

### Verified

- live: `/backtest/strategies` → **99 strategies, 17 families**; the page renders the
  grouped selector and runs; `smc.bos` on BTCUSDT 15m returned 32 samples / 4 filled /
  −4R in ~25 s, and the rule mode returned a profit factor of 2.02 — both previously 400;
- `pytest`: **994 passed** (6 new: catalog, preset ids, both replays, unknown strategy,
  cache-per-bar) · ruff clean · `tsc --noEmit` clean.

**Not claimed:** a strategy replay is sampled (default 40 cut points, step ≈ 8 bars on a
400-bar window), not tick-by-tick; and it measures one strategy's participation in the
desk's cycle, not a standalone trading system.

## 34. "The chart has no signals" — it had four, the page could not say so (2026-12-14)

The desk was fine. Measured at the time of the complaint:

```
floor 0.70 → 28 pairs analysed, 4 drawable:
  USO 1h SELL 0.746 · EURUSD 5m BUY 0.738 · EURUSD 1h SELL 0.735 · GBPUSD 1h SELL 0.731
```

Three page-level faults hid that:

1. **The first sweep was cold.** The chart asked for `budget_seconds: 6`, and a cold
   backend needs ~28 cycles (~11 s). The response was 9 of 28 rows, all NO_SETUP — which
   on screen is indistinguishable from "there are no signals". The chart now asks for 14 s.
2. **The default pair had nothing.** The page opens on XAUUSD, which was CONFLICT /
   NO_SETUP at that moment. That is the honest answer for that pair, but an empty chart
   reads as broken.
3. **Nothing said where the setups were.** Now:
   * a gold dot on every rail symbol that carries a setup **on the timeframe you are
     watching**;
   * a chip in the header — `4 SETUPS · USO 1h` — that jumps straight to the strongest
     pair;
   * while pairs are still queued the sweep re-polls every 4 s instead of 20 s, so the
     labels appear in seconds after a restart, not after a minute.

### The label bug this exposed

On USO the trade levels sit inside a two-point range, so the five right-edge plates
(entry, SL, TP1, TP2, side) landed 3–4 px apart and stacked into an unreadable smear —
`data-position-tags="5"` while the screen showed nothing legible. `spreadTags()` now
pushes colliding plates apart by one plate height while keeping their order, so above
still means above.

Measured after the fix (XAUUSD 15m): plate gaps `22, 13, 19, 20` px, all five readable.

### Verified

- `curl` sweep: 28 rows, `pending 0`, 4 drawable at 0.70
- chip click → USO 1h → 5 position tags; header shows the instrument and timeframe
- plate spacing measured in the DOM, not eyeballed: minimum gap 13 px
- `pytest`: **1003 passed** · `tsc --noEmit` clean

**Still true:** the chart only labels setups at or above the measured 0.70 floor (§32).
When nothing clears it, the chart is empty and says how many pairs do have one — that is
the desk being honest, not being broken.
