"""Deterministic SchedulerService with leases, cooldowns, and budget ceilings (M2-5)."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from backend.scheduler.models import (
    JobKind,
    JobStatus,
    QuotaPolicy,
    QuotaUsage,
    QuotaVerdict,
    ScheduledJob,
)
from backend.scheduler.store import (
    get_job,
    get_quota_policy,
    insert_job,
    list_jobs,
    save_job,
    upsert_quota_policy,
)

__all__ = ["JobHandler", "SchedulerService", "evaluate_quota"]

JobHandler = Callable[[ScheduledJob], Awaitable[dict[str, Any]]]


def _parse_iso(value: str) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _retry_at(current: datetime, retry_after_seconds: int) -> str:
    delay = max(1, int(retry_after_seconds or 1))
    return (current + timedelta(seconds=delay)).isoformat()


def evaluate_quota(
    job: ScheduledJob,
    policy: QuotaPolicy,
    usage: QuotaUsage,
    *,
    now: datetime | None = None,
) -> QuotaVerdict:
    """Deterministically enforce concurrency, cooldown, daily caps, and LLM budget."""
    current = (now or datetime.now(UTC)).astimezone(UTC)

    if usage.active_leases >= policy.max_concurrent_jobs:
        return QuotaVerdict(
            allowed=False,
            reason="max_concurrent_jobs_exceeded",
            retry_after_seconds=60,
        )

    if job.estimated_cost_usd > 0 and (
        usage.llm_spend_today_usd + job.estimated_cost_usd > policy.daily_llm_budget_usd
    ):
        return QuotaVerdict(
            allowed=False,
            reason="daily_llm_budget_exceeded",
            retry_after_seconds=3600,
        )

    if job.kind is JobKind.PUBLISH:
        if usage.publishes_today >= policy.daily_publish_limit:
            return QuotaVerdict(
                allowed=False,
                reason="daily_publish_limit_exceeded",
                retry_after_seconds=3600,
            )
        if job.channel_id and policy.channel_cooldown_seconds > 0:
            last_raw = usage.last_channel_publish_at.get(job.channel_id, "")
            last_dt = _parse_iso(last_raw)
            if last_dt is not None:
                elapsed = (current - last_dt).total_seconds()
                if elapsed < policy.channel_cooldown_seconds:
                    remaining = max(1, int(policy.channel_cooldown_seconds - elapsed))
                    return QuotaVerdict(
                        allowed=False,
                        reason="channel_cooldown_active",
                        retry_after_seconds=remaining,
                    )

    if job.outreach_units > 0 and (
        usage.outreach_today + job.outreach_units > policy.daily_outreach_limit
    ):
        return QuotaVerdict(
            allowed=False,
            reason="daily_outreach_limit_exceeded",
            retry_after_seconds=3600,
        )

    return QuotaVerdict(allowed=True)


class SchedulerService:
    """In-process persistent job queue with lease guards and quota enforcement."""

    def __init__(self, handlers: Mapping[JobKind, JobHandler] | None = None) -> None:
        self._handlers: dict[JobKind, JobHandler] = dict(handlers or {})

    def register_handler(self, kind: JobKind, handler: JobHandler) -> None:
        self._handlers[kind] = handler

    async def enqueue(
        self,
        *,
        person_id: str,
        owner_user_id: str,
        kind: JobKind,
        idempotency_key: str,
        run_at: str | None = None,
        channel_id: str = "",
        estimated_cost_usd: float = 0.0,
        outreach_units: int = 0,
        payload: Mapping[str, Any] | None = None,
    ) -> ScheduledJob:
        now = datetime.now(UTC).isoformat()
        job = ScheduledJob(
            job_id=f"job_{uuid.uuid4().hex[:16]}",
            person_id=person_id,
            owner_user_id=owner_user_id,
            channel_id=channel_id,
            kind=kind,
            idempotency_key=idempotency_key,
            run_at=run_at or now,
            estimated_cost_usd=max(0.0, float(estimated_cost_usd)),
            outreach_units=max(0, int(outreach_units)),
            payload=dict(payload or {}),
            created_at=now,
            updated_at=now,
        )
        return await insert_job(job)

    async def cancel(self, job_id: str, *, owner_user_id: str) -> ScheduledJob | None:
        job = await get_job(job_id, owner_user_id=owner_user_id)
        if job is None:
            return None
        if job.status in {JobStatus.COMPLETED, JobStatus.CANCELLED}:
            return job
        return await save_job(job.model_copy(update={"status": JobStatus.CANCELLED}))

    async def get_quota(self, person_id: str, *, owner_user_id: str) -> QuotaPolicy:
        return await get_quota_policy(person_id, owner_user_id=owner_user_id)

    async def set_quota(self, policy: QuotaPolicy) -> QuotaPolicy:
        return await upsert_quota_policy(policy)

    async def compute_usage(self, owner_user_id: str, *, now: datetime | None = None) -> QuotaUsage:
        current = (now or datetime.now(UTC)).astimezone(UTC)
        day_prefix = current.date().isoformat()
        jobs = await list_jobs(owner_user_id, limit=200)
        publishes = 0
        outreach = 0
        spend = 0.0
        active_leases = 0
        last_channel_pub: dict[str, str] = {}

        for job in jobs:
            if job.status is JobStatus.LEASED:
                exp = _parse_iso(job.lease_expires_at)
                if exp is None or exp > current:
                    active_leases += 1
            if job.updated_at.startswith(day_prefix) and job.status is JobStatus.COMPLETED:
                spend += job.estimated_cost_usd
                outreach += job.outreach_units
                if job.kind is JobKind.PUBLISH:
                    publishes += 1
                    if job.channel_id:
                        prev = last_channel_pub.get(job.channel_id, "")
                        if job.updated_at > prev:
                            last_channel_pub[job.channel_id] = job.updated_at
        return QuotaUsage(
            publishes_today=publishes,
            outreach_today=outreach,
            llm_spend_today_usd=round(spend, 6),
            active_leases=active_leases,
            last_channel_publish_at=last_channel_pub,
        )

    async def tick(
        self,
        owner_user_id: str,
        *,
        worker_id: str = "scheduler-local",
        now: datetime | None = None,
        lease_seconds: int = 120,
    ) -> list[ScheduledJob]:
        """Claim and run due jobs respecting leases, cooldowns, and hard quotas."""
        current = (now or datetime.now(UTC)).astimezone(UTC)
        # A crashed worker must not strand a job in LEASED forever: once its
        # lease has expired, put it back in the queue for this pass.
        leased = await list_jobs(owner_user_id, status=JobStatus.LEASED, limit=100)
        for stale in leased:
            expires_at = _parse_iso(stale.lease_expires_at)
            if expires_at is not None and expires_at <= current:
                await save_job(
                    stale.model_copy(
                        update={
                            "status": JobStatus.QUEUED,
                            "lease_owner": "",
                            "lease_expires_at": "",
                            "last_error": "lease_expired_requeued",
                        }
                    ),
                    at=current.isoformat(),
                )

        queued = await list_jobs(owner_user_id, status=JobStatus.QUEUED, limit=100)
        paused = await list_jobs(owner_user_id, status=JobStatus.PAUSED_QUOTA, limit=100)
        due_paused: list[ScheduledJob] = []
        for job in paused:
            retry_at = _parse_iso(job.next_attempt_at)
            if retry_at is None or retry_at <= current:
                due_paused.append(job)
        jobs = sorted(
            [*queued, *due_paused],
            key=lambda item: (item.run_at, item.job_id),
        )[:100]
        processed: list[ScheduledJob] = []

        for job in jobs:
            due = _parse_iso(job.run_at)
            if due is not None and due > current:
                continue
            policy = await get_quota_policy(job.person_id, owner_user_id=owner_user_id)
            usage = await self.compute_usage(owner_user_id, now=current)
            verdict = evaluate_quota(job, policy, usage, now=current)
            if not verdict.allowed:
                paused = await save_job(
                    job.model_copy(
                        update={
                            "status": JobStatus.PAUSED_QUOTA,
                            "last_error": verdict.reason,
                            "next_attempt_at": _retry_at(current, verdict.retry_after_seconds),
                        }
                    ),
                    at=current.isoformat(),
                )
                processed.append(paused)
                continue

            lease_until = (current + timedelta(seconds=max(10, lease_seconds))).isoformat()
            leased = await save_job(
                job.model_copy(
                    update={
                        "status": JobStatus.LEASED,
                        "lease_owner": worker_id,
                        "lease_expires_at": lease_until,
                        "next_attempt_at": "",
                    }
                ),
                at=current.isoformat(),
            )
            handler = self._handlers.get(job.kind)
            if handler is None:
                done = await save_job(
                    leased.model_copy(
                        update={
                            "status": JobStatus.FAILED,
                            "last_error": f"no handler registered for {job.kind.value}",
                            "lease_owner": "",
                            "lease_expires_at": "",
                        }
                    ),
                    at=current.isoformat(),
                )
                processed.append(done)
                continue
            try:
                result = await handler(leased)
                done = await save_job(
                    leased.model_copy(
                        update={
                            "status": JobStatus.COMPLETED,
                            "result": dict(result or {}),
                            "last_error": "",
                            "lease_owner": "",
                            "lease_expires_at": "",
                        }
                    ),
                    at=current.isoformat(),
                )
            except Exception as exc:
                done = await save_job(
                    leased.model_copy(
                        update={
                            "status": JobStatus.FAILED,
                            "last_error": str(exc),
                            "lease_owner": "",
                            "lease_expires_at": "",
                        }
                    ),
                    at=current.isoformat(),
                )
            processed.append(done)
        return processed
