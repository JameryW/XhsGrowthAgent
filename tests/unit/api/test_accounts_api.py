"""Tests for accounts API routes."""

from __future__ import annotations

import os
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def setup_crypto():
    """Ensure ENCRYPTION_KEY is set for tests."""
    from backend.db.crypto import generate_key

    os.environ["ENCRYPTION_KEY"] = generate_key()
    import backend.db.crypto as crypto_mod

    crypto_mod._fernet = None
    yield
    os.environ.pop("ENCRYPTION_KEY", None)
    crypto_mod._fernet = None


@pytest.fixture
def client():
    """Create a test client with the accounts router mounted + auth override."""
    from fastapi import FastAPI

    from backend.api.deps import get_current_user
    from backend.api.routes.accounts import router

    app = FastAPI()
    app.include_router(router, prefix="/api/accounts")

    async def _user():
        return {"id": "user-test", "username": "tester"}

    app.dependency_overrides[get_current_user] = _user
    return TestClient(app)


def test_list_accounts_empty(client):
    """GET /api/accounts returns empty list when no accounts exist."""
    with patch("backend.db.accounts.list_accounts", new_callable=AsyncMock) as mock_list:
        mock_list.return_value = []
        resp = client.get("/api/accounts")
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["data"] == []


def test_create_account(client):
    """POST /api/accounts creates a new account."""
    from backend.db.accounts import AccountRow

    mock_account = AccountRow(
        id="acc-1",
        name="Test Account",
        is_active=False,
        created_at="2026-01-01T00:00:00",
        owner_user_id="user-test",
    )

    with patch("backend.db.accounts.create_account", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_account
        resp = client.post("/api/accounts", json={"name": "Test Account", "is_active": False})

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["data"]["name"] == "Test Account"


def test_create_account_empty_name(client):
    """POST /api/accounts with empty name returns validation error."""
    # ValidationError is an APIError(400) but without the error middleware,
    # FastAPI returns 500. Check that the endpoint raises the specific error.
    from backend.api.errors import ValidationError

    with pytest.raises(ValidationError):
        client.post("/api/accounts", json={"name": "  ", "is_active": False})


def test_delete_account(client):
    """DELETE /api/accounts/{id} removes an account."""
    from backend.db.accounts import AccountRow

    owned = AccountRow(
        id="acc-1",
        name="Test",
        is_active=False,
        owner_user_id="user-test",
    )
    with (
        patch(
            "backend.api.account_scope.get_account",
            new_callable=AsyncMock,
            return_value=owned,
        ),
        patch("backend.db.accounts.delete_account", new_callable=AsyncMock) as mock_del,
    ):
        mock_del.return_value = True
        resp = client.delete("/api/accounts/acc-1")

    assert resp.status_code == 200
    assert resp.json()["data"]["deleted"] is True


def test_delete_account_blocks_while_a_workflow_is_running(client):
    """A live run writes new data after the sweep, so erasure must wait."""
    from backend.api.errors import ValidationError
    from backend.db.accounts import AccountRow

    owned = AccountRow(id="acc-1", name="Test", owner_user_id="user-test")
    with (
        patch(
            "backend.api.account_scope.get_account",
            new_callable=AsyncMock,
            return_value=owned,
        ),
        patch("backend.db.pool.is_pool_ready", return_value=True),
        patch(
            "backend.db.workflows.list_workflows",
            new_callable=AsyncMock,
            return_value=([], 1),
        ),
        pytest.raises(ValidationError, match="Cancel it first"),
    ):
        client.delete("/api/accounts/acc-1")


def test_delete_account_runs_account_wide_memory_sweep(client):
    """MemCut #53: an account erasure removes legacy rows too, not just the row."""
    from types import SimpleNamespace

    from langgraph.store.memory import InMemoryStore

    from backend.db.accounts import AccountRow

    store = InMemoryStore()
    store.put(
        ("accounts", "acc-1", "performance_insights"),
        "k1",
        {"insight": "from a run", "source_turn_ids": ["t1"]},
    )
    store.put(
        ("accounts", "acc-1", "strategy_notes"),
        "legacy",
        {"note": "predates the lineage contract"},
    )
    store.put(("accounts", "acc-2", "strategy_notes"), "keep", {"note": "other"})
    client.app.state.graph = SimpleNamespace(store=store)

    owned = AccountRow(
        id="acc-1",
        name="Test",
        is_active=False,
        owner_user_id="user-test",
    )
    with (
        patch(
            "backend.api.account_scope.get_account",
            new_callable=AsyncMock,
            return_value=owned,
        ),
        patch("backend.db.accounts.delete_account", new_callable=AsyncMock, return_value=True),
        patch(
            "backend.db.erasure.list_thread_ids_for_account",
            new_callable=AsyncMock,
            return_value=["t1"],
        ),
    ):
        resp = client.delete("/api/accounts/acc-1")

    assert resp.status_code == 200
    erasure = resp.json()["data"]["erasure"]
    assert erasure["mode"] == "account_sweep"
    assert erasure["deleted_memory_count"] == 2
    assert store.get(("accounts", "acc-1", "performance_insights"), "k1") is None
    assert store.get(("accounts", "acc-1", "strategy_notes"), "legacy") is None
    assert store.get(("accounts", "acc-2", "strategy_notes"), "keep") is not None
