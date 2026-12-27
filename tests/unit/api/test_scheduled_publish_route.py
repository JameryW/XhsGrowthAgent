"""API tests for POST /api/channels/runs/{run_id}/schedule (M10)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import channels as channel_routes
from backend.db import canonical_assets as ca_db
from backend.db import personal_identity as pi_db
from backend.scheduler import JobStatus
from backend.scheduler import store as sched_store
from backend.services.canonical_asset_service import adapt_asset_parallel, create_canonical_asset
from backend.services.effect_ledger_runtime import reset_shared_effect_store


@pytest.fixture(autouse=True)
def _clean_state() -> None:
    ca_db._reset_memory_store()
    pi_db._reset_memory_store()
    sched_store._reset_memory_store()
    reset_shared_effect_store()
    from backend.scheduler.runtime import reset_runtime_service

    reset_runtime_service()


def _client(user_id: str = "alice") -> TestClient:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(channel_routes.router, prefix="/api/channels")
    app.dependency_overrides[get_current_user] = lambda: {"id": user_id, "username": user_id}
    return TestClient(app)


async def test_schedule_publish_route_guards_approval_idempotency_and_owner(tmp_path) -> None:
    from backend.scheduler.runtime import get_runtime_service

    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    binding = await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="own_site",
        account_ref="blog",
        display_name="Blog",
        config={"export_dir": str(tmp_path)},
    )
    asset = await create_canonical_asset(owner_user_id="alice", thesis="Route schedule")
    run = (await adapt_asset_parallel(asset, [binding]))[0]

    alice = _client("alice")
    # Unapproved run cannot be scheduled.
    denied = alice.post(f"/api/channels/runs/{run.run_id}/schedule", json={})
    assert denied.status_code == 409
    assert denied.json()["error"]["code"] == "ERROR_CREATOR_ACTION_EXECUTION_NOT_ALLOWED"

    approved = alice.post(
        f"/api/channels/runs/{run.run_id}/approve",
        json={"approved": True, "review_note": "ready"},
    )
    assert approved.status_code == 200
    assert approved.json()["data"]["status"] == "approved"

    bad_time = alice.post(
        f"/api/channels/runs/{run.run_id}/schedule",
        json={"run_at": "not-a-timestamp"},
    )
    assert bad_time.status_code == 400

    scheduled = alice.post(
        f"/api/channels/runs/{run.run_id}/schedule",
        json={"idempotency_key": "sched-run-1", "dry_run": False},
    )
    assert scheduled.status_code == 200
    job = scheduled.json()["data"]
    assert job["kind"] == "publish"
    assert job["status"] == "queued"
    assert job["payload"] == {"run_id": run.run_id, "dry_run": False}
    assert job["channel_id"] == binding.channel_id

    # Same idempotency key returns the same job.
    again = alice.post(
        f"/api/channels/runs/{run.run_id}/schedule",
        json={"idempotency_key": "sched-run-1"},
    )
    assert again.status_code == 200
    assert again.json()["data"]["job_id"] == job["job_id"]

    # A different owner cannot see or schedule the run.
    bob = _client("bob")
    assert bob.post(f"/api/channels/runs/{run.run_id}/schedule", json={}).status_code == 404

    processed = await get_runtime_service().tick("alice")
    assert len(processed) == 1 and processed[0].status is JobStatus.COMPLETED
    assert processed[0].result["status"] == "published"
    file_path = next(tmp_path.glob("*.md"))
    assert file_path.is_file()

    runs = alice.get(f"/api/channels/assets/{asset.asset_id}/runs")
    assert runs.status_code == 200
    published = runs.json()["data"][0]
    assert published["run_id"] == run.run_id
    assert published["status"] == "published"

    # Once published, scheduling is refused until reconciled/reset explicitly.
    post_publish = alice.post(
        f"/api/channels/runs/{run.run_id}/schedule",
        json={"idempotency_key": "sched-run-2"},
    )
    assert post_publish.status_code == 409


async def test_schedule_publish_route_accepts_future_iso_time(tmp_path) -> None:
    from backend.scheduler.runtime import get_runtime_service

    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    binding = await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="own_site",
        account_ref="blog",
        display_name="Blog",
        config={"export_dir": str(tmp_path)},
    )
    asset = await create_canonical_asset(owner_user_id="alice", thesis="Scheduled later")
    run = (await adapt_asset_parallel(asset, [binding]))[0]
    await ca_db.update_distribution_run(run.run_id, owner_user_id="alice", status="approved")

    alice = _client("alice")
    scheduled = alice.post(
        f"/api/channels/runs/{run.run_id}/schedule",
        json={"run_at": "2030-01-01T00:00:00+08:00", "idempotency_key": "future-1"},
    )
    assert scheduled.status_code == 200
    job = scheduled.json()["data"]
    assert job["run_at"] == "2029-12-31T16:00:00+00:00"
    # Not due yet: tick leaves it queued.
    processed = await get_runtime_service().tick("alice")
    assert processed == []
    stored = await sched_store.get_job(job["job_id"], owner_user_id="alice")
    assert stored is not None and stored.status is JobStatus.QUEUED
