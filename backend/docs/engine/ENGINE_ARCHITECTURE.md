# Engine Architecture

SABAY Analytics is a modular monolith. Deterministic Python engines compute and
detect; LLM agents interpret, challenge and synthesise. The engines are not
allowed to make trading decisions, and the LLMs are not allowed to invent data.

## Layering

```
backend/app/engines/
├── config.py            central, versioned, validated parameter catalog
├── schemas.py           Candle, MarketData, EngineInput/Output, Evidence, Warnings
├── errors.py            EngineError hierarchy + status vocabulary
├── data.py              arrays, quality reports, alignment, sessions, windows
├── base.py              BaseEngine (validation, timing, envelope)
├── registry.py          EngineRegistry (register / discover / run)
├── bootstrap.py         explicit registration of the 14 engines
├── indicators/          pure math: numeric, moving_averages, momentum,
│                        volatility, trend, volume
├── analyzers/           engines: technical, price_action, structure, ict,
│                        smc, levels, regime, mtf (incl. correlation)
├── risk.py              plan validation, stops, sizing, RiskConfig
├── fundamentals.py      provider protocols + normalized research records
├── llm/
│   ├── tools.py         allowlisted tool catalog with caps and timeouts
│   ├── router.py        provider-neutral ModelRouter interface
│   ├── agents.py        specialist panel → critic → decision orchestration
│   └── validation.py    PublishGate (no LLM may bypass it)
├── learning_models.py   signal / review / lesson tables
└── learning.py          lifecycle, investigation, metrics, guardrails
```

Dependencies point downwards only: analyzers → indicators → numeric; nothing in
`indicators/` imports an analyzer, and no deterministic module imports an LLM
provider SDK.

## Five responsibilities

| Responsibility | Where | Rule |
|---|---|---|
| Market data | `schemas.py`, `data.py` | Validate, never fabricate or fill gaps |
| Deterministic engines | `indicators/`, `analyzers/`, `risk.py` | Reproducible, parameterized, no signals |
| LLM intelligence | `llm/` | Interprets supplied evidence only; routed by capability |
| Plan validation | `risk.py`, `llm/validation.py` | Python decides whether a plan may be published |
| History & learning | `learning.py`, `learning_models.py` | Snapshot at publication; lessons curated; no auto-apply |

## Execution flow

```
MarketData ──validate──> BaseEngine.run
                          ├─ resolve parameters (overrides, validated)
                          ├─ check warm-up (minimum_bars)
                          ├─ _compute(data, config, options)  ← pure
                          ├─ attach evidence, warnings, quality
                          └─ EngineOutput (uniform envelope)

LLM tool call ──allowlist + caps──> EngineToolCatalog.execute ──timeout──> EngineOutput
LLM proposal ──schema──> PublishGate ──risk engine──> accepted | rejected
```

## Determinism and quality

- Every output carries `config_version`, the full resolved parameter set and a
  `deterministic_key` (engine, version, symbol, timeframe, bar count, last bar,
  config fingerprint).
- All rolling calculations use explicit warm-ups; insufficient data returns
  `status="insufficient_data"` with a reason, never zeros.
- No engine reads a bar after the index it is reporting on. Swing pivots carry a
  separate `confirm_index`; structure breaks require a close; Ichimoku exposes the
  standard displaced plot under an explicitly labelled `chikou_plot`.

## Failure model

| Status | Meaning |
|---|---|
| `success` | Result produced |
| `insufficient_data` | Warm-up not satisfied |
| `invalid_input` | Bad parameters or request shape |
| `unavailable_data` | External provider not configured |
| `calculation_error` | Unexpected internal failure (logged) |
| `timeout` | Tool execution exceeded its budget |
