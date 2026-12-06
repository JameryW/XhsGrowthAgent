"""GET /api/system/state-compaction-plan — read-only retention planning."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes.system import router
from backend.db.workflows import WorkflowRow


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/system")
    app.middleware("http")(error_handler_middleware)

    async def _user() -> dict[str, str]:
        return {"id": "u1", "username": "ops"}

    app.dependency_overrides[get_current_user] = _user
    return TestClient(app)


def _rows() -> list[WorkflowRow]:
    now = datetime.now(UTC)
    return [
        WorkflowRow(
            thread_id="fresh",
            status="completed",
            created_at=(now - timedelta(hours=2)).isoformat(),
            updated_at=(now - timedelta(hours=1)).isoformat(),
        ),
        WorkflowRow(
            thread_id="old",
            status="completed",
            created_at=(now - timedelta(days=100)).isoformat(),
            updated_at=(now - timedelta(hours=1)).isoformat(),
        ),
    ]


def test_returns_tier_plan(monkeypatch) -> None:
    monkeypatch.setattr("backend.db.pool.is_pool_ready", lambda: True)
    monkeypatch.setattr(
        "backend.db.workflows.list_workflows",
        AsyncMock(return_value=(_rows(), 2)),
    )

    data = _client().get("/api/system/state-compaction-plan").json()["data"]

    assert data["available"] is True
    assert data["workflow_count"] == 2
    assert data["tier_counts"] == {"hot": 1, "warm": 0, "cold": 1}
    assert data["scanned"] == 2
    assert data["registry_total"] == 2
    assert {plan["thread_id"] for plan in data["plans"]} == {"fresh", "old"}


def test_degrades_when_db_unavailable(monkeypatch) -> None:
    monkeypatch.setattr("backend.db.pool.is_pool_ready", lambda: False)

    data = _client().get("/api/system/state-compaction-plan").json()["data"]

    assert data["available"] is False
    assert data["reason"] == "db_unavailable"


def test_degrades_on_registry_error(monkeypatch) -> None:
    monkeypatch.setattr("backend.db.pool.is_pool_ready", lambda: True)
    monkeypatch.setattr(
        "backend.db.workflows.list_workflows",
        AsyncMock(side_effect=RuntimeError("registry down")),
    )

    data = _client().get("/api/system/state-compaction-plan").json()["data"]

    assert data["available"] is False
    assert data["reason"] == "db_error"


def test_account_and_limit_are_forwarded(monkeypatch) -> None:
    monkeypatch.setattr("backend.db.pool.is_pool_ready", lambda: True)
    mocked = AsyncMock(return_value=([], 0))
    monkeypatch.setattr("backend.db.workflows.list_workflows", mocked)

    _client().get(
        "/api/system/state-compaction-plan",
        params={"account_id": "acc-7", "limit": 10},
    )

    assert mocked.await_args.kwargs["account_id"] == "acc-7"
    assert mocked.await_args.kwargs["limit"] == 10
