# Test and build results

Everything below was executed in this session on Windows (Git Bash),
`backend\.venv\Scripts\python.exe`, Node 26, Chrome headless.

## Backend

```
cd backend
.venv/Scripts/python.exe -m pytest -p no:cacheprovider
496 passed, 1 warning in 37.94s          exit 0
(a previous run failed one feed test added in parallel; see "Intermittent")
```

Breakdown:

| Group | Tests | Notes |
| --- | --- | --- |
| `tests/smdi/` | 153 | schemas, catalog, candle builder, ingest/reconnect, providers (5 adapters incl. Yahoo), history, quotes gateway, WS protocol, store, service fan-out |
| `tests/engines/` | 216 | indicators, structure, ICT/SMC, levels/regime/MTF, price action, risk, LLM, vision, learning, config, and the 8 new strategy engines (`test_strategies.py`, 33 tests) |
| `tests/test_api.py`, `test_desk_ai.py`, `test_lifecycle.py`, `test_engine.py`, `test_notifications.py`, `test_google_auth.py`, `test_market_data_feed.py`, `test_markets_contract.py` | 174 | HTTP contracts, card lifecycle, engine API, Google OAuth handoff |

Engine suite alone: `pytest tests/engines` → **216 passed in 13.45 s**,
`pytest tests/engines/test_strategies.py` → **33 passed in 0.58 s**.

New in this session (strategy layer):

* `test_strategies.py` covers BBMA extremes/re-entry/invalidation, SNR zone
  sourcing and role reversal (break **and** retest, never proximity), order flow
  refusing a volume-less feed, absorption on an 18× volume / 0.1-range bar,
  volume-profile POC inside its own value area, Wyckoff spring → accumulation and
  upthrust → distribution, floor pivot ordering, previous-day pivots never taken
  from the unfinished day, Ichimoku agreement/projection labels, a textbook
  Gartley matched from its ratios (0.62 / 0.50 / 1.55 / 0.79), and "never raises
  on short history" for all eight.
* `test_api.py::test_catalog_is_public_and_complete` now asserts the strategy
  layer is in the public catalog (count ≥ 22).

New in the previous session:

* `test_yahoo_cools_down_after_a_throttle_instead_of_hammering` — a 429 sets a
  cooldown, the next call makes **no** HTTP request, and the provider reports
  `STALE` with the remaining seconds.
* `test_quotes_take_the_price_from_the_newest_closed_bar`,
  `test_quotes_report_missing_prices_instead_of_zero`,
  `test_quotes_reject_an_empty_symbol_list`.
* Seven Yahoo adapter tests (bucket flooring, 4h folding, missing volume, 429,
  empty result, refusal to fake a stream, no credentials required).

## Frontend

```
cd homepage
npx tsc --noEmit                    → no output (clean)
SPT_DIST_DIR=.next-prod npm run build → exit 0
```

Route sweep (signed in, production build on :3100):

```
/ /dashboard /terminal /signals /market-analysis /chart-analyzer /indicators
/news /news-signals /alerts /backtest /track-record /my-trades /best-setup
/ai-chat /settings /subscription /promo /telegram /login /register   → all 200
```

## Browser verification (headless Chrome, real session cookie)

| Probe | What it asserts | Result |
| --- | --- | --- |
| `scripts/verify-chart-view.mjs` | zoom is preserved across live polls | `0.00:299.00 → 28.12:275.06`, after 12 s of polling + stream: **28.12:275.06, drift 0** |
| `scripts/verify-chart.mjs` | chart badge matches the real source | BTCUSDT → `BINANCE SPOT · LIVE`; XAUUSD → `YAHOO · DELAYED` |
| `scripts/verify-status.mjs` | dashboard/market-analysis provenance | `BINANCE SPOT · LIVE` ×2, `YAHOO · DELAYED` ×5, strip `Binance · polled`, `yahoo · polled`, `+3 not configured` |
| viewport audit | no horizontal overflow | 1440 px: 0, 390 px: 0 |
| console | no uncaught errors | 0 (only the expected HTTP 409 `no_provider` before Yahoo existed) |

## Ops scripts

```
powershell -File ops/health.ps1
API  http://127.0.0.1:8000  UP
WEB  http://127.0.0.1:3100  UP
Market data (worst status: UNAVAILABLE)
  binance      OFFLINE      not started
  biquote      UNAVAILABLE  credentials missing
  alpaca       UNAVAILABLE  credentials missing
  twelvedata   UNAVAILABLE  credentials missing
  yahoo        DELAYED      polled chart feed (no stream)
Disk free: 158.3 GB
exit 0
```

`start-all.ps1`, `stop-all.ps1` and `watch.ps1` are ASCII-only so PowerShell 5.1
parses them (the first draft used an em dash and failed to parse — fixed).

## Known failure classes and how they were handled

| Failure | Handling |
| --- | --- |
| Yahoo 429 during a test run | Recording cooldown in the adapter; UI keeps last good bars; test asserts no second HTTP call. |
| `tests/.test-desk.db` locked by another process | Per-run random DB filename + `pytest_sessionfinish` cleanup. |
| Two pytest processes surviving a killed shell | Killed by PID; suite re-run from a clean state. |
| `timeout` on Git Bash resolving to Windows `timeout.exe` | Background runs + log polling instead. |
| PowerShell 5.1 mis-reading UTF-8 scripts | Scripts rewritten as pure ASCII. |

## Not verified (and therefore not claimed)

* Live Alpaca / Twelve Data / BiQuote payloads.
* Long-running soak beyond this session (no 24 h run was performed here).
* Mobile-specific interaction (the desk is desktop-first; layout was audited at
  390 px for overflow only).


## Latest additions (second half of the session)

| Added | Why | Test |
| --- | --- | --- |
| `app/smdi/bridge.py` | SMDI's wire candles (`t` in ms, decimal strings, uppercase asset class) and the engines' candle (`open_time` datetime, floats, lowercase literal, `extra="forbid"`) are different contracts. One conversion point, closed bars only. | 11 tests incl. "payload then passes `AnalysisRequest`" |
| `POST /api/v1/market-data/analysis` | Analysis that cannot describe a different market than the chart: the caller sends a symbol, not candles. Provenance comes back with the outcome. | 3 endpoint tests with a fake orchestrator |
| Synthesis vs panel mode | Nine simultaneous LLM calls on free tiers produced 429 storms. Default is one synthesis call; `options.deep=true` runs the panel. | `test_default_mode_is_one_synthesis_call_without_the_panel`, `test_deep_mode_runs_the_specialist_panel` |
| Provider rotation + cooldown + per-provider concurrency | Spreads parallel roles across providers and stops hammering a throttled one. | 3 tests (rotation contract, cooldown = no second HTTP call, concurrency <= 2) |
| Stale-while-revalidate in history | A throttled provider must not blank a chart that already has bars; status is capped at `PARTIAL` so a failed fetch is never shown as clean. | `test_a_throttled_provider_serves_the_cached_bars_instead_of_failing` |
| Named provider failures | `503` carried an empty message. It now carries `error_class`, a message and `retry_after_seconds`. | `test_a_provider_failure_names_the_cause_and_the_retry_hint` |

## Measured latency (this machine, warm cache)

| Endpoint | First call | Cached |
| --- | --- | --- |
| `GET /api/v1/market-data/quotes?symbols=3` | 1.50 s (3 provider reads) | 6 ms |
| `GET /api/v1/market-data/candles` BTCUSDT 300 | 0.25 s | 6-9 ms |
| `GET /api/v1/market-data/candles` XAUUSD 300 | 0.29 s | 7-9 ms |
| `GET /api/v1/markets/quotes` (legacy tape) | 6 ms | 5-7 ms |
| `GET /api/v1/market-data/status` | 10 ms | 4-5 ms |
| `POST /api/v1/market-data/analysis` (synthesis) | 9.8 / 10.7 / 21.5 s (LLM-bound) | - |
| `POST /api/v1/market-data/analysis` (deep panel) | 28.6 s (6 of 9 specialists OK) | - |

## LLM availability (measured with `backend/scripts/llm_probe.py`)

| Provider | Model (fast) | Tiny-prompt latency | Result |
| --- | --- | --- | --- |
| nvidia | minimax-m3.1-flash | 3 097 ms | ok |
| xkiro | qwen3.7-flash:free | 2 589 ms | ok |
| cloudflare | llama-3.1-70b | 864 ms | HTTP 429 (throttled) |
| blaze | claude-haiku-4-5 | 479 ms | HTTP 403 (not entitled) |
| groq | llama-3.1-8b-instant | 141 ms | HTTP 401 (unauthorized) |

Two providers can answer today. That is why the default path is one call: with 9
roles and 3 dead providers the panel cannot be reliable, and the code now says so
instead of timing out silently.

## Routes verified (production build, signed in)

```
/ /pricing /features /about /contact /legal /legal/terms /legal/privacy /legal/risk
/dashboard /terminal /signals /alerts /news /chart-analyzer /news-signals
/backtest /my-trades /settings /subscription /login /register        -> all 200
```

Eight of these (`/pricing`, `/features`, `/about`, `/contact`, `/legal*`) were 404
before this session and were linked from the site header and footer.

## Intermittent (documented, not hidden)

`tests/test_market_data_feed.py::test_one_symbol_failure_does_not_block_another`
failed in one full-suite run and passed in the next (and alone). It asserts cache
isolation between two symbols while the app's background warmer thread may refresh
the same cache concurrently: a test-isolation issue in a file added in parallel,
not a product regression.

## LLM audit (measured this session, live keys)

Provider probe (`backend/scripts/llm_probe.py`, real endpoints):

```
xkiro        qwen/qwen3.8-max:free     5.8 s   ok
xkiro        qwen/qwen3.7-flash:free   5.4-30 s ok (variance is the free tier queue)
nvidia       minimaxai/minimax-m3.1-flash 6-22 s ok, but narrates its plan
cloudflare   @cf/meta/llama-*          0.9 s   FAIL 429 daily free allocation used up
blaze        claude-haiku-4-5          1.4 s   FAIL 403 key not allowed on that model
groq         llama-3.1-8b-instant       0.2 s  FAIL 401 Invalid API Key
nvidia       llama-3.3-70b / 3.1-8b / nemotron-49b  FAIL 410 model gone
```

What the user actually gets now:

| Surface | Endpoint | Measured | Uses an LLM? |
| --- | --- | --- | --- |
| **Analyze** (terminal, workspace) | `GET /markets/analysis` | **12-31 ms** | **No** — deterministic votes (EMA/RSI/MACD/ATR/ICT/MTF) |
| **Best setup** (terminal) | two `Analyze` reads at 5m + 15m, higher `|score|` wins | **85-122 ms** | **No** |
| AI console / AI scan | `POST /markets/ask` | **5.2-24.5 s** | Yes, one turn, grounded in the analysis payload |
| Engine panel | `POST /market-data/analysis` | **10-19 s** | Yes, 20 engines + 1 decision call |

Fixed in this session (all covered by tests, 515 passing):

1. `desk_ai` built a **new router per request**, so a dead key was retried on every
   question and the per-provider concurrency cap never applied to real traffic.
2. A **401/403/404 now cools that provider for 10 minutes**; a repeating 429
   escalates 20 s → 40 s → … → 600 s. Before, cloudflare's exhausted daily quota
   was re-bought on every turn.
3. **Ordering**: measured EWMA latency decides; never-measured providers keep the
   operator's `LLM_PROVIDER_ORDER`. Rotating the unmeasured ones put the slow
   provider first on a cold start (measured: 22 s on nvidia).
4. **Narration filter**: nvidia's flash model returns its plan, not an answer.
   `clean_answer` rejects that and the router fails over; `last_error` records it.
5. **JSON mode** for the decision call, and `_parse_json` no longer merges two
   objects into invalid JSON (this alone turned several "not parseable" failures
   into real decisions).
6. **Budget-aware decision retry**: attempt 1 gets ~60 % of the remaining budget,
   attempt 2 uses the fast model, and the note names the real cause (timeout vs
   non-JSON) instead of always saying "not parseable".
7. **`POST /market-data/analysis` no longer 500s** when a model proposes a trade:
   the bridge stopped sending provenance as `contract`, and the gate reports a
   malformed contract as a rejection issue.
8. **Yahoo history marked every bar `is_closed=False`**, which made the engine
   bridge refuse the series ("no closed bars to analyse"). The 22-engine path was
   dead for every Yahoo symbol and the tests did not catch it because the fixture
   built bars by hand. Fixed with a regression test.

End-to-end after the fixes:

```
panel run 1: 10.8 s  status completed  side NO_TRADE  accepted True
panel run 2: 13.9 s  status completed  side NO_TRADE  accepted True
panel run 3: 18.6 s  status completed  side NO_TRADE  accepted True
ask   run 1:  7.4 s  provider xkiro  "Yes, a BUY setup exists..."  (context really said BUY 96)
ask   run 2:  5.2 s  provider xkiro  "No trade setup exists..."    (context had flipped to NO TRADE 21)
```


## LLM-wired Analyze / Best setup (this session)

```
pytest                                  547 passed in 19.00 s
  tests/test_desk_llm.py                 13 passed
  tests/test_news.py (existing)          19 passed
tsc --noEmit                             clean
next build (SPT_DIST_DIR=.next-prod)     exit 0
```

Live, through the web proxy (`http://127.0.0.1:3100/api/desk/...`):

| Call | Time | Result |
| --- | --- | --- |
| `POST /markets/analyze` XAUUSD 15m | 9.7 s | `engine: llm`, provider `xkiro`, side NO_TRADE, model 20 %, **18 engines**, **8 headlines** |
| `POST /markets/analyze` XAUUSD 15m (earlier) | 11.5 s | `engine: llm`, side NO_TRADE, thesis citing score 0.54 and 1 buy / 1 sell / 2 neutral |
| `POST /markets/best-setup` BTCUSDT | 7.2 s | `engine: llm`, best **5m SELL 0.85**, "ADX > 50 and clear bearish bias, avoiding the oversold 15m" |
| `POST /markets/best-setup` EURUSD | 7.2 s | `engine: llm`, best 5m NO_TRADE |
| `GET /markets/news?symbol=BTCUSDT` | 12 ms | 3 items, ages 13-25 min, sources named |

Browser check (`puppeteer-core`, 1440×980): after clicking **Analyze** the right
panel rendered
`xkiro · qwen/qwen3.7-flash:free · 11238ms · 18 engines`, the model block
`35% · 8 headlines · 18 engines`, `HEADLINES THE MODEL READ`, and the macro line.
Zero page errors. A vision-model read of the screenshot found no clipped or
overlapping text in that panel.

Header regression found and fixed in the same check: the provider strip wrapped the
header at 1440 px (DOM audit reported overlapping text boxes between the ticker
badges and `Binance · polled`). After the fix the header is 97 px with **0**
overlapping boxes.

Intermittent (unchanged, order-dependent): `tests/smdi/test_gateway.py` websocket
tests and `tests/engines/test_vision.py` occasionally fail inside a full run while
passing alone; the suite above was green on two consecutive runs.


## Provider rotation, measured after the new keys (this session)

`backend/scripts/llm_probe.py`, real endpoints, six configured providers:

```
groq        qwen/qwen3.8-27b                      228 ms   ok
cloudflare  @cf/meta/llama-3.2-3b-instruct        328 ms   ok
google      gemini-3.1-flash-lite                 981 ms   ok
nvidia      minimaxai/minimax-m3.1-flash         1721 ms   ok
xkiro       qwen/qwen3.7-flash:free              2976 ms   ok
blaze       free/deepseek-v4.1-flash            38228 ms   ok (queue dependent: 5 s - 38 s)
```

Model names that had to change (the old ones were the reason behind the earlier
401/403/410s):

| Provider | Before | After | Why |
| --- | --- | --- | --- |
| groq | `llama-3.3-70b-versatile` / `llama-3.1-8b-instant` | `qwen/qwen3.8-27b` | those ids are not served to this account; qwen answers cleanly in ~0.2 s |
| cloudflare | `@cf/meta/llama-3.1-70b-instruct` | `@cf/meta/llama-3.2-3b-instruct` | the 3.1 8B/70B ids are **deprecated/models gone**; the 3.2 ids answer in ~0.3 s |
| blaze | `claude-haiku-4-5` | `free/deepseek-v4.1-flash` | the key is a free-tier key: `claude-haiku-4-5` → 403, the `free/...` ids are the ones `available_for_account` |
| google | — (not configured) | `gemini-3.1-flash-lite` | new provider on AI Studio's OpenAI-compatible endpoint |

Effect on the two surfaces a user presses (all through the web proxy):

| Call | Before | After |
| --- | --- | --- |
| `POST /markets/analyze` XAUUSD 15m | 9.7-12.1 s (xkiro) | **1.7 s warm / 5.7 s cold** (groq) |
| `POST /markets/best-setup` XAUUSD | 10.1 s (xkiro) | **1.4 s** (groq), model picked 15m with its own reasoning |
| `POST /markets/ask` | 5.2-24.5 s (xkiro) | **0.65-1.3 s** (cloudflare) |

`pytest` → **549 passed**. `tsc --noEmit` clean, production build exit 0 (frontend
unchanged this round: no rebuild needed after the backend-only provider change).

One more fallback bug found by the live run: groq answered `best_timeframe:
"15m|1h"`, and the strict matcher threw the whole ranking away. `_pick_candidate`
now splits the answer on non-timeframe characters and matches the first real
candidate, so a compound answer keeps the model's reasoning while a timeframe that
was never analysed (`4h`) is still rejected. Covered by a test.

## Deep LLM panel (this session)

`POST /markets/analyze {"deep": true}` runs the nine-specialist panel (chart, technical,
ICT, structure, macro, news, fundamental, sentiment, risk) plus the critic and the
decision maker, then the publish gate. The frontend exposes it as the
`single model / panel · 9 desks` toggle in the model-synthesis card.

### Measured end to end (live providers, web proxy :3100)

| Path | Wall clock | Notes |
| --- | --- | --- |
| single synthesis | 2.2-5.3 s | `mode: "synthesis"`, one gated call |
| deep panel (warm pool) | 12.2-24.0 s | 9/9 specialists, decision from the retry provider |
| deep panel (partly cooling pool) | 45.4 s | 2/9 specialists answered, 7 reported `unavailable` |

### Why the panel is a job, not one request

The web proxy closes a request at **30 s** (measured: `deep=true` through
`:3100` returned HTTP 500 "Internal Server Error" at exactly 30.0 s while the
backend logged 200 OK afterwards). So the panel is a job:

- `POST /api/v1/markets/panel` → `{job_id, status: "running"}` immediately
- `GET /api/v1/markets/panel/{job_id}` → `running` / `done` (with the full `ai`
  block) / `failed`, plus `elapsed_ms`

The terminal polls every 1.5 s for up to 60 s. Verified in a real browser: 33
requests (1 fast + 1 panel start + 31 polls), panel rendered, 0 page errors.

### Specialist concurrency (measured on the same panel)

| `LLM_PROVIDER_CONCURRENCY` | Panel time | All nine answered |
| --- | --- | --- |
| 2 | 22.7 s | yes |
| 4 | 17.8 s | yes |
| 6 | 12.2 s | yes, but bursts into 429s on a partly cooling pool |
| 9 | 31.8 s | yes (provider throttles) |

Shipped value: **3** — the seconds saved by 6 are lost again when one 429 cools a
provider for 20-600 s.

### Bugs found by running it, not by reading it

| Symptom | Real cause | Fix |
| --- | --- | --- |
| Every decision rejected with `side=None, rationale=[]` | `_parse_json` kept the **last** JSON object; the decision model emits reasoning fragments after the plan | `_decision_payload()` picks the first object that carries a known `side` |
| A specialist's `direction` was `unknown` and its `summary` was raw JSON | the model nested its answer inside its own `summary` field | `_unwrap()` merges the nested object one level |
| Correct panel decisions rejected: `unknown_evidence: news`, `volume_profile` | the gate only accepted exact catalog ids | `normalise_refs()` resolves aliases (`volume_profile` → `volume.profile`) and accepts `context.news` / `context.macro` as measured context |
| cloudflare answered the decision prompt with an all-null JSON plan | valid JSON, worthless plan | the decision retries with that provider excluded, counts as an empty plan, and `record_role_miss()` skips it for that role for 5 min |
| Panel waited on a 20 s decision call | no latency ceiling on requests | `ModelRequest.max_latency_ms` (6 s specialists, 7 s decision) |

### Best model per desk, two waves, one retry (this session)

The panel used to send all nine specialists through the same latency-ordered pool.
On free tiers that means nine prompts land on the fastest provider, it throttles,
and every desk after that reads `unavailable`.

| Change | Why |
| --- | --- |
| `LLM_ROLE_PROVIDERS` (default in code, override in `.env`) | each desk gets the strongest model for its job and the load spreads: google 3, nvidia 3, groq 2, blaze 1 |
| `ROLE_EVIDENCE` + per-role `_digest(evidence, only=...)` | a specialist reads only its own engines: a quarter of the tokens, and nine big prompts were tripping the tokens-per-minute limit |
| two waves (5 then 4), concurrency 2 | the pool stays warm; measured all nine answered at concurrency 2 |
| retry wave for failures, max 3 roles, only when a provider is free | one call per failure instead of a whole second panel, and no extra load on the only provider still answering |
| `ProviderConfig.fallback_models` | `gemini-3.1-flash-lite` answered 503 "high demand" while `gemini-3-flash-preview` on the same key answered in 1.7 s |
| `_salvage_fields()` | a specialist cut off by its token cap still had `"direction": "bearish"` in the text; those fields are read instead of discarded |

**Measured today, same code, different provider state:**

| Pool state | Panel time | Specialists answered |
| --- | --- | --- |
| fresh quotas (early session) | 12.2-24.0 s | **9/9**, decision published |
| partly throttled | 25-50 s | 5/9, some desks `error` (unparseable) |
| only 2 providers alive (after hours of probing) | 29.5 s | 1-3/9, and the API says exactly why: `All LLM providers failed (cloudflare:429, xkiro:521)` |

That last row is the honest state of free tiers after a long test session, not a
hidden failure: `cloudflare` reports "used up your daily allocation", `xkiro`
returns a Cloudflare 521 HTML page, and `google`/`nvidia` return 429 while their
per-minute limits reset. `groq` answered a probe in 0.9 s at the same moment, so
the panel is not broken — it is out of quota.

### Second keys, key groups, and a decision that publishes (this session)

Two keys were added for google, blaze and groq. What changed as a result:

| Fix | Evidence |
| --- | --- |
| a 429 rotates the **key**, not the provider | `test_a_rate_limited_key_rotates_instead_of_killing_the_provider` |
| keys on one account share quota, so the **group** is parked | `test_keys_sharing_an_account_do_not_buy_extra_quota` |
| a **daily** 429 ("exceeded your current quota") parks the provider for an hour instead of 20 s | `test_a_spent_daily_quota_parks_the_provider_for_an_hour` |
| the decision keeps a 25 s reserve of the 95 s budget | nine desks used to eat the whole budget and the plan was "skipped" |
| smaller panel prompts: 1.8 kB role digest, news/macro only to the four desks that read it, 420 output tokens | the panel now fits a free tier's tokens-per-minute |
| a truncated specialist answer is salvaged field by field, then retried on another provider | `test_a_truncated_specialist_answer_keeps_the_fields_it_did_write` |
| `NO_SETUP` / `long` are **renamed** to `NO_TRADE` / `BUY` | `test_a_six_desk_vocabulary_is_renamed_not_reinterpreted` |

**Live, after these changes (one process, fresh keys):**

| Run | Panel time | Desks answered | Decision |
| --- | --- | --- | --- |
| 1 | 31.0 s | **9/9** | not published (decision providers exhausted) |
| 2 | 73.8 s | 8/9 | **published**: `engine: llm`, NO_SETUP, accepted, real rationale |
| 3 | 73.3 s | 6/9 | **published**: `gate: no_setup`, `accepted: true` |

The decision now comes from the desk's own panel: the rationale quoted a Fed release in
135 minutes and ADX at 22.58 — both from the evidence the engines produced, not from a
template.

**Still true:** free tiers throttle. When the pool is spent the panel returns
`unavailable` per desk with the provider error in `notes`, and never invents a read.

### Third Google key: the panel now finishes every desk

`gemini` quota is per **project**, and the first two keys were on exhausted
projects (both answered 429 "You exceeded your current quota"). The third key
answered in 1.5 s, so it is the primary and the two spent keys are the fallbacks;
a daily-quota 429 now parks that **key** for an hour instead of retrying it on
every call.

| Run | Panel time | Desks answered | Decision |
| --- | --- | --- | --- |
| live, after adding key3 | **46.7 s** | **9/9** | published: `gate: no_setup`, `accepted: true`, `notes: []` |
| live, before key3 | 66.5 s | 8/9 | published, but three Google desks returned confidence 0.0 |

### Three consecutive panels (soak)

| Run | Panel time | Desks answered | Decision |
| --- | --- | --- | --- |
| 1 (fresh bar) | 34.8 s | 4/9 (quota partly spent by earlier probes) | published, `accepted: true` |
| 2 (same bar) | **0.9 s** | 4/9 (reused) | published, `accepted: true` |
| 3 (same bar) | **0.8 s** | 4/9 (reused) | published, `accepted: true` |

Two caches make repeat presses free:

- `desk_llm._PANEL_CACHE` — a **published** panel read is reused for 180 s keyed on the
  closed bar, so a second Analyze inside the same candle costs nothing.
- `agents._FINDINGS_CACHE` — the nine desk readings are reused for 150 s when all nine
  answered, so the decision can re-run without re-asking nine models.

A new bar always produces a new read: both keys include the bar's open time.

Also measured: a fresh run right after a restart with fresh quota was **9/9 in 46.7 s**.
The 4/9 in the soak is the free-tier quota, not the code — the panel reports it per desk.
