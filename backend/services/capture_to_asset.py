"""Create a CanonicalAsset from a distilled Capture knowledge card (M14).

Closes Loop A → Loop B: a distilled capture (with its deterministic knowledge
card) can seed an immutable, platform-agnostic idea master carrying
``source_capture_ids`` lineage.  It never mutates the PersonalModel and keeps
the capture's privacy level as the asset sensitivity.
"""

from __future__ import annotations

from typing import Any

from backend.channels.protocol import CanonicalAsset
from backend.db.captures import CaptureStatus, get_capture_item
from backend.services.canonical_asset_service import create_canonical_asset
from backend.services.capture_service import build_distilled_card

__all__ = ["create_canonical_asset_from_capture"]


async def create_canonical_asset_from_capture(
    *,
    owner_user_id: str,
    capture_id: str,
) -> CanonicalAsset | None:
    """Build a CanonicalAsset from one owned distilled capture.

    Returns ``None`` when the capture is missing or belongs to another owner.
    Raises ``ValueError`` when the capture has not been distilled yet.
    """
    owner = (owner_user_id or "").strip()
    cid = (capture_id or "").strip()
    if not owner or not cid:
        return None
    capture = await get_capture_item(cid, owner_user_id=owner)
    if capture is None:
        return None
    if capture.status is not CaptureStatus.DISTILLED:
        raise ValueError("capture must be distilled before creating a canonical asset")
    card: dict[str, Any] = capture.distilled_card or build_distilled_card(capture)
    thesis = str(card.get("thesis") or capture.title or capture.content[:500]).strip()[:500]
    if not thesis:
        raise ValueError("capture has no usable thesis for a canonical asset")
    raw_points = card.get("key_points")
    key_points = (
        [str(point).strip()[:500] for point in raw_points if str(point).strip()][:10]
        if isinstance(raw_points, list)
        else []
    )
    raw_tags = card.get("suggested_tags")
    tags = list(
        dict.fromkeys(
            [
                *(str(tag).strip() for tag in capture.tags if str(tag).strip()),
                *(
                    [str(tag).strip() for tag in raw_tags if str(tag).strip()]
                    if isinstance(raw_tags, list)
                    else []
                ),
            ]
        )
    )[:20]
    structured_body = {
        "title": (capture.title or thesis)[:80],
        "summary": thesis,
        "key_points": key_points,
        "tags": tags,
    }
    return await create_canonical_asset(
        owner_user_id=owner,
        thesis=thesis,
        structured_body=structured_body,
        source_capture_ids=(capture.capture_id,),
        sensitivity=capture.privacy_level.value,
        account_id=capture.account_id,
    )
