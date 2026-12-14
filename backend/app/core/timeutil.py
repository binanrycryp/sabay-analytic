"""Time helpers. One timezone rule for the whole product: GMT+7, no DST."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

from app.core.config import settings

TZ = timezone(timedelta(minutes=settings.tz_offset_minutes))


def now_ms() -> int:
    return int(datetime.now(tz=UTC).timestamp() * 1000)


def day_key(at_ms: int | None = None) -> str:
    """Daily bucket used by every quota — resets at 00:00 GMT+7."""
    at = datetime.fromtimestamp((at_ms if at_ms is not None else now_ms()) / 1000, tz=UTC)
    return at.astimezone(TZ).strftime("%Y-%m-%d")


def iso(ms: int | None) -> str | None:
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=UTC).isoformat().replace("+00:00", "Z")


def hhmm(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=UTC).astimezone(TZ).strftime("%H:%M (GMT+7)")


def minutes_between(a_ms: int, b_ms: int) -> float:
    return (b_ms - a_ms) / 60_000


def floor_candle(ts_ms: int, timeframe: str) -> int:
    """Start of the candle a timestamp belongs to."""
    minutes = {"5m": 5, "15m": 15, "1h": 60, "4h": 240, "1d": 1440}.get(timeframe, 15)
    step = minutes * 60_000
    return ts_ms - (ts_ms % step)
