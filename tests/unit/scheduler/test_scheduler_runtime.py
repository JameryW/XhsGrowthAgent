"""Tests for the M5 process-wide scheduler runtime and auto periodic reviews."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import scheduler as scheduler_routes
from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import channel_metrics as cm_db
from backend.db import creator_agent as ca_repo_db
from backend.db import growth_scorecard as gs_db
from backend.db import personal_identity as pi_db
from backend.scheduler import JobStatus
from backend.scheduler import runtime as sched_runtime
from backend.scheduler import store as sched_store
from backend.services.capture_service import (
    create_capture,
    distill_pending_captures,
    list_capture_proposals,
)


@pytest.fixture(autouse=True)
def _clean_runtime() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()
    sched_store._reset_memory_store()
    gs_db._reset_memory_store()
    ca_repo_db._reset_memory_store()
    cm_db._reset_memory_store()
    sched_runtime.reset_runtime_service()


async def test_runtime_service_registers_periodic_review_handler() -> None:
    service = sched_runtime.get_runtime_service()
    assert sched_runtime.get_runtime_service() is service
    assert "periodic_review" in service._handlers


async def test_run_once_enqueues_and_executes_weekly_and_monthly_reviews() -> None:
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    now = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)  # Monday, ISO week 53 of 2026

    first = await sched_runtime.run_once(now=now)
    assert first["enqueued"] == 2
    assert first["owners"] == 1
    assert first["processed"] == 2
    assert {job["status"] for job in first["jobs"]} == {JobStatus.COMPLETED.value}

    reviews = await gs_db.list_periodic_reviews("alice")
    assert len(reviews) == 2
    assert {review["period_days"] for review in reviews} == {7, 30}
    assert len(await gs_db.list_scorecard_snapshots("alice")) == 2

    # Same ISO week / month: nothing new is enqueued or executed.
    second = await sched_runtime.run_once(now=now)
    assert second["enqueued"] == 0
    assert second["processed"] == 0
    assert len(await gs_db.list_periodic_reviews("alice")) == 2

    jobs = await sched_store.list_jobs(identity.owner_user_id)
    assert sorted(job.idempotency_key for job in jobs) == [
        "auto_review:monthly:2026-12",
        "auto_review:weekly:2026-W53",
    ]


async def test_next_week_enqueues_a_new_weekly_review_only() -> None:
    await pi_db.ensure_personal_identity_for_owner("alice")
    week_one = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)
    week_two = datetime(2027, 1, 4, 9, 0, tzinfo=UTC)

    await sched_runtime.run_once(now=week_one)
    second = await sched_runtime.run_once(now=week_two)
    assert second["enqueued"] == 2  # new ISO week + new calendar month
    assert len(await gs_db.list_periodic_reviews("alice")) == 4


async def test_run_once_auto_distills_inbox_captures_idempotently() -> None:
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    capture = await create_capture(owner_user_id="alice", content="Daily note to distill.")
    now = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)

    first = await sched_runtime.run_once(now=now)
    assert first["enqueued"] == 3  # weekly review + monthly review + capture digest
    assert first["processed"] == 3
    jobs = await sched_store.list_jobs(identity.owner_user_id)
    digest_job = next(
        job for job in jobs if job.idempotency_key == "auto_capture_digest:2026-12-28"
    )
    assert digest_job.status is JobStatus.COMPLETED
    assert digest_job.result["distilled"] == 1
    assert digest_job.result["capture_ids"] == [capture.capture_id]

    from backend.db.captures import get_capture_item

    updated = await get_capture_item(capture.capture_id, owner_user_id="alice")
    assert updated is not None and updated.status.value == "distilled"
    assert len(await list_capture_proposals("alice")) == 1

    second = await sched_runtime.run_once(now=now)
    assert second["enqueued"] == 0
    assert second["processed"] == 0
    assert len(await list_capture_proposals("alice")) == 1


async def test_distill_pending_captures_is_bounded_and_reports_progress() -> None:
    await pi_db.ensure_personal_identity_for_owner("alice")
    await create_capture(owner_user_id="alice", content="First note.")
    await create_capture(owner_user_id="alice", content="Second note.")

    result = await distill_pending_captures("alice", limit=1)
    assert result["distilled"] == 1
    assert result["scanned"] == 1
    assert result["limited"] is True
    assert result["proposal_ids"][0].startswith("capprop_")

    remaining = await distill_pending_captures("alice", limit=10)
    assert remaining["distilled"] == 1
    assert remaining["limited"] is False


async def test_manual_tick_route_dispatches_registered_handler() -> None:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(scheduler_routes.router, prefix="/api/scheduler")
    app.dependency_overrides[get_current_user] = lambda: {"id": "alice", "username": "alice"}
    await pi_db.ensure_personal_identity_for_owner("alice")

    with TestClient(app) as client:
        created = client.post(
            "/api/scheduler/jobs",
            json={
                "kind": "periodic_review",
                "idempotency_key": "manual-review-1",
                "payload": {"period_days": 7},
            },
        )
        assert created.status_code == 200
        ticked = client.post("/api/scheduler/tick")
        assert ticked.status_code == 200
        jobs = ticked.json()["data"]
        assert len(jobs) == 1
        assert jobs[0]["status"] == "completed"
        assert jobs[0]["result"]["review_id"].startswith("rev_")


def test_tick_seconds_env_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XHS_SCHEDULER_TICK_SECONDS", raising=False)
    assert sched_runtime.scheduler_tick_seconds() == 60.0

    monkeypatch.setenv("XHS_SCHEDULER_TICK_SECONDS", "0")
    assert sched_runtime.scheduler_tick_seconds() == 0.0

    monkeypatch.setenv("XHS_SCHEDULER_TICK_SECONDS", "0.1")
    assert sched_runtime.scheduler_tick_seconds() == 5.0

    monkeypatch.setenv("XHS_SCHEDULER_TICK_SECONDS", "99999")
    assert sched_runtime.scheduler_tick_seconds() == 3600.0

    monkeypatch.setenv("XHS_SCHEDULER_TICK_SECONDS", "not-a-number")
    assert sched_runtime.scheduler_tick_seconds() == 60.0


async def test_start_stop_runtime_respects_disabled_knob(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = FastAPI()
    monkeypatch.setenv("XHS_SCHEDULER_TICK_SECONDS", "0")
    assert sched_runtime.start_scheduler_runtime(app) is None
    assert app.state.personal_growth_scheduler_status["enabled"] is False

    monkeypatch.setenv("XHS_SCHEDULER_TICK_SECONDS", "60")
    task = sched_runtime.start_scheduler_runtime(app)
    assert task is not None
    assert app.state.personal_growth_scheduler is task
    assert app.state.personal_growth_scheduler_status == {
        "enabled": True,
        "interval_seconds": 60.0,
    }
    await sched_runtime.stop_scheduler_runtime(task)
    assert task.cancelled()

    # Stopping None is a no-op.
    await sched_runtime.stop_scheduler_runtime(None)
    assert sched_runtime.runtime_snapshot()["service_initialized"] is False
