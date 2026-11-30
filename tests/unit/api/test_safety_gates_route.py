"""GET /api/system/safety-gates — opt-in gate inventory + recent refusals."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.db.workflow_events import _reset_memory_store, append_events


@pytest.fixture(autouse=True)
def _reset_events(monkeypatch):
    monkeypatch.setattr("backend.db.workflow_events.is_pool_ready", lambda: False)
    _reset_memory_store()
    for env in ("XHS_JEV_GATE", "XHS_CLAIM_AUDIT", "XHS_REPLY_GUARD"):
        monkeypatch.delenv(env, raising=False)
    yield
    _reset_memory_store()


@pytest.fixture
def client(monkeypatch):
    from backend.api.deps import get_current_user

    app.dependency_overrides[get_current_user] = lambda: {"id": "u1", "username": "ops"}
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_lists_every_gate_without_values(client):
    resp = client.get("/api/system/safety-gates")

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["total"] == len(data["gates"])
    assert data["enabled"] == sum(1 for gate in data["gates"] if gate["enabled"])
    jev = next(gate for gate in data["gates"] if gate["key"] == "jev_gate")
    assert jev["env"] == "XHS_JEV_GATE"
    assert jev["enabled"] is False
    assert set(jev) == {"key", "env", "category", "description", "enabled"}


def test_reflects_enabled_switches(client, monkeypatch):
    monkeypatch.setenv("XHS_JEV_GATE", "1")
    monkeypatch.setenv("XHS_CLAIM_AUDIT", "true")

    data = client.get("/api/system/safety-gates").json()["data"]

    enabled = {gate["key"] for gate in data["gates"] if gate["enabled"]}
    assert {"jev_gate", "claim_audit"} <= enabled


def test_recent_refusals_count_by_reason(client):
    now = datetime.now(UTC)
    asyncio.run(
        append_events(
            "t1",
            [
                {
                    "kind": "publish_refused",
                    "reason": "jev_gate_blocked",
                    "timestamp": (now - timedelta(hours=1)).isoformat(),
                },
                {
                    "kind": "publish_refused",
                    "reason": "matrix_collision",
                    "timestamp": (now - timedelta(hours=2)).isoformat(),
                },
                {
                    "kind": "publish_blocked",
                    "reason": "not_a_refusal",
                    "timestamp": (now - timedelta(hours=1)).isoformat(),
                },
            ],
        )
    )

    data = client.get("/api/system/safety-gates").json()["data"]

    assert data["recent_refusals"]["window_hours"] == 24.0
    assert data["recent_refusals"]["total"] == 2
    assert data["recent_refusals"]["counts"] == {
        "jev_gate_blocked": 1,
        "matrix_collision": 1,
    }


def test_window_can_be_narrowed(client):
    now = datetime.now(UTC)
    asyncio.run(
        append_events(
            "t1",
            [
                {
                    "kind": "publish_refused",
                    "reason": "old",
                    "timestamp": (now - timedelta(hours=10)).isoformat(),
                }
            ],
        )
    )

    data = client.get("/api/system/safety-gates", params={"window_hours": 1}).json()["data"]

    assert data["recent_refusals"]["total"] == 0
