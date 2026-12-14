# Market data architecture — SABAY ANALYTICS

Status: as-built after the Phase 1–4 optimisation. Every claim here is checkable
in the files named.

## One live path, one fallback

```
provider (Yahoo REST / Binance REST)
        │  shared keep-alive httpx client
        ▼
backend/app/services/feed.py        ← ingestion, normalisation, aggregation,
        │                             cache, warm loop, circuit breaker
        ▼
backend/app/services/market.py      ← symbol metadata, digits, tape fallback,
        │                             closed-candle contract for engines
        ▼
backend/app/api/markets.py          ← /quotes /candles /analysis /calendar
        │                             /sentiment /ask /diagnostics
        ▼  Next.js rewrite /api/desk/* → /api/v1/*
frontend/src/lib/market.ts          ← 3 s quote poller (one per tab)
frontend/src/app/(app)/terminal     ← chart poll 5 s, forming bar merged
frontend/src/components/app/candles-chart.tsx
                                    ← setData only on key change,
                                      series.update() for the forming bar
```

## Providers

| Desk symbol | Provider | Endpoint | Semantics |
|---|---|---|---|
| BTCUSDT, ETHUSDT | Binance public mirror | `data-api.binance.vision/api/v3/klines`, `/ticker/24hr` | spot, real-time |
| XAUUSD (preferred) | Biquote (SignalR) | live mid from the Biquote public feed | OTC broker mid, ~4 s old in validation |
| XAUUSD (fallback) | Yahoo Finance | `query1.finance.yahoo.com/v8/finance/chart/GC=F` | COMEX front month, **venue-delayed (~10 min)** — labelled `DELAYED`, never `LIVE` |
| EURUSD, GBPUSD | Yahoo | `…/EURUSD=X`, `…/GBPUSD=X` | cash FX, ~30–60 s poll delay |
| NAS100 | Yahoo | `…/^NDX` | cash index |
| USO | Yahoo | `…/CL=F` | WTI front month |

Symbol mapping lives in `feed.FEED`; timeframes in `feed.INTERVALS`.

## Second stack: SMDI (`backend/app/smdi/`)

An adapter-based layer (binance, biquote, alpaca, twelvedata) with a WebSocket
gateway. It is **not started** (`SPT_SMDI_AUTOSTART` defaults to false) and is not
a second source of truth for the desk: the legacy feed above is authoritative.
SMDI adds coverage only where credentials exist — see `KNOWN_LIMITATIONS.md`.

## Candle contract

`/markets/candles` returns:

* `candles[]` — **closed** bars only: `{t,o,h,l,c,v}` plus `provider`, `is_closed: true`.
* `forming` — the current incomplete bar, `is_closed: false`, or `null`.
* `data_status`, `provider`, `received_at`, `provider_ts`, `age_ms`.

Engines (`analysis.py`, `backtest`, grading) only ever read `candles[]`, so a
forming bar can never move a signal. The chart draws `candles[] + forming`.

## Two consumer paths (documented exception)

The repo now contains two candle sources, and that is deliberate:

1. **`/api/v1/markets/candles` (desk feed, `feed.py`)** — the authoritative path.
   Owns the refresh engine, the UTC-aggregation contract, the forming/closed
   split and the freshness header. Used by the workspace, the analysis engines,
   the backtester and the dashboard's fallback.
2. **`/api/v1/market-data/candles` (SMDI)** — adapter-normalised candles with a
   provider/status header. It covers crypto (Binance) and, since the Yahoo adapter
   was added, gold/FX/indices through Yahoo. The terminal chart reads this path.

Both report a provider, a status and their own timestamps. They must not drift:
if a third source is added, it has to implement the same status vocabulary
(LIVE/DELAYED/STALE/OFFLINE/UNAVAILABLE) and expose the forming bar separately.
The desk feed remains the one engines are allowed to read for analysis.

`desk-chart.tsx` only asks SMDI for BTCUSDT/ETHUSDT; every other instrument goes
straight to the desk feed, so a poll no longer pays a guaranteed 409.

### Freshness is judged by the provider that actually answered

`feed._data_status` resolves expectations per `(symbol, provider)`, not per symbol:
a live Biquote gold mid is `LIVE`, the Yahoo/COMEX fallback for the same symbol is
`DELAYED` at any age (`_DELAYED_VENUES`), FX is `LIVE` up to 3 min, crypto up to
8 s, a closed index becomes `STALE` instead of pretending to be current.

## Refresh cadence

| Loop | Target | Where |
|---|---|---|
| Quotes warmer | 2 s | `feed._warmer_loop` → `feed.refresh_quote` |
| Candles warmer | 6 s | `feed._warmer_loop` → `feed.refresh_candles` |
| Browser quotes | 3 s | `market.ts` |
| Browser chart | 5 s | terminal page |

Provider cadence is the ceiling: a provider that prints once a minute cannot be
made to tick every two seconds, and the payload says so via `provider_ts`.

Measured after the optimisation (10-minute live run, `live-validation.json`):

| Symbol | Quote refresh | Candle series refresh | Provider age (median) | Status seen |
|---|---|---|---|---|
| BTCUSDT | 3.3 s (1.8 s idle) | 8.6 s (6.7 s idle) | 1.1 s | LIVE |
| ETHUSDT | 3.5 s | 10.7 s | 1.2 s | LIVE |
| EURUSD | 3.4 s | 10.7 s | 39.7 s | LIVE |
| GBPUSD | 3.4 s | 10.5 s | 40.5 s | LIVE |
| XAUUSD | 3.4 s | 8.7 s | 612.9 s | DELAYED (venue delay) |
| NAS100 | 3.4 s | 10.0 s | 50 715 s | STALE (index closed) |

Before: quotes every 11.6 s, candles every 24–47 s.
