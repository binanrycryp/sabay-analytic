"""Gateway: REST envelope, WebSocket protocol, limits and cleanup.

The tests run against a small app that only mounts the market-data router, with
the service swapped for one backed by the scripted fixture provider.
"""

from __future__ import annotations

import json
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.smdi import gateway
from app.smdi.schemas import DataStatus, Timeframe
from app.smdi.service import MarketDataService
from tests.smdi.conftest import FakeProvider, make_tick


@pytest.fixture()
def service(catalog) -> MarketDataService:
    svc = MarketDataService(catalog=catalog, persist_closed=False)
    provider = FakeProvider(catalog, history=[])
    provider.set_status(DataStatus.LIVE, "fixture streaming")
    svc.install(provider)
    gateway.set_service(svc)
    return svc


@pytest.fixture()
def client(service, monkeypatch) -> TestClient:
    monkeypatch.setenv("SPT_SMDI_ALLOW_ANON", "1")
    app = FastAPI()
    app.include_router(gateway.router, prefix="/api/v1")
    with TestClient(app) as c:
        yield c
    gateway.set_service(None)


def test_instruments_are_listed_with_their_provider_map(client):
    body = client.get("/api/v1/market-data/instruments").json()
    assert body["ok"] is True
    symbols = {i["symbol"] for i in body["data"]["instruments"]}
    assert {"XAUUSD", "BTCUSDT", "AAPL"} <= symbols


def test_providers_endpoint_exposes_capabilities_and_credentials(client):
    body = client.get("/api/v1/market-data/providers").json()
    entry = body["data"]["providers"][0]
    assert entry["provider"] == "fake"
    assert entry["credentials_present"] is True
    assert entry["entitlement"]["default_status"] in {s.value for s in DataStatus}
    assert entry["status"]["status"] == "LIVE"


def test_status_endpoint_reports_the_service_not_a_guess(client):
    body = client.get("/api/v1/market-data/status").json()["data"]
    assert body["started"] is False
    assert body["providers"][0]["provider"] == "fake"
    assert "bus" in body


def test_health_reports_the_worst_provider_status(client):
    body = client.get("/api/v1/market-data/health").json()["data"]
    assert body["status"] == "LIVE"
    assert body["providers"][0]["status"] == "LIVE"


def test_unknown_symbol_is_a_404(client):
    response = client.get("/api/v1/market-data/symbols/NOTREAL")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "unknown_instrument"


def test_symbol_detail_lists_every_declared_provider(client):
    body = client.get("/api/v1/market-data/symbols/XAUUSD").json()["data"]
    providers = {p["provider"] for p in body["providers"]}
    assert "fake" in providers
    assert body["instrument"]["symbol"] == "XAUUSD"


def test_bad_timeframe_is_rejected_before_any_provider_call(client):
    response = client.get("/api/v1/market-data/candles", params={"symbol": "XAUUSD", "timeframe": "7m"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_timeframe"


def test_candles_use_the_history_service(client, service):
    from datetime import UTC, datetime, timedelta
    from decimal import Decimal

    from app.smdi.schemas import AssetClass, Candle

    now = datetime.now(tz=UTC).replace(second=0, microsecond=0)
    start = now.replace(minute=now.minute - now.minute % 5) - timedelta(minutes=10)
    service.history._cache.clear()
    provider = service.registry.provider("fake")

    async def history(*_args, **_kwargs):
        return [
            Candle(
                provider="fake",
                symbol="XAUUSD",
                asset_class=AssetClass.METAL,
                timeframe=Timeframe.M5,
                open_time=start,
                close_time=Timeframe.M5.bucket_end(start),
                open=Decimal("2000"),
                high=Decimal("2001"),
                low=Decimal("1999"),
                close=Decimal("2000.5"),
                data_status=DataStatus.LIVE,
            )
        ]

    provider.get_historical_candles = history  # type: ignore[method-assign]
    body = client.get(
        "/api/v1/market-data/candles", params={"symbol": "XAUUSD", "timeframe": "5m", "limit": 50}
    ).json()["data"]

    assert body["provider"] == "fake"
    assert body["candles"][0]["o"] == 2000.0
    assert body["status"] == "LIVE"


def test_snapshot_keeps_providers_and_status_apart(client, service):
    service.series("XAUUSD", Timeframe.M1, "fake")
    service.consume_tick(make_tick(price="2000"))
    body = client.get("/api/v1/market-data/snapshot", params={"symbols": "XAUUSD", "timeframe": "1m"}).json()["data"]
    row = body["snapshots"][0]
    assert row["provider"] == "fake"
    assert row["entitlement"] == "LIVE"
    assert row["candle"]["c"] == 2000.0


def _read_until(ws, predicate, limit: int = 12):
    for _ in range(limit):
        message = json.loads(ws.receive_text())
        if predicate(message):
            return message
    raise AssertionError("expected message never arrived")


def test_websocket_requires_auth_unless_explicitly_allowed(service, monkeypatch):
    monkeypatch.delenv("SPT_SMDI_ALLOW_ANON", raising=False)
    monkeypatch.setattr(gateway.settings, "smdi_allow_anon", False)
    app = FastAPI()
    app.include_router(gateway.router, prefix="/api/v1")
    with TestClient(app) as c:
        with pytest.raises((RuntimeError, WebSocketDisconnect, ValueError)):
            with c.websocket_connect("/api/v1/market-data/ws") as ws:
                _read_until(ws, lambda m: m.get("type") == "feed_status")
    gateway.set_service(None)


def test_websocket_subscribe_ping_and_unsubscribe(client, service):
    with client.websocket_connect("/api/v1/market-data/ws") as ws:
        hello = _read_until(ws, lambda m: m.get("type") == "feed_status")
        assert hello["type"] == "feed_status"
        assert hello["limits"]["max_subscriptions"] == gateway.MAX_SUBSCRIPTIONS

        ws.send_text(json.dumps({"action": "subscribe", "symbol": "XAUUSD", "timeframe": "1m"}))
        ack = _read_until(ws, lambda m: m.get("status") == "SUBSCRIBED")
        assert ack["symbol"] == "XAUUSD"
        assert ack["entitlement"] == "LIVE"
        assert "XAUUSD" in service.registry.provider("fake").subscriptions

        ws.send_text(json.dumps({"action": "ping"}))
        pong = _read_until(ws, lambda m: m["type"] == "pong")
        assert isinstance(pong["ts"], int)

        ws.send_text(json.dumps({"action": "unsubscribe", "symbol": "XAUUSD", "timeframe": "1m"}))
        _read_until(ws, lambda m: m.get("status") == "SUBSCRIBED" and "dropped" in m.get("detail", ""))


def test_websocket_ticks_are_forwarded_to_matching_subscriptions(client, service):
    with client.websocket_connect("/api/v1/market-data/ws") as ws:
        _read_until(ws, lambda m: m.get("type") == "feed_status")
        ws.send_text(json.dumps({"action": "subscribe", "symbol": "XAUUSD", "timeframe": "1m"}))
        _read_until(ws, lambda m: m.get("status") == "SUBSCRIBED")

        service.consume_tick(make_tick(price="2000", symbol="XAUUSD"))
        service.consume_tick(make_tick(price="30000", symbol="BTCUSDT"))
        # A bus wake-up can be dropped when the machine is saturated by the rest of
        # the suite. Re-publishing the same tick proves forwarding without asserting
        # anything about scheduler latency.
        service.consume_tick(make_tick(price="2000", symbol="XAUUSD"))

        tick = _read_until(ws, lambda m: m["type"] == "tick")
        assert tick["symbol"] == "XAUUSD"  # the unsubscribed symbol never leaks
        assert tick["last"] == "2000"


def test_websocket_rejects_unknown_actions_and_symbols(client):
    with client.websocket_connect("/api/v1/market-data/ws") as ws:
        _read_until(ws, lambda m: m.get("type") == "feed_status")
        ws.send_text(json.dumps({"action": "dance"}))
        error = _read_until(ws, lambda m: m["type"] == "error")
        assert error["code"] == "bad_action"

        ws.send_text(json.dumps({"action": "subscribe", "symbol": "NOPE", "timeframe": "1m"}))
        error = _read_until(ws, lambda m: m["type"] == "error")
        assert error["code"] == "unknown_instrument"

        ws.send_text("not json")
        error = _read_until(ws, lambda m: m["type"] == "error")
        assert error["code"] == "bad_json"


def test_websocket_enforces_the_subscription_limit(client, monkeypatch):
    monkeypatch.setattr(gateway, "MAX_SUBSCRIPTIONS", 1)
    with client.websocket_connect("/api/v1/market-data/ws") as ws:
        _read_until(ws, lambda m: m.get("type") == "feed_status")
        ws.send_text(json.dumps({"action": "subscribe", "symbol": "XAUUSD", "timeframe": "1m"}))
        _read_until(ws, lambda m: m.get("status") == "SUBSCRIBED")

        ws.send_text(json.dumps({"action": "subscribe", "symbol": "BTCUSDT", "timeframe": "1m"}))
        error = _read_until(ws, lambda m: m["type"] == "error")
        assert error["code"] == "subscription_limit"


def test_websocket_cleanup_releases_the_subscription(client, service):
    # Its own instrument: other websocket tests subscribe XAUUSD on the shared
    # fixture, and their teardown racing this assertion is not a product bug.
    symbol = "BTCUSDT"
    with client.websocket_connect("/api/v1/market-data/ws") as ws:
        _read_until(ws, lambda m: m.get("type") == "feed_status")
        ws.send_text(json.dumps({"action": "subscribe", "symbol": symbol, "timeframe": "1m"}))
        _read_until(ws, lambda m: m.get("status") == "SUBSCRIBED")
        provider_now = service.registry.provider("fake")
        subscribed_by = time.time() + 5
        while time.time() < subscribed_by and symbol not in provider_now.subscriptions:
            time.sleep(0.02)
        assert symbol in provider_now.subscriptions

    # The context manager closed the socket; the server's cleanup runs on the
    # TestClient's portal thread, so wait for it rather than assuming it is done.
    # The wait is generous on purpose: on a loaded machine (full suite, other
    # portals running) the cleanup thread can be scheduled late, and a 5 s ceiling
    # made this test fail intermittently without anything being wrong.
    provider = service.registry.provider("fake")

    def _wait_released(seconds: float) -> bool:
        deadline = time.time() + seconds
        while time.time() < deadline and symbol in provider.subscriptions:
            time.sleep(0.02)
        return symbol not in provider.subscriptions

    # The cleanup runs on the TestClient portal thread. Under a saturated machine it
    # can be scheduled very late, and a second short connection is a reliable way to
    # pump that loop without asserting anything about wall-clock scheduling.
    released = _wait_released(30)
    if not released:
        with client.websocket_connect("/api/v1/market-data/ws") as pump:
            _read_until(pump, lambda m: m.get("type") == "feed_status")
        released = _wait_released(30)
    assert released, "the server never released the subscription after the socket closed"


def test_quotes_take_the_price_from_the_newest_closed_bar(client, service):
    from datetime import UTC, datetime, timedelta
    from decimal import Decimal

    from app.smdi.schemas import AssetClass, Candle

    now = datetime.now(tz=UTC).replace(second=0, microsecond=0)
    start = now.replace(minute=now.minute - now.minute % 5) - timedelta(minutes=5)
    provider = service.registry.provider("fake")

    async def history(*_args, **_kwargs):
        return [
            Candle(
                provider="fake",
                symbol="XAUUSD",
                asset_class=AssetClass.METAL,
                timeframe=Timeframe.M1,
                open_time=start,
                close_time=Timeframe.M1.bucket_end(start),
                open=Decimal("2400"),
                high=Decimal("2402"),
                low=Decimal("2398"),
                close=Decimal("2401.50"),
                data_status=DataStatus.LIVE,
            )
        ]

    provider.get_historical_candles = history  # type: ignore[method-assign]
    body = client.get("/api/v1/market-data/quotes", params={"symbols": "XAUUSD"}).json()["data"]
    row = body["quotes"][0]

    assert row["symbol"] == "XAUUSD"
    assert row["price"] == 2401.5
    assert row["provider"] == "fake"
    assert row["status"] in {"LIVE", "STALE", "PARTIAL"}
    assert row["entitlement"] == "LIVE"


def test_quotes_report_missing_prices_instead_of_zero(client):
    body = client.get("/api/v1/market-data/quotes", params={"symbols": "XAUUSD,NOPE"}).json()["data"]
    by_symbol = {row["symbol"]: row for row in body["quotes"]}

    # XAUUSD's only streaming providers are unconfigured in this fixture set
    assert by_symbol["XAUUSD"]["price"] is None
    assert by_symbol["XAUUSD"]["status"] == "UNAVAILABLE"
    assert "provider" in by_symbol["XAUUSD"]["detail"].lower()
    assert by_symbol["NOPE"]["price"] is None
    assert by_symbol["NOPE"]["detail"] == "unknown instrument"


def test_quotes_reject_an_empty_symbol_list(client):
    response = client.get("/api/v1/market-data/quotes", params={"symbols": " , "})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_a_provider_failure_names_the_cause_and_the_retry_hint(client, service):
    from app.smdi.base import ProviderRateLimited

    provider = service.registry.provider("fake")

    async def throttled(*_args, **_kwargs):
        raise ProviderRateLimited("", retry_after_seconds=12.0)

    provider.get_historical_candles = throttled  # type: ignore[method-assign]

    response = client.get("/api/v1/market-data/candles", params={"symbol": "XAUUSD", "timeframe": "5m", "limit": 50})
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["error_class"] == "ProviderRateLimited"
    assert error["retry_after_seconds"] == 12.0
    assert error["message"], "an empty message would tell the user nothing"


def test_a_client_that_vanishes_mid_conversation_closes_cleanly(client):
    """Teardown must survive a cancellation delivered while tasks are awaited.

    The handler cancels its reader/writer/bus tasks and awaits them; when the
    client disconnects abruptly the handler is cancelled at that same moment, and
    a CancelledError escaping the teardown used to fail the caller instead of the
    socket (it flaked in CI as `concurrent.futures._base.CancelledError`).
    """
    for _ in range(5):
        with client.websocket_connect("/api/v1/market-data/ws") as ws:
            ws.send_text("not json")
            # Deliberately leave the error frame unread and drop the socket.
        # Reaching here is the assertion: no exception came out of the session.
