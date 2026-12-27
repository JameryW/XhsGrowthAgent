"""Unit tests for deterministic SchedulerService and Quota governance (M2-5)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from backend.scheduler import JobKind, JobStatus, QuotaPolicy, SchedulerService
from backend.scheduler import store as sched_store


@pytest.fixture(autouse=True)
def _clean_store() -> None:
    sched_store._reset_memory_store()


async def test_idempotent_enqueue_and_budget_pause() -> None:
    calls: list[str] = []

    async def _ok_handler(job):
        calls.append(job.job_id)
        return {"ok": True}

    svc = SchedulerService({JobKind.PUBLISH: _ok_handler})
    now = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)
    j1 = await svc.enqueue(
        person_id="p1",
        owner_user_id="alice",
        kind=JobKind.PUBLISH,
        idempotency_key="same-key",
        run_at=now.isoformat(),
        channel_id="ch_xhs",
        estimated_cost_usd=1.0,
    )
    j2 = await svc.enqueue(
        person_id="p1",
        owner_user_id="alice",
        kind=JobKind.PUBLISH,
        idempotency_key="same-key",
        run_at=now.isoformat(),
        channel_id="ch_xhs",
        estimated_cost_usd=1.0,
    )
    assert j1.job_id == j2.job_id

    await svc.set_quota(
        QuotaPolicy(
            person_id="p1",
            owner_user_id="alice",
            channel_cooldown_seconds=3600,
            daily_publish_limit=2,
            daily_llm_budget_usd=1.5,
        )
    )

    processed = await svc.tick("alice", now=now)
    assert len(processed) == 1
    assert processed[0].status is JobStatus.COMPLETED

    # Enqueue another job exceeding LLM budget -> paused_quota.
    await svc.enqueue(
        person_id="p1",
        owner_user_id="alice",
        kind=JobKind.PUBLISH,
        idempotency_key="second-key",
        run_at=(now + timedelta(seconds=10)).isoformat(),
        channel_id="ch_site",
        estimated_cost_usd=1.0,
    )
    second = await svc.tick("alice", now=now + timedelta(seconds=20))
    assert second[0].status is JobStatus.PAUSED_QUOTA
    assert second[0].last_error == "daily_llm_budget_exceeded"
    assert len(calls) == 1
