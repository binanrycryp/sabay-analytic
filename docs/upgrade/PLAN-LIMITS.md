# Plan limits — what is metered, and where it is enforced

Every plan (`free`, `plus`, `pro`, `premium`) now has its stated allowances
**enforced by the API**, not just printed on the pricing page. One rule decides
whether a call is free:

> A call is paid for only when it produces something a plan promised, and only
> once per piece of information.

## The allowances

| Plan | Signals / day | AI credits / day | Analyzer reads / day | Alerts |
|---|---|---|---|---|
| free | 3 | 25 | — (locked) | 20 |
| plus | 10 | 150 | — (locked) | 50 |
| pro | 25 | 1 000 | 3 | 150 |
| premium | unlimited | unlimited | unlimited | unlimited |

Source of truth: `app/core/config.py` → `PLAN_LIMITS`, `FEATURE_PLANS`;
prices per metered call: `Settings.credit_*`.

## What costs what

| Surface | Charge | Where |
|---|---|---|
| Terminal read, **tradeable** verdict | 1 signal | `GET /markets/analysis` |
| Terminal read, `NO TRADE` | free (no card to trade) | same |
| Six-agent scan | 25 credits | `POST /agents/analyze` |
| Written desk read | 15 credits | `POST /markets/analyze` |
| Deep panel | 60 credits | `POST /markets/panel` |
| Best-setup ranking | 20 credits | `POST /markets/best-setup` |
| News read | 12 credits | `POST /markets/news/analyze` |
| Event read | 8 credits | `GET /markets/events/{id}/read` |
| Zone narration | 10 credits | `GET /charts/annotations?explain=true` |
| Chart-analyzer read | 40 credits + 1 analyzer read | `app/services/chart_read.py` |
| Chat question / chart snap | 10 / 30 credits | `POST /chat/ask` |
| Publishing a card | 1 signal | `app/services/plans.py` |

Polling is never charged: `/charts/annotations` without `explain`, quotes,
candles, calendar, sentiment are all free.

## Refresh is not a second signal

`UsageDaily.last_signal_key` stores `symbol:timeframe:as_of` of the read the plan
last paid for. Pressing **Analyze** twice on the same closed bar returns the same
verdict and costs nothing; a new bar is a new signal. Without this a nervous
trader would spend a 3-a-day plan in under a minute.

## Refusals

Over budget means **HTTP 402** with a body the web app already understands:

```json
{"ok": false, "error": {"code": "quota_exceeded",
  "message": "You have reached your plan's daily signal limit.",
  "details": {"limit": 3, "used": 3, "reason": "signal_limit"}}}
```

- The terminal turns that into a **lock card over the chart** — "LIMIT REACHED",
  the counters, and an *Upgrade the plan* button — instead of a toast.
- The Analyze / Best setup buttons are **disabled at zero before the request is
  sent**, so the limit is visible rather than discovered.
- Anonymous callers are not metered by plan (there is no plan); they stay under
  the existing per-IP throttle in `desk_ai._allow`.

## Where the user sees it

- `GET /usage` → `{plan, unlimited, usage:{signals,credits,analyzer,shots}, limits}`.
- Terminal header pill: `FREE 3/3 reads 25 cr` · `PREMIUM ∞ reads ∞ cr`, red at 0.
- Subscription page: **Today on your plan** meters (signals, credits, analyzer),
  with `Not included` for a locked desk rather than a false "limit reached".

## Verified

| Check | Result |
|---|---|
| `free` plan, tradeable read × 3 then a 4th | `used 1→2→3`, 4th → **HTTP 402 / `signal_limit`** |
| Same bar read twice | `used` unchanged (dedupe) |
| `free` plan credits, six-agent scan × 2 | first `25/25 used`, second → **HTTP 402 / credits** |
| `premium` plan | pill `∞ reads ∞ cr`, every call allowed |
| Anonymous `/markets/analysis` | 200, no `quota` field, unchanged |
| UI at zero | pill `FREE 0/3`, buttons `Limit` + disabled, dock note |
| UI 402 while stale | lock card "LIMIT REACHED · 3/3 signals · 0/25 credits · Upgrade the plan" |
| Backend suite | `801 passed` |
| Contrast / a11y on `/terminal`, `/subscription` | `dark 0 · light 0`, a11y 0 non-exempt |
| Typecheck / build | `tsc` clean, `next build` exit 0 |
