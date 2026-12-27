"""API tests for /api/channels/metrics/* routes (M11)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import channels as channel_routes
from backend.db import channel_metrics as cm_db
from backend.db import personal_identity as pi_db


@pytest.fixture(autouse=True)
def _clean_stores() -> None:
    pi_db._reset_memory_store()
    cm_db._reset_memory_store()


def _client(user_id: str) -> TestClient:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(channel_routes.router, prefix="/api/channels")
    app.dependency_overrides[get_current_user] = lambda: {"id": user_id, "username": user_id}
    return TestClient(app)


async def test_metrics_sync_and_snapshot_routes_are_owner_scoped() -> None:
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="own_site",
        account_ref="blog",
        display_name="Blog",
    )
    alice = _client("alice")
    bob = _client("bob")

    synced = alice.post("/api/channels/metrics/sync", json={"limit": 20})
    assert synced.status_code == 200
    summary = synced.json()["data"]
    assert summary["bindings_scanned"] == 1
    assert summary["bindings_synced"] == 1
    assert summary["metrics_with_data"] == 0
    assert len(summary["snapshot_ids"]) == 1

    snapshots = alice.get("/api/channels/metrics/snapshots")
    assert snapshots.status_code == 200
    rows = snapshots.json()["data"]
    assert len(rows) == 1
    assert rows[0]["platform"] == "own_site"
    assert rows[0]["has_data"] is False
    assert rows[0]["impressions"] is None

    filtered = alice.get(
        "/api/channels/metrics/snapshots",
        params={"channel_id": "ch_not_matching"},
    )
    assert filtered.status_code == 200
    assert filtered.json()["data"] == []

    # Bob never sees Alice's snapshots and syncing creates nothing for an empty owner.
    assert bob.get("/api/channels/metrics/snapshots").json()["data"] == []
    bob_sync = bob.post("/api/channels/metrics/sync", json={"limit": 20})
    assert bob_sync.status_code == 200
    assert bob_sync.json()["data"]["bindings_scanned"] == 0
    assert bob_sync.json()["data"]["snapshot_ids"] == []
    assert (
        alice.get("/api/channels/metrics/snapshots").json()["data"][0]["owner_user_id"] == "alice"
    )
