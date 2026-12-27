"""Dual-backend persistence for scheduled jobs and quota policies (M2-5)."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import Any

from backend.db.pool import get_pool, is_pool_ready
from backend.scheduler.models import JobStatus, QuotaPolicy, ScheduledJob

__all__ = [
    "ensure_tables",
    "get_job",
    "get_job_by_idempotency_key",
    "get_quota_policy",
    "insert_job",
    "list_jobs",
    "list_queued_owner_ids",
    "save_job",
    "upsert_quota_policy",
]

_mem_jobs: dict[str, ScheduledJob] = {}
_mem_idem: dict[tuple[str, str], str] = {}
_mem_quotas: dict[str, QuotaPolicy] = {}
_mem_lock = asyncio.Lock()


def _reset_memory_store() -> None:
    _mem_jobs.clear()
    _mem_idem.clear()
    _mem_quotas.clear()


_CREATE_JOBS_SQL = """
CREATE TABLE IF NOT EXISTS scheduled_jobs (
    job_id          TEXT PRIMARY KEY,
    person_id       TEXT NOT NULL,
    owner_user_id   TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    status          TEXT NOT NULL,
    run_at          TEXT NOT NULL,
    payload_json    TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    UNIQUE (owner_user_id, idempotency_key)
);
"""

_CREATE_QUOTAS_SQL = """
CREATE TABLE IF NOT EXISTS quota_policies (
    person_id     TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    payload_json  TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
"""


async def ensure_tables() -> None:
    if not is_pool_ready():
        return
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(_CREATE_JOBS_SQL)
        await conn.execute(_CREATE_QUOTAS_SQL)


def _dump(model: ScheduledJob | QuotaPolicy) -> str:
    return json.dumps(model.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))


async def get_job_by_idempotency_key(
    owner_user_id: str, idempotency_key: str
) -> ScheduledJob | None:
    owner = (owner_user_id or "").strip()
    key = (idempotency_key or "").strip()
    if not owner or not key:
        return None
    if not is_pool_ready():
        jid = _mem_idem.get((owner, key))
        return _mem_jobs.get(jid) if jid else None
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT payload_json FROM scheduled_jobs "
            "WHERE owner_user_id = %s AND idempotency_key = %s",
            (owner, key),
        )
        row = await cur.fetchone()
    return ScheduledJob.model_validate_json(str(row[0])) if row else None


async def insert_job(job: ScheduledJob) -> ScheduledJob:
    if not is_pool_ready():
        async with _mem_lock:
            existing_id = _mem_idem.get((job.owner_user_id, job.idempotency_key))
            if existing_id and existing_id in _mem_jobs:
                return _mem_jobs[existing_id]
            _mem_jobs[job.job_id] = job
            _mem_idem[(job.owner_user_id, job.idempotency_key)] = job.job_id
            return job
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO scheduled_jobs (
                job_id, person_id, owner_user_id, idempotency_key,
                status, run_at, payload_json, created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (owner_user_id, idempotency_key) DO NOTHING
            """,
            (
                job.job_id,
                job.person_id,
                job.owner_user_id,
                job.idempotency_key,
                job.status.value,
                job.run_at,
                _dump(job),
                job.created_at,
                job.updated_at,
            ),
        )
    existing = await get_job_by_idempotency_key(job.owner_user_id, job.idempotency_key)
    return existing or job


async def get_job(job_id: str, *, owner_user_id: str) -> ScheduledJob | None:
    jid = (job_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not jid or not owner:
        return None
    if not is_pool_ready():
        row = _mem_jobs.get(jid)
        return row if row is not None and row.owner_user_id == owner else None
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT payload_json FROM scheduled_jobs WHERE job_id = %s AND owner_user_id = %s",
            (jid, owner),
        )
        db_row = await cur.fetchone()
    return ScheduledJob.model_validate_json(str(db_row[0])) if db_row else None


async def list_jobs(
    owner_user_id: str,
    *,
    status: JobStatus | None = None,
    limit: int = 100,
) -> list[ScheduledJob]:
    owner = (owner_user_id or "").strip()
    if not owner:
        return []
    bounded = max(1, min(200, int(limit)))
    if not is_pool_ready():
        rows = [
            j
            for j in _mem_jobs.values()
            if j.owner_user_id == owner and (status is None or j.status is status)
        ]
        rows.sort(key=lambda j: (j.run_at, j.job_id))
        return rows[:bounded]
    clauses = ["owner_user_id = %s"]
    params: list[Any] = [owner]
    if status is not None:
        clauses.append("status = %s")
        params.append(status.value)
    params.append(bounded)
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"SELECT payload_json FROM scheduled_jobs WHERE {' AND '.join(clauses)} "
            "ORDER BY run_at ASC, job_id ASC LIMIT %s",
            params,
        )
        db_rows = await cur.fetchall()
    return [ScheduledJob.model_validate_json(str(r[0])) for r in db_rows]


async def list_queued_owner_ids(limit: int = 500) -> list[str]:
    """Distinct owners with queued or quota-paused work, for the runtime loop."""
    bounded = max(1, min(2000, int(limit)))
    if not is_pool_ready():
        owners = {
            job.owner_user_id
            for job in _mem_jobs.values()
            if job.status in {JobStatus.QUEUED, JobStatus.PAUSED_QUOTA}
        }
        return sorted(owners)[:bounded]
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT DISTINCT owner_user_id FROM scheduled_jobs "
            "WHERE status IN (%s, %s) ORDER BY owner_user_id ASC LIMIT %s",
            (JobStatus.QUEUED.value, JobStatus.PAUSED_QUOTA.value, bounded),
        )
        rows = await cur.fetchall()
    return [str(row[0]) for row in rows]


async def save_job(job: ScheduledJob, *, at: str | None = None) -> ScheduledJob:
    now = at or datetime.now(UTC).isoformat()
    updated = job.model_copy(update={"updated_at": now})
    if not is_pool_ready():
        async with _mem_lock:
            _mem_jobs[updated.job_id] = updated
            return updated
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            UPDATE scheduled_jobs
            SET status = %s, run_at = %s, payload_json = %s, updated_at = %s
            WHERE job_id = %s AND owner_user_id = %s
            """,
            (
                updated.status.value,
                updated.run_at,
                _dump(updated),
                now,
                updated.job_id,
                updated.owner_user_id,
            ),
        )
    return updated


async def get_quota_policy(person_id: str, *, owner_user_id: str) -> QuotaPolicy:
    pid = (person_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not is_pool_ready():
        existing = _mem_quotas.get(pid)
        if existing is not None and existing.owner_user_id == owner:
            return existing
        return QuotaPolicy(person_id=pid, owner_user_id=owner)
    pool = get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            "SELECT payload_json FROM quota_policies WHERE person_id = %s AND owner_user_id = %s",
            (pid, owner),
        )
        row = await cur.fetchone()
    if row:
        return QuotaPolicy.model_validate_json(str(row[0]))
    return QuotaPolicy(person_id=pid, owner_user_id=owner)


async def upsert_quota_policy(policy: QuotaPolicy) -> QuotaPolicy:
    now = datetime.now(UTC).isoformat()
    updated = policy.model_copy(update={"updated_at": now})
    if not is_pool_ready():
        async with _mem_lock:
            _mem_quotas[updated.person_id] = updated
            return updated
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO quota_policies (person_id, owner_user_id, payload_json, updated_at)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (person_id) DO UPDATE SET
                payload_json = EXCLUDED.payload_json,
                updated_at = EXCLUDED.updated_at
            WHERE quota_policies.owner_user_id = EXCLUDED.owner_user_id
            """,
            (updated.person_id, updated.owner_user_id, _dump(updated), now),
        )
    return updated


async def delete_person_scheduler_data(person_id: str, *, owner_user_id: str) -> int:
    """Delete all scheduled jobs and quota policies owned by ``person_id``."""
    pid = (person_id or "").strip()
    owner = (owner_user_id or "").strip()
    if not pid or not owner:
        return 0
    if not is_pool_ready():
        removed = 0
        async with _mem_lock:
            for jid in [
                k for k, v in _mem_jobs.items() if v.person_id == pid and v.owner_user_id == owner
            ]:
                del _mem_jobs[jid]
                removed += 1
            existing_q = _mem_quotas.get(pid)
            if existing_q is not None and existing_q.owner_user_id == owner:
                del _mem_quotas[pid]
                removed += 1
        return removed
    pool = get_pool()
    async with pool.connection() as conn:
        c1 = await conn.execute(
            "DELETE FROM scheduled_jobs WHERE person_id = %s AND owner_user_id = %s",
            (pid, owner),
        )
        c2 = await conn.execute(
            "DELETE FROM quota_policies WHERE person_id = %s AND owner_user_id = %s",
            (pid, owner),
        )
    return int((c1.rowcount or 0) + (c2.rowcount or 0))
