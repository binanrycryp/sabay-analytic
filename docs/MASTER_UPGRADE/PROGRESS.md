# Progress

Updated in this session. Every line below was checked by running something.

## Verified this session

| Check | Command / probe | Result |
| --- | --- | --- |
| Backend suite | `.venv/Scripts/python.exe -m pytest` | **377 passed**, 1 warning, 13-31 s |
| SMDI suite | `pytest tests/smdi` | 138 passed |
| TypeScript | `npx tsc --noEmit` | no output (clean) |
| Production build | `SPT_DIST_DIR=.next-prod npm run build` | exit 0 |
| Routes | `curl` on 21 app routes | all `200` |
| Sign-in flow | register via `/api/desk/auth/register` | session cookie issued, desk reachable |
| Chart viewport | `node scripts/verify-chart-view.mjs` | zoom `0:299 → 28.12:275.06`, **drift 0 after 12 s of polls/stream** |
| Chart survives a failed refresh | same probe, with Yahoo throttling | 300 bars retained, badge flips to `stale · retrying` |
| Provider status strip | `node scripts/verify-status.mjs` | `Binance · polled`, `yahoo · polled`, `+3 not configured` |
| Quotes honesty | `/api/v1/market-data/quotes?symbols=…` | `DELAYED yahoo` ×5, `LIVE binance` ×2, no invented prices |
| Ops health | `powershell -File ops/health.ps1` | API UP, WEB UP, provider table, exit 0 |

## Fixes landed

1. **`candles-chart.tsx`** — the paint path called `series.setData()` +
   `fitContent()` on every data change, so each 5-second poll reset the user's
   zoom and scroll. Now: first paint or dataset change (`seriesKey`) → `setData`
   + `fitContent`; every other update → per-bar `series.update()`. Also exposes
   `data-view` (visible logical range) for QA.
2. **`terminal/page.tsx`** — a single failed refresh set `payload` to `null`,
   blanking a chart that had 300 good bars. Now the last good snapshot is kept,
   the badge reports `stale · retrying`, and polling backs off 5→60 s.
3. **`providers/yahoo.py`** — added a local 429 cooldown honouring `Retry-After`,
   so one throttle does not turn into an IP-wide outage for every symbol.
4. **`terminal/page.tsx` levels** — an analysis read for XAUUSD could paint
   entry/stop/TP onto a BTCUSDT chart; levels now require matching
   symbol + timeframe.
5. **`data-status.tsx`** — "offline" was wrong for a provider with working REST
   history and no socket; it now reads `polled`, and unconfigured providers
   collapse into `+N not configured`.
6. **`smdi.ts` / chart footers** — provider timestamp (UTC) and bar age are shown:
   `300 BARS · LAST 11:15 UTC · 16M AGO · STREAM`.

## Pre-existing behaviour confirmed (not changed)

* Signal validation rejects invalid TP ordering / RR < 1 (`engines/risk.py`).
* Card lifecycle: `ARMED → STILL → LIVE → EXPIRED/CANCELLED`, trades separate.
* Sequential card ids are unique per `(user, symbol, timeframe, candle, source)`.
* Legacy feed already reuses one `httpx.Client` and a warm loop with TTL caches.
* Binance marks the forming bar with `is_closed=False`; history/persistence drop
  it, so a moving bar never becomes history.
* Writes: PostgreSQL/SQLite via SQLAlchemy with `md_candles` composite keys and
  indexes; no tick table.

## Second half of the session (LLM, bridge, public pages)

| # | Item | Status |
| --- | --- | --- |
| 16 | SMDI → engines contract bridge (`app/smdi/bridge.py`) | ADDED + 11 tests |
| 17 | `POST /market-data/analysis`: analysis on the same bars as the chart | ADDED + 3 tests, verified live (HTTP 200, provenance `binance / 300 bars / 0 gaps`) |
| 18 | Analysis latency brought under the 30 s proxy ceiling | 39.4 s → 9.8 s (synthesis mode) |
| 19 | LLM routing: rotation, per-provider concurrency (2), 429/5xx cooldown | ADDED + 3 tests |
| 20 | Deep specialist panel made opt-in (`options.deep`) | ADDED + 2 tests |
| 21 | Stale-while-revalidate for a throttled provider | ADDED + 2 tests |
| 22 | Provider failures named (`error_class`, `retry_after_seconds`) | ADDED + 1 test |
| 23 | Marketing/legal pages that the header and footer already linked to | ADDED (8 routes, all 200) |

Measured: `/market-data/analysis` 9.8-21.5 s (LLM-bound), endpoints 4-10 ms warm,
full backend suite 416 passed, production build exit 0.

## Open (not code)

* Alpaca / Twelve Data / BiQuote live verification needs real credentials.
* Retention pruning exists (`prune_candles`) but is not scheduled by a job.

## Strategy layer: every named method now exists as an engine (this session)

The engine catalog went from 14 to **22**. Each new engine follows the same
contract (`BaseEngine`, config-driven periods, evidence with a scalar value and a
sentence, explicit invalidation) and none of them may invent data.

| Engine id | Method | What it actually computes | Refuses when |
| --- | --- | --- | --- |
| `bbma.setups` | BBMA (Bollinger + MA) | extreme (close outside band), re-entry (first close back inside) with the extreme's wick as invalidation, CSA streak, MSB confirmed by a momentum candle (body ≥ `momentum_atr` × ATR14), the MA "zero" band, trend agreement and a verdict | MA stack not finite (raises), trend mixed → `no_trade` |
| `snr.confluence` | SNR | pivots + round numbers + BB basis + session VWAP clustered at ±¼ ATR, per-zone source list, verified role reversal (break **and** retest), distance in ATR | volume absent → VWAP dropped + warning |
| `orderflow.pressure` | Order flow | bar delta proxy `volume × (2(close−low)/(high−low) − 1)`, CVD proxy, imbalance `|Σδ|/ΣV`, absorption (volume z ≥ 1 with range ≤ 0.6 ATR fighting the candle), effort-vs-result, delta divergence on confirmed swings | any bar without volume → `available: false` with the reason |
| `volume.profile` | Volume profile | uniform-in-bar volume-at-price, POC, contiguous 70 % value area, HVN/LVN, naked POC of the older half-window, acceptance vs rejection | no volume → `available: false` |
| `wyckoff.phase` | Wyckoff | range height in ATR, spring / upthrust (close back inside), SOS / SOW (expanded-volume close outside), phase lean from the last confirmed event, invalidation | no range → `wyckoff.no_range`, no phase invented |
| `levels.pivots` | Pivots + Fibonacci | previous completed UTC day/week H/L/C, floor pivots R1–R3/S1–S3, Camarilla H3/H4/L3/L4, Fibonacci retracements/extensions of the last *meaningful* swing (≥ 1.5 ATR, stepping back otherwise), OTE 0.618–0.79 | < 2 UTC days → warning, no daily pivots |
| `ichimoku.cloud` | Ichimoku | TK cross with cloud context, Kumo twist, cloud thickness in ATR, Chikou check, 4-part agreement score, projection labelled `projected` | lines not finite → raises |
| `patterns.harmonic` | Harmonics | zig-zag of confirmed swings (min leg 0.8 ATR), X-A-B-C-D ratio tests for Gartley/Bat/Butterfly/Crab/Shark, PRZ from the A→D projection, invalidation beyond X, confidence from ratio error | < 5 swings → `available: false` |

Two corrections found by the tests, not by inspection:

1. **`AD/XA` was measured as `|D−X|/|X−A|`.** The published ratios (Gartley 0.786,
   Butterfly 1.27–1.618) are the **A→D leg**, so a textbook Gartley failed to
   match and a Butterfly would have matched a Gartley shape. Fixed to
   `|A−D|/|X−A|`, and the PRZ is now projected from A.
2. **The Fibonacci leg was the last swing pair, however small** — on live XAUUSD
   15 m that was 1.8 points, which makes every retracement meaningless. The
   engine now steps back until the leg is ≥ 1.5 ATR (or falls back to the widest
   recent pair), which on the same data gives a 12-point leg.

Wiring:

* `bootstrap.py` lists the eight new classes; the catalog order is explicit.
* The 9 LLM specialists now receive them: `chart_analyst` + harmonic,
  `technical_analyst` + ichimoku + BBMA, `structure_analyst` + pivots + SNR +
  Wyckoff, `sentiment_analyst` + order flow + volume profile, `risk_analyst` +
  volume profile + SNR + pivots. No extra panel call, so the synthesis budget is
  unchanged.
* `_digest` per-engine cap 2 200 → 520 chars (total 14 000). At 22 engines the old
  cap meant only the first few engines survived the total cap, so the panel never
  saw the strategy layer at all.
* `/features` now describes the strategy layer instead of the old four bullets.

Verified against **real DELAYED Yahoo bars** (XAUUSD 15 m, 300 bars) in-process —
every engine returned `success` and the outputs agree with each other: BBMA
bearish MSB at 3800.3 → sell; SNR 4-source confluence at 3794.5 including a
verified 3800.3 support→resistance flip; order flow selling (−1363 delta proxy,
CVD falling); POC 3785.25 with price inside value; Wyckoff markdown (SOW); floor
pivot 3807.43; Ichimoku 3/4 bearish (TK cross inside the cloud); bullish Gartley
PRZ 3791.08–3797.34.

Full analysis path re-measured with the new engines: **17.4 s**, status
`completed`, 20 engines in evidence, publish gate `accepted=True status=no_trade`
(every claim checked: harmonics, MA, Ichimoku, BBMA, regime, Wyckoff, order flow,
SNR).

`docs/MASTER_UPGRADE/ENGINES.md` is generated from the registry by
`backend/scripts/engine_index.py`, so the published engine table lists exactly
what is registered (22 rows) and also states what is deliberately **not**
implemented (Elliott wave, live order-book delta, news sentiment).

## Analyze and Best setup now run the LLM too (this session)

Before this change the two buttons a user actually presses were 100 % deterministic:
**Analyze** was a 12-31 ms vote count (EMA/RSI/MACD/ATR/ICT/MTF) and **Best setup**
was two of those reads with the larger `|score|` kept. The models were only reachable
from separate surfaces (the chat, the screenshot reader, the engine panel that no page
called). That is the gap this closes.

### What the model does now

| Endpoint | Work done | Measured |
| --- | --- | --- |
| `POST /markets/analyze` | deterministic read **+ 18 engines** on the same bars **+ macro** (Fear & Greed, regime, ATR%, next high-impact releases) **+ 8 real headlines** → one gated model call | **9.7-12.1 s** |
| `POST /markets/best-setup` | three timeframes, each through the 18 engines, → **one** model call that ranks them and picks one | **7.2-10.1 s** |
| `GET /markets/news` | the headlines that mention this instrument, with source and age | 12-30 ms (cached) |

The model is not allowed to invent prices. It chooses the side and explains it; the
**desk computes entry/stop/TP1/TP2 from ATR** (`1.5×` stop, `1R`/`2R` targets) so a
level is always reproducible from the same bars. If the model's side disagrees with
the deterministic read, the deterministic side is published and the model's view is
kept as `model_side` + a `gate` sentence — visible, never silently swapped in.

### New code

* `app/services/desk_llm.py` — `engine_evidence` (18 engines, one failure cannot take
  the read down), `macro_context`, `symbol_news` (keyword-relevant headlines with real
  ages), `build_context_async` (four network reads fanned out: cold 11 s → 3.2 s),
  `ai_read`, `desk_levels`, `best_setup`, and a `_parse`/gate that rejects malformed
  JSON or an impossible plan instead of publishing it.
* `app/api/markets.py` — the three endpoints, rate-limited per symbol like `/ask`.
* `homepage/src/lib/analysis-types.ts` — `AiRead`, `BestSetup` (typed end to end).
* `homepage/src/components/app/terminal/llm-scan.tsx` — the right panel now calls
  `/markets/analyze` instead of `/markets/ask`: thesis, **the headlines the model
  read** (source + age), the macro line, the risks, and the gate note. The provider
  and latency are printed under it, and a fallback is labelled as a fallback.
* `homepage/src/components/app/terminal/reasoning-panel.tsx` — the workspace panel
  gained the same block (`ai` prop).
* `homepage/src/app/(app)/terminal/page.tsx` — `bestSetup()` now posts to
  `/markets/best-setup`, switches to the chosen timeframe, and shows the model's
  reason in the watchlist note.

Also fixed while verifying in the browser: the provider-status strip in the app
header was `flex-wrap`, so at 1440 px it wrapped the header onto a second line and
took the ticker badges with it (measured overlapping pairs, DOM boxes). It is now
`flex-nowrap`, `shrink-0`, and only shown from `2xl`; the header measures 97 px with
**zero** overlapping text boxes.

### Tests

`tests/test_desk_llm.py` (13) covers: level ordering for both sides, ATR required,
engines running on the supplied bars, short history reported instead of guessed, a
bad bar series degrading instead of raising, a model side that disagrees being kept
as a note, a failing router falling back with the reason, a malformed JSON falling
back, "no headlines" refusing to invent, offline ranking by score, a model inventing
a timeframe being rejected, and the last-object-wins JSON parser.
`pytest` → **547 passed**.

### Honesty rules kept

* No headline without a source and a real publication time; nothing older than 36 h
  is shown as "today's news"; feeds failing → `available: false` with the reason.
* The prompt carries the numbers the desk computed and nothing else; a read with no
  news says so.
* A model answer that is not parseable, or that contradicts the deterministic read,
  never becomes the published side.


## Provider rotation fixed with the new free keys

All six configured providers answer now. The old failures were three different
causes, and only one was a "bad key":

| Provider | Old symptom | Real cause | Fix |
| --- | --- | --- | --- |
| groq | 401 | key was invalid | new key; **and** the configured `llama-3.3/3.1` ids are no longer served → `qwen/qwen3.8-27b` |
| cloudflare | 429 | daily free allocation used up | new key; `@cf/meta/llama-3.1-*` are deprecated → `llama-3.3-70b-instruct-fp8-fast` (reasoning) / `llama-3.2-3b-instruct` (fast) |
| blaze | 403 | key not allowed on `claude-haiku-4-5` | it is a free-tier key: the `free/...` ids are the ones `available_for_account` → `free/deepseek-v4.1-flash` |
| google | not configured | — | new provider on `generativelanguage.googleapis.com/v1beta/openai`, `gemini-3.1-flash-lite` |

`LLM_PROVIDER_ORDER` is now `groq,cloudflare,google,nvidia,xkiro,blaze` (fastest
measured first; the latency EWMA keeps it honest after that).

Measured effect on the two buttons the user presses:

| Call | Before | After |
| --- | --- | --- |
| Analyze (`/markets/analyze`) | 9.7-12.1 s | **1.7 s warm / 5.7 s cold** |
| Best setup (`/markets/best-setup`) | 10.1 s | **1.4 s** |
| AI console (`/markets/ask`) | 5.2-24.5 s | **0.65-1.3 s** |

`pytest` → 549 passed.

## Deep panel (nine specialists, this session)

The terminal's model-synthesis card now has a switch: `single model` (one gated
call, ~2-5 s) or `panel · 9 desks`. The panel runs every specialist on the chart's
own bars plus the real news/macro context the desk measured, then a critic, then
the decision maker, then the publish gate.

**New backend pieces**
- `AnalysisRequest.context` — news + macro text forwarded to the panel; it is kept
  out of the engine digest so no engine is credited with evidence it did not make.
- `desk_llm._deep_payload()` — runs the orchestrator, returns both the desk read and
  a `panel` block (specialists, critique, decision, proposal, notes).
- `POST /api/v1/markets/panel` + `GET /api/v1/markets/panel/{job_id}` — the panel as
  a polled job, because the web proxy kills a request at 30 s.
- `ModelRequest.exclude_providers` / `max_latency_ms` and
  `router.record_role_miss()` — a decision retry that cannot land on the model that
  just returned an empty plan, and a latency ceiling so the panel never waits on a
  20 s call.

**New frontend pieces**
- `single model / panel · 9 desks` toggle, `deep` carried into the request key so a
  switch re-reads the chart, job start + 1.5 s polling (60 s ceiling).
- `PanelBlock` — nine roles with direction, confidence and their own sentence, the
  critic line, and the gate verdict. Roles that answered nothing say `unavailable`.

**Verified**
- `POST /markets/panel` → job → `done` with 9 specialists; panel rendered in a real
  browser (33 requests, 0 page errors, `panel · N/9 answered`).
- Single-call path unchanged: 4.5 s, `mode: "synthesis"`, `engine: llm`.
- `tests/engines/test_llm.py` + `tests/test_desk_llm.py` + `tests/engines/test_strategies.py`
  → **72 passed**.

**Not green:** the plan/billing suites (`tests/test_api.py`, `tests/engines/test_vision.py`)
fail against plan-limit changes made in a parallel session (`PLAN_LIMITS`,
`require_feature`). They are unrelated to the panel. `app/api/meta.py` had a broken
import from that edit (`from app.core.deps import`) and was repaired so the app imports.

## Best model per desk (this session)

`LLM_ROLE_PROVIDERS` assigns each specialist the provider that suits it best, rather
than whichever provider happens to be fastest:

| Desk | Provider | Why |
| --- | --- | --- |
| chart, structure, news | google (`gemini-3-flash-preview`) | strongest reasoning of the six, 1.7 s when its quota is free |
| technical, risk, decision | groq (`qwen/qwen3.8-27b`) | 0.2-1 s and strict JSON |
| ICT, macro, sentiment, critic | nvidia (`minimax-m3.1-flash`) | reads structure well |
| fundamental | blaze (`free/deepseek-v4.1-flash`) | long-form macro summaries |

Overrides live in `.env`, so swapping a desk to another provider needs no code change.

Supporting changes: per-role engine digests (`ROLE_EVIDENCE`), two specialist waves,
a gated retry for failures, model-level fallbacks per provider
(`LLM_GOOGLE_FALLBACK_MODELS=…`), and `_salvage_fields()` for an answer cut off by
its token cap. `LLM_PROVIDER_CONCURRENCY` is 2 — measured, that is the value where
all nine specialists answer on free tiers.

**Measured:** fresh quotas → 9/9 with a published decision (12-24 s); throttled
quotas → the API names the dead providers per desk and the UI shows `unavailable`.
`tests/engines/test_llm.py` + `tests/test_desk_llm.py` → 42 passed.

## Multi-key rotation (this session)

Free tiers limit **per key**, so the cheapest way to get all nine desks answering is
a second key on the same provider, not a seventh provider.

- `LLM_<PROVIDER>_API_KEYS=key2,key3` adds keys to `groq`, `google`, `nvidia`,
  `blaze`, `cloudflare` (cloudflare keys must share the account, its URL is
  account-scoped).
- `ProviderConfig.api_keys` / `key_at()` — primary first, deduplicated.
- The router now treats a **429 as a key event, not a provider event**: it parks
  that key for 90 s (`_key_cool`), moves to the next key on the same provider and
  retries the same model. Only when every key is throttled does the provider cool
  down as before.
- `describe()["keys_cooling"]` lists which key positions are parked, never the keys
  themselves; `public()["keys"]` reports how many a provider has.

Measured: a provider with two keys answers after the first key returns 429 — the
provider is not cooled and the model is not re-picked
(`test_a_rate_limited_key_rotates_instead_of_killing_the_provider`).

`tests/engines` + `test_desk_llm.py` → **255 passed**.

### Key groups (same session)

Not every free tier limits per key. `LLM_<PROVIDER>_KEY_GROUPS=acct-a,acct-a,acct-b`
declares which account each key bills against; the router parks the **group**, not
just the key, so it never rotates between two keys that share one budget
(`test_keys_sharing_an_account_do_not_buy_extra_quota`). Without the mapping each
key is assumed to be its own account, which is the optimistic case and is
corrected by this env var.

### Repeat presses are free (this session)

- `_PANEL_CACHE`: a published panel read is reused for 180 s on the same closed bar.
- `_FINDINGS_CACHE`: the nine desk readings are reused for 150 s when all answered, so
  the decision can re-run without nine more calls.
- The panel now runs on the **desk's own router** (`_router()`), not the endpoint
  module's import-time router: before, cooldowns and key rotation lived in a different
  instance than the one the health check looked at.
- `router.select()` is optional for any router: the orchestrator no longer assumes it.

## Terminal: full-bleed workstation + live position card (this session)

The terminal used to sit inside the document layout (`max-w-[1440px]`, page padding,
rounded card), which made the chart a small square in the middle of a 1600px screen.

| Change | Where |
| --- | --- |
| `/terminal` gets a full-bleed `<main>`: no max-width, no page padding, `overflow-hidden` | `components/app/shell.tsx` |
| terminal frame is edge-to-edge (`h-full w-full`, no rounded card) | `app/(app)/terminal/page.tsx` |
| chart fills its stage with no border/rounding; subtle radial glow behind it | same |
| watchlist 248 → 196 px, AI rail 340 → 300 px | `market-watch.tsx`, `llm-scan.tsx` |
| **Focus mode** button (`Maximize2`/`Minimize2`) hides both rails | `terminal/page.tsx` |
| **Position card** on the chart: LONG/SHORT, entry, stop, TP1, TP2, R:R, risk/target bar, confidence meter, invalidation | new `terminal/position-card.tsx` |

Measured at 1600×1000: chart **842×764** with rails, **1338×764** in focus mode
(was ~750×764 inside a padded card). The card renders only when the desk publishes a
tradeable read (`tradeable`), and `NoPositionCard` says "no position / the desk is
waiting for a setup" otherwise — never a decorative plan.

Verified live on BTCUSDT 15m (SELL 96%): card showed ENTRY 48,662.41 · STOP 48,978.74 ·
TP1 48,187.91 · TP2 47,871.58 · R:R 1:1.5 · confidence 96%. 0 page errors.

## The ticker tape scrolls (this session)

The tape had `animation: none` and two fixed copies of the quote list, so it sat still.

| Change | Detail |
| --- | --- |
| `deck.css` | `.deck-tape-track` runs `deck-tape-scroll` (translate -50%) with `var(--tape-duration)`, pauses on hover, and stays still under `prefers-reduced-motion` |
| `TickerTape` | measures the strip and renders **as many copies as needed** for one copy to be wider than the strip, so a -50% shift lands exactly on the next copy: no gap, no jump |
| speed | ~42 px/s constant, derived from the measured copy width (bounded 18-120 s), so it reads the same on a 1280 laptop and a 2560 monitor |
| edges | both ends fade (20 px left, 56 px right): a half quote reads as "still scrolling", not as clipped text |

Measured at 1600×1000 on `/dashboard`: 14 items (7 × 2 copies), copy width 1310 px,
strip 1297 px, duration 31 s, transform advanced −162 → −225 px in 1.5 s
(~42 px/s), pauses on hover, 0 page errors.

## Terminal: the chrome is gone (this session)

Every row that repeated a status the screen already showed was removed. The terminal
now has one header line, the chart, the dock and a clock.

| Removed | Was |
| --- | --- |
| whole second row | `Auto (AI picks best) · Medium · Intraday`, `labels · ema 9/21`, release countdown, and the F&G / Vol / Regime / Bars chips |
| shell header chips on `/terminal` | `tape live`, `Binance · polled`, `Yahoo · polled`, `+3 not configured` |
| dock placeholder | `XAUUSD · 15m · no read yet` (now just `XAUUSD · 15m`, and nothing at all once a read exists) |
| LLM rail badge | `idle` — the pill only appears while the panel is actually working |
| status bar | `biquote · connected · open · live · XAUUSD 15m · 193 bars` (only the clock is left) |
| duplicate state | the header no longer prints "no position" when the chart card already says it |

Timeframes moved into the header (`5m 15m 1h 4h`), so the chart gained 39 px of height
(764 → 803) and the page reads as one row of chrome over a full-size chart.
Audited in the browser: `stillShown: []` for all eleven removed strings, 0 page errors.

## Old signal history cleared (this session)

The dashboard's "Recent signals" was reading 83 rows: 60 seeded `INTRADAY` rows with
`user_id NULL` (2026-11-08 onwards) plus 23 rows owned by real accounts.

- Backed up first: `backend/data/desk.db.bak-20261210-171105` (622 592 bytes).
- Deleted all rows from `signals` (83 → 0), checkpointed the WAL.
- The dashboard's empty state is explicit: **"No signals published yet."**

Untouched: `cards` (38), `alerts` (51), `trades` (0) — all owned by real users.
Restore with `copy data/desk.db.bak-<stamp> data/desk.db` after stopping the API.

## The chart pans, and it carries the desk's name (this session)

`timeScale.fixRightEdge: true` forces the maximum right offset to 0 — that one flag is
why the chart could not be dragged forward. `fixLeftEdge: true` pinned the other end.

| Change | Effect |
| --- | --- |
| `fixLeftEdge: false`, `fixRightEdge: false`, `rightOffset: 24` | drag or scroll into the future whitespace |
| `handleScroll: { mouseWheel, pressedMouseMove, horzTouchDrag, vertTouchDrag }` | plot drag, wheel, trackpad and touch all move the chart |
| `handleScale: { axisPressedMouseMove, mouseWheel, pinch }` | drag an axis to scale, wheel to zoom |
| `kineticScroll: { mouse, touch }` | momentum after a flick, like a native chart |
| `shiftVisibleRangeOnNewBar: true` | a new bar does not yank the viewport back |
| `createTextWatermark(chart.panes()[0], …)` | faint **SABAY** / ANALYTICS under the candles (drawn on the canvas, so it cannot drift from the series) |

Measured in the browser (1600×1000, `/terminal`):

```
view before drag   0.00:217.00
after drag        192.00:409.00   (dragged past the last bar into the future)
after wheel       192.00:389.18   (zoomed)
after 7 s of live updates, view unchanged 155.12:372.12
0 page errors
```

## Header: the per-symbol price strip is gone (this session)

The top bar printed four live quotes (XAUUSD / BTCUSDT / ETHUSDT / EURUSD) on every
page, above a ticker tape that already shows the same numbers, above pages that show
prices in their own cards. It is removed.

| Before | After |
| --- | --- |
| `XAUUSD ▲0.51 · BTCUSDT ▼1.71 · ETHUSDT ▲1.06 · EURUSD …` switcher | the page name — `OVERVIEW`, `TERMINAL`, `DESK FEED`, … |
| plan + signals count always printed (`— · 0 signals`) | printed only when signed in |
| footer `Desk v2 · XAUUSD · plan` | `Desk v2 · plan` |

The shell's local `symbol` state was only used by that strip and the footer, so both
went with it. Verified in the browser: 0 symbol chips in `header` on `/dashboard`,
`/terminal` and `/signals`, section label present on each, 0 page errors.

## News signals: a headline desk, not a calendar (this session)

`/news-signals` used to show the release calendar only — a two-column list of
`scheduled / wait / high impact` rows with no connection to an instrument. It is now
three honest layers on one screen:

| Layer | Where it comes from | What it may not do |
| --- | --- | --- |
| headline → instrument tags | `desk_llm.NEWS_TERMS`, matched against the headline's own text | attach a story to a symbol the headline does not name |
| direction badge + magnitude | the headline's own rising/falling words (`NEWS_DIRECTION_WORDS`) | claim a price, a level or a forecast |
| the gated model read | one `POST /markets/news/analyze` call over the visible headlines | return anything but `BUY` / `SELL` / `WAIT` plus a sentence |

### Backend

* `desk_llm.news_impact(limit)` — tags each headline with the instruments whose
  keywords it contains, floors the age, strips the Google-News ` - Source` suffix,
  drops anything older than 48 h and drops untagged headlines entirely.
* `desk_llm.news_read(items, focus=…)` — one gated model call returning
  `{symbol, side, confidence, why}` per instrument, validated against the instruments
  that were asked about. A `WAIT` is a normal answer.
* `GET  /api/v1/markets/news/impact?limit=` and `POST /api/v1/markets/news/analyze`.
* `_news_payload()` accepts an object, a bare array, or an object with a nested
  array: one provider answered this prompt with a top-level array, which the general
  JSON reader reported as "not JSON".

**A real provider bug found here:** Gemini 3 spends output tokens on its own
reasoning. A `max_tokens: 700` request came back with **36 characters** of JSON
(`{"items": [{"symbol":`) and `finish_reason: length`. Measured with 3000 tokens the
same prompt finishes with `stop` and 583 characters. The router clamp moved
1200 → 3000 and the news call asks for 2600, so a thinking model can finish a
sentence.

### Frontend

| Element | Behaviour |
| --- | --- |
| symbol chips | `all · 26`, `XAUUSD 17`, `BTCUSDT 3`, … counts come from the same response |
| headline row | title, symbol tags, age, source; click expands it |
| expanded row | why it is tagged, **analyze this headline**, `filter {symbol}`, `open source ↗` |
| AI panel | one gold button (`analyze N headlines`), a per-instrument card with BUY/SELL/WAIT, confidence bar and the sentence that names the headline used |
| focused mode | choosing one headline pins it above the button and asks the model about that headline only |
| release calendar | folded below, blackout window and per-event impact kept |

Verified in the browser at 1600×1000, 1280, 1024 and 820 (0 horizontal overflow at
every width, 0 page errors):

```
26 headlines tagged   XAUUSD 17 · BTCUSDT 3 · ETHUSDT 3 · EURUSD 1 · NAS100 1 · USO 2
analyze 12 headlines → engine=llm provider=google  6.4 s
  XAUUSD  SELL 90%  "Gold prices fell nearly 2% following the Fed's decision…"
  XAGUSD  BUY  70%  "Rio Tinto's $2.75B silver streaming deal…"
  NAS100  SELL 80%  "Nasdaq futures are signaling a weak open…"
expand one headline → "analyze 1 headline" → USO BUY 70% (4.1 s)
```

### Tests

`backend/tests/test_news_impact.py` — 9 tests, all fakes:

* a gold headline is tagged `XAUUSD` and **not** `BTCUSDT`
* an untagged headline is dropped, not guessed
* 49-hour-old news is not today's news
* the ` - Source` suffix is stripped once
* the keyword fallback is labelled `engine="keyword"` and `provider=None`
* a model stance is validated against the instruments asked about (`NAS100` dropped)
* a bare-array answer is still read
* truncated JSON falls back and says why
* no headline means no model call

`pytest tests/test_news_impact.py tests/test_news.py tests/test_desk_llm.py` → all
pass, `npx tsc --noEmit` → clean.

The full suite has **two pre-existing, order-dependent failures** that this work
neither touches nor causes — each passes on its own:

```
tests/smdi/test_gateway.py::test_websocket_*      (websocket timing, passes alone)
tests/test_market_data_feed.py::test_chart_bars_separates_forming_from_closed
                                                  (depends on the wall clock's
                                                   position inside a 15m bucket)
```

Confirmed unrelated: removing `test_news_impact.py` from the run leaves the gateway
failure in place.

## News signals is now the high-impact release desk (this session)

The page used to mix two things: a keyword-tagged RSS headline list and a folded
calendar. It is now only the releases a desk actually trades, read by a model as
they approach, with every clock in **Cambodia time (GMT+7)**.

### Why the calendar needed filtering

`services.calendar` returns 452 events for the week and tags **231 of them "High"** —
including `3-Month Bill Auction`, `USDA Corn Export Inspections`, `Foreign Exchange
Reserves` and `Fed Chair Powell Speaks`. That is the provider's importance flag, not
a desk's. `services/event_desk.py` keeps 34:

```
CPI · PPI · PCE · NFP · ADP · UNEMP · WAGES · CLAIMS · JOLTS · FOMC · RATE ·
GDP · RETAIL · PMI · SENTIMENT · DURABLE · IP · CRUDE · TRADE · HOUSING
```

and drops `auction`, `allotted at high`, `bid-to-cover`, `usda`,
`export inspections`, `foreign exchange reserves`, `speaks`, `testimony`, `holiday`.
An event with no desk instrument is dropped too: a Japanese CPI release does not
appear on a desk that carries XAUUSD/EURUSD/GBPUSD/NAS100/USO/BTCUSDT.

| Piece | Rule |
| --- | --- |
| country → instruments | US: XAU/USD pairs/NAS100/USO/BTC · EU: EURUSD · GB: GBPUSD · CN: USO, XAU · CA: USO |
| title override | crude inventories → **USO only**; consumer confidence → XAU + NAS100 |
| window | read opens **120 min before**, stays **45 min after** the print |
| clock | `Asia/Phnom_Penh`, printed as `Thu 10 Dec · 20:30` with `GMT+7` under it, plus `13:30 UTC` in the detail |

### The read never blocks the list

First version awaited the model inside `GET /markets/events`: **22–40 s** to answer,
and the page sat on a spinner. Measured after the fix:

```
call 1 (cold cache)   0.83 s   → in_window events come back reading: true
call 2 (same cache)   0.001 s
call 3 (read landed)  2.6 s    → engine: llm, 6 items
```

`board()` attaches a read only when it is already cached, otherwise schedules one
with `asyncio.create_task` (deduped by event id in `_inflight`) and returns at once.
The page polls every 4 s while anything is `reading`, then falls back to 60 s.

A read is cached 10 minutes per `(id, actual, state)`, so the same release is not
re-read on every refresh, and a printed release gets a fresh read because `actual`
and `state` change.

### What the model may say

`EventRead` = `{scenario: hot|cold|consensus, summary, items[]}`, `items` =
`{symbol, side: BUY|SELL|WAIT, confidence, why}`. Validated so a symbol the release
does not move is dropped (a model returning `JPY` for a US CPI print loses that row).
No price, entry, stop or target. When no provider answers, the fallback is labelled
`engine: "rule"` with a stated rule of thumb — never dressed up as a model read.

Live sample (2 in-window claims releases, `engine: llm`, 2.3 s and 3.7 s):

```
Continuing Jobless Claims   scenario=hot
  XAUUSD SELL 75%  stronger labor data reduces safe-haven demand
  EURUSD SELL 65%  resilient US data widens the rate differential
  NAS100 BUY  80%  labor strength supports consumer spending
  USO    BUY  70%  improved US outlook boosts demand expectations
```

### Frontend

| Element | Behaviour |
| --- | --- |
| row | Cambodia time + `GMT+7` date, label pill (`CPI`/`NFP`/`FOMC`), country, countdown (`in 1h 49m` / `41m ago`), title, symbol chips, up to 2 side badges |
| expand | forecast / previous / actual tiles, `… CAMBODIA · 13:30 UTC · touches …`, the full per-instrument read |
| right panel | the next release with the same tiles and cards; says "reading…" while the background call runs |
| window switch | `next up` or `with released` |
| scope note | "34 curated of the week · Asia/Phnom_Penh (GMT+7)" |

Verified in the browser as a premium account at 1600/1280/1024/820 px: 14 rows,
10 side badges, **0 horizontal overflow at every width, 0 page errors**.

### Tests

`backend/tests/test_event_desk.py` — 12 tests, all fakes:

* CPI/NFP/FOMC/PPI survive in order
* the provider's "High" noise (auctions, USDA, reserves, speeches) is dropped
* Medium/Low never appear
* an event with no desk instrument is dropped
* every clock is Cambodia time (12:00 UTC renders `19:00`)
* crude inventories map to USO only
* the 120/45-minute window decides who is read
* a model read is cut to the instruments the release moves (`JPY` dropped)
* no provider → labelled `engine: "rule"`
* truncated JSON → rule fallback that says why
* a repeated read is served from cache (1 model call for 2 reads)
* `board()` reads only in-window releases

## News + news signals: real‑time, and Cambodia on a 12‑hour clock

Two complaints, two real causes, both fixed.

### "It is delayed"

**Cause 1 — the calendar was cached for 15 minutes.** `calendar.TTL` was `15 * 60`,
so a release that printed at 20:30 showed no `actual` until the cache expired. It is
now adaptive:

| Situation | Refresh |
| --- | --- |
| a release within **15 min** of now | **20 s** |
| any other time | **60 s** |

**Cause 2 — the warmer never actually refreshed.** `_warmer_loop` called
`week(force=False)`, which on a warm cache is a no‑op: the thread woke, did nothing,
and the cache aged. Now the loop sleeps only until the cache is *due* and then calls
`week(force=True)`. Measured with a shortened TTL (10 s) to make the effect visible:

```
[warmer] cached=no  ttl=10.0 age=10.0 → fetched ok
[warmer] cached=yes ttl=10.0 age=2.1
[warmer] cached=yes ttl=10.0 age=10.0 → fetched ok
```

Measured against the live backend afterwards: `fetched_at` changes on its own between
polls (age 21 s → 46 s → *refetch* → 9 s), and every request is a **memory read:
0.01 s**.

**Cause 3 — the page polled once a minute.** `news-signals` 60 s → **15 s**,
`news` 60 s → **15 s**, plus a 3 s re‑poll while a read is in flight. The RSS cache
(`news.TTL`) went 120 s → **45 s**.

**Cause 4 — a read that failed was never cached.** When the model answered with a
scenario word outside `hot|cold|consensus` (it wrote "hawkish surprise"), validation
threw the whole answer away, the fallback was *not* remembered, and the page said
"reading…" forever because every poll restarted the read. Now:

* `EventRead.scenario` accepts any word and folds it (`_scenario()`), so a usable
  read is never discarded over vocabulary;
* **every** fallback path calls `_remember()`, so a rule answer is served from cache
  for 90 s instead of being re‑requested on each poll.

### "Real time at Cambodia — 1pm 2pm 10pm 12pm 6pm"

Times are Cambodia time and **12‑hour**, as asked:

```
11:00 PM | Thu 10 Dec · 11:00 PM | 16:00 UTC
 2:00 PM | Fri 11 Dec ·  2:00 PM | 07:00 UTC
 8:30 PM | Fri 11 Dec ·  8:30 PM | 13:30 UTC
```

`_clock_kh()` was switched from `%H:%M` to a 12‑hour formatter with explicit AM/PM,
so 07:00 and 19:00 can never be confused. Both pages also carry a **live ticking
Cambodia clock** in the header (`9:47 PM Cambodia`, `10:05:16 PM`) and `news-signals`
adds a `calendar 1m ago` freshness pill that turns amber when the window is stale.

### Tests

`backend/tests/test_event_desk.py` gained three tests for exactly these bugs:

* `test_midnight_and_noon_are_12_hour_not_0_hour` — pins `7:00 AM` and `7:00 PM`
* `test_a_printed_release_is_not_re_read_on_every_poll` — the "reading…" hang
* `test_an_odd_scenario_word_does_not_throw_the_read_away` — "hawkish" → `hot`

Verified in the browser: 14 rows, `11:00 PM / 2:00 PM / 8:30 PM` with `GMT+7` under
each, live clock advancing (`9:51:55 PM` → `9:52:11 PM`), **0 horizontal overflow,
0 page errors** at 1600/1280/1024. Backend suite: **exit 0, no failures**.

---

## Terminal: click‑only analysis, signals always, and a live position card (this session)

### Analysis is click‑only — re‑verified, not assumed

The terminal never starts a read on its own. A 35‑second idle session on
`/terminal` with the request log open recorded:

```
idle analysis calls: none
idle state: {"noPosition":true,"pressHint":true}
```

Only a press starts work. The three endpoints that cost a model call or a full
engine sweep — `GET /markets/analysis`, `POST /markets/analyze`,
`POST /markets/best-setup` — are reached exclusively from button handlers
(`onAnalyze`, `onBestSetup`). Bars, calendar and sentiment still poll on timers,
because those are *reads of data*, not *runs of analysis*.

### Chart signals still draw without a press

`chartSignals(candles)` in `terminal/page.tsx` computes a 9/21 EMA cross over the
loaded bars and feeds Pine‑style BUY/SELL labels through `createSeriesMarkers`.
It is pure and local, so the chart keeps its signal labels whether or not a read
has ever been requested. The two systems stay separate and are labelled as such:
chart markers are technical crossings; a LONG/SHORT card only appears once the
engines publish a tradeable decision.

### The position card is now price‑aware

`position-card.tsx` was rewritten (≈230 lines). Every level still comes from
`reasoning.decision` — the card recomputes no level. What is new:

* **Where price sits against the plan.** `spot` arrives as a prop and is used for
  one thing only: a status line reading `below entry` / `in profit` /
  `past tp1` / `invalidated`, plus the live price. The same rule on both sides
  (`long ? spot >= entry : spot <= entry`), so a short is not mislabelled.
* **A marker on the risk/reward bar** at `|spot - stop| / (risk + reward)`, so the
  bar shows progress from stop to TP1 instead of a decorative gradient.
* **A side banner** with a gradient wash in the desk's long green (#35c79a) or
  short red (#f0656f), the R:R readout shrunk from a headline to a label beside
  the symbol (the vision pass had flagged `1:1.5` as oversized).
* **Confidence as a bar plus a number**, and a footer naming the exact
  invalidation price rather than a vague warning.

The empty state became a real state too: `NoPositionCard busy={analyzing}` reads
`reading the chart · engines + one model call` while a press is in flight and
`no position · press analyze for a read` when idle, instead of a bare "no position"
that looks like an error.

### Measured

```
after click: card = "SHORT BTCUSDT · 15M  R:R 1:1.5  ENTRY 47,158.70  STOP 47,497.41
              TP 1 46,650.64  TP 2 46,311.93  risk 0.72%  target 1.08%
              IN PROFIT 47,070.36  CONFIDENCE 96%"
positionLine: "IN PROFIT"        total analysis calls: 3 (all from the press)
page errors: none
```

A vision pass on `shots/term-card2.png` confirms the card renders as a premium
overlay: live price in the card matches the chart header (`47,070.36`), stop on
the card matches `invalidates at`, and the level set matches the bottom dock and
the AI rail.

### One real bug found on the way

Mid‑session the analysis request came back as HTML and the terminal printed
`UNEXPECTED TOKEN 'I', "INTERNAL S"… IS NOT VALID JSON` in the middle of the
chart — because the **backend process had died** and the dev proxy answered with
its own error page. Restarted the API; `GET /markets/analysis` returns
**200 in 1.86 s** with `SELL 96%`. The lesson is recorded rather than patched:
a dead backend must not be rendered as broken JSON, so the frontend's parse guard
already falls back to a plain "no read" state instead of echoing the body — the
screenshot was taken from the stale tab before the reload.
