"""Authenticated HTTP routes for Channel SPI & CanonicalAsset Studio (M2-3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from backend.api.deps import get_current_user
from backend.api.errors import APIError, ErrorCode, ValidationError
from backend.api.responses import ApiResponse, success
from backend.channels.registry import get_default_channel_registry
from backend.db.canonical_assets import (
    get_canonical_asset,
    get_distribution_run,
    list_canonical_assets,
    list_distribution_runs,
)
from backend.db.personal_identity import (
    ChannelBindingRow,
    ensure_personal_identity_for_owner,
    get_channel_binding,
    list_channel_bindings,
)
from backend.services.canonical_asset_service import (
    DistributionApprovalRequiredError,
    DistributionComplianceBlockedError,
    adapt_asset_parallel,
    approve_distribution_run,
    create_canonical_asset,
    publish_distribution_run,
    reconcile_distribution_run,
)
from backend.services.effect_ledger_runtime import get_shared_effect_ledger
from backend.state.effects import EffectBlockedError, EffectLedger

router = APIRouter()


def _effect_ledger(request: Request) -> EffectLedger:
    graph = getattr(request.app.state, "graph", None)
    store = getattr(graph, "store", None) if graph is not None else None
    return EffectLedger(store) if store is not None else get_shared_effect_ledger()


class CreateAssetRequest(BaseModel):
    thesis: str = Field(min_length=1, max_length=500)
    structured_body: dict[str, Any] = Field(default_factory=dict)
    visual_concepts: list[dict[str, Any]] = Field(default_factory=list)
    source_capture_ids: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    model_revision: int = Field(default=1, ge=1)
    audience_intent: str = Field(default="", max_length=500)
    sensitivity: str = Field(default="public")
    account_id: str = Field(default="", max_length=128)


class AdaptAssetRequest(BaseModel):
    channel_ids: list[str] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)


class ApproveRunRequest(BaseModel):
    approved: bool = True
    review_note: str = Field(default="", max_length=1000)


class PublishRunRequest(BaseModel):
    dry_run: bool = True


class KnowledgeImportRequest(BaseModel):
    limit: int = Field(default=50, ge=1, le=200)


class SchedulePublishRequest(BaseModel):
    run_at: str | None = None
    dry_run: bool = False
    idempotency_key: str | None = Field(default=None, max_length=180)


class MetricsSyncRequest(BaseModel):
    limit: int = Field(default=50, ge=1, le=200)


def _not_found(label: str, rid: str) -> APIError:
    return APIError(
        code=ErrorCode.WORKFLOW_NOT_FOUND,
        message=f"{label} '{rid}' not found",
        details={"id": rid},
        status_code=404,
    )


@router.get("/adapters")
async def list_adapters() -> ApiResponse[list[dict[str, object]]]:
    """List registered ChannelAdapter plugins and capabilities."""
    return success(data=get_default_channel_registry().list_adapters())


@router.get("/metrics/snapshots")
async def list_my_metric_snapshots(
    channel_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    """List recent channel metric snapshots owned by the caller."""
    from backend.db.channel_metrics import list_metric_snapshots

    rows = await list_metric_snapshots(
        str(user["id"]).strip(),
        channel_id=channel_id,
        limit=limit,
    )
    return success(data=[row.model_dump(mode="json") for row in rows])


@router.post("/metrics/sync")
async def sync_my_channel_metrics(
    request: MetricsSyncRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Immediately reconcile UNKNOWN runs and capture channel metric snapshots."""
    from backend.services.metrics_sync import sync_owner_metrics

    owner = str(user["id"]).strip()
    summary = await sync_owner_metrics(owner, limit=request.limit)
    return success(data=summary)


@router.post("/bindings/{channel_id}/import-knowledge")
async def import_channel_knowledge(
    channel_id: str,
    request: KnowledgeImportRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Read configured local Markdown into vault captures (unverified external evidence)."""
    from backend.services.knowledge_import import import_channel_signals

    owner = str(user["id"]).strip()
    try:
        result = await import_channel_signals(
            owner_user_id=owner,
            channel_id=channel_id,
            limit=request.limit,
        )
    except ValueError as exc:
        raise ValidationError("channel_id", str(exc)) from exc
    if result is None:
        raise _not_found("channel_binding", channel_id)
    return success(data=result)


@router.get("/assets")
async def list_assets(
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    assets = await list_canonical_assets(str(user["id"]).strip())
    return success(data=[a.model_dump(mode="json") for a in assets])


@router.post("/assets")
async def create_asset(
    request: CreateAssetRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    asset = await create_canonical_asset(
        owner_user_id=str(user["id"]).strip(),
        thesis=request.thesis,
        structured_body=request.structured_body,
        visual_concepts=request.visual_concepts,
        source_capture_ids=request.source_capture_ids,
        evidence_ids=request.evidence_ids,
        model_revision=request.model_revision,
        audience_intent=request.audience_intent,
        sensitivity=request.sensitivity,
        account_id=request.account_id,
    )
    return success(data=asset.model_dump(mode="json"))


@router.get("/assets/{asset_id}")
async def get_asset(
    asset_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    asset = await get_canonical_asset(asset_id, owner_user_id=str(user["id"]).strip())
    if asset is None:
        raise _not_found("CanonicalAsset", asset_id)
    return success(data=asset.model_dump(mode="json"))


@router.post("/assets/{asset_id}/adapt")
async def adapt_asset(
    asset_id: str,
    request: AdaptAssetRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    owner_id = str(user["id"]).strip()
    asset = await get_canonical_asset(asset_id, owner_user_id=owner_id)
    if asset is None:
        raise _not_found("CanonicalAsset", asset_id)

    identity = await ensure_personal_identity_for_owner(owner_id)
    all_bindings = await list_channel_bindings(identity.person_id, owner_user_id=owner_id)
    if request.channel_ids:
        wanted = set(request.channel_ids)
        selected: list[ChannelBindingRow] = [b for b in all_bindings if b.channel_id in wanted]
    else:
        selected = [b for b in all_bindings if b.is_active]
    reg = get_default_channel_registry()
    supported = [b for b in selected if reg.get(b.platform) is not None]
    if not supported:
        raise ValidationError("channel_ids", "no supported active channel bindings found")

    runs = await adapt_asset_parallel(asset, supported, registry=reg, context=request.context)
    return success(data=[r.model_dump(mode="json") for r in runs])


@router.get("/assets/{asset_id}/runs")
async def list_asset_runs(
    asset_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    owner_id = str(user["id"]).strip()
    asset = await get_canonical_asset(asset_id, owner_user_id=owner_id)
    if asset is None:
        raise _not_found("CanonicalAsset", asset_id)
    runs = await list_distribution_runs(owner_id, asset_id=asset_id)
    return success(data=[r.model_dump(mode="json") for r in runs])


@router.post("/runs/{run_id}/approve")
async def approve_run(
    run_id: str,
    request: ApproveRunRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    try:
        updated = await approve_distribution_run(
            run_id,
            owner_user_id=str(user["id"]).strip(),
            approved=request.approved,
            review_note=request.review_note,
        )
    except DistributionComplianceBlockedError as exc:
        raise APIError(
            code=ErrorCode.VALIDATION_ERROR,
            message=str(exc),
            status_code=409,
        ) from exc
    if updated is None:
        raise _not_found("ChannelDistributionRun", run_id)
    return success(data=updated.model_dump(mode="json"))


@router.post("/runs/{run_id}/publish")
async def publish_run(
    run_id: str,
    request: PublishRunRequest,
    http_request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    owner_id = str(user["id"]).strip()
    run = await get_distribution_run(run_id, owner_user_id=owner_id)
    if run is None:
        raise _not_found("ChannelDistributionRun", run_id)
    binding = await get_channel_binding(run.channel_id, owner_user_id=owner_id)
    try:
        updated = await publish_distribution_run(
            run_id,
            owner_user_id=owner_id,
            effect_ledger=_effect_ledger(http_request),
            binding_config=binding.config if binding else None,
            dry_run=request.dry_run,
        )
    except DistributionApprovalRequiredError as exc:
        raise APIError(
            code=ErrorCode.CREATOR_ACTION_EXECUTION_NOT_ALLOWED,
            message=str(exc),
            status_code=409,
        ) from exc
    except DistributionComplianceBlockedError as exc:
        raise APIError(
            code=ErrorCode.VALIDATION_ERROR,
            message=str(exc),
            status_code=409,
        ) from exc
    except EffectBlockedError as exc:
        raise APIError(
            code=ErrorCode.CREATOR_ACTION_PUBLISH_ALREADY_ATTEMPTED,
            message=str(exc),
            status_code=409,
        ) from exc
    if updated is None:
        raise _not_found("ChannelDistributionRun", run_id)
    return success(data=updated.model_dump(mode="json"))


@router.post("/runs/{run_id}/reconcile")
async def reconcile_run(
    run_id: str,
    http_request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    owner_id = str(user["id"]).strip()
    run = await get_distribution_run(run_id, owner_user_id=owner_id)
    if run is None:
        raise _not_found("ChannelDistributionRun", run_id)
    binding = await get_channel_binding(run.channel_id, owner_user_id=owner_id)
    updated = await reconcile_distribution_run(
        run_id,
        owner_user_id=owner_id,
        effect_ledger=_effect_ledger(http_request),
        binding_config=binding.config if binding else None,
    )
    if updated is None:
        raise _not_found("ChannelDistributionRun", run_id)
    return success(data=updated.model_dump(mode="json"))


@router.post("/runs/{run_id}/schedule")
async def schedule_run_publish(
    run_id: str,
    request: SchedulePublishRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Enqueue an approved distribution run as a deterministic scheduled publish job."""
    from datetime import UTC, datetime

    from backend.scheduler.models import JobKind
    from backend.scheduler.runtime import get_runtime_service

    owner = str(user["id"]).strip()
    run = await get_distribution_run(run_id, owner_user_id=owner)
    if run is None:
        raise _not_found("ChannelDistributionRun", run_id)
    if run.status != "approved":
        raise APIError(
            code=ErrorCode.CREATOR_ACTION_EXECUTION_NOT_ALLOWED,
            message=f"distribution run {run_id!r} must be approved before scheduling",
            status_code=409,
        )
    if run.compliance.get("allowed") is False:
        raise APIError(
            code=ErrorCode.VALIDATION_ERROR,
            message=f"distribution run {run_id!r} failed compliance and cannot be scheduled",
            status_code=409,
        )
    if request.run_at:
        raw = request.run_at.strip()
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValidationError("run_at", f"invalid ISO-8601 run_at: {raw}") from exc
        run_at = (
            parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
        ).isoformat()
    else:
        run_at = datetime.now(UTC).isoformat()
    idempotency_key = (
        request.idempotency_key.strip()
        if request.idempotency_key and request.idempotency_key.strip()
        else f"publish_run:{run_id}:{run_at}"
    )
    job = await get_runtime_service().enqueue(
        person_id=run.person_id,
        owner_user_id=owner,
        kind=JobKind.PUBLISH,
        idempotency_key=idempotency_key,
        run_at=run_at,
        channel_id=run.channel_id,
        payload={"run_id": run.run_id, "dry_run": bool(request.dry_run)},
    )
    return success(data=job.model_dump(mode="json"))
