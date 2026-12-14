# Implementation plan and what actually happened

Scope was set by the master brief (20 sections). This file records the plan and
the real outcome, including the parts that were already built before this session.

## Discovery result

The platform was already substantial: 377 backend tests, 21 app routes, a working
auth stack (password + Google OAuth), an engines library (indicators, structure,
ICT, SMC, levels, MTF, regime, risk), an LLM layer with agents and validation, the
SMDI market-data module, and a production build split (`.next-dev` / `.next-prod`).

So this session did **not** rewrite the platform. It verified the brief's
highest-risk claims against the code and fixed the defects that were real.

## Work items

| # | Item | Status |
| --- | --- | --- |
| 1 | Repository discovery, inventory, doc set | DONE |
| 2 | Verify chart updates are incremental (brief §3) | **DEFECT FOUND + FIXED + VERIFIED** |
| 3 | Verify chart viewport survives live polls | **VERIFIED (0 drift over 12 s)** |
| 4 | Provider timestamp / data age in the UI (brief §3) | ADDED + VERIFIED |
| 5 | Failed refresh must not blank the chart | **DEFECT FOUND + FIXED + VERIFIED** |
| 6 | Polling backoff after provider failure | ADDED (5→60 s, capped) |
| 7 | Yahoo 429 cooldown (no IP-wide hammering) | ADDED + unit-tested |
| 8 | Yahoo adapter for FX/metals/index symbols | ADDED (previous session) |
| 9 | Canonical quotes endpoint with `price: null` honesty | ADDED + tested |
| 10 | Provider strip + per-symbol provenance chips | ADDED + browser-verified |
| 11 | Analysis levels gated to the chart's symbol/timeframe | **DEFECT FOUND + FIXED** |
| 12 | 24/7 Windows operations (start/stop/health/watch) | ADDED + health run verified |
| 13 | Full backend suite | 377 passed |
| 14 | TypeScript + production build | clean / exit 0 |
| 15 | Route sweep (21 routes) | all 200 |

## Explicitly not done in this session

| Item | Why |
| --- | --- |
| UI redesign from scratch | The desk already has a coherent light design system (`desk3.css`, `deck.css`). Re-skinning 21 routes would have replaced working UI with unverified UI; the brief's own rule is "avoid unnecessary rewrites". |
| Live verification of Alpaca / Twelve Data / BiQuote | No credentials exist in this environment. Their adapters are fixture-tested only and say so. |
| Redis / Kafka / queue workers | The brief forbids heavyweight infrastructure without measured need; the process handles the desk's load with in-process buses and SQLite. |
| Tick-level storage | Retention and write amplification; closed candles + provider state are enough for the product. |
| Latency SLAs from providers | Yahoo/Alpaca/Twelve Data do not guarantee latency, so only measured, local timings are reported. |

## Order of work used

1. Read the tree, count tests, list routes, confirm which providers have adapters.
2. Reproduce the chart defects in a real browser (headless Chrome, signed-in).
3. Fix chart update path + failure handling; re-verify with a gesture-based probe.
4. Harden the provider side (cooldown) so the UI fix is not fighting a 429 storm.
5. Add the operational scripts, run the health check.
6. Re-run backend suite + build + route sweep; write these documents.
