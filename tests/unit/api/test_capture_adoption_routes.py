"""API tests for POST /api/captures/{id}/adopt (M7-1)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import captures as captures_routes
from backend.db import captures as caps_db
from backend.db import creator_agent as ca_repo_db
from backend.services.capture_service import create_capture, distill_capture
from backend.services.proposal_adoption import adopt_capture_proposal  # noqa: F401


@pytest.fixture(autouse=True)
def _clean_stores(monkeypatch: pytest.MonkeyPatch) -> None:
    caps_db._reset_memory_store()
    ca_repo_db._reset_memory_store()

    async def _owned(_user_id: str, _account_id: str):
        return object()

    monkeypatch.setattr(captures_routes, "require_owned_account", _owned)


def _client(user_id: str) -> TestClient:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(captures_routes.router, prefix="/api/captures")
    app.dependency_overrides[get_current_user] = lambda: {"id": user_id, "username": user_id}
    return TestClient(app)


async def _seed_model() -> None:
    from backend.creator_agent import CreatorModelDefinition, CreatorModelStore
    from backend.db.creator_agent import DurableCreatorAgentRepository

    await CreatorModelStore(DurableCreatorAgentRepository()).save(
        "acc-1",
        CreatorModelDefinition(identity_summary="Builder"),
        expected_revision=0,
    )


async def test_adopt_route_creates_revision_and_maps_errors() -> None:
    await _seed_model()
    capture = await create_capture(owner_user_id="alice", content="Adoption route evidence.")
    await distill_capture(capture.capture_id, owner_user_id="alice")

    alice = _client("alice")
    adopted = alice.post(
        f"/api/captures/{capture.capture_id}/adopt",
        json={"account_id": "acc-1", "expected_revision": 1},
    )
    assert adopted.status_code == 200
    data = adopted.json()["data"]
    assert data["adopted"] is True
    assert data["revision"] == 2
    assert f"ev_cap_{capture.capture_id}" in [ev["evidence_id"] for ev in data["model"]["evidence"]]

    # Stale expected_revision maps to the API conflict envelope.
    stale = alice.post(
        f"/api/captures/{capture.capture_id}/adopt",
        json={"account_id": "acc-1", "expected_revision": 1},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "ERROR_CREATOR_MODEL_REVISION_CONFLICT"

    # Foreign owner cannot see the capture (even though the account guard stub passed).
    bob = _client("bob")
    assert (
        bob.post(
            f"/api/captures/{capture.capture_id}/adopt",
            json={"account_id": "acc-1", "expected_revision": 2},
        ).status_code
        == 404
    )

    raw = await create_capture(owner_user_id="alice", content="Not distilled yet.")
    undistilled = alice.post(
        f"/api/captures/{raw.capture_id}/adopt",
        json={"account_id": "acc-1", "expected_revision": 2},
    )
    assert undistilled.status_code == 400

    no_model = alice.post(
        f"/api/captures/{capture.capture_id}/adopt",
        json={"account_id": "acc-none", "expected_revision": 0},
    )
    assert no_model.status_code == 404
    assert no_model.json()["error"]["code"] == "ERROR_CREATOR_MODEL_NOT_FOUND"
