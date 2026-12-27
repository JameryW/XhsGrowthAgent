"""Tests for creating a CanonicalAsset from a distilled Capture (M14)."""

from __future__ import annotations

import pytest

from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import personal_identity as pi_db
from backend.services.capture_service import create_capture, distill_capture
from backend.services.capture_to_asset import create_canonical_asset_from_capture


@pytest.fixture(autouse=True)
def _clean_stores() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()


async def test_distilled_capture_seeds_canonical_asset_with_lineage_and_privacy() -> None:
    capture = await create_capture(
        owner_user_id="alice",
        content="先写清母本，再分发各端。每个渠道都有自己的节奏。证据始终可追溯。",
        title="一思多端",
        tags=["创作", "增长"],
        privacy_level=cap_db.CapturePrivacy.UNLISTED,
        account_id="acc-1",
    )
    with pytest.raises(ValueError, match="must be distilled"):
        await create_canonical_asset_from_capture(
            owner_user_id="alice", capture_id=capture.capture_id
        )

    distilled, _proposal = await distill_capture(capture.capture_id, owner_user_id="alice")
    asset = await create_canonical_asset_from_capture(
        owner_user_id="alice", capture_id=capture.capture_id
    )
    assert asset is not None
    assert asset.owner_user_id == "alice"
    assert asset.account_id == "acc-1"
    assert asset.source_capture_ids == (capture.capture_id,)
    assert asset.thesis == distilled.distilled_card["thesis"]
    assert asset.sensitivity == "unlisted"
    assert asset.structured_body["title"] == "一思多端"
    assert asset.structured_body["summary"] == asset.thesis
    assert asset.structured_body["key_points"] == distilled.distilled_card["key_points"]
    assert set(asset.structured_body["tags"]) >= {"创作", "增长"}
    stored = await ca_db.get_canonical_asset(asset.asset_id, owner_user_id="alice")
    assert stored is not None and stored.asset_id == asset.asset_id


async def test_capture_to_asset_is_owner_scoped_and_missing_capture_returns_none() -> None:
    capture = await create_capture(owner_user_id="alice", content="Alice private thought.")
    await distill_capture(capture.capture_id, owner_user_id="alice")

    assert (
        await create_canonical_asset_from_capture(
            owner_user_id="bob", capture_id=capture.capture_id
        )
        is None
    )
    assert (
        await create_canonical_asset_from_capture(owner_user_id="alice", capture_id="cap_missing")
        is None
    )
    assert await ca_db.list_canonical_assets("bob") == []
