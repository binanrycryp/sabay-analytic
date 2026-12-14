"""The SMDI → engines contract bridge, and the analysis endpoint that uses it."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import ClassVar

import pytest

from app.smdi.bridge import (
    BridgeError,
    analysis_payload,
    asset_class_for_engine,
    candle_for_engine,
    candles_for_engine,
    timeframe_for_engine,
)
from app.smdi.schemas import AssetClass, Candle, DataStatus, Timeframe, VolumeType

START = datetime.now(tz=UTC).replace(second=0, microsecond=0) - timedelta(minutes=60)


def bar(
    minute: int,
    *,
    closed: bool = True,
    volume: str | None = "12.5",
    asset: AssetClass = AssetClass.METAL,
    tf: Timeframe = Timeframe.M5,
) -> Candle:
    start = START + timedelta(minutes=minute)
    return Candle(
        provider="yahoo",
        symbol="XAUUSD" if asset is AssetClass.METAL else "BTCUSDT",
        asset_class=asset,
        timeframe=tf,
        open_time=start,
        close_time=tf.bucket_end(start),
        open=Decimal("2400.00"),
        high=Decimal("2405.00"),
        low=Decimal("2395.00"),
        close=Decimal("2402.00"),
        volume=Decimal(volume) if volume is not None else None,
        volume_type=VolumeType.TRADE if volume is not None else VolumeType.NONE,
        is_closed=closed,
        data_status=DataStatus.DELAYED,
    )


def test_asset_classes_map_to_the_engine_vocabulary():
    assert asset_class_for_engine(AssetClass.FX) == "forex"
    assert asset_class_for_engine(AssetClass.METAL) == "metals"
    assert asset_class_for_engine(AssetClass.INDEX) == "indices"
    assert asset_class_for_engine(AssetClass.EQUITY) == "stocks"
    assert asset_class_for_engine(AssetClass.ETF) == "stocks"
    assert asset_class_for_engine(AssetClass.CRYPTO) == "crypto"
    assert asset_class_for_engine(AssetClass.ENERGY) == "commodities"


def test_unmapped_asset_class_is_rejected_not_guessed():
    with pytest.raises(BridgeError):
        asset_class_for_engine(AssetClass.UNKNOWN)


def test_timeframe_ids_are_translated():
    assert timeframe_for_engine("15m") == "15m"
    assert timeframe_for_engine("1mo") == "1M"
    with pytest.raises(BridgeError):
        timeframe_for_engine("7m")


def test_a_candle_becomes_engine_numbers_plus_identity():
    row = candle_for_engine(bar(0))
    assert row["asset_class"] == "metals"
    assert row["timeframe"] == "5m"
    assert row["complete"] is True
    assert row["open"] == 2400.0 and row["close"] == 2402.0
    assert row["volume"] == 12.5
    assert row["open_time"].startswith("20")  # ISO-8601 text is accepted by pydantic
    assert row["symbol"] == "XAUUSD"


def test_missing_volume_is_zero_not_an_invented_number():
    row = candle_for_engine(bar(0, volume=None))
    assert row["volume"] == 0.0


def test_a_forming_bar_cannot_be_analysed_as_history():
    with pytest.raises(BridgeError):
        candle_for_engine(bar(0, closed=False))


def test_series_is_sorted_and_closed_only():
    rows = candles_for_engine([bar(10), bar(0, closed=False), bar(5)])
    assert [row["open_time"] for row in rows] == sorted(row["open_time"] for row in rows)
    assert len(rows) == 2


def test_series_without_closed_bars_is_an_error():
    with pytest.raises(BridgeError):
        candles_for_engine([bar(0, closed=False)])


def test_payload_identity_comes_from_the_candles():
    payload = analysis_payload([bar(0), bar(5)], digits=2)
    assert payload["symbol"] == "XAUUSD"
    assert payload["asset_class"] == "metals"
    assert payload["timeframe"] == "5m"
    # Provenance, not a contract: contract size and tick value are broker facts.
    assert "contract" not in payload
    assert payload["market_data"]["digits"] == 2
    assert payload["market_data"]["provider"] == "yahoo"
    assert len(payload["candles"]) == 2


def test_payload_then_passes_the_engine_schema():
    from app.engines.llm.agents import AnalysisRequest

    payload = analysis_payload([bar(0), bar(5)], digits=2)
    request = AnalysisRequest(
        symbol=payload["symbol"],
        asset_class=payload["asset_class"],
        timeframe=payload["timeframe"],
        candles=payload["candles"],
    )
    assert request.symbol == "XAUUSD"
    assert request.candles[0]["complete"] is True


# ── endpoint ────────────────────────────────────────────────────────────────


@pytest.fixture()
def client(service):
    """The gateway router only, wired to the fixture service.

    (The repository-wide `client` fixture mounts the whole desk app; these tests
    care about the market-data router and its own service singleton.)
    """
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.smdi import gateway

    gateway.set_service(service)
    app = FastAPI()
    app.include_router(gateway.router, prefix="/api/v1")
    with TestClient(app) as client:
        yield client
    gateway.set_service(None)


def test_analysis_endpoint_feeds_the_orchestrator_from_smdi(client, service, monkeypatch):
    from app.smdi import gateway

    seen: dict[str, object] = {}

    class FakeOutcome:
        status: ClassVar[str] = "completed"
        decision: ClassVar[dict[str, str]] = {"side": "NO_TRADE", "why": "fixture"}

        def model_dump(self, mode="json"):
            return {"status": self.status, "decision": self.decision}

    class FakeOrchestrator:
        async def analyze(self, request):
            seen["symbol"] = request.symbol
            seen["asset_class"] = request.asset_class
            seen["timeframe"] = request.timeframe
            seen["bars"] = len(request.candles)
            seen["first"] = request.candles[0]
            return FakeOutcome()

    monkeypatch.setattr(gateway, "_orchestrator_for_tests", lambda: FakeOrchestrator(), raising=False)
    monkeypatch.setitem(__import__("sys").modules, "app.api.engines", type("m", (), {"orchestrator": FakeOrchestrator()}))

    provider = service.registry.provider("fake")
    # the fixture provider must be the one printed on its own bars
    bars = [bar(0).model_copy(update={"provider": "fake"}),
            bar(5).model_copy(update={"provider": "fake"}),
            bar(10).model_copy(update={"provider": "fake"})]

    async def history(*_args, **_kwargs):
        return bars

    provider.get_historical_candles = history  # type: ignore[method-assign]

    response = client.post("/api/v1/market-data/analysis", json={"symbol": "XAUUSD", "timeframe": "5m", "limit": 100})
    assert response.status_code == 200, response.text
    body = response.json()["data"]

    assert body["outcome"]["status"] == "completed"
    assert body["provenance"]["provider"] == "fake"
    assert body["provenance"]["bars"] == 3
    assert seen["symbol"] == "XAUUSD"
    assert seen["asset_class"] == "metals"
    assert seen["bars"] == 3
    assert seen["first"]["asset_class"] == "metals"


def test_analysis_endpoint_rejects_an_unknown_symbol_and_bad_limit(client):
    bad_symbol = client.post("/api/v1/market-data/analysis", json={"symbol": "NOPE", "timeframe": "5m"})
    assert bad_symbol.status_code == 404
    assert bad_symbol.json()["error"]["code"] == "unknown_instrument"

    bad_limit = client.post("/api/v1/market-data/analysis", json={"symbol": "XAUUSD", "limit": 5})
    assert bad_limit.status_code == 400
    assert bad_limit.json()["error"]["code"] == "bad_request"

    bad_tf = client.post("/api/v1/market-data/analysis", json={"symbol": "XAUUSD", "timeframe": "7m"})
    assert bad_tf.status_code == 400
    assert bad_tf.json()["error"]["code"] == "bad_timeframe"
