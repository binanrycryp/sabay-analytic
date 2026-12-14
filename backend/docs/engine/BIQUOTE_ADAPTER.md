# Biquote XAUUSD adapter

Live gold for the SABAY desk, from the public (key-free) Biquote API and its
SignalR hub. One managed upstream connection serves the chart, the quote cache,
the signal engine snapshot and the SSE stream the browser reads.

Provider documentation: <https://biquote.io/docs/>

---

## 1. What the provider gives us

| Capability | Endpoint / event | Notes |
|---|---|---|
| Latest tick | `GET https://biquote.io/api/XAUUSD` | `mid` is the price; `last` is always `0` for FX/CFD |
| OHLC history | `GET https://biquote.io/api/XAUUSD/ohlc?interval=1m&limit=300` | `{symbol, interval, bars:[…]}`, newest first, `isOpen` marks the forming bar |
| Tick stream | SignalR `wss://biquote.io/hubs/tick` | `Subscribe(['XAUUSD'])` → `ReceiveTick` |
| Closed candles | same hub | `SubscribeCandles(['XAUUSD'], '1m')` → `ReceiveCandle` |

Documented intervals: `1m 5m 15m 30m 1h 4h 1d`. Documented archive depth (a
larger `limit` is clamped, never trusted): M1 300 · M5 288 · M15/M30 192 ·
H1 168 · H4 180 · D1 500.

SignalR is **not** plain WebSocket JSON: the negotiate handshake, framing and
invocation shapes are protocol-specific. The adapter uses `pysignalr`, the
asyncio client for the ASP.NET Core SignalR protocol.

Subscriptions do **not** survive a reconnect, so every `on_open` re-sends
`Subscribe` and `SubscribeCandles` for all seven intervals.

---

## 2. Where it sits in the architecture

```
                 ┌──────────────────────────── backend process ───────────────────────────┐
Biquote REST ───▶│ app/services/biquote.py                                                │
Biquote SignalR ─┼─▶ one worker thread (own asyncio loop)                               │
   (1 socket)    │      ├─ ReceiveTick  → validate → dedupe → tick snapshot + bar book   │
                 │      ├─ ReceiveCandle→ validate → confirm closed bar                  │
                 │      └─ REST history → bootstrap / refresh closed bars                │
                 │                                                                        │
                 │  feed.quote("XAUUSD")     ◀── mid + bid/ask/spread + measured status   │
                 │  feed.chart_bars("XAUUSD") ◀── closed bars + forming bar + provenance  │
                 └───────────────┬─────────────────────────────────────────────────────────┘
                                 │
        ┌────────────────────────┼─────────────────────────────┬──────────────────────┐
        ▼                        ▼                             ▼                      ▼
 /api/v1/markets/quotes   /api/v1/markets/candles    /api/v1/markets/stream     engines, cards,
 (chart header, watchlist) (history for the chart)   (SSE: tick/candle/status)   indicators, backtest
```

The frontend never connects to a provider. It reads the SSE stream and applies
deltas to the chart, so there is exactly one upstream connection per process and
one validated snapshot behind every consumer.

Files:

| File | Role |
|---|---|
| `app/services/biquote.py` | adapter: REST, SignalR worker, validation, bar book, freshness, snapshot |
| `app/services/feed.py` | routes `XAUUSD` to the adapter, keeps the labelled Yahoo fallback |
| `app/api/markets.py` | `/markets/biquote/status`, `/markets/stream` (SSE) |
| `app/main.py` | starts/stops the worker with the app lifespan |
| `homepage/src/lib/use-live-feed.ts` | EventSource hook (tick/candle/status) |
| `homepage/src/app/api/desk/markets/stream/route.ts` | streaming proxy (the rewrite path gzips and buffers SSE) |
| `homepage/src/components/app/feed-status.tsx` | provider/status strip |

---

## 3. Validation rules (nothing is repaired by guessing)

**Ticks** are rejected when the symbol is not `XAUUSD`, bid/ask is missing or
non-positive, the book is crossed (`ask < bid`), or no provider timestamp can be
parsed. A mid outside its own book is recomputed from `(bid+ask)/2`.

**Bars** are rejected when prices are non-positive, `high < max(open, close)`,
`low > min(open, close)`, the open time is not aligned to its own interval bucket,
or the bar starts in the future. Duplicate open times collapse to one bar (newest
record wins) and the series is sorted chronologically.

**Ordering** — a tick older than the last accepted tick is dropped and counted
(`ticks_out_of_order`); an exact repeat of the previous `(timestamp, bid, ask)` is
dropped and counted (`ticks_duplicate`). Ticks in the same second with different
prices are accepted.

**Gaps are counted, never filled.** `snapshot().intervals[tf].gaps` and the
`/markets/candles` payload report a missing window as a gap. Nothing is
interpolated: a missing bar stays missing.

---

## 4. Freshness (why a socket is not "LIVE")

`data_status` is computed from the **provider tick timestamp**, not from the fact
that the socket is open:

| Condition | `data_status` |
|---|---|
| tick age ≤ `SPT_BIQUOTE_LIVE_MS` (5 s) | `LIVE` |
| tick age ≤ `SPT_BIQUOTE_DELAYED_MS` (30 s) | `DELAYED` |
| tick age ≤ `SPT_BIQUOTE_STALE_MS` (120 s) | `STALE` |
| older, or no tick at all | `OFFLINE` |

`market_state` comes from the provider (`marketState` on REST; a brand-new tick is
also evidence the market is open). A closed market never reports `LIVE`: the last
known price is shown as `CLOSED`, not as a new print.

For candle series, a bar that sits more than three of its own buckets behind the
clock downgrades the series to `DELAYED` (ten buckets → `STALE`) even if the HTTP
fetch just happened. This is what keeps a licensed/delayed venue from being
labelled live.

REST is also probed every 30 s when the hub is silent for 20 s, so a dead feed
inside a live socket surfaces as `STALE`/`OFFLINE` instead of looking healthy.

---

## 5. Fallback policy

Explicit, labelled, never merged:

1. `XAUUSD` is served by Biquote while the adapter holds a tick younger than the
   stale window.
2. If it has nothing, the desk falls back to the labelled alternative
   (`yahoo` / `GC=F`, note `COMEX gold front month (venue delay)`). The payload
   carries that provider name, its own timestamps and a `DELAYED` status.
3. If neither works, the API returns an empty series with `OFFLINE` — never a
   fabricated one.

Biquote and Yahoo bars are never mixed inside one candle array. Prices carry their
own `provider` and `provider_symbol` fields, and the UI prints the active source.

---

## 6. HTTP surface

| Route | Purpose |
|---|---|
| `GET /api/v1/markets/biquote/status` | provider, symbol, feed source, connection, market state, data status, last tick (ISO + age), last candle, bid/ask/mid/spread, tick rate, counters, per-interval bar counts and gaps |
| `GET /api/v1/markets/candles?symbol=XAUUSD&timeframe=1m&count=300` | closed bars + forming bar with `provider`, `provider_ts`, `data_status`, `age_ms` |
| `GET /api/v1/markets/stream?symbol=XAUUSD&timeframe=1m` | SSE: `status`, `tick`, `candle`, heartbeat comment every 15 s |
| `GET /api/v1/markets/status` | includes the full Biquote snapshot under `biquote` |

The SSE endpoint is a plain `text/event-stream`; the Next.js streaming proxy at
`/api/desk/markets/stream` exists because the rewrite path runs the body through
the compression middleware and buffers gzipped SSE.

---

## 7. Configuration

| Variable | Default | Meaning |
|---|---|---|
| `SPT_BIQUOTE_ENABLED` | `1` | `0` disables the adapter entirely |
| `SPT_BIQUOTE_SYMBOL` | `XAUUSD` | instrument requested from the provider |
| `SPT_BIQUOTE_BASE_URL` | `https://biquote.io` | REST base |
| `SPT_BIQUOTE_HUB_URL` | `https://biquote.io/hubs/tick` | SignalR hub |
| `SPT_BIQUOTE_LIVE_MS` | `5000` | LIVE threshold |
| `SPT_BIQUOTE_DELAYED_MS` | `30000` | DELAYED threshold |
| `SPT_BIQUOTE_STALE_MS` | `120000` | STALE threshold |

No API key is used or required.

---

## 8. Failure and recovery behaviour

* The worker reconnects with exponential backoff (1 s → 30 s, jittered) and
  re-subscribes on every successful open.
* `reconnects`, `connected_at`, `disconnected_at` and `last_error` are all
  published in `/markets/biquote/status`.
* Malformed frames are counted (`ticks_rejected`, `candles_rejected`), not applied.
* Shutdown is graceful: the lifespan stops the worker, cancels pending tasks and
  closes the HTTP client.

---

## 9. Tests

| Suite | Covers |
|---|---|
| `tests/test_biquote.py` (46 tests) | tick/OHLC validation, dedupe, out-of-order, bounded buffer, bar aggregation and rollover, `ReceiveCandle` confirmation, freshness thresholds, closed-market labelling, snapshot shape, feed routing, labelled fallback, weekly aggregation |
| `homepage/scripts/verify-biquote.mjs` (11 checks) | live API candles, status block, chart render, provider badge, connection line, ticks arriving, viewport preserved, timeframe switch, symbol switch away and back, no page errors |
| `backend/scripts/biquote_soak.py` | 30-minute live run: tick frequency, tick age percentiles, interruptions, reconnects, candle consistency, CPU/memory |

See `BIQUOTE_LIVE_VALIDATION.md` for the measured run.
