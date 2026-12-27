"""Reliability tests for scheduler leases and quota-paused retry (M6-1)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from backend.scheduler import JobKind, JobStatus, QuotaPolicy, SchedulerService
from backend.scheduler import store as sched_store


@pytest.fixture(autouse=True)
def _clean_store() -> None:
    sched_store._reset_memory_store()


def _now() -> datetime:
    return datetime(2026, 12, 28, 9, 0, tzinfo=UTC)


async def test_expired_lease_is_reclaimed_and_executed() -> None:
    calls: list[str] = []

    async def handler(job):
        calls.append(job.job_id)
        return {"ok": True}

    svc = SchedulerService({JobKind.PERIODIC_REVIEW: handler})
    now = _now()
    job = await svc.enqueue(
        person_id="p1",
        owner_user_id="alice",
        kind=JobKind.PERIODIC_REVIEW,
        idempotency_key="lease-expired",
        run_at=now.isoformat(),
    )
    stale = job.model_copy(
        update={
            "status": JobStatus.LEASED,
            "lease_owner": "dead-worker",
            "lease_expires_at": (now - timedelta(seconds=30)).isoformat(),
        }
    )
    await sched_store.save_job(stale)

    processed = await svc.tick("alice", now=now)
    assert len(processed) == 1
    assert processed[0].job_id == job.job_id
    assert processed[0].status is JobStatus.COMPLETED
    assert calls == [job.job_id]


async def test_active_lease_is_not_reclaimed() -> None:
    calls: list[str] = []

    async def handler(job):
        calls.append(job.job_id)
        return {"ok": True}

    svc = SchedulerService({JobKind.PERIODIC_REVIEW: handler})
    now = _now()
    job = await svc.enqueue(
        person_id="p1",
        owner_user_id="alice",
        kind=JobKind.PERIODIC_REVIEW,
        idempotency_key="lease-active",
        run_at=now.isoformat(),
    )
    await sched_store.save_job(
        job.model_copy(
            update={
                "status": JobStatus.LEASED,
                "lease_owner": "live-worker",
                "lease_expires_at": (now + timedelta(seconds=60)).isoformat(),
            }
        )
    )

    processed = await svc.tick("alice", now=now)
    assert processed == []
    assert calls == []
    stored = await sched_store.get_job(job.job_id, owner_user_id="alice")
    assert stored is not None and stored.status is JobStatus.LEASED


async def test_paused_quota_job_auto_resumes_after_retry_window() -> None:
    calls: list[str] = []

    async def handler(job):
        calls.append(job.job_id)
        return {"ok": True}

    svc = SchedulerService({JobKind.PUBLISH: handler})
    now = _now()
    await svc.set_quota(
        QuotaPolicy(
            person_id="p1",
            owner_user_id="alice",
            daily_publish_limit=1,
            daily_llm_budget_usd=10.0,
        )
    )
    first = await svc.enqueue(
        person_id="p1",
        owner_user_id="alice",
        kind=JobKind.PUBLISH,
        idempotency_key="pub-1",
        run_at=now.isoformat(),
        channel_id="ch1",
    )
    assert (await svc.tick("alice", now=now))[0].status is JobStatus.COMPLETED

    second = await svc.enqueue(
        person_id="p1",
        owner_user_id="alice",
        kind=JobKind.PUBLISH,
        idempotency_key="pub-2",
        run_at=(now + timedelta(seconds=1)).isoformat(),
        channel_id="ch2",
    )
    paused = await svc.tick("alice", now=now + timedelta(seconds=5))
    assert len(paused) == 1
    assert paused[0].status is JobStatus.PAUSED_QUOTA
    assert paused[0].last_error == "daily_publish_limit_exceeded"
    assert paused[0].next_attempt_at

    # Not due yet: tick returns nothing and does not call the handler again.
    assert await svc.tick("alice", now=now + timedelta(seconds=10)) == []
    assert calls == [first.job_id]

    # The owner is still listed while quota-paused so the runtime loop keeps
    # visiting it; next day the daily limit resets and the job resumes.
    assert "alice" in await sched_store.list_queued_owner_ids()
    resumed = await svc.tick("alice", now=now + timedelta(days=1))
    assert len(resumed) == 1
    assert resumed[0].job_id == second.job_id
    assert resumed[0].status is JobStatus.COMPLETED
    assert calls == [first.job_id, second.job_id]
