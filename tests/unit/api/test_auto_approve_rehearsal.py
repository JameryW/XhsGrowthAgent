"""GET /api/system/auto-approve-rehearsal — read-only #97 evidence."""

from __future__ import annotations

from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes.system import router


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/system")
    app.middleware("http")(error_handler_middleware)

    async def _user() -> dict[str, str]:
        return {"id": "u1", "username": "ops"}

    app.dependency_overrides[get_current_user] = _user
    return TestClient(app)


def test_reports_paired_rehearsal(monkeypatch) -> None:
    monkeypatch.setattr("backend.db.pool.is_pool_ready", lambda: True)
    events = [{"thread_id": "t1", "decision": "approved"}] * 20
    monkeypatch.setattr(
        "backend.db.workflow_events.recent_events",
        AsyncMock(return_value=events),
    )
    monkeypatch.setattr(
        "backend.db.evaluator_config.fetch_latest_evaluator_decisions",
        AsyncMock(return_value={f"t{i}": "approved" for i in range(20)}),
    )

    data = _client().get("/api/system/auto-approve-rehearsal").json()["data"]

    assert data["available"] is True
    assert data["review_events"] == 20
    assert data["paired"] == 20
    assert data["rehearsal"]["samples"] == 20


def test_degrades_when_db_unavailable(monkeypatch) -> None:
    monkeypatch.setattr("backend.db.pool.is_pool_ready", lambda: False)

    data = _client().get("/api/system/auto-approve-rehearsal").json()["data"]

    assert data["available"] is False
    assert data["reason"] == "db_unavailable"


def test_reports_insufficient_samples(monkeypatch) -> None:
    monkeypatch.setattr("backend.db.pool.is_pool_ready", lambda: True)
    monkeypatch.setattr(
        "backend.db.workflow_events.recent_events",
        AsyncMock(return_value=[{"thread_id": "t1", "decision": "approved"}]),
    )
    monkeypatch.setattr(
        "backend.db.evaluator_config.fetch_latest_evaluator_decisions",
        AsyncMock(return_value={"t1": "approved"}),
    )

    data = _client().get("/api/system/auto-approve-rehearsal").json()["data"]

    assert data["available"] is True
    assert data["paired"] == 1
    assert data["rehearsal"]["promote"] is False
    assert data["rehearsal"]["reasons"] == ["insufficient_samples"]
