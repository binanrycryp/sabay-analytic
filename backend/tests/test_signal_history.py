"""The history the chart stamps on its candles.

A chart marker is only honest if it says *when* a signal existed and *whose* record
it is. These tests pin both: the pair filter, and the provenance field that lets the
page draw the desk's demo history as DEMO instead of passing it off as its own.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.db import SessionLocal
from app.core.security import new_id
from app.core.timeutil import now_ms
from app.models import Signal


def _signal(symbol: str, timeframe: str, direction: str, source: str | None) -> str:
    db = SessionLocal()
    try:
        row = Signal(
            id=new_id("sig"),
            symbol=symbol,
            timeframe=timeframe,
            kind="signal",
            direction=direction,
            entry=100.0,
            target=110.0,
            stop=95.0,
            conviction=0.7,
            playbook="auto",
            filled=False,
            state="pending",
            opened_at=now_ms(),
            source=source,
        )
        db.add(row)
        db.commit()
        return row.id
    finally:
        db.close()


def test_signal_rows_expose_provenance(client: TestClient, pro_account) -> None:
    """`source` travels with the row: seed history must never look like the record."""
    live = _signal("EURUSD", "15m", "BUY", None)
    demo = _signal("EURUSD", "1h", "SELL", "seed")

    body = client.get("/api/v1/signals?symbol=EURUSD&limit=50").json()["data"]["signals"]
    by_id = {row["id"]: row for row in body}
    assert by_id[live]["source"] is None
    assert by_id[demo]["source"] == "seed"


def test_signals_can_be_filtered_by_timeframe(client: TestClient, pro_account) -> None:
    _signal("GBPUSD", "15m", "BUY", None)
    _signal("GBPUSD", "4h", "SELL", None)

    body = client.get("/api/v1/signals?symbol=GBPUSD&timeframe=4h&limit=50").json()["data"]["signals"]
    assert body, "the pair must have its own row"
    assert {row["timeframe"] for row in body} == {"4h"}
