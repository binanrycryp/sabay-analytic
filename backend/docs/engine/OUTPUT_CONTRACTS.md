# Output Contracts

Every engine returns one `EngineOutput` (`app/engines/schemas.py`). The frontend,
the API and LLM tools all read the same shape.

```json
{
  "engine_id": "technical.momentum",
  "engine_name": "Momentum Indicators",
  "engine_version": "1.0.0",
  "category": "technical",
  "status": "success",
  "symbol": "XAUUSD",
  "asset_class": "metals",
  "timeframe": "15m",
  "config_version": "1.0.0",
  "parameters": { "rsi_period": 14, "atr_period": 14, "...": "..." },
  "calculated_at": "2026-01-05T00:00:00Z",
  "input_timestamp": "2026-01-04T23:45:00Z",
  "results": { "...engine specific..." },
  "evidence": [
    { "kind": "rsi", "statement": "RSI(14) is 62.1 (bullish_bias).", "value": 62.1, "source": "engine" }
  ],
  "warnings": [
    { "code": "volume_kind", "message": "Volume is tick volume...", "details": {} }
  ],
  "data_quality": {
    "bars": 400, "completed_bars": 400, "gaps_detected": 0,
    "freshness_seconds": 120.0, "volume_kind": "exchange", "provider": "synthetic",
    "notes": []
  },
  "error": null,
  "duration_ms": 4.2,
  "deterministic_key": "9f2c…"
}
```

## Statuses

| Status | `results` | `error` |
|---|---|---|
| `success` | populated | `null` |
| `insufficient_data` | `{}` | `{code, message, details:{required, available}}` |
| `invalid_input` | `{}` | `{code, message, details}` |
| `unavailable_data` | `{}` | `{code, message}` |
| `calculation_error` | `{}` | `{code, message}` |
| `timeout` | `{}` | `{code, message}` |

A consumer must branch on `status` first. Empty `results` never means "all zeros".

## Evidence

`EngineEvidence` statements are checkable sentences derived from the same
numbers as `results`. They exist so an LLM can cite `kind` values without
retelling invented numbers.

## Warnings

Warnings are non-fatal and structured: `volume_kind`, `zero_volume`,
`few_swings`, `short_window`, `skipped_timeframe`, `volume_kind_mismatch`,
`stop_too_tight`, `contract_spec_required`, `position_size_unavailable`.

## Data quality

`DataQualityReport` is produced from the input, never from repaired data:
duplicate timestamps, gaps (with examples), invalid values, freshness, volume
kind, provider and explanatory notes.

## `MarketData` input

```json
{
  "symbol": "XAUUSD",
  "asset_class": "metals",
  "timeframe": "15m",
  "provider": "broker-feed",
  "digits": 2,
  "tick_size": 0.01,
  "volume_kind": "tick",
  "candles": [
    { "open_time": "2026-01-05T00:00:00Z", "open": 2400.0, "high": 2404.0,
      "low": 2398.0, "close": 2402.0, "volume": 1200, "spread": 0.2, "complete": true }
  ]
}
```

Validation rejects: non-finite prices, `high < max(open, close)`,
`low > min(open, close)`, negative volume/spread, duplicate or descending
timestamps, unknown symbols characters, unsupported timeframes. Forming candles
(`complete=false`) are excluded unless `completed_only=false`.

## Trading plan

```json
{
  "symbol": "XAUUSD", "asset_class": "metals", "timeframe": "15m",
  "side": "BUY", "entry": 2400.0, "stop_loss": 2390.0,
  "tp1": 2420.0, "tp2": 2440.0, "confidence": 0.7
}
```

`PlanValidation` returns `valid`, `status`, `issues[]` (code, message,
severity) and `metrics` (risk distance, rewards, R:R, break-even win rate,
spread ratio, position size). Exactly two distinct, correctly ordered targets
are required.
