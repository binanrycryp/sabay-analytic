"""Market data foundation: arrays, quality reporting and alignment helpers.

The library never fabricates candles. Missing bars are reported, not filled.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import numpy as np

from app.engines.schemas import TIMEFRAMES, Candle, DataQualityReport, MarketData


@dataclass(slots=True)
class Arrays:
    """Columnar view of validated candles, oldest first."""

    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray
    times: list[datetime]

    def __len__(self) -> int:
        return int(self.close.shape[0])

    @property
    def typical(self) -> np.ndarray:
        return (self.high + self.low + self.close) / 3.0

    @property
    def body(self) -> np.ndarray:
        return self.close - self.open

    @property
    def range(self) -> np.ndarray:
        return self.high - self.low


def to_arrays(candles: Sequence[Candle]) -> Arrays:
    if not candles:
        empty = np.array([], dtype=float)
        return Arrays(empty, empty, empty, empty, empty, [])
    return Arrays(
        open=np.array([c.open for c in candles], dtype=float),
        high=np.array([c.high for c in candles], dtype=float),
        low=np.array([c.low for c in candles], dtype=float),
        close=np.array([c.close for c in candles], dtype=float),
        volume=np.array([c.volume for c in candles], dtype=float),
        times=[c.open_time for c in candles],
    )


def arrays_for(data: MarketData, *, completed_only: bool = True) -> Arrays:
    candles = data.completed if completed_only else data.candles
    return to_arrays(candles)


def data_with_bars(data: MarketData, count: int, *, completed_only: bool = True) -> MarketData:
    candles = data.completed if completed_only else data.candles
    return data.model_copy(update={"candles": candles[-count:]})


def bar_delta(timeframe: str) -> timedelta | None:
    minutes = TIMEFRAMES.get(timeframe)
    return timedelta(minutes=minutes) if minutes else None


def quality_report(data: MarketData, now: datetime | None = None) -> DataQualityReport:
    """Structural quality report. Never mutates or repairs the input."""
    now = now or datetime.now(tz=UTC)
    candles = data.candles
    duplicate = 0
    gaps: list[dict[str, object]] = []
    step = bar_delta(data.timeframe)
    invalid = 0

    seen: set[datetime] = set()
    for candle in candles:
        if candle.open_time in seen:
            duplicate += 1
        seen.add(candle.open_time)
        if not all(np.isfinite(v) for v in (candle.open, candle.high, candle.low, candle.close)):
            invalid += 1

    if step and len(candles) > 1:
        for previous, current in itertools.pairwise(candles):
            expected = [previous.open_time + step * i for i in (1,)]  # single step first
            missing = 0
            probe = expected[0]
            while probe < current.open_time and missing < 1000:
                if probe not in seen:
                    missing += 1
                probe += step
            if missing:
                gaps.append(
                    {
                        "after": previous.open_time.isoformat(),
                        "before": current.open_time.isoformat(),
                        "missing_bars": missing,
                    }
                )

    last_time = candles[-1].open_time if candles else None
    freshness = (now - last_time).total_seconds() if last_time else None
    notes: list[str] = []
    if data.volume_kind != "exchange":
        notes.append(
            "Volume is not exchange volume; relative volume compares this feed against itself "
            "and is not comparable across providers."
        )
    if not data.digits and not data.tick_size:
        notes.append("No instrument tick size supplied; ATR-relative tolerances are used for price comparisons.")

    return DataQualityReport(
        bars=len(candles),
        completed_bars=len(data.completed),
        first_time=candles[0].open_time if candles else None,
        last_time=last_time,
        duplicate_timestamps=duplicate,
        gaps_detected=sum(int(str(g["missing_bars"])) for g in gaps),
        gap_examples=gaps[:5],
        invalid_values=invalid,
        freshness_seconds=freshness,
        volume_kind=data.volume_kind,
        provider=data.provider,
        notes=notes,
    )


def validate_payload(data: MarketData) -> DataQualityReport:
    """Validation used by the API. Raises nothing: the model already validated."""
    return quality_report(data)


def align_series(left: MarketData, right: MarketData) -> tuple[np.ndarray, np.ndarray, list[datetime]]:
    """Align two series on identical UTC timestamps.

    Returns matched closes only. No forward filling: an observation is either
    present in both series or excluded.
    """
    left_map = {c.open_time: c.close for c in left.completed}
    right_map = {c.open_time: c.close for c in right.completed}
    common = sorted(set(left_map) & set(right_map))
    return (
        np.array([left_map[t] for t in common], dtype=float),
        np.array([right_map[t] for t in common], dtype=float),
        common,
    )


def pearson(x: np.ndarray, y: np.ndarray) -> float | None:
    """Pearson correlation; None when either series has zero variance."""
    if x.size != y.size or x.size < 2:
        return None
    if not (np.isfinite(x).all() and np.isfinite(y).all()):
        return None
    dx = x - x.mean()
    dy = y - y.mean()
    denominator = float(np.sqrt((dx * dx).sum() * (dy * dy).sum()))
    if denominator == 0:
        return None
    return float((dx * dy).sum() / denominator)


# Trading sessions in UTC. DST is not modelled: sessions are fixed UTC windows
# and are documented as an approximation for session-liquidity analysis only.
SESSIONS: dict[str, tuple[int, int]] = {
    "sydney": (21, 6),
    "tokyo": (0, 9),
    "london": (7, 16),
    "new_york": (12, 21),
}


def session_of(moment: datetime, timezone_name: str = "UTC") -> str | None:
    """Which configured session contains ``moment`` (fixed UTC windows)."""
    if timezone_name != "UTC":
        # Only fixed-offset or UTC sessions are supported; documented limitation.
        raise ValueError("only UTC session boundaries are supported in this version")
    hour = moment.astimezone(UTC).hour
    for name, (start, end) in SESSIONS.items():
        if start <= end:
            if start <= hour < end:
                return name
        elif hour >= start or hour < end:
            return name
    return None


def session_bounds(day: datetime, session: str) -> tuple[datetime, datetime]:
    start_hour, end_hour = SESSIONS[session]
    base = day.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    start = base + timedelta(hours=start_hour)
    end = base + timedelta(hours=end_hour)
    if end <= start:
        end += timedelta(days=1)
    return start, end


def window_bounds(reference: datetime, span: str, back: int = 1) -> tuple[datetime, datetime]:
    """Calendar window used by previous-day/week/month levels."""
    ref = reference.astimezone(UTC)
    if span == "day":
        end = ref.replace(hour=0, minute=0, second=0, microsecond=0)
        start = end - timedelta(days=back)
    elif span == "week":
        end = (ref - timedelta(days=ref.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        start = end - timedelta(weeks=back)
    elif span == "month":
        end = ref.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        month_index = end.month - back
        year = end.year + (month_index - 1) // 12
        month = (month_index - 1) % 12 + 1
        start = end.replace(year=year, month=month)
    else:  # pragma: no cover - guarded by callers
        raise ValueError(f"unsupported span {span}")
    return start, end


def in_window(times: Iterable[datetime], start: datetime, end: datetime) -> list[int]:
    return [index for index, moment in enumerate(times) if start <= moment < end]
