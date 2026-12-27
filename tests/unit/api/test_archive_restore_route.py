"""API tests for POST /api/personal/archive/restore (M8)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import personal as personal_routes
from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import creator_agent as ca_repo_db
from backend.db import growth_scorecard as gs_db
from backend.db import personal_identity as pi_db
from backend.scheduler import store as sched_store
from backend.services.capture_service import create_capture, distill_capture


def _reset_all() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()
    sched_store._reset_memory_store()
    gs_db._reset_memory_store()
    ca_repo_db._reset_memory_store()


@pytest.fixture(autouse=True)
def _clean() -> None:
    _reset_all()


def _client(user_id: str = "alice") -> TestClient:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(personal_routes.router, prefix="/api/personal")
    app.dependency_overrides[get_current_user] = lambda: {"id": user_id, "username": user_id}
    return TestClient(app)


async def test_archive_export_restore_dry_run_confirm_and_tamper_rejection() -> None:
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    await pi_db.bind_channel(
        identity.person_id, "alice", platform="own_site", account_ref="blog", display_name="Blog"
    )
    capture = await create_capture(owner_user_id="alice", content="Restore route note.")
    await distill_capture(capture.capture_id, owner_user_id="alice")

    alice = _client("alice")
    exported = alice.post("/api/personal/archive/export")
    assert exported.status_code == 200
    data = exported.json()["data"]
    archive = data["archive"]
    assert data["verification"]["valid"] is True
    assert archive["manifest"]["format_version"] == 2

    _reset_all()

    dry = alice.post(
        "/api/personal/archive/restore",
        json={"archive": archive, "dry_run": True},
    )
    assert dry.status_code == 200
    dry_data = dry.json()["data"]
    assert dry_data["dry_run"] is True
    assert dry_data["captures"]["restored"] == 1
    assert dry_data["channels"]["restored"] == 1
    assert await pi_db.get_personal_identity_by_owner("alice") is None

    confirmed = alice.post(
        "/api/personal/archive/restore",
        json={"archive": archive, "dry_run": False},
    )
    assert confirmed.status_code == 200
    restored = confirmed.json()["data"]
    assert restored["dry_run"] is False
    assert restored["identity"]["created"] is True
    assert restored["captures"]["restored"] == 1
    restored_identity = await pi_db.get_personal_identity_by_owner("alice")
    assert restored_identity is not None
    assert (
        len(await pi_db.list_channel_bindings(restored_identity.person_id, owner_user_id="alice"))
        == 1
    )
    restored_capture = await cap_db.get_capture_item(capture.capture_id, owner_user_id="alice")
    assert restored_capture is not None and restored_capture.content == "Restore route note."

    again = alice.post(
        "/api/personal/archive/restore",
        json={"archive": archive, "dry_run": False},
    )
    assert again.status_code == 200
    again_data = again.json()["data"]
    assert again_data["captures"]["restored"] == 0
    assert again_data["captures"]["skipped_existing"] == 1

    tampered = dict(archive)
    tampered["files"] = {
        **archive["files"],
        "captures.jsonl": archive["files"]["captures.jsonl"] + " ",
    }
    rejected = alice.post(
        "/api/personal/archive/restore",
        json={"archive": tampered, "dry_run": False},
    )
    assert rejected.status_code == 400
    assert rejected.json()["error"]["code"] == "ERROR_VALIDATION"
