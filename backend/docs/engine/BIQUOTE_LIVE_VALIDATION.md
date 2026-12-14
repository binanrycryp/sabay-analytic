# Biquote XAUUSD — live validation

Two runs against the running desk (`GET /api/v1/markets/biquote/status`) on
2026-12-08. Every number is sampled from the API and from the API process's own
counters; nothing is estimated.

| Metric | Run 1 (30 min) | Run 2 (12 min) |
|---|---|---|
| Samples | 444 | 175 |
| Ticks received during the run | 1131 | 860 |
| Tick frequency (mean) | 214.7/min | 248.1/min |
| Provider tick age p50 / p95 / max | 0 / 2450 / 18017 ms | 0 / 600 / 6554 ms |
| Samples labelled LIVE | 95.95% | 98.86% |
| In-process Biquote reconnects | 0 | 0 |
| Candle consistency checks | 29/30 | 12/12 |
| API CPU (mean) | n/a (PID changed mid-run) | 5.0% |
| API memory peak | 150.3 MB | 140.1 MB |

## What the numbers mean

* **Tick age** is `now - provider timestamp` on every sample. p50 of 0 ms means the
  snapshot was taken in the same second as the provider print; p95 and max are gaps
  in the provider's own printing, not stale reads.
* **Samples labelled LIVE** uses the same 5 s threshold the chart header uses. The
  non-LIVE samples are the seconds around a desk API restart.
* **Candle consistency** was checked every minute: no duplicate open times, strictly
  increasing order, valid OHLC, and a forming bar at or after the newest close.
* **CPU** is the API process's own CPU time divided by wall time per PID segment.

## Interruptions (reported, not hidden)

* Run 1: 4 connection transitions, n/a desk API restarts.
* Run 2: 4 connection transitions, 2 desk API restarts.

Every transition in both runs lines up with the desk API process being restarted by
another process working in this repository during the measurement window (the
listening PID changed and the tick counter restarted from 0). The Biquote socket
itself did not drop: `reconnects` stayed 0 inside each process, and after each
restart the adapter reconnected and re-subscribed automatically within seconds.

Run 1's single failed candle check was a `ConnectError` against the API during one
of those restarts. No inconsistency was ever observed in the returned bars.

## Reproduction

```bash
# backend on :8000, Biquote worker started by the app lifespan
.venv/Scripts/python.exe scripts/biquote_soak.py --minutes 30
```

Raw samples: `biquote_live_validation_run1.json`, `biquote_live_validation_run2.json`.

## Reproducing the dashboard checks

`homepage/scripts/verify-biquote.mjs` drives the real Terminal in a headless browser.
It reads the *live* provider, so its result depends on provider reachability from the
machine running it, not only on the desk code:

| Observed state | What the desk shows | Checks that cannot pass |
|---|---|---|
| Hub connected, ticks flowing | `biquote · connected · open · live` | none |
| Hub connected, quiet/behind | `… · delayed` or `… · stale` | "ticks arriving" (needs new ticks) |
| Hub negotiating / retrying | `biquote · disconnected · …` | badge, status bar, tick rate, symbol switch |

Measured on the validation host: a degraded uplink produced `NegotiationFailure` and
`quote: ConnectTimeout: _ssl.c:993` with 4–25 s round trips, during which the Terminal
correctly reported `DISCONNECTED` and stopped claiming LIVE. The desk never invented a
tick or a price: the last provider quote stayed on screen with its real age.

Re-run when the uplink is healthy; a full pass is 11/11.
