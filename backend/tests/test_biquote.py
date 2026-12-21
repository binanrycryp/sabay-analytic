"""Biquote XAUUSD adapter tests — validation, ordering, freshness, fallback.

Nothing here touches the network: the provider payloads are the ones documented at
https://biquote.io/docs/ (quote object, OHLC bars array, SignalR tick and candle
messages), so the tests pin the contract the desk depends on.
"""

from __future__ import annotations

import time
from typing import Any

import pytest

from app.services import biquote, feed

NOW = int(time.time() * 1000)


def _tick(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "symbol": "XAUUSD",
        "bid": 2400.10,
        "ask": 2400.30,
        "last": 0.0,
        "volume": 0,
        "spread": 0.2,
        "mid": 2400.20,
        "timestamp": "2026-12-08T12:00:00Z",
        "source": "ScoreCM.com",
        "exchange": "OTC",
        "marketState": "open",
        "dayDiffPercent": -0.5,
        "high": 2410.0,
        "low": 2390.0,
        "stale": False,
        "description": "Gold vs US Dollar",
    }
    payload.update(overrides)
    return payload


@pytest.fixture(autouse=True)
def _clean_state() -> None:
    """Each test starts from an empty adapter (every configured instrument)."""
    with biquote._S.lock:
        for state in biquote._SYMBOLS.values():
            state.tick = None
            state.ticks.clear()
            state.bars.clear()
            state.ticks_total = 0
            state.ticks_rejected = 0
            state.ticks_duplicate = 0
            state.ticks_out_of_order = 0
            state.candles_total = 0
            state.candles_rejected = 0
            state.last_candle_at = None
            state.last_candle_interval = None
            state.rest_market_state = ""
            state.rest_market_at = 0
        biquote._S.connection = "DISCONNECTED"
        biquote._S.subscribed = False
        biquote._S.last_error = None
    yield


# ------------------------------------------------------------- validation
class TestTickValidation:
    def test_documented_tick_normalises(self) -> None:
        tick = biquote._normalise_tick(_tick())
        assert tick is not None
        assert tick["mid"] == pytest.approx(2400.20)
        assert tick["spread"] == pytest.approx(0.2)
        assert tick["source"] == "ScoreCM.com"
        assert tick["ts"] == 1796731200000

    def test_last_is_never_used_as_price(self) -> None:
        # Biquote always reports last=0 for FX/CFD; the desk price must be mid.
        tick = biquote._normalise_tick(_tick(last=0.0, mid=2400.20))
        assert tick is not None
        assert tick["mid"] == pytest.approx(2400.20)

    def test_mid_falls_back_to_book_when_missing(self) -> None:
        tick = biquote._normalise_tick(_tick(mid=None, bid=2400.0, ask=2400.4))
        assert tick is not None
        assert tick["mid"] == pytest.approx(2400.2)

    def test_mid_outside_book_is_recomputed(self) -> None:
        tick = biquote._normalise_tick(_tick(mid=9999.0, bid=2400.0, ask=2400.4))
        assert tick is not None
        assert tick["mid"] == pytest.approx(2400.2)

    @pytest.mark.parametrize(
        "overrides",
        [
            {"symbol": "AUDUSD"},  # instrument the adapter is not configured for
            {"bid": 0},  # no bid
            {"ask": 0},
            {"bid": None},
            {"ask": 2399.0},  # crossed book
            {"timestamp": None, "lastQuoteAt": None},  # no event time
            {"timestamp": "not-a-time"},
        ],
    )
    def test_rejects_unusable_payloads(self, overrides: dict[str, Any]) -> None:
        assert biquote._normalise_tick(_tick(**overrides)) is None

    def test_rejects_non_dict(self) -> None:
        assert biquote._normalise_tick([1, 2, 3]) is None
        assert biquote._normalise_tick("XAUUSD") is None


class TestOhlcValidation:
    def test_valid_bar(self) -> None:
        bar = biquote._normalise_bar(
            {"openTime": "2026-12-08T12:00:00Z", "open": 1, "high": 3, "low": 1, "close": 2, "tickVolume": 5, "isOpen": False},
            "1m",
        )
        assert bar is not None
        assert bar["is_closed"] is True
        assert bar["v"] == pytest.approx(5)

    def test_open_bar_is_marked_forming(self) -> None:
        bar = biquote._normalise_bar(
            {"openTime": "2026-12-08T12:00:00Z", "open": 1, "high": 3, "low": 1, "close": 2, "isOpen": True},
            "1m",
        )
        assert bar is not None
        assert bar["is_closed"] is False

    @pytest.mark.parametrize(
        "payload",
        [
            {"openTime": "2026-12-08T12:00:00Z", "open": 2, "high": 1, "low": 1, "close": 2},  # high < open
            {"openTime": "2026-12-08T12:00:00Z", "open": 1, "high": 3, "low": 4, "close": 2},  # low > close
            {"openTime": "2026-12-08T12:00:00Z", "open": 0, "high": 3, "low": 0, "close": 2},  # zero price
            {"openTime": "2026-12-08T12:00:30Z", "open": 1, "high": 3, "low": 1, "close": 2},  # not bucket aligned
            {"openTime": None, "open": 1, "high": 3, "low": 1, "close": 2},
        ],
    )
    def test_rejects_malformed_bars(self, payload: dict[str, Any]) -> None:
        assert biquote._normalise_bar(payload, "1m") is None

    def test_rejects_future_bar(self) -> None:
        future = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 7200))
        assert biquote._normalise_bar({"openTime": future, "open": 1, "high": 3, "low": 1, "close": 2}, "1m") is None

    def test_dedupe_keeps_newest_and_sorts(self) -> None:
        bars = [
            {"t": 300, "c": 3},
            {"t": 100, "c": 1},
            {"t": 300, "c": 9},
        ]
        unique, duplicates = biquote._dedupe_sorted([dict(bar) for bar in bars])
        assert [bar["t"] for bar in unique] == [100, 300]
        assert unique[-1]["c"] == 9
        assert duplicates == 1

    def test_gap_counting_reports_but_never_fills(self) -> None:
        step = biquote.TIMEFRAMES["1m"] * 1000
        bars = [{"t": 0}, {"t": step}, {"t": step * 4}]
        assert biquote._count_gaps(bars, "1m") == 1


# ------------------------------------------------------------- tick ingest
class TestTickIngest:
    def test_out_of_order_tick_is_dropped(self) -> None:
        older = biquote._normalise_tick(_tick(timestamp="2026-12-08T12:00:05Z"))
        newer = biquote._normalise_tick(_tick(timestamp="2026-12-08T12:00:01Z", bid=2400.5, ask=2400.7))
        assert older is not None and newer is not None
        assert biquote._ingest_tick(older) is True
        assert biquote._ingest_tick(newer) is False
        assert biquote._S.ticks_out_of_order == 1
        assert biquote._S.tick is not None and biquote._S.tick["ts"] == older["ts"]

    def test_duplicate_tick_is_dropped(self) -> None:
        tick = biquote._normalise_tick(_tick())
        assert tick is not None
        assert biquote._ingest_tick(tick) is True
        assert biquote._ingest_tick(dict(tick)) is False
        assert biquote._S.ticks_duplicate == 1
        assert biquote._S.ticks_total == 1

    def test_same_second_different_price_is_accepted(self) -> None:
        first = biquote._normalise_tick(_tick(bid=2400.1, ask=2400.3, mid=2400.2))
        second = biquote._normalise_tick(_tick(bid=2400.2, ask=2400.4, mid=2400.3))
        assert first is not None and second is not None
        assert biquote._ingest_tick(first) is True
        assert biquote._ingest_tick(second) is True
        assert biquote._S.ticks_total == 2

    def test_tick_buffer_is_bounded(self) -> None:
        for index in range(biquote.TICK_BUFFER + 50):
            tick = biquote._normalise_tick(
                _tick(timestamp=f"2026-12-08T12:00:{index % 60:02d}Z", bid=2400.0 + index, ask=2400.2 + index)
            )
            if tick is not None:
                biquote._ingest_tick(tick)
        assert len(biquote._S.ticks) <= biquote.TICK_BUFFER


# ---------------------------------------------------------- bar aggregation
class TestBarAggregation:
    def _tick_at(self, iso: str, mid: float) -> dict[str, Any]:
        tick = biquote._normalise_tick(_tick(timestamp=iso, bid=mid - 0.1, ask=mid + 0.1, mid=mid))
        assert tick is not None
        return tick

    def test_forming_bar_tracks_high_low_close(self) -> None:
        biquote._ingest_tick(self._tick_at("2026-12-08T12:00:05Z", 2400.0))
        biquote._ingest_tick(self._tick_at("2026-12-08T12:00:20Z", 2402.0))
        biquote._ingest_tick(self._tick_at("2026-12-08T12:00:40Z", 2398.5))
        store = biquote._S.bars["1m"]
        assert store.forming is not None
        assert store.forming["o"] == pytest.approx(2400.0)
        assert store.forming["h"] == pytest.approx(2402.0)
        assert store.forming["l"] == pytest.approx(2398.5)
        assert store.forming["c"] == pytest.approx(2398.5)

    def test_new_bucket_closes_the_previous_bar(self) -> None:
        biquote._ingest_tick(self._tick_at("2026-12-08T12:00:05Z", 2400.0))
        biquote._ingest_tick(self._tick_at("2026-12-08T12:01:05Z", 2401.0))
        store = biquote._S.bars["1m"]
        assert [bar["t"] for bar in store.closed] == [1796731200000]
        assert store.closed[0]["is_closed"] is True
        assert store.forming is not None and store.forming["t"] == 1796731260000
        assert store.closed_from_tick == 1

    def test_no_duplicate_closed_bar_on_replay(self) -> None:
        biquote._ingest_tick(self._tick_at("2026-12-08T12:00:05Z", 2400.0))
        biquote._ingest_tick(self._tick_at("2026-12-08T12:01:05Z", 2401.0))
        # same bucket again, then the next one: the closed bar is not repeated
        biquote._ingest_tick(self._tick_at("2026-12-08T12:01:30Z", 2401.5))
        biquote._ingest_tick(self._tick_at("2026-12-08T12:02:05Z", 2402.0))
        starts = [bar["t"] for bar in biquote._S.bars["1m"].closed]
        assert len(starts) == len(set(starts)) == 2

    def test_candle_event_confirms_and_dedupes(self) -> None:
        biquote._ingest_tick(self._tick_at("2026-12-08T12:00:05Z", 2400.0))
        assert biquote._ingest_candle(
            {
                "symbol": "XAUUSD",
                "interval": "1m",
                "openTime": "2026-12-08T12:00:00Z",
                "open": 2400.0,
                "high": 2401.0,
                "low": 2399.0,
                "close": 2400.5,
                "tickVolume": 12,
            }
        )
        assert biquote._ingest_candle(
            {
                "symbol": "XAUUSD",
                "interval": "1m",
                "openTime": "2026-12-08T12:00:00Z",
                "open": 2400.0,
                "high": 2401.0,
                "low": 2399.0,
                "close": 2400.7,
                "tickVolume": 13,
            }
        )
        closed = biquote._S.bars["1m"].closed
        assert len(closed) == 1
        assert closed[0]["c"] == pytest.approx(2400.7)
        assert closed[0]["provenance"] == "candle"
        assert biquote._S.bars["1m"].forming is None  # the provider says it closed

    def test_candle_for_unknown_interval_is_rejected(self) -> None:
        assert not biquote._ingest_candle({"symbol": "XAUUSD", "interval": "3m", "openTime": "2026-12-08T12:00:00Z"})
        assert biquote._S.candles_rejected == 1

    def test_settle_forming_closes_when_window_ended(self) -> None:
        biquote._ingest_tick(self._tick_at("2026-12-08T12:00:05Z", 2400.0))
        store = biquote._S.bars["1m"]
        biquote._settle_forming(store, "1m", int(store.forming["t"]) + 60_000 + 1)
        assert store.forming is None
        assert len(store.closed) == 1


# --------------------------------------------------------------- freshness
class TestFreshness:
    def _tick_at_age(self, age_ms: int, **overrides: Any) -> dict[str, Any]:
        ts = NOW - age_ms
        iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts / 1000))
        tick = biquote._normalise_tick(_tick(timestamp=iso, **overrides))
        assert tick is not None
        return tick

    def test_live_when_fresh(self) -> None:
        status, market = biquote._freshness(NOW, self._tick_at_age(500))
        assert (status, market) == ("LIVE", "OPEN")

    def test_delayed_when_a_few_seconds_old(self) -> None:
        status, _ = biquote._freshness(NOW, self._tick_at_age(biquote.LIVE_MS + 1000))
        assert status == "DELAYED"

    def test_stale_after_threshold(self) -> None:
        status, _ = biquote._freshness(NOW, self._tick_at_age(biquote.DELAYED_MS + 1000))
        assert status == "STALE"

    def test_offline_when_older_than_stale_window(self) -> None:
        status, _ = biquote._freshness(NOW, self._tick_at_age(biquote.STALE_MS + 1000))
        assert status == "OFFLINE"

    def test_no_tick_is_offline_and_unknown(self) -> None:
        assert biquote._freshness(NOW, None) == ("OFFLINE", "UNKNOWN")

    def test_closed_market_is_never_live(self) -> None:
        status, market = biquote._freshness(NOW, self._tick_at_age(500, marketState="closed"))
        assert market == "CLOSED"
        assert status == "DELAYED"

    def test_connected_socket_with_old_tick_is_not_live(self) -> None:
        # The socket being up is irrelevant; the provider timestamp decides.
        with biquote._S.lock:
            biquote._S.connection = "CONNECTED"
        status, _ = biquote._freshness(NOW, self._tick_at_age(biquote.STALE_MS + 1000))
        assert status == "OFFLINE"


# ---------------------------------------------------------------- snapshot
class TestSnapshot:
    def test_snapshot_shape(self) -> None:
        tick = biquote._normalise_tick(_tick())
        assert tick is not None
        biquote._ingest_tick(tick)
        snap = biquote.snapshot()
        for key in (
            "provider",
            "symbol",
            "connection",
            "market_state",
            "data_status",
            "last_tick_at",
            "last_tick_age_ms",
            "last_candle_at",
            "bid",
            "ask",
            "mid",
            "spread",
            "feed_source",
        ):
            assert key in snap
        assert snap["provider"] == "biquote"
        assert snap["symbol"] == "XAUUSD"
        assert snap["mid"] == pytest.approx(2400.20)

    def test_quote_shaped_like_the_desk_feed(self) -> None:
        tick = biquote._normalise_tick(_tick())
        assert tick is not None
        biquote._ingest_tick(tick)
        quote = biquote.quote()
        assert quote is not None
        assert quote["price"] == pytest.approx(2400.20)
        assert quote["provider"] == "biquote"
        assert quote["ticker"] == "XAUUSD"
        assert quote["bid"] <= quote["price"] <= quote["ask"]
        assert quote["data_status"] in {"LIVE", "DELAYED", "STALE", "OFFLINE"}


# ------------------------------------------------------- feed integration
class TestFeedIntegration:
    def test_gold_and_fx_are_routed_to_biquote(self) -> None:
        assert feed.FEED["XAUUSD"].provider == "biquote"
        assert feed.FEED["EURUSD"].provider == "biquote"
        assert feed.FEED["GBPUSD"].provider == "biquote"
        assert feed.FEED["BTCUSDT"].provider == "binance"
        assert feed.FEED["NAS100"].provider == "yahoo"

    def test_fallback_is_labelled_not_merged(self) -> None:
        gold = feed._fallback_info(feed.FEED["XAUUSD"])
        assert gold is not None
        assert gold.provider == "yahoo"
        assert gold.ticker == "GC=F"
        assert "delay" in gold.note.lower()
        for symbol, yahoo_ticker in (("EURUSD", "EURUSD=X"), ("GBPUSD", "GBPUSD=X")):
            alt = feed._fallback_info(feed.FEED[symbol])
            assert alt is not None
            assert alt.provider == "yahoo"
            assert alt.ticker == yahoo_ticker

    def test_chart_bars_carry_provider_and_status(self, monkeypatch: pytest.MonkeyPatch) -> None:
        start = int(time.time() // 60 * 60) - 600
        candles = [
            {
                "t": start + index * 60_000,
                "o": 2400.0,
                "h": 2401.0,
                "l": 2399.0,
                "c": 2400.5,
                "v": 1.0,
                "symbol": "XAUUSD",
                "timeframe": "1m",
                "provider": "biquote",
                "provider_ts": start + index * 60_000,
                "received_at": NOW,
                "is_closed": True,
            }
            for index in range(30)
        ]
        forming = {**candles[-1], "t": start + 30 * 60_000, "is_closed": False}
        monkeypatch.setattr(
            biquote,
            "bars",
            lambda tf, count=300, symbol=None: {
                "candles": candles,
                "forming": forming,
                "provider": "biquote",
                "provider_symbol": "XAUUSD",
                "received_at": NOW,
                "provider_ts": NOW,
                "data_status": "LIVE",
                "market_state": "OPEN",
                "gaps": 0,
                "provenance": {},
            },
        )
        chart = feed.chart_bars("XAUUSD", "1m", 30)
        assert chart is not None
        assert chart["provider"] == "biquote"
        assert chart["data_status"] == "LIVE"
        assert chart["forming"] is not None
        assert feed.candles("XAUUSD", "1m", 30) is not None

    def test_feed_falls_back_with_label_when_adapter_is_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(biquote, "bars", lambda tf, count=300, symbol=None: None)
        monkeypatch.setattr(biquote, "quote", lambda symbol=None: None)
        # No yahoo network call: the desk must simply report nothing rather than
        # inventing bars for this symbol.
        monkeypatch.setattr(feed, "_cached_chart", lambda info, tf, count: None)
        monkeypatch.setattr(feed, "_cached_quote", lambda info: None)
        assert feed.chart_bars("XAUUSD", "15m", 100) is None
        assert feed.quote("XAUUSD") is None

    def test_week_and_month_aggregate_from_daily(self, monkeypatch: pytest.MonkeyPatch) -> None:
        day = 86_400_000
        base = (NOW // day) * day - 40 * day
        daily = [
            {
                "t": base + index * day,
                "o": 2400.0 + index,
                "h": 2402.0 + index,
                "l": 2398.0 + index,
                "c": 2401.0 + index,
                "v": 1.0,
                "symbol": "XAUUSD",
                "timeframe": "1d",
                "provider": "biquote",
                "provider_ts": base + index * day,
                "received_at": NOW,
                "is_closed": True,
            }
            for index in range(30)
        ]
        monkeypatch.setattr(
            biquote,
            "bars",
            lambda tf, count=300, symbol=None: {
                "candles": daily,
                "forming": None,
                "provider": "biquote",
                "provider_symbol": "XAUUSD",
                "received_at": NOW,
                "provider_ts": NOW,
                "data_status": "LIVE",
                "market_state": "OPEN",
                "gaps": 0,
                "provenance": {},
            },
        )
        weekly = feed.chart_bars("XAUUSD", "1w", 100)
        assert weekly is not None
        assert weekly["provider"] == "biquote"
        assert len(weekly["candles"]) >= 4
        for bar in weekly["candles"]:
            assert bar["h"] >= max(bar["o"], bar["c"])
            assert bar["l"] <= min(bar["o"], bar["c"])


# ------------------------------------------------------------ multi-symbol
class TestMultiSymbol:
    def _fx_tick(self, symbol: str, mid: float = 1.0667, ts: str = "2026-12-08T12:00:00Z") -> dict[str, Any]:
        tick = biquote._normalise_tick(
            _tick(
                symbol=symbol,
                bid=mid - 0.00005,
                ask=mid + 0.00005,
                mid=mid,
                spread=0.0001,
                source="ScoreCM.com",
                exchange="FOREX",
                timestamp=ts,
                marketState="open",
                dayDiffPercent=-0.55,
                description="Euro vs US Dollar",
            )
        )
        assert tick is not None
        return tick

    def test_forex_symbols_are_validated(self) -> None:
        assert biquote._normalise_tick(_tick(symbol="EURUSD")) is not None
        assert biquote._normalise_tick(_tick(symbol="GBPUSD")) is not None
        assert biquote._normalise_tick(_tick(symbol="USDJPY")) is None

    def test_states_are_isolated_per_symbol(self) -> None:
        gold = biquote._normalise_tick(_tick())
        eur = self._fx_tick("EURUSD", mid=1.0667)
        gbp = self._fx_tick("GBPUSD", mid=1.2771)
        assert gold is not None
        assert biquote._ingest_tick(gold) is True
        assert biquote._ingest_tick(eur) is True
        assert biquote._ingest_tick(gbp) is True

        quote_eur = biquote.quote("EURUSD")
        assert quote_eur is not None
        assert quote_eur["ticker"] == "EURUSD"
        assert quote_eur["price"] == pytest.approx(1.0667)
        assert quote_eur["bid"] == pytest.approx(1.06665)
        assert biquote.quote("XAUUSD")["price"] == pytest.approx(2400.20)
        assert biquote.quote("GBPUSD")["price"] == pytest.approx(1.2771)

        # Each instrument owns its own forming bar; gold never leaks into FX.
        assert biquote._state("EURUSD").bars["1m"].forming["symbol"] == "EURUSD"
        assert biquote._state("EURUSD").bars["1m"].forming["c"] == pytest.approx(1.0667)
        assert biquote._state("XAUUSD").bars["1m"].forming["symbol"] == "XAUUSD"
        assert biquote._state("XAUUSD").ticks_total == 1
        assert biquote._state("EURUSD").ticks_total == 1

    def test_duplicates_are_tracked_per_symbol(self) -> None:
        eur = self._fx_tick("EURUSD")
        assert biquote._ingest_tick(eur) is True
        assert biquote._ingest_tick(dict(eur)) is False
        assert biquote.quote("EURUSD") is not None
        # A duplicate EURUSD tick does not mark the XAUUSD tick as duplicate.
        assert biquote._normalise_tick(_tick(timestamp="2026-12-08T12:00:01Z")) is not None
        assert biquote._ingest_tick(biquote._normalise_tick(_tick(timestamp="2026-12-08T12:00:01Z"))) is True
        assert biquote._state("XAUUSD").ticks_duplicate == 0
        assert biquote._state("EURUSD").ticks_duplicate == 1

    def test_snapshot_reports_every_symbol(self) -> None:
        assert biquote._ingest_tick(self._fx_tick("EURUSD", mid=1.0667)) is True
        snap = biquote.snapshot("EURUSD")
        assert snap["symbol"] == "EURUSD"
        assert snap["mid"] == pytest.approx(1.0667)
        assert snap["symbols_configured"] == list(biquote.SYMBOLS)
        assert set(snap["symbols"]) >= {"XAUUSD", "EURUSD", "GBPUSD"}
        assert snap["symbols"]["EURUSD"]["mid"] == pytest.approx(1.0667)
        assert snap["symbols"]["XAUUSD"]["mid"] is None
        # Default snapshot still describes the primary instrument.
        assert biquote.snapshot()["symbol"] == biquote.SYMBOL

    def test_candle_event_routes_to_its_symbol(self) -> None:
        assert biquote._ingest_candle(
            {
                "symbol": "EURUSD",
                "interval": "1m",
                "openTime": "2026-12-08T12:00:00Z",
                "open": 1.0665,
                "high": 1.0670,
                "low": 1.0662,
                "close": 1.0668,
                "tickVolume": 12,
            }
        )
        assert biquote._state("EURUSD").bars["1m"].closed[0]["symbol"] == "EURUSD"
        assert "1m" not in biquote._state("XAUUSD").bars


# ------------------------------------------------------- worker lifecycle
class TestWorkerLifecycle:
    """Reconnect, backoff and re-subscription — the parts a 30-minute soak hides."""

    def test_reconnects_with_backoff_after_failures(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import asyncio

        attempts: list[float] = []
        sleeps: list[float] = []

        async def flaky_session(self) -> None:
            attempts.append(time.time())
            if len(attempts) < 3:
                raise ConnectionError("hub dropped")

        async def fake_sleep(delay: float) -> None:
            sleeps.append(delay)
            if len(sleeps) >= 3:
                biquote._STOP.set()

        monkeypatch.setattr(biquote._Worker, "_session", flaky_session)
        monkeypatch.setattr(biquote.asyncio, "sleep", fake_sleep)
        biquote._STOP.clear()
        worker = biquote._Worker()
        try:
            asyncio.run(worker._main())
        finally:
            biquote._STOP.clear()

        assert len(attempts) == 3
        assert sleeps[0] >= 1.0, "first retry must not hammer the hub"
        assert sleeps[1] >= sleeps[0], "backoff must grow, not shrink"
        assert biquote._S.last_error and "ConnectionError" in biquote._S.last_error

    def test_resubscribes_on_every_open(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Subscriptions do not survive a reconnect: every open must re-send them."""
        import asyncio

        sends: list[tuple[str, Any]] = []

        class FakeClient:
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                self.handlers: dict[str, Any] = {}
                self.opened: Any = None

            def on_open(self, handler: Any) -> None:
                self.opened = handler

            def on(self, name: str, handler: Any) -> None:
                self.handlers[name] = handler

            def on_close(self, handler: Any) -> None: ...
            def on_error(self, handler: Any) -> None: ...

            async def send(self, method: str, payload: Any) -> None:
                sends.append((method, payload))

            async def run(self) -> None:
                assert self.opened is not None
                await self.opened()
                biquote._STOP.set()

        import pysignalr.client as signalr_client

        monkeypatch.setattr(signalr_client, "SignalRClient", FakeClient)
        monkeypatch.setattr(biquote, "_bootstrap_history", lambda: None)
        biquote._STOP.clear()
        worker = biquote._Worker()
        try:
            asyncio.run(worker._session())
        finally:
            biquote._STOP.clear()

        methods = [name for name, _ in sends]
        assert methods.count("Subscribe") == 1
        assert methods.count("SubscribeCandles") == len(biquote.TIMEFRAMES)
        assert sends[0][1] == [list(biquote.SYMBOLS)]
        assert "XAUUSD" in biquote.SYMBOLS and "EURUSD" in biquote.SYMBOLS and "GBPUSD" in biquote.SYMBOLS
        assert biquote._S.subscribed is True

    def test_disconnect_resets_subscription_state(self) -> None:
        with biquote._S.lock:
            biquote._S.connection = "CONNECTED"
            biquote._S.subscribed = True
        biquote._set_connection("DISCONNECTED")
        assert biquote._S.connection == "DISCONNECTED"
        assert biquote._S.subscribed is False
        assert biquote._S.disconnected_at is not None
