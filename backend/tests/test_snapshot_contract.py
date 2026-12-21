"""Phase 1 contracts: one snapshot, one quality verdict, typed evidence.

These tests are about the properties a later phase will rely on: no forming
candle, no duplicate or out-of-order bars, no future data, a fingerprint that
changes when the series changes, and evidence that keeps its provenance.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.services import market
from app.services import snapshot as snap_mod

DAY = 86_400_000


def bars(count: int = 40, *, minutes: int = 15, start: datetime | None = None) -> list[dict]:
    moment = start or datetime(2026, 5, 4, tzinfo=UTC)  # a Monday
    rows = []
    price = 2400.0
    for index in range(count):
        nxt = price + 0.5
        rows.append(
            {
                "t": int((moment + timedelta(minutes=minutes * index)).timestamp() * 1000),
                "o": price,
                "h": max(price, nxt) + 0.2,
                "l": min(price, nxt) - 0.2,
                "c": nxt,
                "v": 0.0,
            }
        )
        price = nxt
    return rows


@pytest.fixture()
def feed(monkeypatch):
    series = bars()
    now = series[-1]["t"] + 15 * 60_000 + 30_000
    monkeypatch.setattr(market, "now_ms", lambda: now)
    monkeypatch.setattr(market, "candles", lambda *a, **k: series)
    monkeypatch.setattr(market, "chart", lambda *a, **k: None)
    monkeypatch.setattr(
        market,
        "symbol_info",
        lambda symbol: type(
            "Info",
            (),
            {"id": symbol, "digits": 2, "label": symbol, "session": "24/5", "base": 2400.0, "pip": 0.1},
        )(),
    )
    monkeypatch.setattr(
        market,
        "source",
        lambda symbol: {"provider": "test-feed", "data_status": "LIVE"},
    )
    return series


# ------------------------------------------------------------- bar alignment


def test_the_forming_candle_is_dropped():
    series = bars()
    now = series[-1]["t"] + 60_000  # one minute into the last bar's bucket
    aligned = snap_mod.closed_bars(series, "15m", now=now)
    assert len(aligned) == len(series) - 1
    assert aligned[-1]["t"] == series[-2]["t"]


def test_a_fully_closed_series_is_kept_whole():
    series = bars()
    now = series[-1]["t"] + 15 * 60_000
    assert len(snap_mod.closed_bars(series, "15m", now=now)) == len(series)


def test_duplicate_and_out_of_order_bars_are_repaired():
    series = bars(10)
    scrambled = [series[3], series[1], series[1], series[0], *series[4:]]
    aligned = snap_mod.closed_bars(scrambled, "15m", now=series[-1]["t"] + 15 * 60_000)
    stamps = [bar["t"] for bar in aligned]
    assert stamps == sorted(stamps)
    assert len(stamps) == len(set(stamps))
    assert len(aligned) == 9  # nine distinct buckets survive


# ----------------------------------------------------------------- snapshot


def test_the_snapshot_cites_the_last_closed_bar_and_never_the_future(feed):
    snap = snap_mod.snapshot("XAUUSD", "15m", 40)
    assert snap.as_of == feed[-1]["t"]
    assert all(bar["t"] <= snap.as_of for bar in snap.bars)
    assert snap.closed_only is True
    assert snap.provider == "test-feed"
    assert snap.data_status == "LIVE"


def test_the_fingerprint_changes_when_the_series_changes(feed):
    first = snap_mod.snapshot("XAUUSD", "15m", 40)
    assert first.fingerprint
    assert len(first.fingerprint) == 16

    moved = [dict(bar) for bar in feed]
    moved[-1]["c"] = moved[-1]["c"] + 5
    second = snap_mod.snapshot("XAUUSD", "15m", 40, bars=moved)
    assert second.fingerprint != first.fingerprint


def test_the_payload_carries_provenance_but_not_the_series(feed):
    payload = snap_mod.snapshot("XAUUSD", "15m", 40).as_payload()
    assert "bars" in payload and isinstance(payload["bars"], int)
    assert "fingerprint" in payload
    assert "closed_bars_only" in payload
    assert "series" not in payload


def test_a_screenshot_snapshot_is_marked_as_such(feed):
    snap = snap_mod.snapshot("XAUUSD", "15m", bars=feed[-30:], source="screenshot")
    assert snap.data_status == "SCREENSHOT"
    assert snap.source == "screenshot"


# -------------------------------------------------------------- data quality


def test_a_fresh_snapshot_is_usable(feed):
    snap = snap_mod.snapshot("XAUUSD", "15m", 40)
    quality = snap_mod.data_quality(snap)
    assert quality["usable"] is True
    assert quality["stale"] is False
    assert quality["closed_bars_only"] is True


def test_a_dead_feed_is_not_usable_and_says_why(feed, monkeypatch):
    snap = snap_mod.snapshot("XAUUSD", "15m", 40)
    monkeypatch.setattr(market, "now_ms", lambda: snap.as_of + 60 * 15 * 60_000)
    quality = snap_mod.data_quality(snap)
    assert quality["usable"] is False
    assert "not publishing" in (quality["reason"] or "")


def test_a_closed_session_is_reported_but_not_refused(feed):
    snap = snap_mod.snapshot("XAUUSD", "15m", 40)
    friday = snap.as_of + 15 * 60_000
    saturday = friday + ((5 - datetime.fromtimestamp(friday / 1000, tz=UTC).weekday()) % 7) * DAY + DAY // 2
    quality = snap_mod.data_quality(snap, now=saturday)
    assert quality["market_closed"] is True
    assert quality["usable"] is True
    assert "session is closed" in (quality["note"] or "")


def test_an_offline_provider_is_not_usable(feed, monkeypatch):
    monkeypatch.setattr(market, "source", lambda symbol: {"provider": "test-feed", "data_status": "OFFLINE"})
    snap = snap_mod.snapshot("XAUUSD", "15m", 40)
    quality = snap_mod.data_quality(snap)
    assert quality["usable"] is False
    assert "offline" in (quality["reason"] or "").lower()


def test_an_empty_snapshot_is_refused_not_faked(feed):
    snap = snap_mod.snapshot("XAUUSD", "15m", bars=[], source="empty")
    quality = snap_mod.data_quality(snap)
    assert quality["usable"] is False
    assert quality["reason"] == "no closed bars in this snapshot"


# ------------------------------------------------------------------ evidence


def _registry() -> snap_mod.EvidenceRegistry:
    return snap_mod.EvidenceRegistry(as_of=1_700_000_000_000, fingerprint="abc123")


def test_every_claim_keeps_its_kind_and_source():
    reg = _registry()
    reg.add("observed", "vision", "price axis top reads 2418.40", value=2418.4)
    reg.add("inferred", "ict.liquidity", "bullish FVG between 2402 and 2404")
    reg.add("confirmed", "technical.trend", "EMA20 above EMA50 and price above both")
    reg.add("uncertain", "vision", "right shoulder of a possible head and shoulders")

    summary = reg.summary()
    assert summary["by_kind"] == {"observed": 1, "inferred": 1, "confirmed": 1, "uncertain": 1}
    assert summary["by_source"]["vision"] == 2
    assert summary["as_of"] == 1_700_000_000_000
    assert summary["fingerprint"] == "abc123"


def test_the_same_engine_saying_the_same_thing_is_one_claim():
    reg = _registry()
    first = reg.add("inferred", "ict.liquidity", "bullish FVG between 2402 and 2404")
    second = reg.add("inferred", "ict.liquidity", "bullish FVG between 2402 and 2404")
    assert first is not None
    assert second is None
    assert len(reg.items) == 1


def test_confirmation_upgrades_a_claim_instead_of_counting_it_twice():
    reg = _registry()
    reg.add("inferred", "structure.market_structure", "bullish BOS at 2412")
    reg.add("confirmed", "structure.market_structure", "bullish BOS at 2412")
    assert len(reg.items) == 1, "one claim, one row: double-counting is how a read inflates itself"
    assert reg.items[0].kind == "confirmed"


def test_a_downgrade_never_weakens_a_confirmed_claim():
    reg = _registry()
    reg.add("confirmed", "structure.market_structure", "bullish BOS at 2412")
    reg.add("uncertain", "structure.market_structure", "bullish BOS at 2412")
    assert reg.items[0].kind == "confirmed"


def test_an_unknown_kind_is_a_programming_error_not_a_silent_guess():
    reg = _registry()
    with pytest.raises(ValueError):
        reg.add("probably", "vision", "something")  # type: ignore[arg-type]


def test_the_payload_is_plain_and_cites_the_snapshot():
    reg = _registry()
    reg.add("observed", "vision", "candle 14 is a bullish engulfing", refs=("candle:14",))
    payload = reg.as_payload()
    assert payload[0]["kind"] == "observed"
    assert payload[0]["fingerprint"] == "abc123"
    assert payload[0]["refs"] == ["candle:14"]


def test_a_registry_is_bound_to_one_snapshot(feed):
    snap = snap_mod.snapshot("XAUUSD", "15m", 40)
    reg = snap_mod.registry_for(snap)
    reg.add("inferred", "mtf.multi_timeframe", "1h bias is bullish")
    assert reg.items[0].as_of == snap.as_of
    assert reg.items[0].fingerprint == snap.fingerprint


# ------------------------------------------------- through the analyzer service


def test_the_analyzer_payload_carries_the_snapshot_and_evidence(feed, monkeypatch):
    """The audit found the payload had no snapshot, quality or evidence keys."""
    import asyncio
    import inspect

    from app.services import chart_read

    async def _no_vision(*a, **k):
        return None

    monkeypatch.setattr(chart_read, "chart_router", None)
    monkeypatch.setattr(chart_read, "read_candles", _no_vision)

    async def _no_agents(*a, **k):
        return None

    monkeypatch.setattr(chart_read.six_agents, "analyze_six", _no_agents)

    # With no agent outcome the service falls back to the card engine; stub it so
    # this test stays about the payload contract, not about card creation.
    card = type("Card", (), {"id": "card-1", "kind": "TRADE_NOW", "direction": "BUY"})()
    monkeypatch.setattr(chart_read.plans, "create_card", lambda *a, **k: (card, False, {"x": 1}))
    monkeypatch.setattr(chart_read.plans, "serialize_card", lambda *a, **k: {"id": "card-1", "direction": "BUY"})
    monkeypatch.setattr(
        chart_read.usage,
        "snapshot",
        lambda *a, **k: type("Usage", (), {"as_dict": lambda self: {}})(),
    )

    class _User:
        id = "u-test"

    if inspect.iscoroutinefunction(chart_read.run):
        data = asyncio.run(
            chart_read.run(
                None,
                _User(),
                image_base64=None,
                image_mime=None,
                platform="TradingView",
                symbol="XAUUSD",
                timeframe="15m",
                risk="Medium",
                router=None,
            )
        )
    else:  # pragma: no cover - synchronous variant
        data = chart_read.run(
            None,
            _User(),
            image_base64=None,
            image_mime=None,
            platform="TradingView",
            symbol="XAUUSD",
            timeframe="15m",
            risk="Medium",
            router=None,
        )

    assert "snapshot" in data and data["snapshot"]["closed_bars_only"] is True
    assert "data_quality" in data and data["data_quality"]["bars"] > 0
    assert "evidence" in data and isinstance(data["evidence"], list)
    assert set(data["evidence_summary"]) >= {"total", "by_kind", "by_source", "as_of", "fingerprint"}
    assert data["evidence_summary"]["fingerprint"] == data["snapshot"]["fingerprint"]
    # Existing keys must survive the addition.
    for key in ("stages", "image", "card", "signal", "htf", "agents", "history_id"):
        assert key in data


def test_the_analyzer_publishes_a_candidate_ranking(feed, monkeypatch):
    """Phase 5: the payload carries all four candidates, or WAITING FOR VALID ENTRY."""
    import asyncio

    from app.services import candidates, chart_read

    async def _no_agents(*a, **k):
        return None

    card = type("Card", (), {"id": "card-1", "kind": "TRADE_NOW", "direction": "BUY"})()
    monkeypatch.setattr(chart_read, "chart_router", None)
    monkeypatch.setattr(chart_read, "read_candles", lambda *a, **k: None)
    monkeypatch.setattr(chart_read.six_agents, "analyze_six", _no_agents)
    monkeypatch.setattr(chart_read.plans, "create_card", lambda *a, **k: (card, False, {"x": 1}))
    monkeypatch.setattr(chart_read.plans, "serialize_card", lambda *a, **k: {"id": "card-1", "direction": "BUY"})
    monkeypatch.setattr(
        chart_read.usage, "snapshot", lambda *a, **k: type("Usage", (), {"as_dict": lambda self: {}})()
    )

    data = asyncio.run(
        chart_read.run(
            None,
            type("User", (), {"id": "u"})(),
            image_base64=None,
            image_mime=None,
            platform="TradingView",
            symbol="XAUUSD",
            timeframe="15m",
            risk="Medium",
            router=None,
        )
    )
    report = data["candidates"]
    assert report is not None, "a read with a card always ranks its candidates"
    assert report["status"] in {"SIGNAL", candidates.WAITING}
    assert report["evaluated"] == 4
    kinds = {row["kind"] for row in report["candidates"]}
    assert kinds == {"BUY", "SELL", "BUY_LIMIT", "SELL_LIMIT"}
    if report["status"] == "SIGNAL":
        assert report["signal_type"] in kinds
        # The ladder publishes the side the series supports, so the level order
        # follows that side rather than always being a long.
        if report["signal_type"].startswith("BUY"):
            assert report["stop"] < report["entry"] < report["tp1"] < report["tp2"]
        else:
            assert report["stop"] > report["entry"] > report["tp1"] > report["tp2"]
