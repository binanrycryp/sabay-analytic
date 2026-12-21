"""Feed refresh engine: UTC buckets, forming bars, TTL bypass, dedupe, backoff.

No network: every provider call is stubbed. These tests pin the behaviours the
latency audit found broken — cadence clamped by the read TTL, index-based
aggregation, and inconsistent forming-bar handling between providers.
"""

from __future__ import annotations

import threading
import time

import pytest

from app.services import feed

MINUTE = 60_000


def _bar(ts_ms: int, o: float, h: float, low: float, c: float, v: float = 1.0) -> dict:
    return {"t": ts_ms, "o": o, "h": h, "l": low, "c": c, "v": v}


@pytest.fixture(autouse=True)
def _clean_state(monkeypatch):
    # Stop any warmer a previous (API) test started, and wait for it to leave the
    # module state alone: otherwise it races these tests and repopulates caches.
    feed.stop_warmer()
    if feed._warmer is not None and feed._warmer.is_alive():
        feed._warmer.join(timeout=3)
    feed._warmer = None
    feed.close_client()
    feed._quotes.clear()
    feed._candles.clear()
    feed._penalty.clear()
    feed._inflight.clear()
    # `_flight()` is non-blocking: if a per-key lock is momentarily held (a refresh
    # thread from an earlier module still winding down), ``refresh_quote`` returns
    # the cache and never calls the provider. Replacing the lock table makes these
    # tests independent of whatever a previous test left running.
    with feed._lock:
        feed._key_locks.clear()
    # A stale background refresh thread from an earlier module (the engines suite
    # takes long enough to leave one running) would otherwise re-fetch mid-test and
    # change the call counts these tests assert on. The background path is not what
    # is under test here, so it is disabled for the duration of each test.
    monkeypatch.setattr(feed, "refresh_in_background", lambda kind, key: None)
    yield
    feed.stop_warmer()
    feed.close_client()


# ------------------------------------------------------------------ buckets
def test_bucket_alignment_4h_is_utc():
    # every 4h bucket starts at 00/04/08… UTC, whatever the sample is
    base = feed.bucket_start_ms(1_796_712_000_000, "4h")
    for offset_ms, expected in [
        (0, base),
        (3 * 3_600_000 + 59 * MINUTE, base),
        (4 * 3_600_000, base + 14_400_000),
        (11 * 3_600_000, base + 2 * 14_400_000),
    ]:
        assert feed.bucket_start_ms(base + offset_ms, "4h") == expected


def test_bucket_alignment_week_starts_monday_and_month_starts_first():
    # 2026-12-08 is a Tuesday; the week bucket must start Monday 00:00 UTC.
    ts = 1_796_712_000_000
    week = feed.bucket_start_ms(ts, "1w")
    assert (week // 1000) % 86_400 == 0
    assert time.strftime("%A", time.gmtime(week / 1000)) == "Monday"
    month = feed.bucket_start_ms(ts, "1mo")
    moment = time.gmtime(month / 1000)
    assert (moment.tm_mday, moment.tm_hour, moment.tm_min) == (1, 0, 0)


def test_bucket_end_matches_next_bucket_start():
    ts = 1_796_712_000_000
    for timeframe in ("1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w", "1mo"):
        start = feed.bucket_start_ms(ts, timeframe)
        end = feed.bucket_end_ms(ts, timeframe)
        assert end > start
        assert feed.bucket_start_ms(end, timeframe) == end


# --------------------------------------------------------------- aggregation
def test_aggregate_4h_groups_by_time_not_array_position():
    base = feed.bucket_start_ms(1_796_712_000_000, "4h")
    rows = [_bar(base + i * 3_600_000, 10 + i, 12 + i, 9 + i, 11 + i) for i in range(8)]
    aggregated = feed._aggregate(rows, "4h")

    assert [b["t"] for b in aggregated] == [base, base + 4 * 3_600_000]
    first, second = aggregated
    assert first["o"] == 10 and first["c"] == 14 and first["h"] == 15 and first["l"] == 9
    assert second["o"] == 14 and second["c"] == 18


def test_aggregate_keeps_gaps_and_never_fabricates():
    base = feed.bucket_start_ms(1_796_712_000_000, "4h")
    rows = [_bar(base, 1, 2, 0.5, 1.5), _bar(base + 12 * 3_600_000, 3, 4, 2.5, 3.5)]
    aggregated = feed._aggregate(rows, "4h")
    # two bars three buckets apart: the middle buckets are simply absent
    assert [b["t"] for b in aggregated] == [base, base + 12 * 3_600_000]


def test_aggregate_monthly_uses_calendar_boundaries():
    rows = [
        _bar(1_796_712_000_000, 1, 2, 0.5, 1.5),
        _bar(1_796_712_000_000 + 20 * 86_400_000, 2, 3, 1.5, 2.5),  # same month
        _bar(1_799_000_000_000, 5, 6, 4.5, 5.5),  # next month
    ]
    aggregated = feed._aggregate(rows, "1mo")
    assert len(aggregated) == 2
    assert aggregated[0]["h"] == 3
    assert aggregated[0]["c"] == 2.5


# ------------------------------------------------------- forming / closed split
def test_normalise_drops_forming_from_closed_set():
    now = 1_796_712_000_000 + 10 * MINUTE  # 08:10 UTC
    rows = [
        _bar(feed.bucket_start_ms(now, "15m") - 30 * MINUTE, 1, 2, 0.5, 1.5),
        _bar(feed.bucket_start_ms(now, "15m") - 15 * MINUTE, 2, 3, 1.5, 2.5),
        _bar(feed.bucket_start_ms(now, "15m"), 3, 4, 2.5, 3.5),  # forming
    ]
    closed, forming = feed._normalise("BTCUSDT", "15m", "binance", rows, now)

    assert [b["is_closed"] for b in closed] == [True, True]
    assert forming is not None and forming["is_closed"] is False
    assert forming["t"] == feed.bucket_start_ms(now, "15m")
    assert all(b["t"] < forming["t"] for b in closed)


def test_normalise_drops_future_bars():
    now = 1_796_712_000_000
    rows = [_bar(now + 3 * 86_400_000, 1, 2, 0.5, 1.5)]
    closed, forming = feed._normalise("BTCUSDT", "1d", "binance", rows, now)
    assert closed == [] and forming is None


def test_normalise_identical_for_both_providers():
    now = 1_796_712_000_000 + 5 * MINUTE
    start = feed.bucket_start_ms(now, "1h")
    rows = [_bar(start - 3_600_000, 1, 2, 0.5, 1.5), _bar(start, 2, 3, 1.5, 2.5)]

    closed_b, forming_b = feed._normalise("BTCUSDT", "1h", "binance", rows, now)
    closed_y, forming_y = feed._normalise("XAUUSD", "1h", "yahoo", rows, now)

    assert [b["is_closed"] for b in closed_b] == [b["is_closed"] for b in closed_y]
    assert bool(forming_b) == bool(forming_y) is True
    assert closed_b[0]["provider"] == "binance" and closed_y[0]["provider"] == "yahoo"


def test_late_and_duplicate_provider_rows_merge_into_one_bar():
    now = 1_796_712_000_000 + 20 * MINUTE
    start = feed.bucket_start_ms(now, "15m") - 15 * MINUTE
    rows = [
        _bar(start, 10, 11, 9, 10.5),
        _bar(start, 10, 12, 9, 11.5),  # provider revision inside the same bucket
        _bar(start + 60_000, 11.5, 13, 11, 12.5),  # late row, same bucket
    ]
    closed, _ = feed._normalise("BTCUSDT", "15m", "binance", rows, now)
    assert len(closed) == 1
    bar = closed[0]
    assert bar["t"] == start
    assert bar["o"] == 10 and bar["h"] == 13 and bar["l"] == 9 and bar["c"] == 12.5


# ----------------------------------------------------------------- refresh
def test_refresh_bypasses_read_ttl_and_read_does_not(monkeypatch):
    calls = []

    def fake_quote(ticker: str) -> dict:
        calls.append(ticker)
        return {"price": 100 + len(calls), "change_pct": 0.1, "prev_close": 99, "provider_ts": int(time.time() * 1000)}

    monkeypatch.setattr(feed, "_binance_quote_row", fake_quote)

    first = feed.refresh_quote("BTCUSDT")
    second = feed.refresh_quote("BTCUSDT")
    assert len(calls) == 2, "the warm path must not be clamped by the read TTL"
    assert first["price"] != second["price"]

    # two immediate reads are served from cache
    before = len(calls)
    assert feed.quote("BTCUSDT")["price"] == second["price"]
    assert feed.quote("BTCUSDT")["price"] == second["price"]
    assert len(calls) == before


def test_concurrent_refresh_collapses_to_one_provider_call(monkeypatch):
    calls = []
    started = threading.Event()

    def slow_quote(ticker: str) -> dict:
        calls.append(ticker)
        started.set()
        time.sleep(0.25)
        return {"price": 42.0, "change_pct": 0.0, "prev_close": 42.0, "provider_ts": int(time.time() * 1000)}

    monkeypatch.setattr(feed, "_binance_quote_row", slow_quote)

    results = []
    first = threading.Thread(target=lambda: results.append(feed.refresh_quote("BTCUSDT")))
    first.start()
    started.wait(1)
    # while the first call is inside the provider, a second one must not repeat it
    results.append(feed.refresh_quote("BTCUSDT"))
    first.join()

    assert len(calls) == 1
    assert any(item is None or item["price"] == 42.0 for item in results)


def test_failure_opens_breaker_then_recovers(monkeypatch):
    attempts = {"n": 0}

    def boom(ticker: str) -> dict:
        attempts["n"] += 1
        raise RuntimeError("provider down")

    monkeypatch.setattr(feed, "_binance_quote_row", boom)
    for _ in range(feed.CIRCUIT_AFTER + 1):
        feed.refresh_quote("BTCUSDT")

    # breaker: the next attempt is scheduled in the future and the call is skipped
    assert feed._next_attempt_at("quote:BTCUSDT") > time.time()
    before = attempts["n"]
    feed.refresh_quote("BTCUSDT")
    assert attempts["n"] == before

    # provider recovers → penalty cleared, real values flow again
    feed._penalty.clear()
    monkeypatch.setattr(
        feed,
        "_binance_quote_row",
        lambda ticker: {"price": 7.0, "change_pct": 0.0, "prev_close": 7.0, "provider_ts": int(time.time() * 1000)},
    )
    assert feed.refresh_quote("BTCUSDT")["price"] == 7.0
    assert feed._penalty == {}


def test_one_symbol_failure_does_not_block_another(monkeypatch):
    def selective(ticker: str) -> dict:
        if ticker == "BTCUSDT":
            raise RuntimeError("binance down")
        return {"price": 1.08, "change_pct": 0.1, "prev_close": 1.07, "provider_ts": int(time.time() * 1000)}

    monkeypatch.setattr(feed, "_binance_quote_row", selective)
    monkeypatch.setattr(feed, "_yahoo_quote_row", selective)
    # EURUSD streams from Biquote; when the adapter has nothing it must fall
    # back to the labelled Yahoo source instead of failing with Binance.
    monkeypatch.setattr(feed.biquote, "quote", lambda symbol=None: None)

    assert feed.refresh_quote("BTCUSDT") is None
    assert feed.refresh_quote("EURUSD")["price"] == 1.08


def test_http_client_is_shared():
    assert feed._client() is feed._client()
    feed.close_client()
    assert feed._client().is_closed is False


def test_chart_bars_separates_forming_from_closed(monkeypatch):
    now = int(time.time() * 1000)
    start = feed.bucket_start_ms(now, "15m")
    closed_rows = [_bar(start - (25 - i) * 15 * MINUTE, 1, 2, 0.5, 1.5) for i in range(25)]
    rows = [*closed_rows, _bar(start, 2, 3, 1.5, 2.5)]  # last one is still forming
    monkeypatch.setattr(feed, "_binance_rows", lambda ticker, interval: rows)

    chart = feed.chart_bars("BTCUSDT", "15m", 100)
    assert chart is not None
    assert len(chart["candles"]) == 25
    assert chart["candles"][-1]["t"] == start - 15 * MINUTE
    assert chart["candles"][-1]["is_closed"] is True
    assert chart["forming"]["t"] == start and chart["forming"]["is_closed"] is False
    assert feed.candles("BTCUSDT", "15m", 100) == chart["candles"]


def test_data_status_uses_provider_expectations():
    now = int(time.time() * 1000)
    # gold when it is served by the delayed futures venue
    xau = feed.FeedSymbol("XAUUSD", "yahoo", "GC=F", "futures", source_max_age_ms=60_000, stale_after_ms=2_400_000)
    btc = feed.FEED["BTCUSDT"]

    fresh = {"provider_ts": now - 30_000, "provider": "binance"}
    assert feed._data_status(btc, {"provider_ts": now - 2_000}, now) == "LIVE"
    assert feed._data_status(btc, fresh, now) == "DELAYED"
    assert feed._data_status(btc, {"provider_ts": now - 900_000}, now) == "STALE"
    # Gold is judged by the provider that actually answered. A live Biquote mid is
    # fresh; the Yahoo/COMEX fallback is a futures print that is normally ~10
    # minutes old, so it is DELAYED (never silently LIVE) and only STALE when the
    # futures clock itself is stale.
    assert feed._data_status(xau, {"provider_ts": now - 2_000, "provider": "biquote"}, now) == "LIVE"
    assert feed._data_status(xau, {"provider_ts": now - 10 * MINUTE, "provider": "yahoo"}, now) == "DELAYED"
    assert feed._data_status(xau, {"provider_ts": now - 60 * MINUTE, "provider": "yahoo"}, now) == "STALE"
    assert feed._data_status(xau, None, now) == "OFFLINE"
