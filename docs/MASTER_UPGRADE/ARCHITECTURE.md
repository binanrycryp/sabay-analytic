# SABAY ANALYTICS — architecture (as it actually is)

Last verified: this session, against the running tree (`backend/` + `homepage/`).

## Runtime shape

```
browser ──HTTP──▶ Next.js 16 (port 3100, .next-prod)
   │                 │  /api/desk/*  →  rewrite  →  FastAPI (127.0.0.1:8000)
   └──WebSocket──────▶  /api/desk/market-data/ws  →  same FastAPI process
                                                     ├── SMDI (app/smdi)
                                                     │     ├── providers: binance, alpaca, twelvedata, biquote, yahoo
                                                     │     ├── candle builders 1m…1mo
                                                     │     ├── history + LRU cache
                                                     │     └── SQLite store (closed bars, provider state)
                                                     ├── engines (app/engines)
                                                     │     ├── indicators, structure, ICT, SMC, levels, MTF, regime
                                                     │     ├── risk validation
                                                     │     └── LLM agents + providers + validation
                                                     └── services (feed, market, plans, agent, calendar, grading…)
SQLite: backend/data/desk.db (dev/prod), tests use a throw-away file per run.
```

Two market-data paths exist on purpose and are labelled in the UI:

| Path | Used by | Contract |
| --- | --- | --- |
| **SMDI** (`/api/v1/market-data/*`) | terminal chart, quotes, provider status, dashboard provenance | canonical `Tick`/`Candle`, explicit `LIVE/DELAYED/STALE/OFFLINE/UNAVAILABLE/PARTIAL`, no silent provider swap |
| **legacy feed** (`/api/v1/markets/*`) | quote tape, alerts form, analysis, calendar, sentiment | warm-cache poller over Binance mirror + Yahoo, `live` boolean |

The tape is not dressed up as SMDI data: it is labelled `tape live` next to the
provider strip, and every SMDI-backed price carries its own chip.

## Backend modules

| Area | Files |
| --- | --- |
| HTTP | `app/api/{auth,google,desk,trading,content,account,meta,engines,markets}.py`, `app/smdi/gateway.py` |
| Core | `app/core/{config,db,deps,security}.py` |
| Market data (new) | `app/smdi/{schemas,catalog,base,registry,candles,ingest,quality,history,store,service,gateway}.py`, `app/smdi/providers/*.py` |
| Market data (legacy) | `app/services/feed.py`, `app/services/market.py` |
| Analysis engines | `app/engines/{indicators,analyzers,llm,risk,data,schemas,registry,bootstrap}.py` |
| Product logic | `app/services/{plans,agent,desk_ai,analysis,calendar,sentiment,grading,usage,notify,backtest,engine}.py` |
| Persistence | `app/models.py` (users, sessions, cards, card_events, trades, signals, alerts, chat, usage, md_*) |

## Frontend modules

| Area | Files |
| --- | --- |
| Shell | `src/components/app/shell.tsx`, `src/app/(app)/layout.tsx` |
| Terminal | `src/app/(app)/terminal/page.tsx` + `components/app/terminal/{desk-rail,market-watch,analysis-dock,ai-console}` |
| Chart | `components/app/candles-chart.tsx` (incremental updates), `desk-chart.tsx` (SMDI-first wrapper) |
| Market data client | `src/lib/market.ts` (legacy tape), `src/lib/smdi.ts`, `use-smdi-quotes.ts`, `use-smdi-stream.ts` |
| Status surfaces | `components/app/data-status.tsx` |
| Other pages | dashboard, signals, market-analysis, chart-analyzer, indicators, news, news-signals, alerts, backtest, track-record, my-trades, best-setup, ai-chat, settings, subscription, promo, telegram |

## Contracts that must not regress

1. **Status honesty** — a delayed feed never reports `LIVE`; `connected` (socket)
   and price quality are separate fields (`status` vs `stream`).
2. **No fabricated numbers** — missing volume/bid/ask/price stay `null`.
3. **No provider substitution** — `ProviderRegistry.select()` raises instead of
   picking a neighbour.
4. **Closed bars only** for history and persistence; a forming bar is never
   written.
5. **UTC bucketing** — `Timeframe.bucket_start/end`, weeks start Monday, months
   are calendar months; provider stamps are floored to the bucket.
6. **Chart viewport is user-owned** — incremental `series.update()` on polls,
   `setData` + `fitContent` only on first paint or a dataset change.
7. **One connection per provider per process**, fanned out to all consumers.
