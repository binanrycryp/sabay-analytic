"""Status evaluation: the difference between live, stale and unavailable."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.smdi.quality import FreshnessPolicy, detect_gaps, status_payload
from app.smdi.schemas import Candle, DataStatus, Timeframe

NOW = datetime(2024, 5, 6, 12, 0, tzinfo=UTC)


def policy() -> FreshnessPolicy:
    return FreshnessPolicy(stale_after_seconds=20, offline_after_seconds=120)


@pytest.mark.parametrize(
    ("connected", "age", "entitlement", "expected"),
    [
        (True, 1, DataStatus.LIVE, DataStatus.LIVE),
        (True, 30, DataStatus.LIVE, DataStatus.STALE),
        (True, 1, DataStatus.DELAYED, DataStatus.DELAYED),
        (True, 1, DataStatus.PARTIAL, DataStatus.PARTIAL),
        (False, 5, DataStatus.LIVE, DataStatus.STALE),
        (False, 600, DataStatus.LIVE, DataStatus.OFFLINE),
        (True, 1, DataStatus.UNAVAILABLE, DataStatus.UNAVAILABLE),
    ],
)
def test_freshness_matrix(connected, age, entitlement, expected):
    status = policy().evaluate(
        last_event_at=NOW - timedelta(seconds=age),
        now=NOW,
        connected=connected,
        entitlement=entitlement,
    )
    assert status is expected


def test_connected_without_any_event_is_not_called_live():
    status = policy().evaluate(
        last_event_at=None, now=NOW, connected=True, entitlement=DataStatus.LIVE
    )
    assert status is DataStatus.STALE


def test_gaps_downgrade_a_live_entitlement_to_partial():
    status = policy().evaluate(
        last_event_at=NOW,
        now=NOW,
        connected=True,
        entitlement=DataStatus.LIVE,
        has_gaps=True,
    )
    assert status is DataStatus.PARTIAL


def _candle(minute: int, timeframe: Timeframe = Timeframe.M5) -> Candle:
    from decimal import Decimal

    from app.smdi.schemas import AssetClass

    start = datetime(2024, 5, 6, 12, minute, tzinfo=UTC)
    return Candle(
        provider="fake",
        symbol="XAUUSD",
        asset_class=AssetClass.METAL,
        timeframe=timeframe,
        open_time=start,
        close_time=timeframe.bucket_end(start),
        open=Decimal("1"),
        high=Decimal("1"),
        low=Decimal("1"),
        close=Decimal("1"),
    )


def test_gap_detection_reports_holes_without_filling_them():
    series = [_candle(0), _candle(5), _candle(25)]
    gaps = detect_gaps(series, Timeframe.M5)
    assert len(gaps) == 1
    after, before = gaps[0]
    assert after.minute == 5 and before.minute == 25


def test_gap_detection_tolerates_the_expected_step():
    assert detect_gaps([_candle(0), _candle(5), _candle(10)], Timeframe.M5) == []


def test_gap_detection_for_calendar_months():
    def monthly(month: int) -> Candle:
        from decimal import Decimal

        from app.smdi.schemas import AssetClass

        start = datetime(2024, month, 1, tzinfo=UTC)
        return Candle(
            provider="fake",
            symbol="XAUUSD",
            asset_class=AssetClass.METAL,
            timeframe=Timeframe.MO1,
            open_time=start,
            close_time=Timeframe.MO1.bucket_end(start),
            open=Decimal("1"),
            high=Decimal("1"),
            low=Decimal("1"),
            close=Decimal("1"),
        )

    assert detect_gaps([monthly(1), monthly(2)], Timeframe.MO1) == []
    assert len(detect_gaps([monthly(1), monthly(3)], Timeframe.MO1)) == 1


def test_status_payload_carries_provenance_and_notes():
    payload = status_payload(
        provider="alpaca",
        status=DataStatus.PARTIAL,
        entitlement=DataStatus.PARTIAL,
        last_event_at=NOW,
        notes=["IEX only"],
        gaps=2,
    )
    assert payload["provider"] == "alpaca"
    assert payload["status"] == "PARTIAL"
    assert payload["gaps"] == 2
    assert payload["last_event_ts"] == int(NOW.timestamp() * 1000)
