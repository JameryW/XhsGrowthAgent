"""Lightweight deterministic scheduler and quota models (M2-5)."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

__all__ = [
    "JobKind",
    "JobStatus",
    "QuotaPolicy",
    "QuotaUsage",
    "QuotaVerdict",
    "ScheduledJob",
]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class JobKind(StrEnum):
    PUBLISH = "publish"
    PERIODIC_REVIEW = "periodic_review"
    METRICS_SYNC = "metrics_sync"
    CAPTURE_DIGEST = "capture_digest"


class JobStatus(StrEnum):
    QUEUED = "queued"
    LEASED = "leased"
    COMPLETED = "completed"
    FAILED = "failed"
    PAUSED_QUOTA = "paused_quota"
    CANCELLED = "cancelled"


class ScheduledJob(BaseModel):
    job_id: str = Field(min_length=1, max_length=64)
    person_id: str = Field(min_length=1, max_length=64)
    owner_user_id: str = Field(min_length=1, max_length=128)
    channel_id: str = Field(default="", max_length=64)
    kind: JobKind
    idempotency_key: str = Field(min_length=1, max_length=200)
    run_at: str
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    outreach_units: int = Field(default=0, ge=0)
    payload: dict[str, Any] = Field(default_factory=dict)
    status: JobStatus = JobStatus.QUEUED
    lease_owner: str = ""
    lease_expires_at: str = ""
    last_error: str = ""
    #: Earliest time a quota-paused job should be re-evaluated (ISO-8601 UTC).
    next_attempt_at: str = ""
    result: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=_now_iso)
    updated_at: str = Field(default_factory=_now_iso)


class QuotaPolicy(BaseModel):
    person_id: str = Field(min_length=1, max_length=64)
    owner_user_id: str = Field(min_length=1, max_length=128)
    channel_cooldown_seconds: int = Field(default=3600, ge=0)
    daily_publish_limit: int = Field(default=5, ge=0)
    daily_outreach_limit: int = Field(default=20, ge=0)
    max_concurrent_jobs: int = Field(default=3, ge=1)
    daily_llm_budget_usd: float = Field(default=5.0, ge=0.0)
    updated_at: str = Field(default_factory=_now_iso)


class QuotaUsage(BaseModel):
    publishes_today: int = 0
    outreach_today: int = 0
    llm_spend_today_usd: float = 0.0
    active_leases: int = 0
    last_channel_publish_at: dict[str, str] = Field(default_factory=dict)


class QuotaVerdict(BaseModel):
    allowed: bool
    reason: str = ""
    retry_after_seconds: int = 0
