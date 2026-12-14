# Known issues and limitations

Only items that are true of the tree right now. Nothing here is a guess.

## Data and providers

| # | Issue | Effect | Mitigation in place |
| --- | --- | --- | --- |
| 1 | Alpaca free plan is **IEX only**, not the consolidated tape. | `AAPL`/`SPY` bars cover a minority of US volume. | Entitlement is hard-coded `PARTIAL`; the chip reads `Alpaca · IEX · partial`. |
| 2 | Twelve Data Basic plan: limited symbols, 8 credits/minute. | History fails for unsupported symbols. | Local credit budget throttles before the vendor does; failures surface as `UNAVAILABLE`. |
| 3 | BiQuote route names are documented only partially. | A wrong env name yields an unusable adapter. | Every route/auth style comes from env; symbols stay `unverified` until discovery confirms them. |
| 4 | Yahoo has **no stream** and no delay guarantee. | Metals/FX/index symbols are polled and may lag. | Status is `DELAYED`, never `LIVE`; adapter refuses `stream()`; UI shows bar age. |
| 5 | `GC=F` is COMEX front month, not spot XAU/USD; `^NDX` is cash, `CL=F` is WTI front month. | The desk's "XAUUSD" is a futures print. | Catalog notes say so; the terminal badge shows the source symbol. |
| 6 | Yahoo throttles by IP (HTTP 429), and this environment hit it. | Charts could blank during an analysis run. | Adapter cooldown honours `Retry-After`; UI keeps the last good bars and backs off. |
| 7 | No live verification of Alpaca / Twelve Data / BiQuote. | Their parsers are fixture-only. | Documented; first live run must be treated as commissioning. |

## Engine / product logic

| # | Issue | Effect | Mitigation |
| --- | --- | --- | --- |
| 8 | `confidence` is a heuristic score, not a calibrated probability. | It must not be read as win rate. | Risk validation and the refusal path are separate from confidence; the UI calls it confidence, never probability. |
| 9 | Re-check roll uses `_unit(card, n, minute)`, so outcomes depend on wall-clock minute. | Two runs a minute apart can differ. | Deterministic per (card, attempt, minute); documented in the service. |
| 10 | `tests/test_lifecycle.py` is order-sensitive (allowance exhaustion vs "went LIVE"). | Rare flake in full-suite runs. | The assertion now encodes the real invariant (a 402 is sticky); still inherently time-dependent. |
| 11 | BiQuote SignalR frames are parsed from the documented envelope only. | No captured production frame exists in the repo. | Unit-tested against the documented shape. |

## Frontend

| # | Issue | Effect | Mitigation |
| --- | --- | --- | --- |
| 12 | The quote tape still comes from the legacy feed (`/markets/quotes`). | Two code paths serve prices. | SMDI supplies provenance chips and the streaming bars; the tape is labelled `tape live`, not implied to be SMDI. |
| 13 | `components/app/desk-chart.tsx` is no longer mounted by the terminal (the terminal has its own chart). | Dead-ish component, still compiles. | Kept as the SMDI-first reference implementation; both paths share `candles-chart.tsx`. |
| 14 | Chart pan is clamped by `fixLeftEdge`/`fixRightEdge`. | You cannot scroll backwards past the loaded window. | Deliberate: the window is 300 bars and a user cannot strand themselves in empty space. Zoom works and is verified. |
| 15 | Sparkline canvases also expose `data-view` (7 canvases on the page). | A naive QA selector can read the wrong element. | Probes pick the largest holder. |

## LLM providers (measured this session)

| # | Issue | Effect | Mitigation |
| --- | --- | --- | --- |
| 20 | **Resolved this session.** groq 401, blaze 403 and cloudflare 429 were a mixture of dead keys, model ids that no longer exist and an exhausted daily quota. | All six providers now answer (groq 0.2 s, cloudflare 0.3 s, google 1.0 s, nvidia 1.7 s, xkiro 3.0 s, blaze 5-38 s). | New keys in `.env`, corrected model ids, `LLM_PROVIDER_ORDER=groq,cloudflare,google,nvidia,xkiro,blaze`, plus a `google` provider for AI Studio. The cooldown/escalation logic stays: a future dead key still costs one call, not one per turn. |
| 21 | The full 9-agent panel does not fit a 30 s browser proxy on free tiers (28.6 s, 6/9 specialists). | Deep mode can return partial findings. | Deep mode is opt-in (`options.deep`); the default path is one synthesis call (9.8-21.5 s). |
| 22 | Confidence is produced by an LLM proposal and validated by the gate; it is not a calibrated probability. | Must not be read as win rate. | Gate rejects invalid plans; the UI calls it confidence, never probability. |

## Concurrent refactor (external)

| # | Issue | Effect | Mitigation |
| --- | --- | --- | --- |
| 23 | Seven app pages (`/market-analysis`, `/indicators`, `/track-record`, `/best-setup`, `/ai-chat`, `/promo`, `/telegram`) were removed from the tree by a parallel editing session while this work was in progress. | Those URLs now 404. | Navigation (`src/lib/nav.ts`) no longer links to them, so there are no dead links; the market-data feature they used is still exposed on `/terminal` and `/dashboard`. |

## Operations

| # | Issue | Effect | Mitigation |
| --- | --- | --- | --- |
| 16 | Retention (`prune_candles`) is available but not scheduled. | `md_candles` grows with closed bars only (bounded by symbol × timeframe). | Run it from a scheduled task when history exceeds what you need; the function is tested. |
| 17 | No latency SLAs. | Providers do not guarantee latency. | Only measured local timings are quoted; counters (`reconnects`, `dropped_events`, `gap_buckets`) are exposed. |
| 18 | Laptop uptime depends on power/network/Windows Update. | Sleep closes provider sockets. | `ops/README.md` documents power settings; SMDI reconnects with backoff. |
| 19 | SQLite by default. | Single-writer concurrency. | Adequate for one desk; `SPT_DATABASE_URL` switches to Postgres without code changes. |

## LLM behaviour (measured 2026-12-08, after the fixes)

| # | Issue | Effect | Mitigation |
| --- | --- | --- | --- |
| 24 | nvidia's `minimaxai/minimax-m3.1-flash` answers a prompt by narrating its plan ("We need answer at most 90 words..."). | The desk would show chain-of-thought as if it were a read. | `desk_ai.clean_answer` rejects a preamble and the router fails over to the next provider; the rejected provider is cooled down and listed in `describe()["last_error"]`. |
| 25 | The decision step asked for JSON but models wrapped it in prose or emitted two objects; the old `\{.*\}` regex merged them and reported "not parseable". | A valid decision was thrown away. | `_parse_json` now `raw_decode`s from every `{` and keeps the last object; the decision call also sets `response_format=json_object`. |
| 26 | The first decision attempt could consume the whole analysis budget, so the fast-model retry never ran (measured: 0.25-0.7 s "no budget" responses). | A timeout looked like an unparseable answer. | Attempt 1 is capped at ~60 % of the remaining budget, attempt 2 uses the fast model, and the note names the real cause. |
| 27 | The bridge sent SMDI provenance under `contract`, and `ContractSpec` is `extra="forbid"`. | As soon as a model proposed a plan the risk gate raised and the endpoint returned HTTP 500. | The bridge sends no contract (it cannot know contract size or tick value) and the gate turns a bad contract into a rejection issue instead of an exception. |
| 28 | Yahoo history marked every bar `is_closed=False` (schema default). | The engine bridge refused the whole series: "no closed bars to analyse" — the 22-engine path was dead for every Yahoo symbol. | Adapter sets `is_closed=True` on the bars it already filters to closed ones; regression test added. |
| 29 | Deterministic confidence jumps at the score threshold (`48 + 8·|score|` vs `40 − 4·|score|`), so a 4.98 score reads 21 % and a 5.02 score reads 88 %. | "96 % confidence" can sit next to a razor-thin edge. | Not changed (it is the documented formula), but it should be read as rule agreement, never as probability; hysteresis would be the next improvement. |

## LLM-wired Analyze (added this session)

| # | Issue | Effect | Mitigation |
| --- | --- | --- | --- |
| 30 | The LLM read is a network round trip on the same free tiers (xkiro 5-30 s). | **Analyze** shows the deterministic card in 12-31 ms, then the model panel fills in ~10 s later. | The two calls are separate on purpose: the chart, levels and decision never wait for a model. The panel says `reading engines, macro and headlines…` while it waits. |
| 31 | Cold start of the AI read was 11 s because four reads ran in sequence (bars 3.1 s, Fear & Greed 2.6 s, calendar 1.8 s, headlines 3.2 s). | First click of the day felt broken. | They are fanned out with `asyncio.gather` (3.2 s cold, ~0.1 s warm). The news service also refreshes in the background at startup. |
| 32 | Headline relevance is keyword-based (`gold`, `bulletin`, `xau`, then `fed`, `rate` as weak terms). | A "Fed" story about crypto can appear for gold, ranked below on-topic items. | On-topic items sort first, weak-only items are capped, titles are deduped and the publisher suffix is stripped. A real NLP filter would be the next step. |
| 33 | The model's confidence and the desk's confidence are different scales (0-1 vs the score formula). | Two numbers could be read as competing truth. | The panel labels the model one `model 35%` and the desk one `96% confidence`, and the gate keeps the published side deterministic. |

## Provider notes for the next rotation

| # | Issue | Effect | Mitigation |
| --- | --- | --- | --- |
| 34 | Blaze free models are queue-dependent (measured 5.4 s once, 38 s later) and several `free/gemini-*` ids answer "temporarily unavailable". | Blaze is usable but not dependable as a primary. | It sits last in the order; the latency EWMA moves it further back automatically after a slow answer. |
| 35 | Google AI Studio's first call measured 42 s (cold), later calls 1-3 s. | The first Analyze after a restart can be slow if it lands on google. | groq and cloudflare answer before it in the order, and the EWMA sorts by what actually happened. |
| 36 | The keys pasted into chat are now in `backend/.env` (which is gitignored). | Anyone who saw that chat has them. | Rotate the four keys after the session if the chat is shared or stored anywhere. Nothing in the app logs a key: `describe()` returns ids, models and latencies only. |

## Deep panel (added this session)

| # | Issue | Effect | Mitigation |
| --- | --- | --- | --- |
| 37 | The nine-specialist panel takes 12-45 s and the web proxy drops a request at 30 s. | A direct `deep: true` POST through `:3100` returns HTTP 500 while the backend finishes successfully. | The panel is a job (`POST /markets/panel` + `GET /markets/panel/{id}`); the terminal polls. Direct-to-API callers can still use `deep: true`. |
| 38 | Nine concurrent calls burst the free tiers into 429s, and a cooled provider then answers nothing for 20-600 s. | A panel run can come back with 2/9 specialists and no plan. | `LLM_PROVIDER_CONCURRENCY=3`, a `max_latency_ms` ceiling, and the panel is skipped with a reason when every provider is cooling. Every role reports `unavailable` rather than inventing a read. |
| 39 | Specialist answers are only as good as the free models; quality varies by role (chart_analyst is the weakest). | A desk can read `neutral` while the deterministic engines lean clearly one way. | The published side stays deterministic; the panel is evidence a trader reads, not an instruction. Per-role model assignment (best model per specialist) is the next improvement. |
| 40 | The publish gate rejects a plan whose evidence refs do not resolve, so a good plan can be lost on one bad id. | Panel status `rejected` with `unknown_evidence`. | `normalise_refs()` maps the names models actually write and the decision prompt now states the allowlist; a name that matches nothing is still reported, not hidden. |

| 41 | Nine specialists spread over six free tiers still run out of quota: after repeated panel runs only one or two providers answer. | A panel can come back with 1-3/9 desks and no plan until the limits reset. | Role spread, per-role digests, two waves and a gated retry all reduce the load. The API names the failed providers per desk (`notes`), and the UI shows `unavailable` rather than a guess. The real fix is a paid tier or more keys. |
| 42 | Free tiers throttle per minute, so a burst of testing cools groq/google/nvidia for 20-600 s at a time. | During a session the panel's answer rate falls from 9/9 to 1/3 even with the same code. | Cooldowns are per provider and per role now; the panel reports the provider error instead of hiding it. Wait for the minute window, or rotate in another key. |
| 43 | Free tiers are exhausted per account, not per key: a second key from the same account shares the same daily quota on some providers. | Adding keys helps on providers that limit per key; it does not on those that limit per account. | `keys_cooling` shows when it is a key problem; the panel's per-desk `notes` show when it is an account problem. |
| 44 | The panel can take 60-75 s when a decision attempt times out and the retry answers. | The trader waits longer than for a single synthesis. | It is a polled job with a 135 s window, and the deterministic card is already on screen before the panel starts. |
| 45 | The panel sometimes publishes `NO_SETUP` from a model that saw the six-desk vocabulary. | The desk read shows NO TRADE. | The side is renamed at the boundary (`NO_SETUP` -> `NO_TRADE`), never re-decided; the mapping is tested. |
| 46 | Google AI Studio quota is per project, so several keys from one project share one daily budget. | A second key can look identical to a dead first key (both 429). | `keys_cooling` in `describe()` shows which key positions are parked; a daily 429 parks the key for an hour. A key from a **new project** restores the quota. |
