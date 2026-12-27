"""Authenticated HTTP routes for the Capture Inbox (M1-2)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.api.account_scope import require_owned_account
from backend.api.deps import get_current_user
from backend.api.errors import APIError, ErrorCode
from backend.api.responses import ApiResponse, success
from backend.db.captures import (
    CapturePrivacy,
    CaptureSourceKind,
    CaptureStatus,
    delete_capture_item,
    get_capture_item,
    list_capture_items,
    update_capture_item,
)
from backend.services.capture_service import (
    create_capture,
    distill_capture,
    list_capture_proposals,
)
from backend.services.proposal_adoption import adopt_capture_proposal

router = APIRouter()


class CreateCaptureRequest(BaseModel):
    content: str = Field(min_length=1, max_length=50000)
    source_kind: CaptureSourceKind = CaptureSourceKind.NOTE
    title: str = Field(default="", max_length=300)
    source_ref: str = Field(default="", max_length=1000)
    tags: list[str] = Field(default_factory=list, max_length=50)
    privacy_level: CapturePrivacy = CapturePrivacy.PRIVATE
    account_id: str = Field(default="", max_length=128)
    ttl_seconds: int | None = Field(default=None, ge=0)


class UpdateCaptureRequest(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    content: str | None = Field(default=None, max_length=50000)
    tags: list[str] | None = None
    privacy_level: CapturePrivacy | None = None
    status: CaptureStatus | None = None


class AdoptCaptureProposalRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=128)
    expected_revision: int = Field(ge=0)


def _not_found(capture_id: str) -> APIError:
    return APIError(
        code=ErrorCode.CREATOR_EVIDENCE_NOT_FOUND,
        message=f"Capture item '{capture_id}' not found",
        details={"capture_id": capture_id},
        status_code=404,
    )


@router.get("")
async def list_my_captures(
    status: CaptureStatus | None = Query(default=None),
    source_kind: CaptureSourceKind | None = Query(default=None),
    tag: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    owner_id = str(user["id"]).strip()
    items = await list_capture_items(
        owner_id,
        status=status,
        source_kind=source_kind,
        tag=tag,
        query=q,
        limit=limit,
    )
    return success(data=[it.model_dump(mode="json") for it in items])


@router.post("")
async def create_my_capture(
    request: CreateCaptureRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    owner_id = str(user["id"]).strip()
    item = await create_capture(
        owner_user_id=owner_id,
        content=request.content,
        source_kind=request.source_kind,
        title=request.title,
        source_ref=request.source_ref,
        tags=request.tags,
        privacy_level=request.privacy_level,
        account_id=request.account_id,
        ttl_seconds=request.ttl_seconds,
    )
    return success(data=item.model_dump(mode="json"))


@router.get("/proposals")
async def get_capture_proposals(
    limit: int = Query(default=50, ge=1, le=100),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    """Read-only EvidenceProposals derived from distilled captures."""
    owner_id = str(user["id"]).strip()
    proposals = await list_capture_proposals(owner_id, limit=limit)
    return success(data=[prop.model_dump(mode="json") for prop in proposals])


@router.get("/{capture_id}")
async def get_my_capture(
    capture_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    item = await get_capture_item(capture_id, owner_user_id=str(user["id"]).strip())
    if item is None:
        raise _not_found(capture_id)
    return success(data=item.model_dump(mode="json"))


@router.patch("/{capture_id}")
async def patch_my_capture(
    capture_id: str,
    request: UpdateCaptureRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    updated = await update_capture_item(
        capture_id,
        owner_user_id=str(user["id"]).strip(),
        title=request.title,
        content=request.content,
        tags=request.tags,
        privacy_level=request.privacy_level,
        status=request.status,
    )
    if updated is None:
        raise _not_found(capture_id)
    return success(data=updated.model_dump(mode="json"))


@router.delete("/{capture_id}")
async def delete_my_capture(
    capture_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    deleted = await delete_capture_item(capture_id, owner_user_id=str(user["id"]).strip())
    if not deleted:
        raise _not_found(capture_id)
    return success(data={"deleted": True, "capture_id": capture_id})


@router.post("/{capture_id}/distill")
async def distill_my_capture(
    capture_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Distill a capture into a knowledge card + read-only EvidenceProposal."""
    result = await distill_capture(capture_id, owner_user_id=str(user["id"]).strip())
    if result is None:
        raise _not_found(capture_id)
    item, proposal = result
    return success(
        data={
            "capture": item.model_dump(mode="json"),
            "proposal": proposal.model_dump(mode="json"),
        }
    )


@router.post("/{capture_id}/adopt")
async def adopt_my_capture_proposal(
    capture_id: str,
    request: AdoptCaptureProposalRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Explicitly adopt a distilled capture's proposal into a new Model Revision."""
    from backend.api.errors import (
        CreatorModelNotFoundError,
        ValidationError,
    )
    from backend.api.errors import (
        CreatorModelRevisionConflictError as ApiModelRevisionConflictError,
    )
    from backend.creator_agent.repository import (
        CreatorModelMissingError,
        CreatorModelRevisionConflictError,
    )

    owner = str(user["id"]).strip()
    account_id = request.account_id.strip()
    await require_owned_account(owner, account_id)
    try:
        result = await adopt_capture_proposal(
            owner_user_id=owner,
            capture_id=capture_id,
            account_id=account_id,
            expected_revision=request.expected_revision,
        )
    except CreatorModelRevisionConflictError as exc:
        raise ApiModelRevisionConflictError(exc.expected, exc.actual) from exc
    except CreatorModelMissingError as exc:
        raise CreatorModelNotFoundError(account_id) from exc
    except ValueError as exc:
        raise ValidationError("capture_id", str(exc)) from exc
    if result is None:
        raise _not_found(capture_id)
    return success(data=result)


@router.post("/{capture_id}/canonical-asset")
async def create_my_capture_canonical_asset(
    capture_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Seed a CanonicalAsset from one owned distilled Capture knowledge card."""
    from backend.api.errors import ValidationError
    from backend.services.capture_to_asset import create_canonical_asset_from_capture

    try:
        asset = await create_canonical_asset_from_capture(
            owner_user_id=str(user["id"]).strip(),
            capture_id=capture_id,
        )
    except ValueError as exc:
        raise ValidationError("capture_id", str(exc)) from exc
    if asset is None:
        raise _not_found(capture_id)
    return success(data=asset.model_dump(mode="json"))
