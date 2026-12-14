"""Persistence: closed candles only, idempotent writes, retention, provider state."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.smdi.schemas import AssetClass, Candle, DataStatus, Timeframe, VolumeType
from app.smdi.store import (
    MdCandleRow,
    MdProviderStateRow,
    load_candles,
    prune_candles,
    save_candles,
    save_provider_state,
)

START = datetime(2024, 5, 6, 12, 0, tzinfo=UTC)


@pytest.fixture()
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    MdCandleRow.__table__.create(bind=engine)
    MdProviderStateRow.__table__.create(bind=engine)
    with Session(engine) as db:
        yield db


def candle(minute: int, *, closed: bool = True, volume: str | None = "10", tf: Timeframe = Timeframe.M5) -> Candle:
    start = START + timedelta(minutes=minute)
    return Candle(
        provider="binance",
        symbol="BTCUSDT",
        asset_class=AssetClass.CRYPTO,
        timeframe=tf,
        open_time=start,
        close_time=tf.bucket_end(start),
        open=Decimal("60000.00"),
        high=Decimal("60010.50"),
        low=Decimal("59990.25"),
        close=Decimal("60005.75"),
        volume=Decimal(volume) if volume is not None else None,
        volume_type=VolumeType.TRADE if volume is not None else VolumeType.NONE,
        is_closed=closed,
        data_status=DataStatus.LIVE,
        source_metadata={"venue": "Binance spot"},
    )


def test_only_closed_candles_are_written(session):
    written = save_candles(session, [candle(0, closed=False), candle(5)])
    session.commit()
    assert written == 1
    assert len(load_candles(session, symbol="BTCUSDT", timeframe=Timeframe.M5)) == 1


def test_round_trip_preserves_precision_and_provenance(session):
    save_candles(session, [candle(0)])
    session.commit()
    stored = load_candles(session, symbol="BTCUSDT", timeframe="5m")[0]
    assert stored.high == Decimal("60010.50")
    assert stored.volume == Decimal("10")
    assert stored.volume_type is VolumeType.TRADE
    assert stored.source_metadata["venue"] == "Binance spot"
    assert stored.data_status is DataStatus.LIVE


def test_missing_volume_stays_missing(session):
    save_candles(session, [candle(0, volume=None)])
    session.commit()
    stored = load_candles(session, symbol="BTCUSDT", timeframe=Timeframe.M5)[0]
    assert stored.volume is None
    assert stored.volume_type is VolumeType.NONE


def test_rewriting_the_same_bucket_updates_instead_of_duplicating(session):
    save_candles(session, [candle(0)])
    session.commit()
    corrected = candle(0).model_copy(update={"high": Decimal("60100.00")})
    save_candles(session, [corrected])
    session.commit()

    rows = load_candles(session, symbol="BTCUSDT", timeframe=Timeframe.M5)
    assert len(rows) == 1
    assert rows[0].high == Decimal("60100.00")


def test_loads_are_oldest_first_and_limited(session):
    save_candles(session, [candle(0), candle(5), candle(10)])
    session.commit()
    rows = load_candles(session, symbol="BTCUSDT", timeframe=Timeframe.M5, limit=2)
    assert [r.open_time.minute for r in rows] == [5, 10]


def test_providers_are_kept_separate(session):
    save_candles(session, [candle(0)])
    other = candle(0).model_copy(update={"provider": "other"})
    save_candles(session, [other])
    session.commit()
    assert len(load_candles(session, symbol="BTCUSDT", timeframe=Timeframe.M5)) == 2
    assert len(load_candles(session, symbol="BTCUSDT", timeframe=Timeframe.M5, provider="other")) == 1


def test_prune_removes_only_the_requested_timeframe_and_window(session):
    save_candles(session, [candle(0), candle(5), candle(0, tf=Timeframe.H1)])
    session.commit()
    removed = prune_candles(session, before=START + timedelta(minutes=1), timeframe=Timeframe.M5)
    session.commit()
    assert removed == 1
    remaining = load_candles(session, symbol="BTCUSDT", timeframe=Timeframe.M5)
    assert [r.open_time.minute for r in remaining] == [5]
    assert len(load_candles(session, symbol="BTCUSDT", timeframe=Timeframe.H1)) == 1


def test_provider_state_is_upserted(session):
    save_provider_state(
        session,
        {"provider": "binance", "status": "LIVE", "detail": "streaming", "connected": True, "updated_ts": 1000},
    )
    session.commit()
    save_provider_state(
        session,
        {"provider": "binance", "status": "STALE", "detail": "no events", "connected": True, "reconnects": 3, "updated_ts": 2000},
    )
    session.commit()

    row = session.get(MdProviderStateRow, "binance")
    assert row is not None
    assert row.status == "STALE"
    assert row.reconnects == 3
    assert row.updated_at_ms == 2000
