"""Provider adapters against recorded payloads — no network, no credentials.

Each test pins the published message shape (Binance trades/klines, Alpaca
trades/quotes/bars, Twelve Data time series, BiQuote quotes) and the honesty
rules around missing credentials and unentitled symbols.
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest

from app.smdi.base import ProviderAuthError, ProviderRateLimited, ProviderUnavailable
from app.smdi.catalog import DEFAULT_CATALOG, build_default_catalog
from app.smdi.providers.alpaca import AlpacaProvider
from app.smdi.providers.binance import BinanceProvider
from app.smdi.providers.biquote import BiQuoteProvider, register_verified_mappings
from app.smdi.providers.twelvedata import TwelveDataProvider
from app.smdi.schemas import DataStatus, Timeframe, VolumeType


def client_for(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def run(coro):
    # a fresh loop per call: another test may have closed the default one
    return asyncio.run(coro)


# ── Binance ──────────────────────────────────────────────────────────────────


def test_binance_trade_normalizes_with_real_volume():
    provider = BinanceProvider(DEFAULT_CATALOG)
    raw = json.dumps(
        {"e": "trade", "E": 1700000000123, "s": "BTCUSDT", "t": 42, "p": "60000.50", "q": "0.015", "T": 1700000000120}
    )
    ticks = provider.normalize_event(raw)
    assert len(ticks) == 1
    tick = ticks[0]
    assert tick.symbol == "BTCUSDT"
    assert tick.last_price == Decimal("60000.50")
    assert tick.volume == Decimal("0.015")
    assert tick.volume_type is VolumeType.TRADE
    assert tick.event_timestamp == datetime(2023, 11, 14, 22, 13, 20, 120000, tzinfo=UTC)
    assert tick.event_id == "binance:trade:42"


def test_binance_combined_stream_is_unwrapped():
    provider = BinanceProvider(DEFAULT_CATALOG)
    raw = {
        "stream": "btcusdt@trade",
        "data": {"e": "trade", "s": "BTCUSDT", "t": 7, "p": "1", "q": "2", "T": 1700000000000},
    }
    assert provider.normalize_event(raw)[0].symbol == "BTCUSDT"


def test_binance_book_ticker_derives_spread_and_no_volume():
    provider = BinanceProvider(DEFAULT_CATALOG)
    tick = provider.normalize_event(
        {"e": "bookTicker", "s": "ETHUSDT", "b": "1999.10", "a": "1999.30", "u": 9}
    )[0]
    assert tick.bid == Decimal("1999.10")
    assert tick.ask == Decimal("1999.30")
    assert tick.spread == Decimal("0.20")
    assert tick.volume is None


def test_binance_kline_becomes_a_closed_candle():
    provider = BinanceProvider(DEFAULT_CATALOG)
    raw = {
        "e": "kline",
        "k": {
            "t": 1700000000000,
            "T": 1700000299999,
            "s": "BTCUSDT",
            "i": "5m",
            "o": "1",
            "h": "2",
            "l": "0.5",
            "c": "1.5",
            "v": "10",
            "x": True,
        },
    }
    candle = provider.normalize_candle(raw)
    assert candle is not None
    assert candle.timeframe is Timeframe.M5
    assert candle.is_closed is True
    assert candle.volume == Decimal("10")
    assert candle.high == Decimal("2")


def test_binance_unknown_payload_is_rejected_not_guessed():
    provider = BinanceProvider(DEFAULT_CATALOG)
    with pytest.raises(ProviderUnavailable):
        provider.normalize_event({"e": "somethingNew", "s": "BTCUSDT"})


def test_binance_history_is_ordered_and_marked_closed():
    rows = [
        [1700000000000, "1", "2", "0.5", "1.5", "10", 1700000299999, "0", 0, "0", "0", "0"],
        [1700000300000, "1.5", "2.5", "1", "2", "11", 1700000599999, "0", 0, "0", "0", "0"],
    ]

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["interval"] == "5m"
        assert int(request.url.params["limit"]) <= 1000
        return httpx.Response(200, json=rows)

    provider = BinanceProvider(DEFAULT_CATALOG, client=client_for(handler))
    candles = run(provider.get_historical_candles("BTCUSDT", Timeframe.M5, limit=2))
    assert [c.open_time for c in candles] == sorted(c.open_time for c in candles)
    assert all(c.is_closed for c in candles)
    assert candles[0].close == Decimal("1.5")


def test_binance_history_rate_limit_is_surfaced():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"retry-after": "3"}, json={})

    provider = BinanceProvider(DEFAULT_CATALOG, client=client_for(handler))
    with pytest.raises(ProviderRateLimited) as exc:
        run(provider.get_historical_candles("BTCUSDT", Timeframe.M5))
    assert exc.value.retry_after_seconds == 3.0


def test_binance_available_symbols_require_trading_status():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "symbols": [
                    {"symbol": "BTCUSDT", "status": "TRADING"},
                    {"symbol": "ETHUSDT", "status": "BREAK"},
                ]
            },
        )

    provider = BinanceProvider(DEFAULT_CATALOG, client=client_for(handler))
    assert run(provider.get_available_symbols()) == ["BTCUSDT"]


def test_binance_declares_no_auth_and_a_single_venue():
    caps = BinanceProvider.capabilities
    assert caps.auth_required is False
    assert caps.credential_env == ()
    assert "single-venue" in caps.entitlement_note.lower()
    assert "24h" in caps.realtime_notes


# ── Alpaca ───────────────────────────────────────────────────────────────────


def test_alpaca_without_credentials_is_unavailable_not_fake():
    provider = AlpacaProvider(DEFAULT_CATALOG, key_id="", secret_key="")
    assert provider.credentials_present() is False
    with pytest.raises(ProviderAuthError):
        run(provider.get_historical_candles("AAPL", Timeframe.M5))
    assert run(provider.get_available_symbols()) == []


def test_alpaca_normalizes_trade_and_quote_as_partial():
    provider = AlpacaProvider(DEFAULT_CATALOG, key_id="k", secret_key="s")
    payload = [
        {"T": "t", "S": "AAPL", "i": 1, "x": "V", "p": 190.25, "s": 10, "t": "2024-05-06T13:30:00.123456789Z"},
        {"T": "q", "S": "AAPL", "bx": "V", "bp": 190.20, "bs": 1, "ap": 190.30, "as": 2, "t": "2024-05-06T13:30:00Z"},
        {"T": "success", "msg": "connected"},
    ]
    ticks = provider.normalize_event(payload)
    assert len(ticks) == 2
    assert ticks[0].last_price == Decimal("190.25")
    assert ticks[0].data_status is DataStatus.PARTIAL
    assert ticks[1].spread == Decimal("0.10")


def test_alpaca_bar_message_is_not_turned_into_a_tick():
    provider = AlpacaProvider(DEFAULT_CATALOG, key_id="k", secret_key="s")
    payload = [{"T": "b", "S": "AAPL", "o": 190, "h": 191, "l": 189, "c": 190.5, "v": 1000, "t": "2024-05-06T13:30:00Z"}]
    assert provider.normalize_event(payload) == []
    candle = provider.normalize_candle(payload)
    assert candle is not None and candle.is_closed is True


def test_alpaca_history_paginates_and_labels_iex():
    pages = [
        {"bars": {"AAPL": [{"t": "2024-05-06T13:30:00Z", "o": 190, "h": 191, "l": 189, "c": 190.5, "v": 1000}]}, "next_page_token": "p2"},
        {"bars": {"AAPL": [{"t": "2024-05-06T13:35:00Z", "o": 190.5, "h": 191, "l": 190, "c": 190.8, "v": 800}]}, "next_page_token": None},
    ]

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["feed"] == "iex"
        token = request.url.params.get("page_token")
        index = 1 if token == "p2" else 0
        return httpx.Response(200, json=pages[index])

    provider = AlpacaProvider(DEFAULT_CATALOG, client=client_for(handler), key_id="k", secret_key="s")
    candles = run(provider.get_historical_candles("AAPL", Timeframe.M5, limit=10))
    assert len(candles) == 2
    assert all(c.data_status is DataStatus.PARTIAL for c in candles)
    assert candles[0].source_metadata["venue"] == "IEX"


def test_alpaca_capability_makes_iex_coverage_explicit():
    caps = AlpacaProvider.capabilities
    assert caps.entitlement_default is DataStatus.PARTIAL
    assert "consolidated" in caps.entitlement_note.lower()
    assert "IEX" in caps.realtime_notes


# ── Twelve Data ──────────────────────────────────────────────────────────────


def test_twelvedata_without_key_is_unavailable():
    provider = TwelveDataProvider(DEFAULT_CATALOG, api_key="")
    assert provider.credentials_present() is False
    with pytest.raises(ProviderAuthError):
        run(provider.get_historical_candles("TWELVE_DEMO", Timeframe.M5))


def test_twelvedata_history_is_partial_and_keeps_missing_volume():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["apikey"] == "key"
        return httpx.Response(
            200,
            json={
                "meta": {"symbol": "AAPL", "exchange": "NASDAQ"},
                "status": "ok",
                "values": [
                    {"datetime": "2024-05-06 13:35:00", "open": "190.5", "high": "191", "low": "190", "close": "190.8"},
                    {"datetime": "2024-05-06 13:30:00", "open": "190", "high": "191", "low": "189", "close": "190.5", "volume": "1000"},
                ],
            },
        )

    provider = TwelveDataProvider(DEFAULT_CATALOG, client=client_for(handler), api_key="key")
    candles = run(provider.get_historical_candles("TWELVE_DEMO", Timeframe.M5, limit=2))
    assert [c.open_time.minute for c in candles] == [30, 35]
    assert candles[0].volume == Decimal("1000")
    assert candles[1].volume is None
    assert candles[1].volume_type is VolumeType.NONE
    assert all(c.data_status is DataStatus.PARTIAL for c in candles)


def test_twelvedata_plan_error_surfaces_as_unavailable():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "error", "code": 401, "message": "symbol not available on Basic plan"})

    provider = TwelveDataProvider(DEFAULT_CATALOG, client=client_for(handler), api_key="key")
    with pytest.raises(ProviderUnavailable):
        run(provider.get_historical_candles("TWELVE_DEMO", Timeframe.M5))


def test_twelvedata_credit_budget_blocks_runaway_calls():
    clock = {"t": 0.0}

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"price": "190.5"})

    provider = TwelveDataProvider(
        DEFAULT_CATALOG, client=client_for(handler), api_key="key", clock=lambda: clock["t"]
    )
    for _ in range(8):
        provider._spend_credit()
    with pytest.raises(ProviderRateLimited):
        provider._spend_credit()


def test_twelvedata_websocket_is_off_unless_enabled():
    provider = TwelveDataProvider(DEFAULT_CATALOG, api_key="key", ws_enabled=False)
    provider.subscribe(["TWELVE_DEMO"])

    async def use():
        async for _ in provider.stream():
            pass

    with pytest.raises(ProviderUnavailable):
        run(use())


# ── BiQuote ──────────────────────────────────────────────────────────────────


def test_biquote_without_key_is_unavailable():
    provider = BiQuoteProvider(DEFAULT_CATALOG, api_key="")
    assert provider.credentials_present() is False
    with pytest.raises(ProviderAuthError):
        run(provider.get_available_symbols())


def test_biquote_discovery_only_lists_what_the_account_actually_has():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"symbol": "XAUUSD"}, {"symbol": "GER40"}]})

    provider = BiQuoteProvider(DEFAULT_CATALOG, client=client_for(handler), api_key="key")
    available = run(provider.get_available_symbols())
    assert available == ["XAUUSD"]
    assert provider.is_verified("XAUUSD") is True


def test_biquote_unrecognised_symbol_payload_raises():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"weird": True})

    provider = BiQuoteProvider(DEFAULT_CATALOG, client=client_for(handler), api_key="key")
    with pytest.raises(ProviderUnavailable):
        run(provider.get_available_symbols())


def test_biquote_quote_normalization_keeps_broker_provenance():
    provider = BiQuoteProvider(DEFAULT_CATALOG, api_key="key")
    tick = provider.normalize_event(
        {"symbol": "XAUUSD", "bid": 2400.1, "ask": 2400.5, "timestamp": 1715000000000}
    )[0]
    assert tick.symbol == "XAUUSD"
    assert tick.spread == Decimal("0.4")
    assert tick.volume is None
    assert tick.exchange_or_broker == "BiQuote"


def test_biquote_payload_without_a_price_is_rejected():
    provider = BiQuoteProvider(DEFAULT_CATALOG, api_key="key")
    with pytest.raises(ProviderUnavailable):
        provider.normalize_event({"symbol": "XAUUSD", "note": "no price"})


def test_biquote_history_is_sorted_and_tolerant_of_ms_timestamps():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "data": [
                    {"time": 1715000300000, "open": 2, "high": 3, "low": 2, "close": 2.5},
                    {"time": 1715000000000, "open": 1, "high": 2, "low": 1, "close": 1.5},
                ]
            },
        )

    provider = BiQuoteProvider(DEFAULT_CATALOG, client=client_for(handler), api_key="key")
    candles = run(provider.get_historical_candles("XAUUSD", Timeframe.M5, limit=10))
    assert len(candles) == 2
    assert candles[0].open_time < candles[1].open_time


def test_verified_mappings_drop_the_unverified_flag():
    catalog = build_default_catalog()
    changed = register_verified_mappings(catalog, ["XAUUSD"])
    assert changed == ["XAUUSD"]
    assert catalog.mapping_for("XAUUSD", "biquote").unverified is False


# ── Yahoo ────────────────────────────────────────────────────────────────────


def _yahoo_body(stamps: list[int], rows: dict[str, list], meta: dict | None = None) -> dict:
    return {
        "chart": {
            "result": [
                {
                    "meta": meta or {"fullExchangeName": "COMEX", "instrumentType": "FUTURE"},
                    "timestamp": stamps,
                    "indicators": {"quote": [rows]},
                }
            ],
            "error": None,
        }
    }


def test_yahoo_needs_no_credentials_and_declares_no_stream():
    from app.smdi.providers.yahoo import YahooProvider

    provider = YahooProvider(DEFAULT_CATALOG)
    assert provider.credentials_present() is True
    assert provider.capabilities.stream_supported is False
    assert provider.capabilities.entitlement_default is DataStatus.DELAYED
    assert "not spot" in provider.capabilities.entitlement_note.lower()


def test_yahoo_bars_are_floored_to_bucket_starts_and_marked_delayed():
    from app.smdi.providers.yahoo import YahooProvider

    # two stamps inside the same 5m bucket, one with a null bar (must be dropped)
    base = 1796709300  # arbitrary epoch seconds
    rows = {
        "open": [1.0, 2.0, None],
        "high": [2.0, 3.0, None],
        "low": [0.5, 1.5, None],
        "close": [1.5, 2.5, None],
        "volume": [10, 11, 12],
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        assert "chart/GC=F" in str(request.url)
        assert "range" in request.url.params
        return httpx.Response(200, json=_yahoo_body([base, base + 120, base + 240], rows))

    provider = YahooProvider(DEFAULT_CATALOG, client=client_for(handler))
    candles = run(provider.get_historical_candles("XAUUSD", Timeframe.M5, limit=10))

    assert candles, "the fixture must yield at least one bar"
    assert all(c.timeframe is Timeframe.M5 for c in candles)
    assert all(c.open_time.second == 0 and c.open_time.minute % 5 == 0 for c in candles)
    assert all(c.data_status is DataStatus.DELAYED for c in candles)
    assert all(c.source_metadata["source_symbol"] == "GC=F" for c in candles)
    assert len({c.open_time for c in candles}) == len(candles)
    # Regression: history bars were emitted with the schema default is_closed=False,
    # so the engine bridge refused the whole series ("no closed bars to analyse").
    assert all(c.is_closed for c in candles)


def test_yahoo_keeps_missing_volume_missing():
    from app.smdi.providers.yahoo import YahooProvider

    rows = {"open": [1.0], "high": [2.0], "low": [0.5], "close": [1.5], "volume": [None]}

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_yahoo_body([1796709300], rows))

    provider = YahooProvider(DEFAULT_CATALOG, client=client_for(handler))
    candle = run(provider.get_historical_candles("XAUUSD", Timeframe.M5, limit=1))[0]
    assert candle.volume is None
    assert candle.volume_type is VolumeType.NONE


def test_yahoo_buckets_four_hour_bars_from_hourly_source():
    from app.smdi.providers.yahoo import YahooProvider

    # A UTC midnight keeps 4h buckets aligned. Use the previous day so the
    # 00:00-04:00 bucket is closed whatever time the suite runs (just after UTC
    # midnight it is still forming, and the provider correctly returns none).
    midnight = datetime.now(tz=UTC).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
    base = int(midnight.timestamp())
    stamps = [base + h * 3600 for h in (0, 1, 2, 3)]
    rows = {
        "open": [10.0, 11.0, 12.0, 13.0],
        "high": [11.0, 12.0, 13.5, 14.0],
        "low": [9.0, 10.5, 11.5, 12.5],
        "close": [10.5, 11.5, 13.0, 13.5],
        "volume": [1, 2, 3, 4],
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["interval"] == "60m"
        return httpx.Response(200, json=_yahoo_body(stamps, rows))

    provider = YahooProvider(DEFAULT_CATALOG, client=client_for(handler))
    candles = run(provider.get_historical_candles("XAUUSD", Timeframe.H4, limit=10))
    assert len(candles) == 1
    bar = candles[0]
    assert bar.open_time.hour == 0
    assert bar.open == Decimal("10.0")
    assert bar.high == Decimal("14.0")
    assert bar.low == Decimal("9.0")
    assert bar.close == Decimal("13.5")
    assert bar.volume == Decimal("10")


def test_yahoo_throttling_is_reported_not_retried_forever():
    from app.smdi.providers.yahoo import YahooProvider

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={})

    provider = YahooProvider(DEFAULT_CATALOG, client=client_for(handler))
    with pytest.raises(ProviderRateLimited):
        run(provider.get_historical_candles("XAUUSD", Timeframe.M5))


def test_yahoo_empty_result_names_the_instrument():
    from app.smdi.providers.yahoo import YahooProvider

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"chart": {"result": None, "error": {"description": "No data found"}}})

    provider = YahooProvider(DEFAULT_CATALOG, client=client_for(handler))
    with pytest.raises(ProviderUnavailable) as exc:
        run(provider.get_historical_candles("NAS100", Timeframe.M5))
    assert "NDX" in str(exc.value)


def test_yahoo_refuses_to_fake_a_stream():
    from app.smdi.providers.yahoo import YahooProvider

    provider = YahooProvider(DEFAULT_CATALOG)
    with pytest.raises(ProviderUnavailable):
        provider.normalize_event({"anything": True})


def test_yahoo_cools_down_after_a_throttle_instead_of_hammering():
    from app.smdi.providers.yahoo import YahooProvider

    calls = {"n": 0}
    clock = {"t": 100.0}

    async def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(429, headers={"retry-after": "12"}, json={})

    provider = YahooProvider(DEFAULT_CATALOG, client=client_for(handler), clock=lambda: clock["t"])
    with pytest.raises(ProviderRateLimited):
        run(provider.get_historical_candles("XAUUSD", Timeframe.M5))
    assert calls["n"] == 1

    # inside the cooldown: no second HTTP request leaves the process
    clock["t"] = 105.0
    with pytest.raises(ProviderRateLimited) as exc:
        run(provider.get_historical_candles("XAUUSD", Timeframe.M5))
    assert calls["n"] == 1
    assert exc.value.retry_after_seconds == pytest.approx(7.0, abs=0.5)
    assert provider.get_provider_status().status is DataStatus.STALE

    # after the cooldown it tries again
    clock["t"] = 130.0
    with pytest.raises(ProviderRateLimited):
        run(provider.get_historical_candles("XAUUSD", Timeframe.M5))
    assert calls["n"] == 2
