# SABAY ANALYTICS — architecture (as built)

Last verified against the running tree (`backend/` + `homepage/`).

## Runtime

```
browser ──HTTP──▶ Next.js (port 3100)
   │                ├── /api/desk/*  → rewrite → FastAPI (127.0.0.1:8000/api/v1/*)
   │                └── /api/desk/markets/stream → dedicated SSE proxy route
   └──EventSource──▶ SSE: status / tick / candle
FastAPI
   ├── market data:  feed.py (Yahoo/Binance/Biquote), biquote.py (managed SignalR worker)
   ├── engines:      22 deterministic strategies (app/engines)
   ├── research:     news.py (RSS), calendar.py (TradingView), sentiment.py (Fear&Greed)
   ├── agents:       six_agents.py  ← the six-agent panel
   │                 desk_llm.py    ← single-model desk read + 9-specialist panel (legacy, kept)
   └── SQLite:       backend/data/desk.db
```

## Six-agent pipeline

`POST /api/v1/agents/analyze` → `app/services/six_agents.analyze_six()`

| # | Agent | Input | Deterministic? |
|---|---|---|---|
| 1 | Technical | all 22 engines over the same bars + EMA-based HTF/LTF bias + the deterministic card | yes |
| 2 | Fundamental | TradingView economic calendar (actual/forecast/previous for the symbol's economies), macro regime | yes (interpretation labelled) |
| 3 | Sentiment | Fear & Greed (crypto), volatility/regime readings, volume proxies | yes (proxies labelled) |
| 4 | News | public RSS headlines per symbol + scheduled high-impact events | yes (no scoring) |
| 5 | Risk | `app/engines/risk.validate_trading_plan` over the card's plan: ordering, R:R floors, spread, sizing | yes |
| 6 | Final | one LLM call over the five reports, then `validate_final_decision()` | LLM + Python gate |

Execution: agents 1–4 run concurrently (`asyncio.gather` + per-agent timeout + failure isolation),
risk runs on the deterministic plan, final runs last. A failed agent is reported as
`status: error` with its message; it is never converted into a neutral opinion. `missing_agents`
travels with the final report.

## Decision contract

`BUY | SELL | BUY_LIMIT | SELL_LIMIT | NO_SETUP` — enforced in `six_agents.DECISIONS` and re-checked
by `validate_final_decision()`:

1. risk `REJECTED` → `NO_SETUP`
2. data `STALE/OFFLINE/UNAVAILABLE` → `NO_SETUP`
3. no deterministic plan → `NO_SETUP` (a decision may never carry invented prices)
4. direction must match the plan's side
5. `stop < entry < tp1 < tp2` (SELL mirrored)
6. limit entries must sit on the correct side of the market
7. TP1 R:R ≥ 1.0

`NO_TRADE` is the legacy spelling: `normalize_decision()` maps it to `NO_SETUP` on read, so
historical rows and old model replies stay readable without a second decision system.

## Where each requirement lives

| Requirement | File |
|---|---|
| strategy inventory + statuses | `app/services/six_agents.py` (`STRATEGY_SPECS`, `_strategy_reports`) |
| deterministic plan (entry/SL/TP1/TP2) | `app/services/engine.py` (`analyze`, `strategy_market_data`) |
| risk gates | `app/engines/risk.py` (`validate_trading_plan`) |
| calendar / news / sentiment feeds | `app/services/{calendar,news,sentiment}.py` |
| API | `app/api/agents.py` |
| frontend panel | `homepage/src/components/app/terminal/six-agents-panel.tsx` |
| tests | `backend/tests/test_six_agents.py` |
| browser verification | `homepage/scripts/verify-six-agents.mjs` |
