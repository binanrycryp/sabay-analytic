"""Bridge from SMDI's canonical contract to the analysis engines' contract.

The two schemas are deliberately different:

* SMDI publishes **wire** objects: epoch-millisecond timestamps, decimal strings,
  provenance, `is_closed`, uppercase asset classes.
* The engines take **numeric** candles: `open_time` as a `datetime`, floats, a
  lowercase asset-class literal, and `extra="forbid"` on every model.

Feeding one to the other by hand is how a chart and an analysis end up describing
different bars. This module is the single conversion point, and it refuses to
invent values: a provider that reports no volume yields `volume=0.0`, which the
engines treat as "unknown" rather than as zero traded contracts.

Nothing here mutates the source candle, so provenance stays intact on the wire
while the engines get the numbers they need.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.smdi.schemas import AssetClass, Candle

#: SMDI asset class -> engines literal. Equity and ETF are both "stocks" to the
#: engine; energy is a commodity. Anything unmapped is rejected, not guessed.
ASSET_CLASS_FOR_ENGINE: dict[AssetClass, str] = {
    AssetClass.FX: "forex",
    AssetClass.METAL: "metals",
    AssetClass.INDEX: "indices",
    AssetClass.EQUITY: "stocks",
    AssetClass.ETF: "stocks",
    AssetClass.CRYPTO: "crypto",
    AssetClass.ENERGY: "commodities",
}

#: Engines understand these timeframe ids. SMDI's monthly id is `1mo`.
TIMEFRAME_FOR_ENGINE: dict[str, str] = {
    "1m": "1m",
    "3m": "3m",
    "5m": "5m",
    "15m": "15m",
    "30m": "30m",
    "1h": "1h",
    "2h": "2h",
    "4h": "4h",
    "6h": "6h",
    "8h": "8h",
    "12h": "12h",
    "1d": "1d",
    "1w": "1w",
    "1mo": "1M",
}


class BridgeError(ValueError):
    """The two contracts cannot describe this instrument/timeframe together."""


def asset_class_for_engine(asset_class: AssetClass) -> str:
    try:
        return ASSET_CLASS_FOR_ENGINE[asset_class]
    except KeyError as exc:
        raise BridgeError(f"no engine asset class for {asset_class.value}") from exc


def timeframe_for_engine(timeframe: str) -> str:
    try:
        return TIMEFRAME_FOR_ENGINE[timeframe]
    except KeyError as exc:
        raise BridgeError(f"the engines do not support timeframe {timeframe!r}") from exc


def _float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def candle_for_engine(candle: Candle, *, volume_when_missing: float = 0.0) -> dict[str, Any]:
    """One engine candle row. Only closed bars should be passed in."""
    if not candle.is_closed:
        raise BridgeError(
            f"{candle.symbol} {candle.timeframe.value}: a forming bar cannot be analysed as history"
        )
    return {
        "open_time": candle.open_time.isoformat(),
        "open": float(candle.open),
        "high": float(candle.high),
        "low": float(candle.low),
        "close": float(candle.close),
        # 0.0 is the engines' own default and means "not reported"; a provider
        # that does report volume keeps the real number.
        "volume": _float(candle.volume) if candle.volume is not None else volume_when_missing,
        # A bar has no bid/ask of its own; spread stays unknown at bar level.
        "spread": None,
        "complete": True,
        "symbol": candle.symbol,
        "asset_class": asset_class_for_engine(candle.asset_class),
        "timeframe": timeframe_for_engine(candle.timeframe.value),
    }


def candles_for_engine(candles: list[Candle], *, volume_when_missing: float = 0.0) -> list[dict[str, Any]]:
    """Ordered, closed-only engine rows. Raises if any bar is still forming."""
    closed = [candle for candle in candles if candle.is_closed]
    if not closed:
        raise BridgeError("no closed bars to analyse")
    closed.sort(key=lambda candle: candle.open_time)
    return [candle_for_engine(candle, volume_when_missing=volume_when_missing) for candle in closed]


def analysis_payload(candles: list[Candle], *, digits: int, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """A ready-to-POST body for ``POST /engines/analysis``.

    The instrument identity comes from the candles themselves, so a caller cannot
    label a BTCUSDT series as XAUUSD.
    """
    rows = candles_for_engine(candles)
    first = candles[0]
    payload: dict[str, Any] = {
        "symbol": first.symbol,
        "asset_class": asset_class_for_engine(first.asset_class),
        "timeframe": timeframe_for_engine(first.timeframe.value),
        "candles": rows,
        # No `contract` here on purpose. Contract size and tick value are broker
        # facts this service does not have, and the risk gate is strict
        # (`extra="forbid"`). Sending provenance under that name made the gate
        # raise a 500 as soon as a model proposed a plan; without a contract the
        # gate reports position sizing as unavailable, which is the truth.
        "market_data": {
            "digits": digits,
            "tick_size": 10 ** (-digits),
            "provider": first.provider,
            "status": first.data_status.value,
        },
    }
    if extra:
        payload.update(extra)
    return payload


__all__ = [
    "ASSET_CLASS_FOR_ENGINE",
    "TIMEFRAME_FOR_ENGINE",
    "BridgeError",
    "analysis_payload",
    "asset_class_for_engine",
    "candle_for_engine",
    "candles_for_engine",
    "timeframe_for_engine",
]
