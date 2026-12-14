"""SABAY Market Data Infrastructure (SMDI).

A provider-agnostic market data layer: adapters, a canonical data contract, a
server-side candle builder, a normalized snapshot/subscription service and a
WebSocket gateway.

Public entry points:
    app.smdi.service.MarketDataService   — the facade internal engines consume
    app.smdi.gateway.router              — HTTP + WebSocket API
"""

from app.smdi.base import (
    BaseMarketDataProvider,
    ProviderAuthError,
    ProviderCapabilities,
    ProviderError,
    ProviderRateLimited,
    ProviderUnavailable,
)
from app.smdi.catalog import DEFAULT_CATALOG, InstrumentCatalog, build_default_catalog
from app.smdi.schemas import (
    AssetClass,
    Candle,
    DataStatus,
    EventType,
    FeedStatus,
    Tick,
    Timeframe,
    VolumeType,
)

__all__ = [
    "DEFAULT_CATALOG",
    "AssetClass",
    "BaseMarketDataProvider",
    "Candle",
    "DataStatus",
    "EventType",
    "FeedStatus",
    "InstrumentCatalog",
    "ProviderAuthError",
    "ProviderCapabilities",
    "ProviderError",
    "ProviderRateLimited",
    "ProviderUnavailable",
    "Tick",
    "Timeframe",
    "VolumeType",
    "build_default_catalog",
]
