"""GET /api/system/maturity — read-only ledger-rollout scorecard."""

from __future__ import annotations

import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes.system import router
from backend.db.workflow_events import _reset_memory_store, append_events


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/system")
    app.middleware("http")(error_handler_middleware)

    async def _user() -> dict[str, str]:
        return {"id": "u1", "username": "ops"}

    app.dependency_overrides[get_current_user] = _user
    return TestClient(app)


@pytest.fixture(autouse=True)
def _memory_events(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("backend.db.workflow_events.is_pool_ready", lambda: False)
    _reset_memory_store()
    yield
    _reset_memory_store()


def test_reports_landed_and_planned_counts() -> None:
    data = _client().get("/api/system/maturity").json()["data"]

    assert data["landed_count"] == 19
    assert data["planned_count"] == 33
    assert data["gates_measured"] is False
    assert data["measured_gates"] == []
    assert data["gates_total"] == 9
    assert data["missing_modules"] == []
    assert data["scorecard"]["layers"]


def test_human_wait_telemetry_measures_the_layer5_gate() -> None:
    asyncio.run(
        append_events(
            "thread-mm-route",
            [
                {"kind": "human_wait", "wait_seconds": 600.0, "gate": "review_gate"},
                {"kind": "human_wait", "wait_seconds": 1800.0, "gate": "review_gate"},
            ],
        )
    )

    data = _client().get("/api/system/maturity").json()["data"]

    assert data["gates_measured"] is False  # aoi_trend still unmeasured
    assert data["measured_gates"] == [
        {"layer": "layer5", "metric": "human_minutes", "value": 20.0, "passed": True}
    ]
    layer5 = data["scorecard"]["layers"][4]
    gate = next(item for item in layer5["gates"] if item["metric"] == "human_minutes")
    assert gate == {"metric": "human_minutes", "value": 20.0, "passed": True, "measured": True}


def test_generated_at_is_present() -> None:
    data = _client().get("/api/system/maturity").json()["data"]

    assert data["generated_at"]
