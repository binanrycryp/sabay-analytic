"""Catalog: canonical symbols, provider spellings, and the refusal to guess."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.smdi.catalog import (
    AmbiguousMapping,
    CatalogError,
    Instrument,
    InstrumentCatalog,
    MappingUnavailable,
    ProviderMapping,
    UnknownInstrument,
    build_default_catalog,
)
from app.smdi.schemas import AssetClass, DataStatus


def _instrument(symbol: str, provider_symbols: dict[str, str]) -> Instrument:
    return Instrument(
        symbol=symbol,
        name=symbol,
        asset_class=AssetClass.FX,
        base_currency="EUR",
        quote_currency="USD",
        tick_size=Decimal("0.00001"),
        price_precision=5,
        contract_size=Decimal("100000"),
        session="24/5",
        mappings={
            provider: ProviderMapping(provider=provider, source_symbol=source, exchange_or_broker=provider)
            for provider, source in provider_symbols.items()
        },
    )


def test_default_catalog_has_provider_specific_spellings():
    catalog = build_default_catalog()
    assert catalog.source_symbol("XAUUSD", "yahoo") == "GC=F"
    assert catalog.source_symbol("BTCUSDT", "binance") == "BTCUSDT"
    assert catalog.source_symbol("AAPL", "alpaca") == "AAPL"
    with pytest.raises(MappingUnavailable):
        catalog.source_symbol("AAPL", "binance")


def test_provider_symbol_resolves_back_to_one_canonical_instrument():
    catalog = build_default_catalog()
    assert catalog.resolve("yahoo", "GC=F").symbol == "XAUUSD"
    assert catalog.resolve("binance", "btcusdt").symbol == "BTCUSDT"
    with pytest.raises(UnknownInstrument):
        catalog.resolve("binance", "NOT_A_SYMBOL")


def test_one_provider_symbol_cannot_mean_two_instruments():
    catalog = InstrumentCatalog([_instrument("EURUSD", {"biquote": "EURUSD"})])
    with pytest.raises(AmbiguousMapping):
        catalog.add(_instrument("EURUSD_ALT", {"biquote": "EURUSD"}))


def test_duplicate_canonical_symbols_are_rejected():
    with pytest.raises(CatalogError):
        InstrumentCatalog([_instrument("EURUSD", {"a": "EURUSD"}), _instrument("EURUSD", {"b": "EURUSD"})])


def test_missing_mapping_is_not_silently_substituted():
    catalog = build_default_catalog()
    assert catalog.get("XAUUSD").mapping("binance") is None
    with pytest.raises(MappingUnavailable):
        catalog.mapping_for("XAUUSD", "binance")


def test_biquote_mappings_are_unverified_until_discovery():
    catalog = build_default_catalog()
    mapping = catalog.mapping_for("XAUUSD", "biquote")
    assert mapping.unverified is True
    assert "discovery" in mapping.notes.lower()


def test_iex_equity_entitlement_is_partial_not_live():
    catalog = build_default_catalog()
    mapping = catalog.mapping_for("AAPL", "alpaca")
    assert mapping.entitlement is DataStatus.PARTIAL
    assert "IEX" in mapping.exchange_or_broker
    assert "consolidated" in mapping.notes.lower()


def test_symbols_for_provider_only_lists_mapped_instruments():
    catalog = build_default_catalog()
    assert catalog.symbols_for("binance") == ["BTCUSDT", "ETHUSDT"]
    assert "AAPL" not in catalog.symbols_for("binance")


def test_runtime_mapping_can_be_verified_without_losing_identity():
    catalog = build_default_catalog()
    verified = ProviderMapping(
        provider="biquote",
        source_symbol="XAUUSD",
        exchange_or_broker="BiQuote",
        unverified=False,
        notes="Verified by discovery.",
    )
    catalog2 = InstrumentCatalog(catalog.all())
    # replace by rebuilding the instrument set (catalogs are immutable per mapping)
    catalog2._instruments.pop("XAUUSD")
    catalog2.add(
        Instrument(
            symbol="XAUUSD",
            name="Gold vs US dollar",
            asset_class=AssetClass.METAL,
            base_currency="XAU",
            quote_currency="USD",
            tick_size=Decimal("0.01"),
            price_precision=2,
            contract_size=Decimal("100"),
            session="24/5",
            mappings={"yahoo": catalog.mapping_for("XAUUSD", "yahoo"), "biquote": verified},
        )
    )
    assert catalog2.mapping_for("XAUUSD", "biquote").unverified is False
    assert catalog2.mapping_for("XAUUSD", "yahoo") is not None
