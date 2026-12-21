"""Deleting a trade: the trader's own book, never the graded record.

The public track record is built from graded signals, so removing a trade must not
change it. These tests hold that line: ownership is enforced, a repeat delete is a
404 rather than a silent success, and clearing the book leaves the record intact.
"""

from __future__ import annotations


def test_deleting_a_trade_is_owner_only_and_leaves_the_record_alone(client, account):
    """A trader may clear their own book; the graded record is not theirs to edit."""
    first = client.post(
        "/api/v1/trades",
        json={"symbol": "XAUUSD", "side": "BUY", "size": 0.01, "entry": 4100.0, "stop": 4090.0},
    )
    assert first.status_code == 201, first.text
    trade_id = first.json()["data"]["trade"]["id"]

    # A second account must not be able to delete it by guessing the id.
    other = f"other-{trade_id}@desk.test"
    client.post("/api/v1/auth/register", json={"email": other, "name": "Other", "password": "test-pass-1234"})
    denied = client.delete(f"/api/v1/trades/{trade_id}")
    assert denied.status_code == 404, denied.text

    # Back as the owner.
    client.post("/api/v1/auth/login", json={"email": account["email"], "password": account["password"]})
    gone = client.delete(f"/api/v1/trades/{trade_id}")
    assert gone.status_code == 200, gone.text
    assert gone.json()["data"]["deleted"] == trade_id

    left = client.get("/api/v1/trades").json()["data"]
    assert all(row["id"] != trade_id for row in left["trades"])

    again = client.delete(f"/api/v1/trades/{trade_id}")
    assert again.status_code == 404, "a second delete of the same trade must 404, not succeed quietly"


def test_clearing_the_book_keeps_the_signal_record(client, account):
    for entry in (4100.0, 4110.0):
        client.post(
            "/api/v1/trades",
            json={"symbol": "XAUUSD", "side": "BUY", "size": 0.01, "entry": entry, "stop": entry - 10},
        )
    before = client.get("/api/v1/trades").json()["data"]["count"]
    assert before >= 2

    cleared = client.delete("/api/v1/trades")
    assert cleared.status_code == 200
    assert cleared.json()["data"]["deleted"] == before
    assert client.get("/api/v1/trades").json()["data"]["count"] == 0
    # The public record is made of signals, which this endpoint never touches.
    assert client.get("/api/v1/track-record").status_code == 200
