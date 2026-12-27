"""Authenticated HTTP routes for 4D Growth Scorecard, Weekly Review, & Eval Gate (M4)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.api.deps import get_current_user
from backend.api.responses import ApiResponse, success
from backend.db.growth_scorecard import (
    insert_scorecard_snapshot,
    list_periodic_reviews,
    list_scorecard_snapshots,
    new_snapshot_id,
)
from backend.services.adaptive_harness_gate import evaluate_adaptive_harness_gate
from backend.services.growth_scorecard import compute_growth_scorecard
from backend.services.periodic_review import generate_periodic_review
from backend.services.personal_growth_eval import run_personal_growth_eval

router = APIRouter()


class GenerateReviewRequest(BaseModel):
    period_days: int = Field(default=7, ge=1, le=365)
    account_ids: list[str] = Field(default_factory=list, max_length=20)


class CreateSnapshotRequest(BaseModel):
    period_days: int = Field(default=7, ge=1, le=365)
    account_ids: list[str] = Field(default_factory=list, max_length=20)


@router.get("/scorecard")
async def get_growth_scorecard(
    period_days: int = Query(default=7, ge=1, le=365),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Compute the 4D Personal Growth Scorecard with honest empty states."""
    scorecard = await compute_growth_scorecard(
        owner_user_id=str(user["id"]).strip(),
        period_days=period_days,
    )
    return success(data=scorecard.model_dump(mode="json"))


@router.post("/scorecard/snapshot")
async def create_scorecard_snapshot(
    request: CreateSnapshotRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Compute and persist a durable 4D scorecard snapshot."""
    owner_id = str(user["id"]).strip()
    scorecard = await compute_growth_scorecard(
        owner_user_id=owner_id,
        account_ids=request.account_ids,
        period_days=request.period_days,
    )
    saved = await insert_scorecard_snapshot(
        {
            "snapshot_id": new_snapshot_id(),
            "person_id": scorecard.person_id,
            "owner_user_id": owner_id,
            "period_days": request.period_days,
            "scorecard": scorecard.model_dump(mode="json"),
        }
    )
    return success(data=saved)


@router.get("/scorecard/snapshots")
async def get_scorecard_snapshots(
    limit: int = Query(default=20, ge=1, le=100),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    """List saved scorecard snapshots for the caller."""
    rows = await list_scorecard_snapshots(str(user["id"]).strip(), limit=limit)
    return success(data=rows)


@router.get("/reviews")
async def get_periodic_reviews(
    limit: int = Query(default=20, ge=1, le=100),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    """List generated periodic growth reviews for the caller."""
    rows = await list_periodic_reviews(str(user["id"]).strip(), limit=limit)
    return success(data=rows)


@router.post("/reviews/generate")
async def post_generate_review(
    request: GenerateReviewRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Generate and persist a periodic growth review without mutating PersonalModel."""
    review = await generate_periodic_review(
        owner_user_id=str(user["id"]).strip(),
        account_ids=request.account_ids,
        period_days=request.period_days,
        persist=True,
    )
    return success(data=review)


@router.get("/eval-gate")
async def get_eval_gate(
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Run the deterministic offline 4-gate personal growth eval summary."""
    _ = user
    result = await run_personal_growth_eval()
    return success(data=result)


@router.get("/adaptive-harness")
async def get_adaptive_harness_gate(
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Return the explicit, opt-in Adaptive Harness gate decision.

    Passing the offline gates is necessary but not sufficient: the gate stays
    closed until ``XHS_ADAPTIVE_HARNESS=1`` is set by the operator.
    """
    _ = user
    result = await evaluate_adaptive_harness_gate()
    return success(data=result)


@router.get("/adaptive-harness/variant")
async def get_adaptive_harness_variant(
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Describe the controlled growth-budget variant and whether the gate allows it.

    This endpoint never applies the variant; loading remains explicit through
    ``XHS_HARNESS_POLICY`` or ``scripts/eval/run_gate.py --variant``.
    """
    _ = user
    from backend.harness.adaptive import resolve_controlled_adaptive_policy, variant_manifest

    resolved = await resolve_controlled_adaptive_policy()
    return success(
        data={
            **variant_manifest(),
            "allowed": resolved["allowed"],
            "policy_available": resolved["policy"] is not None,
            "gate": resolved["gate"],
        }
    )
