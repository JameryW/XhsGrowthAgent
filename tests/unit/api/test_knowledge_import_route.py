"""API tests for /api/channels/bindings/{id}/import-knowledge (M9)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import channels as channel_routes
from backend.db import captures as cap_db
from backend.db import personal_identity as pi_db


@pytest.fixture(autouse=True)
def _clean_stores() -> None:
    cap_db._reset_memory_store()
    pi_db._reset_memory_store()


def _client(user_id: str = "alice") -> TestClient:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(channel_routes.router, prefix="/api/channels")
    app.dependency_overrides[get_current_user] = lambda: {"id": user_id, "username": user_id}
    return TestClient(app)


async def test_import_knowledge_route_owner_isolation_and_validation(tmp_path: Path) -> None:
    (tmp_path / "note.md").write_text("# Route Note\n\nBody from vault.\n", encoding="utf-8")
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    binding = await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="obsidian",
        account_ref="vault",
        display_name="Vault",
        config={"source_dir": str(tmp_path)},
    )
    no_dir = await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="github",
        account_ref="repo",
        display_name="Repo",
    )
    site = await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="own_site",
        account_ref="blog",
        display_name="Blog",
    )

    alice = _client("alice")
    first = alice.post(
        f"/api/channels/bindings/{binding.channel_id}/import-knowledge",
        json={"limit": 10},
    )
    assert first.status_code == 200
    data = first.json()["data"]
    assert data["platform"] == "obsidian"
    assert data["created"] == 1
    assert data["skipped_existing"] == 0
    assert len(data["capture_ids"]) == 1

    second = alice.post(
        f"/api/channels/bindings/{binding.channel_id}/import-knowledge",
        json={"limit": 10},
    )
    assert second.status_code == 200
    assert second.json()["data"]["created"] == 0
    assert second.json()["data"]["skipped_existing"] == 1

    # Cross-owner access is hidden as 404.
    bob = _client("bob")
    assert (
        bob.post(
            f"/api/channels/bindings/{binding.channel_id}/import-knowledge",
            json={"limit": 10},
        ).status_code
        == 404
    )
    assert (
        alice.post(
            f"/api/channels/bindings/{no_dir.channel_id}/import-knowledge",
            json={"limit": 10},
        ).status_code
        == 400
    )
    assert (
        alice.post(
            f"/api/channels/bindings/{site.channel_id}/import-knowledge",
            json={"limit": 10},
        ).status_code
        == 400
    )
    assert (
        alice.post(
            "/api/channels/bindings/ch_missing/import-knowledge",
            json={"limit": 10},
        ).status_code
        == 404
    )
