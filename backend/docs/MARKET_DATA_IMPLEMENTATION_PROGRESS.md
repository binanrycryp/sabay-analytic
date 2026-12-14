# SABAY Market Data Infrastructure (SMDI) — implementation progress

Status: **implemented, tested against fixtures**. No test in this repository has
been run against a live vendor account, so no latency, uptime or coverage claim
below is measured. Everything marked *unverified* is unverified on purpose.

Module root: `backend/app/smdi/`. Router: `/api/v1/market-data/*` (HTTP) and
`/api/v1/market-data/ws` (WebSocket). Tests: `backend/tests/smdi/`.

---

## 1. What exists

| File | Responsibility |
| --- | --- |
| `schemas.py` | Canonical `Tick`, `Candle`, `FeedStatus`, `MarketSnapshot`; `Timeframe` with UTC bucket maths; `DataStatus` / `VolumeType` / `AssetClass` enums; strict Decimal parsing and epoch-ms helpers. |
| `catalog.py` | `InstrumentCatalog`: canonical symbol ↔ per-provider symbol, tick size, precision, contract size, session, entitlement. Ambiguous mappings are rejected. Ships `DEFAULT_CATALOG` with honest notes. |
| `base.py` | `BaseMarketDataProvider` (connect/disconnect/reconnect/health/subscribe/unsubscribe/symbols/history/normalize/status) + `ProviderCapabilities` declaration + reference-counted `SubscriptionBook`. |
| `providers/binance.py` | Spot REST (`data-api.binance.vision`) + stream (`wss://stream.binance.com:9443`). trade, aggTrade, bookTicker, 24hrTicker, kline. |
| `providers/alpaca.py` | US equities/ETFs, `feed=iex` only. Bars with `page_token` pagination, trade/quote/bar frames, `/v2/clock` health, `/v2/assets` discovery. |
| `providers/twelvedata.py` | History + entitlement probe. Local credit budget (8/min). WebSocket only when `SPT_TWELVEDATA_WS=1`. |
| `providers/biquote.py` | FX/metals/energy/index CFDs. Every route, hub method and auth style comes from env — no guessed endpoints. SignalR record framing (`\x1e`, handshake, invocation type 1). |
| `registry.py` | `ProviderRegistry`: registration (auto-disables without credentials), capability listing, deterministic single-provider selection, *no silent fallback*, and a human-readable explanation when nothing can serve a symbol. |
| `candles.py` | `CandleBuilder`: 1m…1mo, UTC-aligned buckets, forming vs closed, late-event rejection with counters, gap counting without filling, explicit corrections, never fabricating volume. |
| `ingest.py` | `EventBus` (bounded per-subscriber queues, drop-oldest + counted), `IngestionRunner` (reconnect with exponential backoff + jitter, dedupe window, 24h session recycling, LIVE↔STALE status loop, graceful stop), `IngestionSupervisor`. |
| `quality.py` | Status precedence (`UNAVAILABLE → OFFLINE/STALE → DELAYED → PARTIAL → LIVE`), gap detection for all timeframes including week/month, status payloads. |
| `history.py` | Rate-limit-aware history with LRU+TTL cache, bar-cap clamping, dedupe/order normalization, provenance and gap reporting. |
| `store.py` | `md_candles` (closed candles only, composite key, indexed) and `md_provider_state` on the existing SQLAlchemy `Base`; retention via `prune_candles`. |
| `service.py` | `MarketDataService`: provider install/start/stop, reference-counted subscriptions, history priming, tick→all-timeframe fan-out, closed-candle persistence, snapshots, status. |
| `gateway.py` | HTTP + WebSocket gateway with auth, per-connection limits, bounded outbound queues and cleanup. |

Mounted in `app/main.py` next to the existing routers; nothing pre-existing was
rewritten. Starting is opt-in (`SPT_SMDI_AUTOSTART=1`) so a checkout without
credentials opens no sockets.

## 2. Section-by-section

1. **Providers** — four adapters, credentials only from env, no key ever logged or returned. Binance handles the 24 h socket expiry by recycling the connection (`max_session_seconds`) and re-sending subscriptions; ping/pong frames are answered in the adapter.
2. **Abstraction** — `BaseMarketDataProvider` + `ProviderCapabilities` + `ProviderRegistry` + `IngestionSupervisor`. Chart code never branches on a vendor name.
3. **Contract** — frozen pydantic models, `extra="forbid"`, `Decimal` internally, strings on the wire, UTC only (naive timestamps rejected), provenance (`provider`, `source_symbol`, `source_metadata`) always carried.
4. **Symbol master** — see `catalog.py`; a provider symbol can map to exactly one canonical instrument, and duplicate/incomplete mappings raise at construction.
5. **Ingestion** — one connection per provider per process, fanned out to every internal consumer through the `EventBus`; never one connection per browser tab.
6. **Candle builder** — forming and closed are separate; a bar that is still forming is never persisted; a late event for a closed bucket is dropped and counted; corrections only through `apply_correction`, which refuses unknown buckets.
7. **Historical** — bar caps honoured per capability, cache with TTL, missing ranges reported as gaps, results ordered and deduplicated.
8. **Gateway** — `SUBSCRIBE` / `UNSUBSCRIBE` / `PING` / `PONG`; emits `tick`, `candle_update`, `candle_closed`, `feed_status`, `error`; 12 subscriptions per socket, 256-message outbound queue, cleanup on disconnect; anonymous access only with an explicit env flag.
9. **Quality** — every payload carries a status from `LIVE, DELAYED, STALE, OFFLINE, UNAVAILABLE, PARTIAL` plus the entitlement behind it. Gaps downgrade a `LIVE` entitlement to `PARTIAL`.
10. **Storage** — closed candles and provider state only. No tick table, so there is nothing unbounded to grow.
11. **Internal consumers** — `service.snapshot()` / `service.candles()` for pull consumers and `service.bus` for push consumers; both read the same builders, so charts, engines and agents cannot disagree.
12. **Performance** — asynchronous I/O, bounded queues, `orjson`-free plain JSON. **No latency number is published because none has been measured.** Single process, no Kafka, no Kubernetes, no extra services.
13. **Testing** — 126 tests in `tests/smdi/`, all deterministic: fixture payloads, `httpx.MockTransport`, scripted providers, injected clock/sleep. No test contacts a vendor.
14. **Rules** — the module is additive; `app/services/feed.py` and `/api/v1/markets/*` still work untouched.
15. **Acceptance** — the suite below was executed (see §6).

## 3. Provider limitations (stated, not hidden)

| Provider | Entitlement | What a client must not assume |
| --- | --- | --- |
| Binance | `LIVE` | Single venue (Binance spot). Not a consolidated market price. Klines carry the venue's own volume. |
| Alpaca | `PARTIAL` | Free Basic plan is **IEX only**, a minority of US volume. Bars are IEX bars even when the consolidated tape differs. |
| Twelve Data | `PARTIAL` | Basic plan: limited symbol set, 8 credits/minute enforced locally. WebSocket is a paid feature and stays off unless enabled. |
| BiQuote | `LIVE` (where discovery confirms the symbol) | CFD/broker quotes, not exchange prints. Symbols start `unverified` until a discovery call confirms them. Route names come from env because the public docs are partial. |
| Yahoo | `DELAYED` | Chart feed, **not** a trading feed. The delay is not guaranteed and varies by venue; `GC=F` is the COMEX front month (not spot XAU/USD), `^NDX` is the cash index, `CL=F` is front-month WTI. No stream exists, so bars are polled and the status never says `LIVE`. |

Cross-cutting rules enforced in code:

* No provider substitution: `ProviderRegistry.select()` raises instead of picking a neighbour.
* No synthesised prices, bids, asks, spreads or volumes: a missing field stays `null` on the wire.
* Volume type is explicit. Quote volume is never reported as trade volume; tick-count volume is labelled as such.
* An auth failure is terminal for that provider (no retry storm) and leaves it `UNAVAILABLE` — a later shutdown does not rewrite that to `OFFLINE`.

## 4. Environment

See `backend/.env.example`, section "Market data (SMDI)". Keys: `SPT_SMDI_AUTOSTART`,
`SPT_SMDI_ALLOW_ANON`, `SPT_SMDI_STALE_AFTER`, `SPT_SMDI_OFFLINE_AFTER`,
`SPT_ALPACA_KEY_ID`, `SPT_ALPACA_SECRET_KEY`, `SPT_TWELVEDATA_API_KEY`,
`SPT_TWELVEDATA_WS`, `SPT_BIQUOTE_*`.

## 5. HTTP / WebSocket surface

```
GET  /api/v1/market-data/instruments
GET  /api/v1/market-data/providers
GET  /api/v1/market-data/status
GET  /api/v1/market-data/health
GET  /api/v1/market-data/symbols/{symbol}
GET  /api/v1/market-data/candles?symbol=XAUUSD&timeframe=5m&limit=300[&provider=]
GET  /api/v1/market-data/quotes?symbols=XAUUSD,BTCUSDT&timeframe=1m
GET  /api/v1/market-data/snapshot?symbols=XAUUSD,BTCUSDT&timeframe=1m
GET  /api/v1/market-data/asset-classes
WS   /api/v1/market-data/ws
```

Client → server: `{"action":"subscribe","symbol":"XAUUSD","timeframe":"5m"}`,
`{"action":"unsubscribe",...}`, `{"action":"ping"}`.

Server → client: `tick`, `candle_update`, `candle_closed`, `feed_status`, `error`,
`pong`. Candle frames carry `is_closed`, `status` and `volume_type`, so a UI can
say "IEX, 15-minute delay" instead of implying a live consolidated price.

Errors are `{"ok": false, "error": {"code", "message"}}` with
`unknown_instrument` (404), `no_provider` (409), `bad_timeframe` (400),
`provider_unavailable` (503).

## 6. Verification actually performed

```
cd backend
.venv/Scripts/python.exe -m pytest tests/smdi -q      # 137 passed
.venv/Scripts/python.exe -m pytest -q                 # 366 passed (229 pre-existing)
```

Live smoke test against `uvicorn app.main:app` with no credentials configured:

```
GET /market-data/providers
  binance     credentials_present=True   OFFLINE      not started
  biquote     credentials_present=False  UNAVAILABLE  credentials missing
  alpaca      credentials_present=False  UNAVAILABLE  credentials missing
  twelvedata  credentials_present=False  UNAVAILABLE  credentials missing

GET /market-data/quotes?symbols=XAUUSD,BTCUSDT,EURUSD,NAS100
  XAUUSD   3807.9    DELAYED  yahoo
  BTCUSDT  47644.51  LIVE     binance
  EURUSD   1.08766   DELAYED  yahoo
  NAS100   26454.18  DELAYED  yahoo
```

Yahoo is the one provider exercised against its real endpoint in this environment:
the numbers above are live HTTP responses, not fixtures. Since Yahoo needs no key,
the FX/metals/index symbols are now served by the new pipeline instead of the
legacy feed, and the adapter's own tests pin the payload shape with a mock
transport so CI stays offline.

## 7. Not done / known gaps

* **No live-vendor verification.** No Alpaca, Twelve Data or BiQuote account was used, so their payload parsing is tested only against fixtures. Treat the first live run as a commissioning step.
* **The legacy quote tape still feeds the ticker.** `/markets/quotes` (Binance mirror + Yahoo) drives the tape and the alerts form; SMDI supplies provenance and the streaming bars beside it. Replacing the tape outright needs a streaming provider for the FX/metals/index symbols, which does not exist yet — until then the tape is labelled `legacy` rather than dressed up.
* **`alerts` and `my-trades` show no provenance chip.** They display triggers and executed prices rather than live quotes, so there is nothing to attribute.
* **No backtesting consumer yet.** `service.candles()` is ready for it, but nothing calls it.
* **Latency instrumentation exists as counters only** (`reconnects`, `dropped_events`, `gap_buckets`, `late_dropped`); there is no histogram and no published number.
* **BiQuote hub frames** are parsed from the documented SignalR envelope, but no captured production frame exists in this repo.
* Retention defaults are conservative (`prune_candles` is available but not scheduled).

## 8. Frontend integration

Files: `homepage/src/lib/smdi.ts` (typed client, badge rules, quotes),
`homepage/src/lib/use-smdi-quotes.ts` (one shared poller + provider health),
`homepage/src/lib/use-smdi-stream.ts` (optional socket),
`homepage/src/components/app/data-status.tsx` (provider strip, per-symbol chip),
and the three surfaces that render prices:

| Surface | What it shows | Where the number comes from |
| --- | --- | --- |
| `/terminal` toolbar | `Binance spot · live` / `legacy · GC=F` / `unavailable` + reason | SMDI candles first, legacy bars only when SMDI answers `no_provider`, nothing otherwise |
| `/dashboard` Market panel | provider strip (`Binance · polled`, `Alpaca · not configured`, …) and a per-symbol chip | SMDI `/quotes` for provenance; the tape itself is still the legacy feed and is labelled as such |
| `/market-analysis` rows | per-symbol source chip | same |

Rules the UI follows, all of them enforced in `describeFeed()` / `ProviderStatus`:

* A status is never upgraded. `PARTIAL` (Alpaca = IEX only), `DELAYED`, `STALE`,
  `OFFLINE` and `UNAVAILABLE` each keep their own wording and colour.
* `connected` (socket) and `price` (bars) are separate facts. A provider with
  working REST history but no open socket reads **polled**, not "live" and not
  "offline".
* A symbol with no closed bar shows `price: null` and the reason; the dashboard
  then labels the visible price with its real origin (`yahoo · legacy`) instead
  of borrowing SMDI's status.
* Levels from an analysis are only drawn when `reasoning.symbol/timeframe` match
  the chart on screen, so a XAUUSD read can no longer paint entry/stop onto a
  BTCUSDT chart.

Live updates: `useSmdiStream` opens `/api/desk/market-data/ws` same-origin and
subscribes to the active symbol/timeframe. Verified that Next 16 rewrites *do*
carry the WebSocket upgrade, so the session cookie authenticates the socket
without exposing the API host. If the socket cannot open, or closes before it
acknowledges, the chart says "blocked" and keeps polling — it never claims to be
streaming when it is not.

Verified in headless Chrome with a signed-in session:

| Page | Evidence |
| --- | --- |
| `/terminal` BTCUSDT | badge `BINANCE SPOT · LIVE`, real 15m Binance candles, `binance` in the footer |
| `/terminal` XAUUSD | badge `YAHOO · DELAYED`, SMDI bars from `GC=F`, no legacy fallback needed |
| `/dashboard` | `BINANCE SPOT · LIVE` on BTC/ETH, `YAHOO · DELAYED` on the five Yahoo instruments, strip shows `Binance · polled`, `yahoo · polled`, `+3 not configured` |
| `/market-analysis` | same per-row provenance |

No horizontal overflow at 1440 or 390 px. The only console entry is the expected
HTTP 409 `no_provider` for the Yahoo instruments.

