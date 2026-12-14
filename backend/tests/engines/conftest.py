"""Fixtures for engine tests: deterministic, clearly synthetic market data."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from app.engines.schemas import Candle, MarketData

START = datetime(2026, 1, 5, 0, 0, tzinfo=UTC)


def make_candles(
    closes: Iterable[float],
    *,
    start: datetime = START,
    step_minutes: int = 15,
    volume: float = 1000.0,
    spread: float | None = None,
) -> list[Candle]:
    """Build valid candles from a close series with symmetric wicks.

    The synthetic tape is deterministic: same closes in, same candles out.
    """
    prices = [float(p) for p in closes]
    candles: list[Candle] = []
    previous = prices[0]
    for index, close in enumerate(prices):
        open_price = previous
        high = max(open_price, close) + abs(close - open_price) * 0.5 + 0.01
        low = min(open_price, close) - abs(close - open_price) * 0.5 - 0.01
        candles.append(
            Candle(
                open_time=start + timedelta(minutes=step_minutes * index),
                open=round(open_price, 6),
                high=round(high, 6),
                low=round(low, 6),
                close=round(close, 6),
                volume=volume,
                spread=spread,
            )
        )
        previous = close
    return candles


def synthetic_walk(
    count: int = 400,
    *,
    start_price: float = 2400.0,
    seed: int = 7,
    drift: float = 0.02,
    sigma: float = 4.0,
    gap_every: int | None = None,
) -> list[float]:
    """Deterministic pseudo-random walk used across engine tests."""
    rng = np.random.default_rng(seed)
    closes = [start_price]
    for _ in range(count - 1):
        closes.append(max(1.0, closes[-1] + drift + rng.normal(0.0, sigma)))
    if gap_every:
        closes = [value for index, value in enumerate(closes) if index % gap_every != gap_every - 1]
    return closes


def make_market(
    closes: Iterable[float] | None = None,
    *,
    symbol: str = "XAUUSD",
    asset_class: str = "metals",
    timeframe: str = "15m",
    volume: float = 1000.0,
    volume_kind: str = "exchange",
    digits: int = 2,
    step_minutes: int = 15,
    provider: str = "synthetic",
) -> MarketData:
    series = list(closes) if closes is not None else synthetic_walk()
    return MarketData(
        symbol=symbol,
        asset_class=asset_class,  # type: ignore[arg-type]
        timeframe=timeframe,  # type: ignore[arg-type]
        candles=make_candles(series, step_minutes=step_minutes, volume=volume),
        provider=provider,
        digits=digits,
        volume_kind=volume_kind,  # type: ignore[arg-type]
    )


@pytest.fixture()
def market() -> MarketData:
    return make_market()


@pytest.fixture()
def trending_market() -> MarketData:
    return make_market([100 + i * 0.8 for i in range(400)])
