"""Instrument catalog and provider symbol mapping.

One canonical symbol per tradable instrument, plus an explicit mapping to each
provider's own spelling. The catalog refuses to guess:

* A provider symbol that maps to two canonical instruments is a configuration
  error, not something to resolve by "first match".
* A canonical symbol with no mapping for a provider is simply not available
  there, and callers get ``None`` rather than a made-up quote.
* ``XAUUSD`` from one broker is **not** automatically ``XAUUSD`` from another:
  each mapping carries its own ``exchange_or_broker`` and entitlement, and the
  data status travels with the price all the way to the client.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from decimal import Decimal

from app.smdi.schemas import AssetClass, DataStatus

# ── errors ───────────────────────────────────────────────────────────────────


class CatalogError(ValueError):
    """Base class for catalog problems."""


class UnknownInstrument(CatalogError):
    pass


class MappingUnavailable(CatalogError):
    """The instrument exists but the provider does not quote it."""


class AmbiguousMapping(CatalogError):
    """One provider symbol maps to more than one instrument."""


# ── models ───────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class ProviderMapping:
    """How one provider spells, quotes and licenses a canonical instrument."""

    provider: str
    source_symbol: str
    exchange_or_broker: str
    entitlement: DataStatus = DataStatus.LIVE
    notes: str = ""
    # Providers that only advertise their symbol list after a session starts are
    # flagged here; until discovery confirms the symbol, status is UNAVAILABLE.
    unverified: bool = False
    lot_size: Decimal | None = None

    def describe(self) -> dict[str, object]:
        return {
            "provider": self.provider,
            "source_symbol": self.source_symbol,
            "exchange_or_broker": self.exchange_or_broker,
            "entitlement": self.entitlement.value,
            "notes": self.notes,
            "verified": not self.unverified,
        }


@dataclass(frozen=True, slots=True)
class Instrument:
    symbol: str
    name: str
    asset_class: AssetClass
    base_currency: str | None
    quote_currency: str | None
    tick_size: Decimal
    price_precision: int
    contract_size: Decimal | None
    session: str
    mappings: dict[str, ProviderMapping] = field(default_factory=dict)

    def mapping(self, provider: str) -> ProviderMapping | None:
        return self.mappings.get(provider)

    def providers(self) -> tuple[str, ...]:
        return tuple(sorted(self.mappings))

    def describe(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "name": self.name,
            "asset_class": self.asset_class.value,
            "base_currency": self.base_currency,
            "quote_currency": self.quote_currency,
            "tick_size": str(self.tick_size),
            "price_precision": self.price_precision,
            "contract_size": str(self.contract_size) if self.contract_size else None,
            "session": self.session,
            "providers": [m.describe() for m in self.mappings.values()],
        }


# ── catalog ──────────────────────────────────────────────────────────────────


class InstrumentCatalog:
    """Registry of canonical instruments and their provider mappings."""

    def __init__(self, instruments: list[Instrument] | None = None) -> None:
        self._instruments: dict[str, Instrument] = {}
        self._by_provider: dict[str, dict[str, str]] = {}
        for instrument in instruments or []:
            self.add(instrument)
        self._validate()

    # -- construction --------------------------------------------------
    def add(self, instrument: Instrument) -> None:
        if instrument.symbol in self._instruments:
            raise CatalogError(f"duplicate canonical symbol {instrument.symbol}")
        if instrument.price_precision < 0:
            raise CatalogError(f"{instrument.symbol}: price_precision cannot be negative")
        if instrument.tick_size <= 0:
            raise CatalogError(f"{instrument.symbol}: tick_size must be positive")
        self._instruments[instrument.symbol] = instrument
        self._validate()

    def clone(self) -> InstrumentCatalog:
        """Copy of the catalog whose mappings can be edited without side effects.

        Used by tests and by verification flows that upgrade an ``unverified``
        broker mapping for the lifetime of one process.
        """
        copy_catalog = InstrumentCatalog()
        for instrument in self._instruments.values():
            copy_catalog._instruments[instrument.symbol] = copy.deepcopy(instrument)
        copy_catalog._validate()
        return copy_catalog

    def add_provider_mapping(self, symbol: str, mapping: ProviderMapping, *, replace: bool = False) -> Instrument:
        """Attach a mapping at runtime (used after provider symbol discovery).

        ``replace=True`` is for verification upgrades: a discovery call proves the
        broker symbol exists, so the ``unverified`` placeholder is replaced in
        place. Canonical identity, precision and entitlement carried over.
        """
        current = self.require(symbol)
        if mapping.provider in current.mappings and not replace:
            raise CatalogError(f"{symbol}: {mapping.provider} mapping already exists")
        updated = Instrument(
            symbol=current.symbol,
            name=current.name,
            asset_class=current.asset_class,
            base_currency=current.base_currency,
            quote_currency=current.quote_currency,
            tick_size=current.tick_size,
            price_precision=current.price_precision,
            contract_size=current.contract_size,
            session=current.session,
            mappings={**current.mappings, mapping.provider: mapping},
        )
        self._instruments[symbol] = updated
        self._validate()
        return updated

    def _validate(self) -> None:
        index: dict[str, dict[str, str]] = {}
        for instrument in self._instruments.values():
            for mapping in instrument.mappings.values():
                bucket = index.setdefault(mapping.provider, {})
                key = mapping.source_symbol.upper()
                existing = bucket.get(key)
                if existing and existing != instrument.symbol:
                    raise AmbiguousMapping(
                        f"{mapping.provider}: {mapping.source_symbol!r} maps to both "
                        f"{existing} and {instrument.symbol}"
                    )
                bucket[key] = instrument.symbol
        self._by_provider = index

    # -- lookup --------------------------------------------------------
    def require(self, symbol: str) -> Instrument:
        try:
            return self._instruments[symbol]
        except KeyError as exc:
            raise UnknownInstrument(f"unknown instrument {symbol!r}") from exc

    def get(self, symbol: str) -> Instrument | None:
        return self._instruments.get(symbol)

    def all(self) -> list[Instrument]:
        return list(self._instruments.values())

    def symbols(self) -> list[str]:
        return sorted(self._instruments)

    def by_asset_class(self, asset_class: AssetClass) -> list[Instrument]:
        return [i for i in self._instruments.values() if i.asset_class is asset_class]

    def resolve(self, provider: str, source_symbol: str) -> Instrument:
        """Provider spelling → canonical instrument."""
        canonical = self._by_provider.get(provider, {}).get(source_symbol.upper())
        if canonical is None:
            raise UnknownInstrument(f"{provider} symbol {source_symbol!r} is not mapped")
        return self._instruments[canonical]

    def source_symbol(self, symbol: str, provider: str) -> str:
        mapping = self.require(symbol).mapping(provider)
        if mapping is None:
            raise MappingUnavailable(f"{symbol} has no {provider} mapping")
        return mapping.source_symbol

    def mapping_for(self, symbol: str, provider: str) -> ProviderMapping:
        mapping = self.require(symbol).mapping(provider)
        if mapping is None:
            raise MappingUnavailable(f"{symbol} has no {provider} mapping")
        return mapping

    def symbols_for(self, provider: str) -> list[str]:
        return sorted(
            i.symbol for i in self._instruments.values() if provider in i.mappings
        )

    def describe(self) -> list[dict[str, object]]:
        return [i.describe() for i in self._instruments.values()]


# ── the shipped catalog ──────────────────────────────────────────────────────


def build_default_catalog() -> InstrumentCatalog:
    """The instruments the desk actually publishes, with honest provenance.

    * Crypto comes from Binance spot (``BTCUSDT`` there is *Binance spot
      BTCUSDT*, not a consolidated cross-exchange price).
    * Metals, FX, index and energy use the public Yahoo chart endpoints, which
      quote front-month futures or cash indices — recorded in ``notes`` so the
      frontend never calls a futures print "spot XAU".
    * Equities/ETFs are Alpaca with the **IEX** feed on the free plan, which is
      a single venue and not the consolidated tape. That limitation is encoded
      in the entitlement (``PARTIAL``) rather than hidden.
    * BiQuote mappings are marked ``unverified`` until the provider's own symbol
      discovery confirms them at runtime.
    """
    d = Decimal
    return InstrumentCatalog(
        [
            Instrument(
                symbol="XAUUSD",
                name="Gold vs US dollar",
                asset_class=AssetClass.METAL,
                base_currency="XAU",
                quote_currency="USD",
                tick_size=d("0.01"),
                price_precision=2,
                contract_size=d("100"),
                session="Sun 22:00 – Fri 21:00 UTC",
                mappings={
                    "yahoo": ProviderMapping(
                        provider="yahoo",
                        source_symbol="GC=F",
                        exchange_or_broker="COMEX front month",
                        entitlement=DataStatus.DELAYED,
                        notes="Futures print, not a spot XAU/USD quote. Yahoo delay is not guaranteed.",
                    ),
                    "biquote": ProviderMapping(
                        provider="biquote",
                        source_symbol="XAUUSD",
                        exchange_or_broker="BiQuote",
                        unverified=True,
                        notes="Availability confirmed by provider discovery.",
                    ),
                },
            ),
            Instrument(
                symbol="BTCUSDT",
                name="Bitcoin vs Tether",
                asset_class=AssetClass.CRYPTO,
                base_currency="BTC",
                quote_currency="USDT",
                tick_size=d("0.01"),
                price_precision=2,
                contract_size=d("1"),
                session="24/7",
                mappings={
                    "binance": ProviderMapping(
                        provider="binance",
                        source_symbol="BTCUSDT",
                        exchange_or_broker="Binance spot",
                        notes="Single-venue spot price, not a global composite.",
                    ),
                    "biquote": ProviderMapping(
                        provider="biquote",
                        source_symbol="BTCUSD",
                        exchange_or_broker="BiQuote",
                        unverified=True,
                    ),
                },
            ),
            Instrument(
                symbol="ETHUSDT",
                name="Ether vs Tether",
                asset_class=AssetClass.CRYPTO,
                base_currency="ETH",
                quote_currency="USDT",
                tick_size=d("0.01"),
                price_precision=2,
                contract_size=d("1"),
                session="24/7",
                mappings={
                    "binance": ProviderMapping(
                        provider="binance",
                        source_symbol="ETHUSDT",
                        exchange_or_broker="Binance spot",
                    ),
                },
            ),
            Instrument(
                symbol="EURUSD",
                name="Euro vs US dollar",
                asset_class=AssetClass.FX,
                base_currency="EUR",
                quote_currency="USD",
                tick_size=d("0.00001"),
                price_precision=5,
                contract_size=d("100000"),
                session="Sun 22:00 – Fri 21:00 UTC",
                mappings={
                    "yahoo": ProviderMapping(
                        provider="yahoo",
                        source_symbol="EURUSD=X",
                        exchange_or_broker="Cash FX",
                        entitlement=DataStatus.DELAYED,
                        notes="Indicative interbank mid, not a tradable quote. Yahoo delay is not guaranteed.",
                    ),
                    "biquote": ProviderMapping(
                        provider="biquote",
                        source_symbol="EURUSD",
                        exchange_or_broker="BiQuote",
                        unverified=True,
                    ),
                },
            ),
            Instrument(
                symbol="GBPUSD",
                name="Sterling vs US dollar",
                asset_class=AssetClass.FX,
                base_currency="GBP",
                quote_currency="USD",
                tick_size=d("0.00001"),
                price_precision=5,
                contract_size=d("100000"),
                session="Sun 22:00 – Fri 21:00 UTC",
                mappings={
                    "yahoo": ProviderMapping(
                        provider="yahoo",
                        source_symbol="GBPUSD=X",
                        exchange_or_broker="Cash FX",
                        entitlement=DataStatus.DELAYED,
                        notes="Indicative interbank mid. Yahoo delay is not guaranteed.",
                    ),
                },
            ),
            Instrument(
                symbol="NAS100",
                name="Nasdaq-100 cash index",
                asset_class=AssetClass.INDEX,
                base_currency=None,
                quote_currency="USD",
                tick_size=d("0.1"),
                price_precision=1,
                contract_size=d("1"),
                session="13:30 – 20:00 UTC (regular)",
                mappings={
                    "yahoo": ProviderMapping(
                        provider="yahoo",
                        source_symbol="^NDX",
                        exchange_or_broker="Nasdaq (cash index)",
                        entitlement=DataStatus.DELAYED,
                        notes="Index level, not an index CFD.",
                    ),
                },
            ),
            Instrument(
                symbol="USO",
                name="WTI crude oil",
                asset_class=AssetClass.ENERGY,
                base_currency=None,
                quote_currency="USD",
                tick_size=d("0.01"),
                price_precision=2,
                contract_size=d("1000"),
                session="Sun 22:00 – Fri 21:00 UTC",
                mappings={
                    "yahoo": ProviderMapping(
                        provider="yahoo",
                        source_symbol="CL=F",
                        exchange_or_broker="NYMEX front month",
                        entitlement=DataStatus.DELAYED,
                        notes="Front-month futures print. Yahoo delay is not guaranteed.",
                    ),
                },
            ),
            Instrument(
                symbol="AAPL",
                name="Apple Inc.",
                asset_class=AssetClass.EQUITY,
                base_currency=None,
                quote_currency="USD",
                tick_size=d("0.01"),
                price_precision=2,
                contract_size=d("1"),
                session="13:30 – 20:00 UTC (regular)",
                mappings={
                    "alpaca": ProviderMapping(
                        provider="alpaca",
                        source_symbol="AAPL",
                        exchange_or_broker="IEX (single venue)",
                        entitlement=DataStatus.PARTIAL,
                        notes=(
                            "Free Basic plan is IEX-only. This is one venue, not the "
                            "consolidated US market, and must be labelled as such."
                        ),
                    ),
                },
            ),
            Instrument(
                symbol="SPY",
                name="SPDR S&P 500 ETF",
                asset_class=AssetClass.ETF,
                base_currency=None,
                quote_currency="USD",
                tick_size=d("0.01"),
                price_precision=2,
                contract_size=d("1"),
                session="13:30 – 20:00 UTC (regular)",
                mappings={
                    "alpaca": ProviderMapping(
                        provider="alpaca",
                        source_symbol="SPY",
                        exchange_or_broker="IEX (single venue)",
                        entitlement=DataStatus.PARTIAL,
                        notes="IEX-only free feed, not consolidated coverage.",
                    ),
                },
            ),
            Instrument(
                symbol="TWELVE_DEMO",
                name="Twelve Data trial symbol (AAPL)",
                asset_class=AssetClass.EQUITY,
                base_currency=None,
                quote_currency="USD",
                tick_size=d("0.01"),
                price_precision=2,
                contract_size=d("1"),
                session="13:30 – 20:00 UTC (regular)",
                mappings={
                    "twelvedata": ProviderMapping(
                        provider="twelvedata",
                        source_symbol="AAPL",
                        exchange_or_broker="Twelve Data (trial)",
                        entitlement=DataStatus.PARTIAL,
                        notes=(
                            "Basic plan trial symbols only; unrestricted WebSocket "
                            "access is not assumed."
                        ),
                        unverified=True,
                    ),
                },
            ),
        ]
    )


DEFAULT_CATALOG = build_default_catalog()
