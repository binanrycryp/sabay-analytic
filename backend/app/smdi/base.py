"""Provider abstraction.

Every adapter implements the same lifecycle and declares, up front, exactly what
it can and cannot do. The declarations are not decoration: the API returns them
verbatim so a client can tell an IEX-only equity quote from a consolidated one,
and the registry refuses to start a provider whose credentials are missing rather
than letting it pretend to be live.
"""

from __future__ import annotations

import abc
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.smdi.catalog import InstrumentCatalog
from app.smdi.schemas import (
    AssetClass,
    Candle,
    DataStatus,
    EventType,
    FeedStatus,
    Tick,
    Timeframe,
)

# ── errors ───────────────────────────────────────────────────────────────────


class ProviderError(RuntimeError):
    """Base class for adapter failures that callers may handle."""


class ProviderAuthError(ProviderError):
    """Credentials are missing or rejected."""


class ProviderUnavailable(ProviderError):
    """The provider cannot be reached or is not entitled for this symbol."""


class ProviderRateLimited(ProviderError):
    def __init__(self, message: str, retry_after_seconds: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


# ── capability declaration ───────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class ProviderCapabilities:
    provider_id: str
    display_name: str
    docs_url: str
    asset_classes: tuple[AssetClass, ...]
    event_types: tuple[EventType, ...]
    timeframes: tuple[Timeframe, ...]
    auth_required: bool
    credential_env: tuple[str, ...]
    subscription_limit: int | None
    historical_max_bars: int
    historical_limit_note: str
    realtime_notes: str
    entitlement_default: DataStatus
    entitlement_note: str
    stream_supported: bool = True

    def describe(self) -> dict[str, Any]:
        return {
            "provider": self.provider_id,
            "display_name": self.display_name,
            "docs_url": self.docs_url,
            "asset_classes": [a.value for a in self.asset_classes],
            "event_types": [e.value for e in self.event_types],
            "timeframes": [t.value for t in self.timeframes],
            "auth_required": self.auth_required,
            "credential_env": list(self.credential_env),
            "subscription_limit": self.subscription_limit,
            "historical_max_bars": self.historical_max_bars,
            "historical_limit_note": self.historical_limit_note,
            "realtime": self.realtime_notes,
            "entitlement": {
                "default_status": self.entitlement_default.value,
                "note": self.entitlement_note,
            },
            "stream_supported": self.stream_supported,
        }


# ── base adapter ─────────────────────────────────────────────────────────────


class BaseMarketDataProvider(abc.ABC):
    """Shared lifecycle, health bookkeeping and subscription validation."""

    capabilities: ProviderCapabilities

    def __init__(self, catalog: InstrumentCatalog) -> None:
        self.catalog = catalog
        self._connected = False
        self._status = DataStatus.OFFLINE
        self._detail = "not started"
        self._last_event_at: datetime | None = None
        self._last_heartbeat_at: datetime | None = None
        self._reconnects = 0
        self._dropped = 0
        self._subscriptions: set[str] = set()

    # -- identity ------------------------------------------------------
    @property
    def provider_id(self) -> str:
        return self.capabilities.provider_id

    def supports_asset_class(self, asset_class: AssetClass) -> bool:
        return asset_class in self.capabilities.asset_classes

    def supports_timeframe(self, timeframe: Timeframe) -> bool:
        return timeframe in self.capabilities.timeframes

    def credentials_present(self) -> bool:
        if not self.capabilities.auth_required:
            return True
        return True  # adapters override with their own env check

    # -- lifecycle -----------------------------------------------------
    @abc.abstractmethod
    async def connect(self) -> None: ...

    @abc.abstractmethod
    async def disconnect(self) -> None: ...

    async def reconnect(self) -> None:
        await self.disconnect()
        self._reconnects += 1
        await self.connect()

    @abc.abstractmethod
    async def health_check(self) -> FeedStatus: ...

    # -- subscriptions -------------------------------------------------
    def subscribe(self, symbols: list[str]) -> None:
        """Record a subscription. Adapters override to talk to the provider."""
        limit = self.capabilities.subscription_limit
        requested = set(self._subscriptions) | set(symbols)
        if limit is not None and len(requested) > limit:
            raise ProviderError(
                f"{self.provider_id}: at most {limit} symbols can be subscribed, "
                f"got {len(requested)}"
            )
        for symbol in symbols:
            self.catalog.mapping_for(symbol, self.provider_id)  # validates mapping
        self._subscriptions = requested

    def unsubscribe(self, symbols: list[str]) -> None:
        self._subscriptions -= set(symbols)

    @property
    def subscriptions(self) -> tuple[str, ...]:
        return tuple(sorted(self._subscriptions))

    # -- data ----------------------------------------------------------
    @abc.abstractmethod
    async def get_available_symbols(self) -> list[str]:
        """Canonical symbols this account can actually receive right now."""

    @abc.abstractmethod
    async def get_historical_candles(
        self,
        symbol: str,
        timeframe: Timeframe,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 500,
    ) -> list[Candle]: ...

    @abc.abstractmethod
    def normalize_event(self, raw: Any) -> list[Tick]:
        """Provider payload → canonical ticks. Unknown payloads raise."""

    @abc.abstractmethod
    def stream(self) -> AsyncIterator[Any]:
        """Yield raw provider messages until cancelled."""
        raise NotImplementedError

    # -- status --------------------------------------------------------
    def mark_event(self) -> None:
        self._last_event_at = datetime.now(tz=UTC)

    def mark_heartbeat(self) -> None:
        self._last_heartbeat_at = datetime.now(tz=UTC)

    def set_status(self, status: DataStatus, detail: str) -> None:
        self._status = status
        self._detail = detail

    def note_dropped(self, count: int = 1) -> None:
        self._dropped += count

    def get_provider_status(self) -> FeedStatus:
        return FeedStatus(
            provider=self.provider_id,
            status=self._status,
            connected=self._connected,
            detail=self._detail,
            last_event_at=self._last_event_at,
            last_heartbeat_at=self._last_heartbeat_at,
            reconnect_count=self._reconnects,
            dropped_events=self._dropped,
        )

    # -- helpers -------------------------------------------------------
    def _entitlement_for(self, symbol: str) -> DataStatus:
        """The status a quote from this provider should carry by contract."""
        mapping = self.catalog.mapping_for(symbol, self.provider_id)
        return mapping.entitlement


@dataclass(slots=True)
class SubscriptionBook:
    """Tracks which consumers want which symbols, so one upstream socket serves
    many internal consumers instead of one connection per browser tab."""

    _counts: dict[str, int] = field(default_factory=dict)

    def add(self, symbol: str) -> bool:
        """Returns True when this is the first subscriber for the symbol."""
        first = symbol not in self._counts
        self._counts[symbol] = self._counts.get(symbol, 0) + 1
        return first

    def remove(self, symbol: str) -> bool:
        """Returns True when the last subscriber left."""
        count = self._counts.get(symbol, 0) - 1
        if count <= 0:
            self._counts.pop(symbol, None)
            return True
        self._counts[symbol] = count
        return False

    @property
    def symbols(self) -> tuple[str, ...]:
        return tuple(sorted(self._counts))
