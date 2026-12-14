# API Documentation — Engine Library

Base path: `/api/v1`. Discovery is public; execution and writes require an
authenticated session (cookie or `Authorization: Bearer <token>`).

Responses use the existing desk envelope:

```json
{ "ok": true, "data": { } }
{ "ok": false, "error": { "code": "not_found", "message": "…", "details": null } }
```

| Code | HTTP |
|---|---|
| `bad_request` | 400 |
| `unauthorized` | 401 |
| `forbidden` | 403 |
| `not_found` | 404 |
| `conflict` | 409 |
| `rate_limited` | 429 |

## Discovery

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/engines/catalog` | — | All engine metadata, categories, config version |
| GET | `/engines/parameters` | — | Full parameter catalog (defaults, ranges, purpose) |
| GET | `/engines/{engine_id}` | — | One engine's metadata + JSON tool schema |
| GET | `/engines/llm/tools` | ✔ | Allowlisted tools for function calling |
| GET | `/strategies` | — | Strategy picker: `{count, auto, strategies[], categories[]}` from the engine registry |

### Desk analysis with a chosen strategy

`GET /markets/analysis?symbol=&timeframe=&risk=&playbook=` accepts any `id` from
`/strategies` (or nothing for Auto). When a strategy id is given, that engine is run over the
same bars and its own read is attached as `strategy`:

```json
"strategy": {
  "id": "bbma.setups", "name": "BBMA Setups", "category": "bbma",
  "status": "success", "bias": null,
  "evidence": [{"kind": "bbma.trend", "statement": "MA stack is bearish: …", "value": 3755.23}],
  "warnings": [], "duration_ms": 3
}
```

`strategy` is `null` for Auto, and the block always reports the engine's real status —
a failing engine is reported, never hidden.

### LLM platform

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/engines/llm/providers` | ✔ | Configured providers, order and models (no keys) |
| GET | `/engines/llm/health?probe=true` | ✔ | Live per-provider reachability |

## Execution

| Method | Path | Auth | Body |
|---|---|---|---|
| POST | `/engines/{engine_id}/run` | ✔ | `{ "data": MarketData, "overrides": {}, "options": {}, "completed_only": true }` |
| POST | `/engines/llm/tools/{engine_id}/execute` | ✔ | tool arguments (see LLM doc) |

Execution never consumes desk quota. Limits: 5,000 candles per call, 8 s tool
timeout, input validated by Pydantic before any engine runs.

Example:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/engines/technical.momentum/run \
  -H 'content-type: application/json' -b cookies.txt \
  -d '{"data":{"symbol":"XAUUSD","asset_class":"metals","timeframe":"15m","candles":[…]},
       "overrides":{"rsi_period":21}}'
```

## Validation

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/engines/validate/market-data` | ✔ | Structural quality report (gaps, duplicates, freshness) |
| POST | `/engines/validate/plan` | ✔ | Deterministic plan validation + metrics |

`validate/plan` body: `{ "plan": TradingPlan, "atr": 8.0, "spread": 0.4,
"contract": {...}, "account": {...}, "min_reward_risk": 1.35 }`.

## Orchestration

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/engines/analysis` | ✔ | Run the specialist panel; returns `unavailable` when no router is configured |

Body: `{ "symbol", "asset_class", "timeframe", "candles", "question?",
"options?", "account?", "contract?", "spread?" }`.

Without a provider the response still contains the deterministic `evidence`
bundle and an explicit note — no invented findings.

## Research providers

| Method | Path | Auth |
|---|---|---|
| GET | `/engines/research/status` | ✔ |
| POST | `/engines/research/news` | ✔ |
| GET | `/engines/research/calendar?days=7` | ✔ |
| GET | `/engines/research/macro?indicator=cpi&country=US` | ✔ |

All return `status: "unavailable_data"` with `items: []` until a real provider is
registered in `app/engines/fundamentals.py::research_registry`.

## Learning

| Method | Path | Body |
|---|---|---|
| POST | `/engines/learning/signals` | `{proposal, snapshot}` |
| POST | `/engines/learning/signals/{id}/outcome` | `{outcome, exit_price?}` |
| POST | `/engines/learning/signals/{id}/investigate` | — |
| GET | `/engines/learning/lessons?category=&tags=&limit=` | — |
| POST | `/engines/learning/lessons` | `{category, statement, validated, sample_size, tags}` |
| GET | `/engines/learning/performance` | — |
| POST | `/engines/learning/change-proposal` | `{sample_size, out_of_sample, improvement_r}` |

Outcomes: `TP1`, `TP2`, `SL`, `CANCELLED`, `EXPIRED`, `INVALIDATED`.

## Database

Two additive tables are created by `init_db()` (no drop, no rewrite):

- `engine_signals` — proposal fields, publication timestamp, snapshot JSON,
  outcome, exit, R multiple.
- `engine_reviews` — post-trade findings per signal.
- `engine_lessons` — curated lessons by category with validation and sample size.

There is no Alembic in this project; `Base.metadata.create_all` is the existing
migration mechanism and the new tables follow it. A migration tool can be added
later without changing these schemas.
