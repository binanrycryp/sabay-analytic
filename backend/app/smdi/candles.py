"""Server-side candle construction.

Rules the builder follows, because each one is a place where a naive
implementation silently invents data:

1. **No fabricated volume.** A quote-only tick has ``volume=None`` and
   ``volume_type=NONE``; it never contributes a zero or an inferred size. Candle
   volume exists only when at least one contributing tick carried real volume.
2. **Boundaries are UTC.** Buckets start on the timeframe's own boundary (Monday
   for ``1w``, the 1st for ``1mo``), not on a rolling offset from "now".
3. **A forming candle is not a closed candle.** Updates carry ``is_closed=False``;
   the final version is emitted once, at the boundary, with ``is_closed=True``.
4. **Late events do not rewrite history.** An event for an already-closed bucket
   is dropped and counted. Corrections happen only through an explicit
   ``apply_correction`` call, which the caller has to make on purpose.
5. **Gaps stay gaps.** If events skip whole buckets no empty candles are
   produced; ``gap_buckets`` records how many were missed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from app.smdi.schemas import (
    AssetClass,
    Candle,
    DataStatus,
    Tick,
    Timeframe,
    VolumeType,
    ensure_utc,
)


@dataclass(slots=True)
class CandleBuilderStats:
    ticks: int = 0
    updates: int = 0
    closed: int = 0
    late_dropped: int = 0
    gap_buckets: int = 0
    corrections: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "ticks": self.ticks,
            "updates": self.updates,
            "closed": self.closed,
            "late_dropped": self.late_dropped,
            "gap_buckets": self.gap_buckets,
            "corrections": self.corrections,
        }


@dataclass(slots=True)
class _Accumulator:
    """Mutable OHLCV state for one bucket."""

    open_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    trade_volume: Decimal = Decimal("0")
    count_volume: Decimal = Decimal("0")
    saw_trade_volume: bool = False
    saw_count_volume: bool = False

    def apply(self, price: Decimal, volume: Decimal | None, volume_type: VolumeType) -> None:
        self.high = max(self.high, price)
        self.low = min(self.low, price)
        self.close = price
        if volume is not None:
            if volume_type is VolumeType.TRADE:
                self.trade_volume += volume
                self.saw_trade_volume = True
            elif volume_type is VolumeType.TICK_COUNT:
                self.count_volume += volume
                self.saw_count_volume = True


class CandleBuilder:
    """Builds one instrument's candles for one timeframe."""

    def __init__(
        self,
        provider: str,
        symbol: str,
        asset_class: AssetClass,
        timeframe: Timeframe | str,
        *,
        data_status: DataStatus = DataStatus.LIVE,
        retain_closed: int = 3000,
    ) -> None:
        self.provider = provider
        self.symbol = symbol
        self.asset_class = asset_class
        self.timeframe = timeframe if isinstance(timeframe, Timeframe) else Timeframe(timeframe)
        self.data_status = data_status
        self.stats = CandleBuilderStats()
        self._current: _Accumulator | None = None
        self._closed: dict[datetime, Candle] = {}
        self._retain = max(1, retain_closed)
        self._last_closed_open: datetime | None = None

    # -- state ----------------------------------------------------------
    @property
    def forming(self) -> Candle | None:
        if self._current is None:
            return None
        return self._snapshot(self._current, is_closed=False)

    def closed(self, limit: int | None = None) -> list[Candle]:
        rows = [self._closed[k] for k in sorted(self._closed)]
        return rows[-limit:] if limit else rows

    def last_closed(self) -> Candle | None:
        if not self._closed:
            return None
        return self._closed[max(self._closed)]

    # -- ingestion ------------------------------------------------------
    def process_tick(self, tick: Tick) -> list[Candle]:
        """Apply one normalized tick. Returns the candles to broadcast."""
        if tick.symbol != self.symbol or tick.provider != self.provider:
            raise ValueError("tick does not belong to this builder")
        price = tick.last_price if tick.last_price is not None else _mid(tick)
        if price is None:
            # A quote without a tradeable price cannot move a candle; it is a
            # book update, not a bar input.
            return []
        return self.add(
            price=price,
            timestamp=tick.event_timestamp,
            volume=tick.volume,
            volume_type=tick.volume_type,
        )

    def add(
        self,
        *,
        price: Decimal,
        timestamp: datetime,
        volume: Decimal | None = None,
        volume_type: VolumeType = VolumeType.NONE,
    ) -> list[Candle]:
        timestamp = ensure_utc(timestamp)
        self.stats.ticks += 1
        bucket = self.timeframe.bucket_start(timestamp)

        emitted: list[Candle] = []

        if self._current is None:
            self._current = _Accumulator(bucket, price, price, price, price)
            self._apply_volume(self._current, volume, volume_type)
            self.stats.updates += 1
            emitted.append(self._snapshot(self._current, is_closed=False))
            return emitted

        current_bucket = self._current.open_time
        if bucket == current_bucket:
            self._current.apply(price, volume, volume_type)
            self.stats.updates += 1
            emitted.append(self._snapshot(self._current, is_closed=False))
            return emitted

        if bucket < current_bucket:
            # Out of order. If the bucket is already closed it belongs to
            # history, which this layer must not rewrite.
            self.stats.late_dropped += 1
            return []

        # A new bucket has started: finalize the old one, then open the new.
        emitted.append(self._close_current())
        missed = _bucket_distance(self.timeframe, current_bucket, bucket) - 1
        if missed > 0:
            self.stats.gap_buckets += missed
        self._current = _Accumulator(bucket, price, price, price, price)
        self._apply_volume(self._current, volume, volume_type)
        self.stats.updates += 1
        emitted.append(self._snapshot(self._current, is_closed=False))
        return emitted

    def close_current(self) -> Candle | None:
        """Force a close (session end, shutdown, or a provider's bar close)."""
        if self._current is None:
            return None
        return self._close_current()

    # -- corrections ----------------------------------------------------
    def seed_closed(self, candles: list[Candle]) -> int:
        """Prime the builder from history without emitting or rewriting.

        Only closed candles strictly before the current forming bucket are
        accepted; anything overlapping live data is ignored rather than merged.
        """
        seeded = 0
        for candle in candles:
            if not candle.is_closed:
                continue
            if candle.timeframe is not self.timeframe:
                continue
            if self._current is not None and candle.open_time >= self._current.open_time:
                continue
            if candle.open_time in self._closed:
                continue
            self._closed[candle.open_time] = candle
            self._last_closed_open = candle.open_time
            seeded += 1
        self._trim()
        return seeded

    def apply_correction(self, candle: Candle) -> Candle:
        """Replace one already-closed candle with a provider correction.

        This is the only path that can change history, and it refuses to touch a
        bucket it has not already closed — so a stray event can never rewrite an
        unrelated bar.
        """
        if not candle.is_closed:
            raise ValueError("corrections must be closed candles")
        if candle.timeframe is not self.timeframe:
            raise ValueError("correction timeframe does not match the builder")
        if candle.open_time not in self._closed:
            raise KeyError("correction targets a bucket this builder never closed")
        self._closed[candle.open_time] = candle
        self.stats.corrections += 1
        return candle

    # -- internals ------------------------------------------------------
    def _apply_volume(
        self, acc: _Accumulator, volume: Decimal | None, volume_type: VolumeType
    ) -> None:
        if volume is None:
            return
        if volume_type is VolumeType.TRADE:
            acc.trade_volume += volume
            acc.saw_trade_volume = True
        elif volume_type is VolumeType.TICK_COUNT:
            acc.count_volume += volume
            acc.saw_count_volume = True
        # QUOTE / NONE volumes are not traded size: they are ignored on purpose.

    def _snapshot(self, acc: _Accumulator, *, is_closed: bool) -> Candle:
        volume: Decimal | None = None
        volume_type = VolumeType.NONE
        if acc.saw_trade_volume:
            volume = acc.trade_volume
            volume_type = VolumeType.TRADE
        elif acc.saw_count_volume:
            volume = acc.count_volume
            volume_type = VolumeType.TICK_COUNT
        return Candle(
            provider=self.provider,
            symbol=self.symbol,
            asset_class=self.asset_class,
            timeframe=self.timeframe,
            open_time=acc.open_time,
            close_time=self.timeframe.bucket_end(acc.open_time),
            open=acc.open,
            high=acc.high,
            low=acc.low,
            close=acc.close,
            volume=volume,
            volume_type=volume_type,
            is_closed=is_closed,
            data_status=self.data_status,
            source_metadata={"built_by": "smdi.candles", "ticks": self.stats.ticks},
        )

    def _close_current(self) -> Candle:
        assert self._current is not None
        candle = self._snapshot(self._current, is_closed=True)
        self._closed[candle.open_time] = candle
        self._last_closed_open = candle.open_time
        self._current = None
        self.stats.closed += 1
        self._trim()
        return candle

    def _trim(self) -> None:
        if len(self._closed) <= self._retain:
            return
        for key in sorted(self._closed)[: len(self._closed) - self._retain]:
            self._closed.pop(key, None)


def _mid(tick: Tick) -> Decimal | None:
    if tick.bid is not None and tick.ask is not None:
        return (tick.bid + tick.ask) / Decimal("2")
    return None


def _bucket_distance(timeframe: Timeframe, start: datetime, end: datetime) -> int:
    """How many buckets apart two boundary-aligned timestamps are."""
    if timeframe is Timeframe.MO1:
        return (end.year - start.year) * 12 + (end.month - start.month)
    if timeframe is Timeframe.W1:
        return (end - start).days // 7
    return int((end - start).total_seconds() // timeframe.seconds)


__all__ = ["CandleBuilder", "CandleBuilderStats"]


@dataclass(slots=True)
class CandleSeries:
    """A builder plus the display metadata a consumer needs to trust it."""

    builder: CandleBuilder
    history_loaded: bool = False
    history_source: str | None = None
    notes: list[str] = field(default_factory=list)

    def describe(self) -> dict[str, object]:
        return {
            "provider": self.builder.provider,
            "symbol": self.builder.symbol,
            "timeframe": self.builder.timeframe.value,
            "history_loaded": self.history_loaded,
            "history_source": self.history_source,
            "stats": self.builder.stats.as_dict(),
            "notes": list(self.notes),
        }
