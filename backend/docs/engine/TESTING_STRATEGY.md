
# Testing Strategy

Run everything: `.\.venv\Scripts\python.exe -m pytest` (197 tests).

## Layers

| Layer | File(s) | What it proves |
|---|---|---|
| Configuration | `test_config.py` | Defaults equal the spec; invalid values raise; overrides don't mutate globals; round-trip |
| Market data | `test_market_data.py` | OHLC integrity, ordering, duplicates, gaps reported not filled, forming bars excluded, alignment |
| Indicator math | `test_indicators.py` | Hand-computed reference values: SMA/EMA/WMA/VWMA, RSI (70.4641), ATR, Bollinger (population σ), Stochastic, CCI, %R, ROC, momentum, ADX bounds, PSAR reversals, Ichimoku no-look-ahead |
| Price action | `test_price_action.py` | Positive **and negative** examples per pattern; timestamp + invalidation present |
| Structure | `test_structure.py` | `confirm_index = pivot + right`; BOS/CHoCH; wick penetration is not a break; truncated-series no-look-ahead |
| ICT/SMC | `test_ict_smc.py` | Exact FVG inequalities, tick-based equal levels, sweep ≠ breakout, order-block displacement requirement, breaker on invalidation, zone creation time = displacement close |
| Levels/regime/MTF/correlation | `test_levels_regime_mtf.py` | Clustering, score bounds, regime labels, bucket aggregation + volume conservation, partial-bucket drop, r = ±1, insufficient/mismatch statuses |
| Risk | `test_risk.py` | Valid BUY/SELL, duplicate/missing/ordered targets, R:R floor, spread checks, sizing with and without contract specs |
| LLM layer | `test_llm.py` | Allowlist, payload caps, publish-gate rejections, unavailable router, scripted end-to-end accept and reject |
| Fundamentals | `test_fundamentals.py` | `unavailable_data` by default; normalized records; provider failure warnings; optional translation |
| Learning | `test_learning.py` | R multiples, immutable snapshot, investigation areas, expectancy/profit factor/drawdown, lesson categories, change guardrails |
| API | `test_api.py` | Discovery, auth, execution envelope, invalid params, insufficient data, plan validation, tool calls, analysis unavailable, research unavailable, full learning lifecycle |

## Discipline

- Numeric engines are checked against hand-computed values, not against
  themselves.
- Detection engines are tested with both positive and negative tapes.
- No-look-ahead is verified by recomputing on a truncated series and comparing
  values at indices that existed in both runs.
- Tests are never weakened to pass. One pre-existing desk test assumed the Free
  quota would not be hit mid-scan; it now tolerates a `402` while continuing to
  assert the same behaviour.
- Quality gates after every module: `ruff check`, `ruff format --check`,
  `mypy app/engines app/api/engines.py`, then the full suite.
