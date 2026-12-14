"""Provider registry.

The registry answers three questions without any provider-specific branching
leaking into the API layer:

* who exists, and what can each one actually do (capabilities);
* which provider should serve a given canonical symbol;
* what a client is allowed to expect from the resulting data (status + source).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.smdi.base import BaseMarketDataProvider, ProviderCapabilities, ProviderError
from app.smdi.catalog import Instrument, InstrumentCatalog, MappingUnavailable
from app.smdi.schemas import AssetClass, DataStatus, Timeframe


@dataclass(slots=True)
class ProviderEntry:
    provider: BaseMarketDataProvider
    enabled: bool = True
    reason_disabled: str | None = None

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self.provider.capabilities

    def describe(self) -> dict[str, Any]:
        payload = self.capabilities.describe()
        payload["enabled"] = self.enabled
        payload["credentials_present"] = self.provider.credentials_present()
        payload["disabled_reason"] = self.reason_disabled
        payload["status"] = self.provider.get_provider_status().to_wire()
        return payload


@dataclass(slots=True)
class ProviderRegistry:
    catalog: InstrumentCatalog
    _entries: dict[str, ProviderEntry] = field(default_factory=dict)

    # -- registration ---------------------------------------------------
    def register(self, provider: BaseMarketDataProvider) -> ProviderEntry:
        provider_id = provider.provider_id
        if provider_id in self._entries:
            raise ProviderError(f"provider {provider_id!r} already registered")
        entry = ProviderEntry(provider=provider)
        if not provider.credentials_present():
            entry.enabled = False
            entry.reason_disabled = "credentials_missing"
            provider.set_status(DataStatus.UNAVAILABLE, "credentials missing")
        self._entries[provider_id] = entry
        return entry

    def disable(self, provider_id: str, reason: str) -> None:
        entry = self._require(provider_id)
        entry.enabled = False
        entry.reason_disabled = reason
        entry.provider.set_status(DataStatus.UNAVAILABLE, reason)

    def enable(self, provider_id: str) -> None:
        entry = self._require(provider_id)
        if not entry.provider.credentials_present():
            raise ProviderError(f"{provider_id}: credentials missing")
        entry.enabled = True
        entry.reason_disabled = None

    # -- lookup ---------------------------------------------------------
    def _require(self, provider_id: str) -> ProviderEntry:
        try:
            return self._entries[provider_id]
        except KeyError as exc:
            raise ProviderError(f"unknown provider {provider_id!r}") from exc

    def get(self, provider_id: str) -> ProviderEntry:
        return self._require(provider_id)

    def provider(self, provider_id: str) -> BaseMarketDataProvider:
        return self._require(provider_id).provider

    def all(self) -> list[ProviderEntry]:
        return list(self._entries.values())

    def enabled(self) -> list[ProviderEntry]:
        return [e for e in self._entries.values() if e.enabled]

    def ids(self) -> list[str]:
        return sorted(self._entries)

    # -- routing --------------------------------------------------------
    def providers_for(self, symbol: str) -> list[BaseMarketDataProvider]:
        instrument = self.catalog.require(symbol)
        return [
            self._entries[p].provider
            for p in instrument.providers()
            if p in self._entries and self._entries[p].enabled
        ]

    def capabilities_for(self, symbol: str) -> list[dict[str, Any]]:
        instrument = self.catalog.require(symbol)
        out: list[dict[str, Any]] = []
        for provider_id in instrument.providers():
            entry = self._entries.get(provider_id)
            mapping = instrument.mapping(provider_id)
            if mapping is None:
                continue
            out.append(
                {
                    **mapping.describe(),
                    "enabled": bool(entry and entry.enabled),
                    "credentials_present": bool(entry and entry.provider.credentials_present()),
                    "status": (
                        entry.provider.get_provider_status().status.value
                        if entry
                        else DataStatus.UNAVAILABLE.value
                    ),
                    "asset_classes": [a.value for a in entry.capabilities.asset_classes] if entry else [],
                }
            )
        return out

    def select(
        self,
        symbol: str,
        *,
        provider_id: str | None = None,
        timeframe: Timeframe | None = None,
        asset_class: AssetClass | None = None,
    ) -> BaseMarketDataProvider:
        """Pick exactly one provider, or fail loudly.

        No silent fallback: if the preferred provider cannot serve the request
        the caller decides what to do. Swapping providers behind a chart's back
        is how two prices end up describing the same instrument.
        """
        instrument = self.catalog.require(symbol)
        if asset_class is not None and instrument.asset_class is not asset_class:
            raise ProviderError(f"{symbol} is {instrument.asset_class.value}, not {asset_class.value}")
        if provider_id is not None:
            entry = self._require(provider_id)
            if not entry.enabled:
                raise ProviderError(f"{provider_id} is disabled: {entry.reason_disabled}")
            if instrument.mapping(provider_id) is None:
                raise MappingUnavailable(f"{symbol} has no {provider_id} mapping")
            if timeframe is not None and not entry.provider.supports_timeframe(timeframe):
                raise ProviderError(f"{provider_id} does not serve {timeframe.value}")
            return entry.provider
        candidates = [
            p for p in self.providers_for(symbol) if timeframe is None or p.supports_timeframe(timeframe)
        ]
        if not candidates:
            raise MappingUnavailable(
                f"no enabled provider serves {symbol}; catalog says: {self._explain_gap(instrument)}"
            )
        # Deterministic order: the catalog's own mapping order decides priority,
        # not dict iteration at call time.
        return candidates[0]

    def _explain_gap(self, instrument: Instrument) -> str:
        """Name each declared provider and exactly why it cannot serve now."""
        described: list[str] = []
        for provider_id in instrument.providers():
            entry = self._entries.get(provider_id)
            if entry is None:
                described.append(f"{provider_id} (no adapter installed)")
            elif not entry.enabled:
                described.append(f"{provider_id} (disabled: {entry.reason_disabled})")
            else:
                described.append(f"{provider_id} (enabled, cannot serve this timeframe)")
        return "; ".join(described) or "no provider mapping declared"

    def describe(self) -> dict[str, Any]:
        return {
            "providers": [e.describe() for e in self.all()],
            "instruments": self.catalog.describe(),
        }
