# LLM Tool Interface

`app/engines/llm/tools.py` turns the registry into a controlled tool surface.

## Discovery

`GET /api/v1/engines/llm/tools` returns OpenAI-style definitions:

```json
{
  "name": "technical_momentum",
  "engine_id": "technical.momentum",
  "description": "RSI(14), MACD(12,26,9), …",
  "category": "technical",
  "min_bars": 35,
  "parameters": {
    "type": "object",
    "properties": {
      "symbol": {"type": "string"},
      "asset_class": {"enum": ["forex","metals","indices","stocks","crypto","commodities"]},
      "timeframe": {"type": "string"},
      "candles": {"type": "array", "items": {...}, "minItems": 35},
      "overrides": {"type": "object"},
      "options": {"type": "object"}
    },
    "required": ["symbol","asset_class","timeframe","candles"]
  }
}
```

## Controls

| Control | Implementation |
|---|---|
| Allowlist | `ToolPolicy.allowlist`; unknown or blocked ids return `tool_not_allowed` |
| Schema | `ToolArguments` (`extra="forbid"`) + `MarketData` validation |
| Size cap | `ToolPolicy.max_bars` (default 5,000) → `payload_too_large` |
| Timeout | Thread with `future.result(timeout=8)` → `timeout` status |
| Errors | Uniform `{ok:false, error:{code,message,details}}` |

An LLM can never pass a raw DataFrame, a provider object, or unvalidated
numbers. Options are restricted to what the engine documents (`aggregate`,
`other`, `plan`, `contract`, `account`).

## Agent roles

`app/engines/llm/agents.py` defines eleven roles: chart, technical, ICT/SMC,
structure, macro, news, fundamental, sentiment, risk, independent critic, and
final decision maker. Each role declares the engines it may read. The
orchestrator runs specialists in parallel, then invokes the critic when
directions disagree, then the decision maker.

## Configured providers

`app/engines/llm/providers.py` reads `backend/.env` (never committed) and builds an
`OpenAICompatibleRouter`. All five providers speak Chat Completions, so one client
covers them. Order is `LLM_PROVIDER_ORDER`; the first successful answer wins.

| Provider | Base URL | Role |
|---|---|---|
| Cloudflare Workers AI | `.../accounts/{account}/ai/v1` | primary (fastest free tier) |
| xKiro | `https://api.xkiro.com/v1` | free `:free` models |
| NVIDIA NIM | `https://integrate.api.nvidia.com/v1` | free NIM catalog |
| BlazeAPI | `https://api.blazeapi.org/paid/v1` | key-restricted models |
| Groq | `https://api.groq.com/openai/v1` | needs a `gsk_` key |

Model selection: decision/critic roles use the provider's reasoning model, every
other role uses its fast model. `content` falling back to `reasoning_content`
keeps reasoning models usable. Keys are never returned by an endpoint, a log line
or an error message; tests assert this.

Health check: `GET /api/v1/engines/llm/health?probe=true` reports per provider
`ok` / `reachable` (no `/models` endpoint) / `unauthorized` / `unreachable`.

One strict retry is issued when a specialist returns non-JSON. Failures are
reported per role (`status: "error" | "unavailable"`), never invented.

## Model router

`ModelRouter` is a protocol (`select(role, require=…)` + `async complete(request)`).
`UnavailableRouter` is the default. `StaticRouter` exists for tests and
single-provider deployments. No provider SDK is imported by any deterministic
module.

## Publish gate

A decision proposal is accepted only when `PublishGate` (Python) confirms:

1. schema validity (`SignalProposal`, `extra="forbid"`);
2. every `evidence_refs` entry exists in the evidence bundle;
3. at least two resolvable references for a BUY/SELL (one for NO_TRADE);
4. non-empty invalidation conditions;
5. the risk engine accepts the plan (ordering, distinct TP1/TP2, R:R floor,
   spread, sizing).

`SignalRejected` is raised otherwise. The LLM cannot write to the signal table
directly; the API's learning endpoint stores only gate-validated proposals.

## Orchestration outcome

```json
{
  "status": "completed | unavailable | rejected",
  "evidence": { "technical.momentum": { …EngineOutput… } },
  "findings": [ { "role": "technical_analyst", "direction": "bullish", "confidence": 0.6 } ],
  "critique": null,
  "proposal": { "side": "BUY", "entry": 2402.1, "stop_loss": 2390.4, "tp1": 2425.5, "tp2": 2449.0 },
  "decision": { "accepted": true, "status": "accepted", "issues": [] },
  "notes": []
}
```

`status: "unavailable"` is returned when no router is configured — with the full
deterministic evidence attached. The system never fabricates analyst output.
