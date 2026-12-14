"""The high-impact release desk: which events survive, and how they are read.

Every calendar row and every model here is a fake. Nothing touches the network.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from app.services import event_desk

BASE = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def ts(minutes: int) -> int:
    return int((BASE + timedelta(minutes=minutes)).timestamp() * 1000)


def row(
    title: str,
    *,
    minutes: int = 60,
    country: str = "US",
    impact: str = "High",
    forecast: str = "",
    previous: str = "",
    actual: str = "",
    ident: str | None = None,
) -> dict:
    return {
        "id": ident or f"{title}-{minutes}",
        "title": title,
        "short": "X",
        "country": country,
        "impact": impact,
        "ts": ts(minutes),
        "forecast": forecast,
        "previous": previous,
        "actual": actual,
        "period": "",
        "unit": "",
    }


def wire(monkeypatch, rows: list[dict], *, now_minutes: int = 0) -> None:
    # The read cache is module-level: a result from an earlier test would make
    # "no provider" pass while secretly returning a cached model answer.
    event_desk.clear_cache()
    monkeypatch.setattr(
        event_desk.calendar,
        "week",
        lambda force=False: {"available": True, "stale": False, "fetched_at": ts(now_minutes), "events": rows},
    )
    # Pin "now" so `minutes` in the fixtures is exact.
    monkeypatch.setattr(event_desk.time, "time", lambda: (BASE + timedelta(minutes=now_minutes)).timestamp())


class FakeResponse:
    def __init__(self, text: str) -> None:
        self.text = text
        self.provider = "fake"
        self.model = "fake-1"


class FakeRouter:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls: list[object] = []

    async def complete(self, request):
        self.calls.append(request)
        return FakeResponse(self.text)


# ------------------------------------------------------------------ filter


def test_cpi_nfp_fomc_and_ppi_survive(monkeypatch) -> None:
    wire(
        monkeypatch,
        [
            row("Core CPI MoM", minutes=60),
            row("Nonfarm Payrolls", minutes=120),
            row("FOMC Statement", minutes=180),
            row("PPI MoM", minutes=240),
        ],
    )
    listing = event_desk.events(limit=10)
    labels = [e["label"] for e in listing["events"]]
    assert labels == ["CPI", "NFP", "FOMC", "PPI"]


def test_the_providers_high_impact_noise_is_dropped(monkeypatch) -> None:
    wire(
        monkeypatch,
        [
            row("3-Month Bill Auction", minutes=30),
            row("4-Week Bill Auction High Yield", minutes=40),
            row("USDA Corn Export Inspections", minutes=50),
            row("Foreign Exchange Reserves", minutes=60, country="CN"),
            row("Fed Chair Powell Speaks", minutes=70),
            row("CPI MoM", minutes=80),
        ],
    )
    listing = event_desk.events(limit=10)
    titles = [e["title"] for e in listing["events"]]
    assert titles == ["CPI MoM"]


def test_medium_and_low_impact_never_appear(monkeypatch) -> None:
    wire(
        monkeypatch,
        [
            row("CPI MoM", minutes=30, impact="Medium"),
            row("PPI MoM", minutes=40, impact="Low"),
            row("NFP", minutes=50, impact="High"),
        ],
    )
    assert [e["label"] for e in event_desk.events(10)["events"]] == ["NFP"]


def test_an_event_with_no_desk_instrument_is_dropped(monkeypatch) -> None:
    wire(monkeypatch, [row("CPI MoM", minutes=30, country="JP")])
    assert event_desk.events(10)["events"] == []


def test_every_clock_is_cambodia_time(monkeypatch) -> None:
    wire(monkeypatch, [row("CPI MoM", minutes=0)])
    event = event_desk.events(10)["events"][0]
    # 12:00 UTC is 7:00 PM in Phnom Penh (GMT+7, no DST), printed 12-hour.
    assert event["clock_kh"] == "7:00 PM"
    assert "7:00 PM" in event["when_kh"]
    assert event["when_utc"] == "12:00 UTC"
    assert event_desk.PHNOM_PENH.key == "Asia/Phnom_Penh"


def test_midnight_and_noon_are_12_hour_not_0_hour(monkeypatch) -> None:
    """`0:30 AM` and `0:00 PM` are the classic 12-hour bugs; pin both edges."""
    wire(monkeypatch, [row("CPI MoM", minutes=0)])
    midnight = event_desk._clock_kh(ts(0) - 12 * 60 * 60_000)  # 00:00 UTC
    noon = event_desk._clock_kh(ts(0))  # 12:00 UTC
    assert midnight.startswith("7:00 AM"), midnight
    assert noon.startswith("7:00 PM"), noon


def test_a_printed_release_is_not_re_read_on_every_poll(monkeypatch) -> None:
    """A fallback read used to be dropped, so the page said 'reading…' forever."""
    wire(monkeypatch, [row("CPI MoM", minutes=-5, actual="3.1")])
    monkeypatch.setattr(event_desk, "router_from_env", lambda: None)
    first = asyncio.run(event_desk.board(limit=10, include_past=True, wait=True))
    first_row = next(r for r in first["events"] if r["in_window"])
    assert first_row["read"]["engine"] == "rule"
    # The next poll must see the same answer from cache, not restart the read.
    second = asyncio.run(event_desk.board(limit=10, include_past=True, wait=False))
    row2 = next(r for r in second["events"] if r["in_window"])
    assert row2["read"]["engine"] == "rule"
    assert row2["reading"] is False


def test_an_odd_scenario_word_does_not_throw_the_read_away(monkeypatch) -> None:
    wire(monkeypatch, [row("CPI MoM", minutes=30)])
    router = FakeRouter(
        '{"scenario": "hawkish surprise", "summary": "x",'
        ' "items": [{"symbol": "XAUUSD", "side": "SELL", "confidence": 0.6, "why": "yields"}]}'
    )
    monkeypatch.setattr(event_desk, "router_from_env", lambda: router)
    event = event_desk.events(10)["events"][0]
    result = asyncio.run(event_desk.read(event))
    assert result["engine"] == "llm"
    assert result["scenario"] == "hot"


def test_oil_inventories_are_an_oil_event_only(monkeypatch) -> None:
    wire(monkeypatch, [row("EIA Crude Oil Inventories", minutes=30)])
    event = event_desk.events(10)["events"][0]
    assert event["symbols"] == ["USO"]


def test_the_window_decides_who_is_read(monkeypatch) -> None:
    wire(
        monkeypatch,
        [
            row("CPI MoM", minutes=60),  # inside 120-minute window
            row("NFP", minutes=200),  # outside
            row("PPI MoM", minutes=-20),  # just printed, still inside
            row("FOMC", minutes=-400),  # long gone
        ],
    )
    rows = {e["label"]: e for e in event_desk.events(10, include_low_grade=True)["events"]}
    assert rows["CPI"]["in_window"] is True
    assert rows["NFP"]["in_window"] is False
    assert rows["PPI"]["in_window"] is True
    assert rows["FOMC"]["in_window"] is False


# -------------------------------------------------------------------- read


def test_a_model_read_is_kept_to_the_instruments_the_release_moves(monkeypatch) -> None:
    wire(monkeypatch, [row("CPI MoM", minutes=30)])
    router = FakeRouter(
        '{"scenario": "hot", "summary": "a hot print lifts yields",'
        ' "items": [{"symbol": "XAUUSD", "side": "SELL", "confidence": 0.7, "why": "real yields"},'
        ' {"symbol": "JPY", "side": "BUY", "confidence": 0.9, "why": "invented"}]}'
    )
    monkeypatch.setattr(event_desk, "router_from_env", lambda: router)
    event = event_desk.events(10)["events"][0]
    result = asyncio.run(event_desk.read(event))
    assert result["engine"] == "llm"
    assert result["scenario"] == "hot"
    assert [item["symbol"] for item in result["items"]] == ["XAUUSD"]


def test_no_provider_falls_back_to_a_labelled_rule(monkeypatch) -> None:
    wire(monkeypatch, [row("CPI MoM", minutes=30)])
    monkeypatch.setattr(event_desk, "router_from_env", lambda: None)
    event = event_desk.events(10)["events"][0]
    result = asyncio.run(event_desk.read(event))
    assert result["engine"] == "rule"
    assert result["provider"] is None
    assert "no LLM provider" in (result["reason"] or "")


def test_a_truncated_answer_falls_back_and_says_why(monkeypatch) -> None:
    wire(monkeypatch, [row("CPI MoM", minutes=30)])
    monkeypatch.setattr(event_desk, "router_from_env", lambda: FakeRouter('{ "items": [ { "sym'))
    event = event_desk.events(10)["events"][0]
    result = asyncio.run(event_desk.read(event))
    assert result["engine"] == "rule"
    assert "did not return JSON" in (result["reason"] or "")


def test_a_repeated_read_is_served_from_the_cache(monkeypatch) -> None:
    wire(monkeypatch, [row("CPI MoM", minutes=30)])
    router = FakeRouter(
        '{"scenario": "cold", "summary": "a cold print caps the dollar",'
        ' "items": [{"symbol": "XAUUSD", "side": "BUY", "confidence": 0.6, "why": "yields"}]}'
    )
    monkeypatch.setattr(event_desk, "router_from_env", lambda: router)
    event = event_desk.events(10)["events"][0]
    event_desk.clear_cache()
    first = asyncio.run(event_desk.read(event))
    second = asyncio.run(event_desk.read(event))
    assert first["cached"] is False
    assert second["cached"] is True
    assert len(router.calls) == 1


def test_the_board_reads_only_events_inside_the_window(monkeypatch) -> None:
    wire(
        monkeypatch,
        [
            row("CPI MoM", minutes=45),
            row("NFP", minutes=300),
        ],
    )
    router = FakeRouter(
        '{"scenario": "hot", "summary": "x",'
        ' "items": [{"symbol": "XAUUSD", "side": "SELL", "confidence": 0.6, "why": "yields"}]}'
    )
    monkeypatch.setattr(event_desk, "router_from_env", lambda: router)
    event_desk.clear_cache()
    board = asyncio.run(event_desk.board(limit=10, include_past=False, wait=True))
    assert len(router.calls) == 1, "only the in-window release is read"
    read_ids = [row["id"] for row in board["events"] if row["read"]]
    assert read_ids == ["CPI MoM-45"]


def test_the_release_list_never_starts_a_model_on_its_own(monkeypatch) -> None:
    """Desk rule: a model runs when the user asks, not when a page is opened.

    Opening the release list used to kick a background read, which spent a model
    call for every visitor. It must now return ``reading: false`` and wait for the
    explicit "read this release" click.
    """
    calls: list[str] = []

    async def _record(event, *args, **kwargs):
        calls.append(event["id"])
        return {"engine": "llm"}

    wire(monkeypatch, [row("CPI MoM", minutes=30)])
    monkeypatch.setattr(event_desk, "read", _record)
    monkeypatch.setattr(event_desk, "_start_read", lambda event: calls.append("started"))

    board = asyncio.run(event_desk.board(limit=10, include_past=True, wait=False))
    watched = [item for item in board["events"] if item["in_window"]]

    assert watched, "the fixture must produce an in-window release"
    for item in watched:
        assert item["reading"] is False
        assert item["read"] is None
    # Let any stray task run, then prove nothing was started or awaited.
    asyncio.run(asyncio.sleep(0))
    assert calls == []


def test_wait_true_still_reads_for_tests_and_probes(monkeypatch) -> None:
    wire(monkeypatch, [row("CPI MoM", minutes=-5, actual="3.1")])
    monkeypatch.setattr(event_desk, "router_from_env", lambda: None)

    board = asyncio.run(event_desk.board(limit=10, include_past=True, wait=True))
    watched = [item for item in board["events"] if item["in_window"]]

    assert watched and watched[0]["read"] is not None
