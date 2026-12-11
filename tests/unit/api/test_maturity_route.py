"""GET /api/system/maturity — read-only ledger-rollout scorecard."""

from __future__ import annotations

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


def test_reports_landed_and_planned_counts() -> None:
    data = _client().get("/api/system/maturity").json()["data"]

    assert data["landed_count"] == 18
    assert data["planned_count"] == 33
    assert data["gates_measured"] is False
    assert data["missing_modules"] == []
    assert data["scorecard"]["layers"]


def test_generated_at_is_present() -> None:
    data = _client().get("/api/system/maturity").json()["data"]

    assert data["generated_at"]
