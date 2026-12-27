"""Authenticated HTTP routes for PersonalIdentity and ChannelBinding (M0-1)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.api.deps import get_current_user
from backend.api.errors import APIError, ErrorCode, ValidationError
from backend.api.responses import ApiResponse, success
from backend.db.personal_identity import (
    bind_channel,
    ensure_personal_identity_for_owner,
    get_channel_binding,
    list_channel_bindings,
    sync_xhs_account_bindings,
    unbind_channel,
    update_channel_binding,
    update_personal_identity,
)
from backend.db.pool import is_pool_ready

router = APIRouter()


class UpdatePersonalIdentityRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    bio: str | None = Field(default=None, max_length=1000)
    primary_language: str | None = Field(default=None, max_length=32)


class BindChannelRequest(BaseModel):
    platform: str = Field(min_length=1, max_length=40)
    account_ref: str = Field(min_length=1, max_length=200)
    display_name: str = Field(default="", max_length=160)
    scopes: list[str] = Field(default_factory=list, max_length=20)
    config: dict[str, Any] = Field(default_factory=dict)


class UpdateChannelRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=160)
    scopes: list[str] | None = Field(default=None, max_length=20)
    config: dict[str, Any] | None = None
    is_active: bool | None = None


def _channel_not_found(channel_id: str) -> APIError:
    return APIError(
        code=ErrorCode.ACCOUNT_NOT_FOUND,
        message=f"Channel binding '{channel_id}' not found",
        details={"channel_id": channel_id},
        status_code=404,
    )


async def _ensure_and_sync(user: dict[str, Any]) -> tuple[Any, list[Any]]:
    owner_id = str(user["id"]).strip()
    display_name = str(user.get("display_name") or user.get("username") or owner_id)
    identity = await ensure_personal_identity_for_owner(owner_id, display_name=display_name)
    if is_pool_ready():
        try:
            from backend.db.accounts import list_accounts

            owned_accounts = await list_accounts(owner_user_id=owner_id)
            if owned_accounts:
                await sync_xhs_account_bindings(owner_id, owned_accounts)
        except Exception:
            # Keep identity endpoint resilient if legacy accounts table is unavailable.
            pass
    channels = await list_channel_bindings(identity.person_id, owner_user_id=owner_id)
    return identity, channels


@router.get("/identity")
async def get_my_identity(
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Return the caller's PersonalIdentity and bound channels (auto-syncing XHS accounts)."""
    identity, channels = await _ensure_and_sync(user)
    return success(
        data={
            "identity": identity.to_dict(),
            "channels": [ch.to_dict() for ch in channels],
        }
    )


@router.put("/identity")
async def put_my_identity(
    request: UpdatePersonalIdentityRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Update display metadata on the caller's PersonalIdentity."""
    owner_id = str(user["id"]).strip()
    identity = await ensure_personal_identity_for_owner(owner_id)
    updated = await update_personal_identity(
        identity.person_id,
        owner_user_id=owner_id,
        display_name=request.display_name,
        bio=request.bio,
        primary_language=request.primary_language,
    )
    if updated is None:
        raise APIError(
            code=ErrorCode.ACCOUNT_NOT_FOUND,
            message="Personal identity not found",
            status_code=404,
        )
    return success(data=updated.to_dict())


@router.get("/channels")
async def list_my_channels(
    platform: str | None = Query(default=None),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    """List channel bindings owned by the caller."""
    owner_id = str(user["id"]).strip()
    identity = await ensure_personal_identity_for_owner(owner_id)
    if is_pool_ready():
        try:
            from backend.db.accounts import list_accounts

            owned_accounts = await list_accounts(owner_user_id=owner_id)
            if owned_accounts:
                await sync_xhs_account_bindings(owner_id, owned_accounts)
        except Exception:
            pass
    channels = await list_channel_bindings(
        identity.person_id,
        owner_user_id=owner_id,
        platform=platform,
    )
    return success(data=[ch.to_dict() for ch in channels])


@router.post("/channels")
async def create_my_channel(
    request: BindChannelRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Bind a platform account or own-site channel to the caller's PersonalIdentity."""
    owner_id = str(user["id"]).strip()
    platform = request.platform.strip().lower()
    account_ref = request.account_ref.strip()
    if not platform or not account_ref:
        raise ValidationError("platform", "platform and account_ref are required")
    identity = await ensure_personal_identity_for_owner(owner_id)
    binding = await bind_channel(
        identity.person_id,
        owner_id,
        platform=platform,
        account_ref=account_ref,
        display_name=request.display_name.strip() or account_ref,
        scopes=request.scopes,
        config=request.config,
    )
    return success(data=binding.to_dict())


@router.patch("/channels/{channel_id}")
async def patch_my_channel(
    channel_id: str,
    request: UpdateChannelRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Update a channel binding owned by the caller (cross-owner returns 404)."""
    owner_id = str(user["id"]).strip()
    updated = await update_channel_binding(
        channel_id,
        owner_user_id=owner_id,
        display_name=request.display_name,
        scopes=request.scopes,
        config=request.config,
        is_active=request.is_active,
    )
    if updated is None:
        raise _channel_not_found(channel_id)
    return success(data=updated.to_dict())


@router.delete("/channels/{channel_id}")
async def delete_my_channel(
    channel_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Unbind a channel owned by the caller (cross-owner returns 404)."""
    owner_id = str(user["id"]).strip()
    existing = await get_channel_binding(channel_id, owner_user_id=owner_id)
    if existing is None:
        raise _channel_not_found(channel_id)
    deleted = await unbind_channel(channel_id, owner_user_id=owner_id)
    if not deleted:
        raise _channel_not_found(channel_id)
    return success(data={"deleted": True, "channel_id": channel_id})


class ErasePersonRequest(BaseModel):
    confirm_person_id: str = Field(min_length=1, max_length=128)


class RestoreArchiveRequest(BaseModel):
    archive: dict[str, Any]
    dry_run: bool = True


@router.post("/archive/export")
async def export_my_archive(
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Export a portable SHA-256-checksummed JSON+Markdown archive for the caller."""
    from backend.services.personal_archive import (
        export_personal_archive,
        verify_personal_archive,
    )

    owner_id = str(user["id"]).strip()
    archive = await export_personal_archive(owner_user_id=owner_id)
    verification = verify_personal_archive(archive)
    return success(data={"archive": archive, "verification": verification})


@router.post("/archive/restore")
async def restore_my_archive(
    request: RestoreArchiveRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Verify and restore a Portable Personal Archive into the caller's stores."""
    from backend.services.archive_restore import restore_personal_archive

    owner_id = str(user["id"]).strip()
    try:
        report = await restore_personal_archive(
            request.archive,
            owner_user_id=owner_id,
            dry_run=request.dry_run,
        )
    except ValueError as exc:
        raise ValidationError("archive", str(exc)) from exc
    return success(data=report)


@router.delete("/channels/{channel_id}/erase")
async def erase_my_channel(
    channel_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Erase one channel's derived data and binding while preserving other channels."""
    from backend.services.personal_archive import erase_channel_data

    owner_id = str(user["id"]).strip()
    try:
        report = await erase_channel_data(owner_user_id=owner_id, channel_id=channel_id)
    except LookupError as exc:
        raise _channel_not_found(channel_id) from exc
    return success(data=report)


@router.delete("/erase")
async def erase_me(
    request: ErasePersonRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Erase all personal data after exact ``confirm_person_id`` confirmation."""
    from backend.services.personal_archive import erase_person_data

    owner_id = str(user["id"]).strip()
    try:
        report = await erase_person_data(
            owner_user_id=owner_id,
            confirm_person_id=request.confirm_person_id,
        )
    except ValueError as exc:
        raise ValidationError("confirm_person_id", str(exc)) from exc
    return success(data=report)
