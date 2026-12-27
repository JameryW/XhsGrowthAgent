"""Authenticated HTTP routes for Scheduler jobs and quota governance (M2-5)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.api.deps import get_current_user
from backend.api.errors import APIError, ErrorCode
from backend.api.responses import ApiResponse, success
from backend.db.personal_identity import ensure_personal_identity_for_owner
from backend.scheduler.models import JobKind, JobStatus, QuotaPolicy
from backend.scheduler.runtime import get_runtime_service
from backend.scheduler.service import SchedulerService
from backend.scheduler.store import list_jobs

router = APIRouter()


def _service() -> SchedulerService:
    """Shared runtime service so manual ticks see production job handlers."""
    return get_runtime_service()


class EnqueueJobRequest(BaseModel):
    kind: JobKind
    idempotency_key: str = Field(min_length=1, max_length=200)
    run_at: str | None = None
    channel_id: str = Field(default="", max_length=64)
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    outreach_units: int = Field(default=0, ge=0)
    payload: dict[str, Any] = Field(default_factory=dict)


class UpdateQuotaRequest(BaseModel):
    channel_cooldown_seconds: int = Field(default=3600, ge=0)
    daily_publish_limit: int = Field(default=5, ge=0)
    daily_outreach_limit: int = Field(default=20, ge=0)
    max_concurrent_jobs: int = Field(default=3, ge=1)
    daily_llm_budget_usd: float = Field(default=5.0, ge=0.0)


@router.get("/jobs")
async def list_my_jobs(
    status: JobStatus | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    jobs = await list_jobs(str(user["id"]).strip(), status=status, limit=limit)
    return success(data=[j.model_dump(mode="json") for j in jobs])


@router.post("/jobs")
async def create_job(
    request: EnqueueJobRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    owner_id = str(user["id"]).strip()
    identity = await ensure_personal_identity_for_owner(owner_id)
    job = await _service().enqueue(
        person_id=identity.person_id,
        owner_user_id=owner_id,
        kind=request.kind,
        idempotency_key=request.idempotency_key,
        run_at=request.run_at,
        channel_id=request.channel_id,
        estimated_cost_usd=request.estimated_cost_usd,
        outreach_units=request.outreach_units,
        payload=request.payload,
    )
    return success(data=job.model_dump(mode="json"))


@router.delete("/jobs/{job_id}")
async def cancel_job(
    job_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    job = await _service().cancel(job_id, owner_user_id=str(user["id"]).strip())
    if job is None:
        raise APIError(
            code=ErrorCode.WORKFLOW_NOT_FOUND,
            message=f"Scheduled job '{job_id}' not found",
            status_code=404,
        )
    return success(data=job.model_dump(mode="json"))


@router.get("/quotas")
async def get_my_quotas(
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    owner_id = str(user["id"]).strip()
    identity = await ensure_personal_identity_for_owner(owner_id)
    policy = await _service().get_quota(identity.person_id, owner_user_id=owner_id)
    usage = await _service().compute_usage(owner_user_id=owner_id)
    return success(
        data={
            "policy": policy.model_dump(mode="json"),
            "usage": usage.model_dump(mode="json"),
        }
    )


@router.put("/quotas")
async def put_my_quotas(
    request: UpdateQuotaRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    owner_id = str(user["id"]).strip()
    identity = await ensure_personal_identity_for_owner(owner_id)
    policy = QuotaPolicy(
        person_id=identity.person_id,
        owner_user_id=owner_id,
        channel_cooldown_seconds=request.channel_cooldown_seconds,
        daily_publish_limit=request.daily_publish_limit,
        daily_outreach_limit=request.daily_outreach_limit,
        max_concurrent_jobs=request.max_concurrent_jobs,
        daily_llm_budget_usd=request.daily_llm_budget_usd,
    )
    saved = await _service().set_quota(policy)
    return success(data=saved.model_dump(mode="json"))


@router.post("/tick")
async def run_scheduler_tick(
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    processed = await _service().tick(str(user["id"]).strip())
    return success(data=[j.model_dump(mode="json") for j in processed])
