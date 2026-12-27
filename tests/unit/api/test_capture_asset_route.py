"""API tests for POST /api/captures/{id}/canonical-asset (M14)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import captures as captures_routes
from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import personal_identity as pi_db


@pytest.fixture(autouse=True)
def _clean_stores() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()


def _client(user_id: str = "alice") -> TestClient:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(captures_routes.router, prefix="/api/captures")
    app.dependency_overrides[get_current_user] = lambda: {"id": user_id, "username": user_id}
    return TestClient(app)


async def test_capture_canonical_asset_route() -> None:
    alice = _client("alice")
    bob = _client("bob")
    created = alice.post(
        "/api/captures",
        json={"content": "Build a canonical idea before adapting channels.", "tags": ["growth"]},
    )
    capture_id = created.json()["data"]["capture_id"]

    undistilled = alice.post(f"/api/captures/{capture_id}/canonical-asset")
    assert undistilled.status_code == 400

    distilled = alice.post(f"/api/captures/{capture_id}/distill")
    assert distilled.status_code == 200

    asset_resp = alice.post(f"/api/captures/{capture_id}/canonical-asset")
    assert asset_resp.status_code == 200
    asset = asset_resp.json()["data"]
    assert asset["source_capture_ids"] == [capture_id]
    assert asset["thesis"]
    assert asset["owner_user_id"] == "alice"
    assert asset["structured_body"]["key_points"]

    assert bob.post(f"/api/captures/{capture_id}/canonical-asset").status_code == 404
    assert alice.post("/api/captures/cap_missing/canonical-asset").status_code == 404
    assert await ca_db.list_canonical_assets("bob") == []
