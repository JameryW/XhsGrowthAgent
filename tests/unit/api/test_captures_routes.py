"""Unit tests for /api/captures routes and owner isolation (M1-2)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import captures
from backend.db import captures as captures_db
from backend.db import personal_identity as pi


@pytest.fixture(autouse=True)
def _clean_stores() -> None:
    captures_db._reset_memory_store()
    pi._reset_memory_store()


def _make_client(user_id: str) -> TestClient:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(captures.router, prefix="/api/captures")
    app.dependency_overrides[get_current_user] = lambda: {"id": user_id, "username": user_id}
    return TestClient(app)


def test_capture_lifecycle_and_owner_isolation() -> None:
    alice = _make_client("alice")
    bob = _make_client("bob")

    created = alice.post(
        "/api/captures",
        json={"content": "长期主义原则：先建自有阵地。", "source_kind": "reflection"},
    )
    assert created.status_code == 200
    cid = created.json()["data"]["capture_id"]

    assert bob.get(f"/api/captures/{cid}").status_code == 404
    assert bob.post(f"/api/captures/{cid}/distill").status_code == 404
    assert bob.delete(f"/api/captures/{cid}").status_code == 404

    distilled = alice.post(f"/api/captures/{cid}/distill")
    assert distilled.status_code == 200
    assert distilled.json()["data"]["capture"]["status"] == "distilled"
    assert distilled.json()["data"]["proposal"]["proposal_id"].startswith("capprop_")

    proposals = alice.get("/api/captures/proposals")
    assert proposals.status_code == 200
    assert len(proposals.json()["data"]) == 1

    assert alice.delete(f"/api/captures/{cid}").status_code == 200
