# Test results

Recorded after the six-agent implementation, on the running tree.

## Backend

| Command | Result |
|---|---|
| `python -m pytest` | **601 passed** (1 known SMDI websocket teardown flake appears about once in three full runs and passes in isolation) |
| `python -m pytest tests/test_six_agents.py` | **26 passed** |
| `ruff check app scripts tests` | **All checks passed** |
| `mypy app` | **no issues in 110 source files** |
| `python scripts/final_verification.py` | **25/25 checks passed** |
| `python scripts/check_strategies.py` | all 22 strategies execute; 21 `success` on XAUUSD 1d, BTCUSDT 1h, EURUSD 1h; intraday gold additionally reports `technical.moving_averages` `INSUFFICIENT_DATA` (192 bars < 200) |

### What `tests/test_six_agents.py` proves

- the decision set is exactly the five official values, and legacy `NO_TRADE` maps to `NO_SETUP`;
- a risk-`REJECTED` plan can never become a trade;
- stale/offline data can never publish a trade;
- a decision without a deterministic plan carries no prices;
- a direction that contradicts the plan is refused;
- limit entries must be on the correct side of the market;
- a target inside the risk distance (TP1 R:R < 1) and inverted targets are refused;
- the Technical Analyst reports **every** registered strategy with an allowed status;
- volume strategies are `NOT_APPLICABLE` on a volume-less feed;
- the Risk Analyst refuses to evaluate when no plan exists, and certifies a real card's numbers;
- a failing agent is reported as `error` (never neutral) and appears in `missing_agents`;
- a `NO_SETUP` outcome never carries entry/stop/TP prices;
- the outcome serialises to the documented API shape.

## Frontend

| Command | Result |
|---|---|
| `npx tsc --noEmit` | clean |
| `npx next build` | exit 0 |
| `node scripts/verify-six-agents.mjs` | **11/11** — five decision types, legacy mapping, Agents tab runs the panel, all six agents displayed, real strategy names on screen, risk block, final decision in the five values, no page errors, API returns six reports, 22/22 strategies evaluated |
| `node scripts/verify-playbook.mjs` | 9/9 (strategy picker + refusals explained) |
| `node scripts/verify-nav.mjs` | 12/12 routes |
| `node scripts/verify-news.mjs` | 13/13 |

## Verified live behaviour (observed, not asserted by tests)

- The Final Decision agent times out when the network is degraded; the desk then returns
  `NO_SETUP` with the reason "the final decision model did not answer within 25 s" and no prices.
  That is the designed behaviour, not a failure of the gate.
- Fundamental agent read 8 released high-impact records for US/EU from the TradingView calendar.
- Technical agent: 2 bullish / 1 bearish / 15 neutral / 4 not applicable on one 15m gold snapshot,
  with the conflict sentence naming the strategies involved.


## 2026-12-10

| gate | result |
| --- | --- |
| `pytest` (backend) | 607 passed |
| `ruff check app scripts tests` | clean |
| `mypy app` | clean, 110 files |
| `next build` | exit 0 |
| `tsc --noEmit` | clean |
| `verify-chart-analyzer.mjs` | 8/8 |
| `verify-six-agents.mjs` | 11/11 |
| `verify-playbook.mjs` | 9/9 |
| image → candles → signal (live) | 23 candles, BUY 3,799.01 / 3,784.01 / 3,821.85 / 3,825.60 |


## 2026-12-10 (pass 2)

| gate | result |
| --- | --- |
| `pytest` (backend) | 618 passed |
| `ruff check app scripts tests` | clean |
| `mypy app` | clean, 112 files |
| `next build` | exit 0 |
| `tsc --noEmit` | clean |
| `verify-six-agents.mjs` | 11/11 |
| `verify-playbook.mjs` | 9/9 |
| `verify-decision-history.mjs` | 7/7 |
| `verify-chart-analyzer.mjs` | 8/8 |
| panel latency (live) | 11 s on the six agents (was 12–40 s on nine) |
| `risk.plan_validation` on a card | valid plan, TP1 1.441R / TP2 2.071R |
| crypto positioning (live) | BTC funding −0.0206%/8h, OI $754.5M from Deribit |


## 2026-12-10 (analyzer)

| gate | result |
| --- | --- |
| `pytest` | 627 passed |
| `ruff` / `mypy` | clean / clean (113 files) |
| `next build` / `tsc` | exit 0 / clean |
| `verify-chart-analyzer.mjs` | 12/12 |
| job read, measured | 26 s total (vision 10 s, agents 12 s, HTF 1 s) |
| image transcription | 24 candles after the third-provider retry |
| higher timeframe | 15m SELL vs 4h BULLISH -> reported as `conflicts` |


## 2026-12-10 (strategy summary + order type)

| gate | result |
| --- | --- |
| `pytest` | 639 passed |
| `ruff` / `mypy` | clean / clean (114 files) |
| `verify-chart-analyzer.mjs` | 12/12 |
| strategy readings on an image read | 18 -> 1 insufficient (history stitched to 90 bars) |
| order type measured | SELL LIMIT · entry 0.34% above price |
