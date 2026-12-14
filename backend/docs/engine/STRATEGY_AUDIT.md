# Strategy audit — does every picker entry actually work?

Last run: 2026-12-09, live desk (`/markets/analysis?playbook=<id>`) over real provider bars.
Reproduce with:

```bash
PYTHONPATH=. .venv/Scripts/python.exe scripts/check_strategies.py
PYTHONPATH=. .venv/Scripts/python.exe scripts/check_strategies.py --symbol BTCUSDT --timeframe 1h
```

`/strategies` advertises **22 strategies in 17 categories** plus the `Auto (AI picks best)`
entry. Every id is executed by the same code path the Terminal uses, on the same bars the card
is built from, and the script fails if any engine reports an id other than the one requested.

## Result per instrument

| Instrument | Ran | `success` | Refused, with a reason |
|---|---|---|---|
| XAUUSD 15m | 22/22 | 20 | `risk.plan_validation`, `technical.moving_averages` |
| XAUUSD 1d | 22/22 | 21 | `risk.plan_validation` |
| BTCUSDT 1h | 22/22 | 21 | `risk.plan_validation` |
| EURUSD 1h | 22/22 | 21 | `risk.plan_validation` |

## The two refusals are real, not failures

| Strategy | Status | Why | When it does answer |
|---|---|---|---|
| `risk.plan_validation` | `invalid_input` | It is a *validator*: it needs `options.plan` (entry/stop/target/size). A chart alone contains no plan, and inventing one would be fabricating a trade. | Called with a plan (card validation path) |
| `technical.moving_averages` | `insufficient_data` | Computes SMA/EMA 200. Biquote's 15m archive is 192 bars, so on intraday gold the warm-up is unmet (the message states required vs available). | 1d gold, BTC/ETH and FX, where the provider has 200+ bars |

Both reasons are surfaced verbatim in the Terminal's reasoning panel
(`STRATEGY · RISK & PLAN VALIDATION / INVALID_INPUT / options.plan is required`), not hidden
behind a generic label.

## What was fixed to reach this state

* `correlation.cross_asset` used to refuse every time because no reference series was supplied.
  It now receives a **real** second instrument from the same feed (`XAUUSD↔NAS100`,
  `BTC↔ETH`, `EUR↔GBP`), snapped onto the same bucket grid so provider timestamps align.
  Example evidence: `Pearson r between XAUUSD and NAS100 is 0.2682 over 50 aligned observations`.
* A strategy that cannot answer previously returned an empty `warnings` list, so the UI showed
  a bare status. The engine's own message is now included.

## Notes on honest gaps

* `orderflow.pressure`, `technical.volume` and `volume.profile` return `success` with the
  statement that the feed carries no volume — they do not invent a delta or a volume profile.
* `bias` is `null` for several strategies on purpose: they describe state (regime, structure,
  volatility) rather than direction. The card's direction never comes from an empty field.
