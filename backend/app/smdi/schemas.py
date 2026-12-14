"""SMDI canonical data contract.

Everything that crosses a module boundary in the market data layer is one of the
models below. They are deliberately strict:

* **Prices are Decimal.** A float cannot represent 0.1 + 0.2, and a trading desk
  that rounds silently is a desk that disagrees with itself. The wire layer
  (``to_wire``) converts to strings for JSON, so nothing is lost in transit.
* **Timestamps are timezone-aware UTC.** Naive datetimes are rejected at the
  boundary instead of being guessed at later.
* **Missing data stays missing.** ``bid``, ``ask``, ``last_price`` and ``volume``
  are ``None`` when the provider did not send them. No field is ever defaulted
  to zero or filled from another provider.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# ── enums ────────────────────────────────────────────────────────────────────


class AssetClass(StrEnum):
    FX = "FX"
    METAL = "METAL"
    ENERGY = "ENERGY"
    INDEX = "INDEX"
    CRYPTO = "CRYPTO"
    EQUITY = "EQUITY"
    ETF = "ETF"
    UNKNOWN = "UNKNOWN"


class EventType(StrEnum):
    TICK = "tick"
    CANDLE_UPDATE = "candle_update"
    CANDLE_CLOSED = "candle_closed"
    FEED_STATUS = "feed_status"
    ERROR = "error"


class DataStatus(StrEnum):
    LIVE = "LIVE"
    DELAYED = "DELAYED"
    STALE = "STALE"
    OFFLINE = "OFFLINE"
    UNAVAILABLE = "UNAVAILABLE"
    PARTIAL = "PARTIAL"


class VolumeType(StrEnum):
    """What a provider's ``volume`` number actually counts.

    ``NONE`` means the number is unknown. Quote-only feeds (many FX brokers) send
    no traded volume at all; reporting ``TICK_COUNT`` or ``TRADE`` there would be
    an invention, so the field stays ``None``.
    """

    TRADE = "TRADE"
    TICK_COUNT = "TICK_COUNT"
    QUOTE = "QUOTE"
    NONE = "NONE"


class Timeframe(StrEnum):
    M1 = "1m"
    M5 = "5m"
    M15 = "15m"
    M30 = "30m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"
    W1 = "1w"
    MO1 = "1mo"

    @property
    def seconds(self) -> int:
        return _TF_SECONDS[self]

    def bucket_start(self, moment: datetime) -> datetime:
        """Start of the candle that ``moment`` belongs to, in UTC.

        Weeks start on Monday (ISO) and months on the 1st, both at 00:00 UTC —
        the convention the exchange feeds use. Fixed-offset flooring would put
        weekly bars on an arbitrary weekday.
        """
        moment = ensure_utc(moment)
        if self is Timeframe.W1:
            day = moment.replace(hour=0, minute=0, second=0, microsecond=0)
            return day - timedelta(days=day.weekday())
        if self is Timeframe.MO1:
            return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        epoch = int(moment.timestamp())
        start = epoch - (epoch % self.seconds)
        return datetime.fromtimestamp(start, tz=UTC)

    def bucket_end(self, moment: datetime) -> datetime:
        start = self.bucket_start(moment)
        if self is Timeframe.MO1:
            year, month = start.year + (start.month // 12), (start.month % 12) + 1
            return start.replace(year=year, month=month)
        if self is Timeframe.W1:
            return start + timedelta(days=7)
        return start + timedelta(seconds=self.seconds)


_TF_SECONDS: dict[Timeframe, int] = {
    Timeframe.M1: 60,
    Timeframe.M5: 300,
    Timeframe.M15: 900,
    Timeframe.M30: 1800,
    Timeframe.H1: 3600,
    Timeframe.H4: 4 * 3600,
    Timeframe.D1: 86_400,
    Timeframe.W1: 7 * 86_400,
    Timeframe.MO1: 30 * 86_400,  # nominal only; buckets use calendar months
}

TIMEFRAME_SECONDS: dict[str, int] = {tf.value: tf.seconds for tf in Timeframe}


def parse_timeframe(value: str | Timeframe) -> Timeframe:
    if isinstance(value, Timeframe):
        return value
    try:
        return Timeframe(value)
    except ValueError as exc:  # pragma: no cover - message is the point
        raise ValueError(
            f"unsupported timeframe {value!r}; expected one of {', '.join(tf.value for tf in Timeframe)}"
        ) from exc


# ── primitives ───────────────────────────────────────────────────────────────


def ensure_utc(value: datetime) -> datetime:
    """Return an aware UTC datetime, rejecting naive input."""
    if value.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware UTC, not naive")
    return value.astimezone(UTC)


def to_decimal(value: Any, *, field: str = "value") -> Decimal | None:
    """Convert to Decimal without inventing precision or value.

    ``None`` and empty strings stay ``None``. NaN/inf and unparseable values
    raise, because a feed that sends them is broken and should be visible.
    """
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise ValueError(f"{field}: booleans are not prices")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field}: {value!r} is not a number") from exc
    if not result.is_finite():
        raise ValueError(f"{field}: {value!r} is not a finite number")
    return result


def decimal_str(value: Decimal | None) -> str | None:
    """Exact decimal text, without exponent notation or float rounding."""
    if value is None:
        return None
    return format(value.normalize(), "f")


def epoch_ms(value: datetime) -> int:
    return int(ensure_utc(value).timestamp() * 1000)


def from_epoch_ms(value: int | float) -> datetime:
    """Millisecond epoch to aware UTC datetime."""
    return datetime.fromtimestamp(float(value) / 1000.0, tz=UTC)


# ── canonical records ────────────────────────────────────────────────────────


class Tick(BaseModel):
    """One normalized market event.

    ``source_symbol`` keeps the provider's own spelling so a price can always be
    traced back to the exact instrument the feed quoted.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    event_id: str
    provider: str
    symbol: str
    source_symbol: str
    asset_class: AssetClass
    exchange_or_broker: str
    event_timestamp: datetime
    received_timestamp: datetime
    bid: Decimal | None = None
    ask: Decimal | None = None
    last_price: Decimal | None = None
    spread: Decimal | None = None
    volume: Decimal | None = None
    volume_type: VolumeType = VolumeType.NONE
    data_status: DataStatus = DataStatus.LIVE
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("event_timestamp", "received_timestamp")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @model_validator(mode="after")
    def _coherent(self) -> Tick:
        for name in ("bid", "ask", "last_price", "volume"):
            value = getattr(self, name)
            if value is not None and value < 0:
                raise ValueError(f"{name} cannot be negative")
        if self.bid is not None and self.ask is not None:
            if self.ask < self.bid:
                raise ValueError("ask cannot be below bid")
            expected = self.ask - self.bid
            if self.spread is None:
                object.__setattr__(self, "spread", expected)
            elif self.spread < 0:
                raise ValueError("spread cannot be negative")
        if self.last_price is None and self.bid is None and self.ask is None:
            raise ValueError("a tick must carry at least one price")
        if self.volume is not None and self.volume_type is VolumeType.NONE:
            raise ValueError("volume without a volume_type would be ambiguous")
        return self

    def to_wire(self) -> dict[str, Any]:
        return {
            "type": EventType.TICK.value,
            "event_id": self.event_id,
            "provider": self.provider,
            "symbol": self.symbol,
            "source_symbol": self.source_symbol,
            "asset_class": self.asset_class.value,
            "exchange": self.exchange_or_broker,
            "event_ts": epoch_ms(self.event_timestamp),
            "received_ts": epoch_ms(self.received_timestamp),
            "bid": decimal_str(self.bid),
            "ask": decimal_str(self.ask),
            "last": decimal_str(self.last_price),
            "spread": decimal_str(self.spread),
            "volume": decimal_str(self.volume),
            "volume_type": self.volume_type.value,
            "status": self.data_status.value,
            "metadata": self.metadata,
        }


class Candle(BaseModel):
    """One OHLCV bar for a canonical symbol and timeframe."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: str
    symbol: str
    asset_class: AssetClass
    timeframe: Timeframe
    open_time: datetime
    close_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None = None
    volume_type: VolumeType = VolumeType.NONE
    is_closed: bool = False
    data_status: DataStatus = DataStatus.LIVE
    source_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("open_time", "close_time")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return ensure_utc(value)

    @model_validator(mode="after")
    def _ordered(self) -> Candle:
        if self.close_time <= self.open_time:
            raise ValueError("close_time must be after open_time")
        if self.high < self.low:
            raise ValueError("high cannot be below low")
        if not (self.low <= self.open <= self.high and self.low <= self.close <= self.high):
            raise ValueError("open/close must sit inside the high-low range")
        if any(value < 0 for value in (self.open, self.high, self.low, self.close)):
            raise ValueError("prices cannot be negative")
        if self.volume is not None and self.volume < 0:
            raise ValueError("volume cannot be negative")
        if self.volume is not None and self.volume_type is VolumeType.NONE:
            raise ValueError("volume without a volume_type would be ambiguous")
        return self

    @property
    def key(self) -> tuple[str, str, str, datetime]:
        return (self.provider, self.symbol, self.timeframe.value, self.open_time)

    def to_wire(self) -> dict[str, Any]:
        return {
            "type": EventType.CANDLE_CLOSED.value if self.is_closed else EventType.CANDLE_UPDATE.value,
            "provider": self.provider,
            "symbol": self.symbol,
            "asset_class": self.asset_class.value,
            "timeframe": self.timeframe.value,
            "open_time": epoch_ms(self.open_time),
            "close_time": epoch_ms(self.close_time),
            "open": decimal_str(self.open),
            "high": decimal_str(self.high),
            "low": decimal_str(self.low),
            "close": decimal_str(self.close),
            "volume": decimal_str(self.volume),
            "volume_type": self.volume_type.value,
            "is_closed": self.is_closed,
            "status": self.data_status.value,
            "source": self.source_metadata,
        }

    def to_chart(self) -> dict[str, float | int | None]:
        """Compact chart shape (``t/o/h/l/c``), floats only at the view layer."""
        return {
            "t": epoch_ms(self.open_time),
            "o": float(self.open),
            "h": float(self.high),
            "l": float(self.low),
            "c": float(self.close),
            "v": float(self.volume) if self.volume is not None else None,
        }


class FeedStatus(BaseModel):
    """A provider's own health, as reported to the frontend."""

    model_config = ConfigDict(frozen=True)

    provider: str
    status: DataStatus
    connected: bool
    detail: str
    last_event_at: datetime | None = None
    last_heartbeat_at: datetime | None = None
    reconnect_count: int = 0
    dropped_events: int = 0
    updated_at: datetime = Field(default_factory=lambda: datetime.now(tz=UTC))

    @field_validator("last_event_at", "last_heartbeat_at", "updated_at")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        return ensure_utc(value) if value is not None else None

    def to_wire(self) -> dict[str, Any]:
        return {
            "type": EventType.FEED_STATUS.value,
            "provider": self.provider,
            "status": self.status.value,
            "connected": self.connected,
            "detail": self.detail,
            "last_event_ts": epoch_ms(self.last_event_at) if self.last_event_at else None,
            "last_heartbeat_ts": epoch_ms(self.last_heartbeat_at) if self.last_heartbeat_at else None,
            "reconnects": self.reconnect_count,
            "dropped_events": self.dropped_events,
            "updated_ts": epoch_ms(self.updated_at),
        }


class MarketSnapshot(BaseModel):
    """A point-in-time view for an internal consumer."""

    symbol: str
    provider: str
    asset_class: AssetClass
    last: Tick | None
    candle: Candle | None
    status: DataStatus
    entitlement: DataStatus
    stale_seconds: float | None = None


ProviderStatusLiteral = Literal["LIVE", "DELAYED", "STALE", "OFFLINE", "UNAVAILABLE", "PARTIAL"]
