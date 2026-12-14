# Known Limitations

Read this before presenting the system. Everything below is deliberate and
documented rather than hidden.

## Provider-dependent capabilities (not verifiable here)

| Capability | State | What is required |
|---|---|---|
| Live market data | Interface only | A `MarketData` producer (broker/exchange feed) writing completed candles |
| LLM specialists and final decision | **Live** through Cloudflare Workers AI, xKiro free models and NVIDIA NIM | Free tiers can rate-limit; Groq and several BlazeAPI models are rejected by their keys |
| Economic calendar | `unavailable_data` | An `EconomicCalendarProvider` registered in `research_registry` |
| Financial news (+ Khmer translation) | `unavailable_data` | A `NewsProvider` and optional `Translator` |
| Macro series (rates, CPI, GDP, employment) | `unavailable_data` | A `MacroProvider` |

No fabricated fallback exists for any of these: the calls return
`status="unavailable_data"` with an explanatory warning.

## Market data

- Analysis uses completed candles by default. Forming candles are accepted but
  excluded (`completed_only=true`).
- Gaps and duplicates are **reported**, never repaired or forward-filled.
- `volume_kind` defaults to `unknown`; tick volume is not comparable to exchange
  volume and every volume output warns accordingly.

## Sessions

Trading sessions use fixed UTC windows (Sydney 21–06, Tokyo 00–09, London 07–16,
New York 12–21). Daylight-saving shifts are **not** modelled. Only UTC session
boundaries are supported in this version.

## Contract specifications

Position sizing needs `contract_size`, `tick_size`, `tick_value`, `min_lot` and
`lot_step`. No built-in table is shipped — that would be fabricated metadata.
Without a supplied `ContractSpec`, sizing returns `unavailable` and the plan is
flagged with a warning.

## Detection nuances

- Swing pivots use a strict-greater left rule so ties resolve to the first pivot.
  A different tie-break would produce different (also valid) pivots.
- Order-block strength and S/R strength are **documented ranking scores**, not
  probabilities.
- FVG inversion is detected on a close through the opposing zone; wick-only
  invalidation is not treated as an inversion.
- Correlation reports co-movement only. No causal or predictive claim is made.

## Learning

- Lessons are stored and retrieved; they are not applied to live rules.
- `evaluate_strategy_change` enforces sample size and out-of-sample checks but
  never mutates configuration.
- Performance metrics depend on recorded outcomes; small samples are not
  statistically meaningful.

## LLM providers

- Cloudflare Workers AI, xKiro (`:free` models) and NVIDIA NIM are verified working.
- The supplied Groq credential is a BlazeAPI key (`blaze-`), so Groq returns 401.
- The BlazeAPI key is valid but its account is not allowed the selected models
  (403); the router therefore skips it after failover.
- Small free models occasionally answer in prose; one strict retry is issued and a
  persistent failure is reported as `error` for that role only.
- `backend/.env` holds credentials, is gitignored, and is never exposed by an API.

## Infrastructure

- No Alembic. Tables are created with `Base.metadata.create_all`, matching the
  existing project convention. A migration tool can be added without schema
  changes.
- No Redis or background workers were introduced: every engine call is
  synchronous, bounded and reproducible.
- The engine API does not consume desk quota and is not rate-limited beyond the
  existing desk limiter; deployments should add a gateway limit for public use.
- Tool timeouts use a thread future; a runaway engine thread cannot be killed by
  Python, though the caller receives a `timeout` status and the thread is pooled.

## Verification statement

The deterministic library is fully implemented and tested. LLM, news, macro and
live-market capabilities are implemented only up to their provider boundary and
are not claimed to work without credentials.
