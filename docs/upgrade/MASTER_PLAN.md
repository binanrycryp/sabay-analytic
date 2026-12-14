# Master plan and status

Scope: integrate the existing strategies into a six-agent analysis architecture, add deterministic
risk validation, unify the decision vocabulary on `NO_SETUP`, and surface all of it in the Terminal.

## Phases

| Phase | Work | Status |
|---|---|---|
| 1 | Audit the repository, discover every implemented strategy | COMPLETED AND VERIFIED |
| 2 | Strategy inventory (`EXISTING_STRATEGY_INVENTORY.md`) | COMPLETED AND VERIFIED |
| 3 | Architecture / plan / progress / known issues / test results | COMPLETED AND VERIFIED |
| 4 | Integrate all 22 strategies into the Technical Analyst | COMPLETED AND VERIFIED |
| 5 | Implement the five analytical agents + final decision | COMPLETED AND VERIFIED |
| 6 | Orchestration: concurrency, timeouts, isolation, missing-report reporting | COMPLETED AND VERIFIED |
| 7 | Market data review (providers, freshness, candles) | COMPLETED AND VERIFIED (no changes needed this round) |
| 8 | Deterministic risk gates + five-decision contract | COMPLETED AND VERIFIED |
| 9 | Frontend: six-agent panel, real strategy names, NO SETUP | COMPLETED AND VERIFIED |
| 10 | Tests + final audit | COMPLETED AND VERIFIED |

## What was actually built

1. **`app/services/six_agents.py`** — the six agents, their structured reports, the deterministic
   plan hook, the final-decision gate and `normalize_decision()`.
2. **`app/api/agents.py`** — `POST /agents/analyze`, `GET /agents/decisions`.
3. **`app/services/engine.py`** — `strategy_market_data()`, `bars_have_volume()`,
   `run_strategy_output()` so the panel and the card share one input contract; TP2 is now forced
   beyond TP1 (a real ordering bug the risk validator caught).
4. **`app/services/desk_llm.py`** — emits `NO_SETUP`; accepts the legacy spelling on read.
5. **`app/engines/llm/{agents,validation}.py`**, `app/engines/learning.py` — same vocabulary.
6. **Frontend** — `six-agents-panel.tsx`, an `Agents` tab in the terminal dock, types for the
   payload, and `NO SETUP` labels in every place a side is displayed.
7. **Tests** — `backend/tests/test_six_agents.py` (26 tests) and
   `homepage/scripts/verify-six-agents.mjs` (11 browser/API checks).

## Deliberately not done

- Broker order execution (out of scope by the brief).
- A second decision system: the older single-model read keeps working but now speaks `NO_SETUP`.
- Any invented strategy, sentiment score, news score or calendar value.
