"""Data quality and status evaluation.

Statuses are computed, never asserted. A feed is only ``LIVE`` when it is
connected, entitled to real-time data, and has delivered an event recently
enough. Everything else degrades to a named state so the frontend can say what
is actually going on:

    LIVE          connected, entitled, fresh
    DELAYED       provider contract says the data is delayed (not our fault)
    PARTIAL       entitled but incomplete: IEX-only, trial symbols, gaps
    STALE         connected but silent for longer than the freshness budget
    OFFLINE       not connected (never started, or disconnected)
    UNAVAILABLE   cannot be used at all: no credentials, not entitled, no symbol
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise

from app.smdi.schemas import Candle, DataStatus, Timeframe, ensure_utc


@dataclass(frozen=True, slots=True)
class FreshnessPolicy:
    """How long a feed may stay silent before it is no longer "live"."""

    stale_after_seconds: float = 20.0
    offline_after_seconds: float = 120.0

    def evaluate(
        self,
        *,
        last_event_at: datetime | None,
        now: datetime | None = None,
        connected: bool,
        entitlement: DataStatus,
        has_gaps: bool = False,
    ) -> DataStatus:
        if entitlement is DataStatus.UNAVAILABLE:
            return DataStatus.UNAVAILABLE
        if not connected:
            if last_event_at is None:
                return DataStatus.OFFLINE
            idle = ((now or datetime.now(tz=UTC)) - ensure_utc(last_event_at)).total_seconds()
            return DataStatus.OFFLINE if idle > self.offline_after_seconds else DataStatus.STALE
        if last_event_at is None:
            # Connected but nothing has arrived yet: not a lie to call it stale,
            # but it is not live either.
            return DataStatus.STALE
        idle = ((now or datetime.now(tz=UTC)) - ensure_utc(last_event_at)).total_seconds()
        if idle > self.stale_after_seconds:
            return DataStatus.STALE
        if entitlement is DataStatus.DELAYED:
            return DataStatus.DELAYED
        if entitlement is DataStatus.PARTIAL or has_gaps:
            return DataStatus.PARTIAL
        return DataStatus.LIVE


def detect_gaps(
    candles: list[Candle], timeframe: Timeframe, *, tolerance: float = 1.5
) -> list[tuple[datetime, datetime]]:
    """Find holes in a series, expressed as ``(missing_after, missing_before)``.

    A gap is reported, never filled. For instruments with sessions (equities,
    FX weekends) a gap is normal market closure, so callers must render it as
    "no data", not as a data-quality fault.
    """
    if len(candles) < 2:
        return []
    ordered = sorted(candles, key=lambda c: c.open_time)
    step = timeframe.seconds if timeframe is not Timeframe.MO1 else None
    gaps: list[tuple[datetime, datetime]] = []
    for previous, current in pairwise(ordered):
        if step is None:  # calendar months: only flag a skipped month
            months = (current.open_time.year - previous.open_time.year) * 12 + (
                current.open_time.month - previous.open_time.month
            )
            if months > 1:
                gaps.append((previous.open_time, current.open_time))
            continue
        delta = (current.open_time - previous.open_time).total_seconds()
        if delta > step * tolerance:
            gaps.append((previous.open_time, current.open_time))
    return gaps


def status_payload(
    *,
    provider: str,
    status: DataStatus,
    entitlement: DataStatus,
    last_event_at: datetime | None,
    notes: list[str],
    gaps: int = 0,
) -> dict[str, object]:
    """The shape the frontend renders under a price."""
    return {
        "provider": provider,
        "status": status.value,
        "entitlement": entitlement.value,
        "last_event_ts": int(last_event_at.timestamp() * 1000) if last_event_at else None,
        "gaps": gaps,
        "notes": notes,
    }
