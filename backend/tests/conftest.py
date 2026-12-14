"""Test harness: one throw-away SQLite file for the whole session."""

from __future__ import annotations

import contextlib
import os
import pathlib
import uuid

import pytest

# A unique file per run. The old fixed name meant a second pytest process (or a
# uvicorn started from this very conftest environment) held the file open, and the
# next run died on `unlink` with WinError 32 before collecting a single test.
DB_FILE = pathlib.Path(__file__).parent / f".test-desk-{uuid.uuid4().hex[:10]}.db"

os.environ["SPT_ENV"] = "test"
os.environ["SPT_DATABASE_URL"] = f"sqlite:///{DB_FILE.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def pytest_sessionfinish(session, exitstatus) -> None:
    """Remove this run's database, best effort (Windows keeps handles open)."""
    with contextlib.suppress(OSError):
        DB_FILE.unlink(missing_ok=True)


@pytest.fixture()
def client() -> TestClient:
    """A fresh client per test: cookies never leak between tests."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def account(client: TestClient) -> dict:
    """A fresh Free account, already signed in on the client's cookie jar."""
    email = f"user-{uuid.uuid4().hex[:8]}@desk.test"
    password = "test-pass-1234"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "name": "Tester", "password": password},
    )
    assert response.status_code == 201, response.text
    payload = response.json()["data"]
    return {"email": email, "password": password, "user": payload["user"], "usage": payload["usage"]}


@pytest.fixture()
def pro_account(client: TestClient) -> dict:
    """An account promoted to Pro through the real billing flow."""
    email = f"pro-{uuid.uuid4().hex[:8]}@desk.test"
    password = "test-pass-1234"
    client.post("/api/v1/auth/register", json={"email": email, "name": "Pro", "password": password})
    checkout = client.post("/api/v1/billing/checkout", json={"plan": "pro", "cycle": "monthly"})
    assert checkout.status_code == 201, checkout.text
    reference = checkout.json()["data"]["subscription"]["reference"]
    confirm = client.post("/api/v1/billing/confirm", json={"reference": reference})
    assert confirm.status_code == 200, confirm.text
    return {"email": email, "password": password, "reference": reference}


@pytest.fixture()
def vip_account(pro_account: dict) -> dict:
    """Legacy alias: the paid tier the analyzer tests expect is Pro."""
    return pro_account
