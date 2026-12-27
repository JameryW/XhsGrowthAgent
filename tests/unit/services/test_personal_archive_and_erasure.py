"""Unit tests for Portable Personal Archive and graded erasure (M3-3)."""

from __future__ import annotations

import pytest

from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import personal_identity as pi_db
from backend.scheduler import store as sched_store
from backend.services.canonical_asset_service import adapt_asset_parallel, create_canonical_asset
from backend.services.capture_service import create_capture, distill_capture
from backend.services.memory_erasure import ErasureReport
from backend.services.personal_archive import (
    erase_channel_data,
    erase_person_data,
    export_personal_archive,
    verify_personal_archive,
)


def _reset_all() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()
    sched_store._reset_memory_store()


async def test_export_verify_and_tamper_detection() -> None:
    _reset_all()
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    await pi_db.bind_channel(
        identity.person_id, "alice", platform="own_site", account_ref="blog", display_name="Blog"
    )
    cap = await create_capture(owner_user_id="alice", content="Build compounding notes every day.")
    await distill_capture(cap.capture_id, owner_user_id="alice")
    await create_canonical_asset(
        owner_user_id="alice",
        thesis="Compounding personal growth archive",
        structured_body={"key_points": ["Exportable", "Checksum verified"]},
    )

    archive = await export_personal_archive(owner_user_id="alice")
    report = verify_personal_archive(archive)
    assert report["valid"] is True
    assert report["verified_files"] == archive["manifest"]["file_count"]
    assert f"knowledge_cards/{cap.capture_id}.md" in archive["files"]

    # Tamper one file -> checksum mismatch caught clean-room.
    archive["files"]["identity.json"] += "\n// tampered"
    bad = verify_personal_archive(archive)
    assert bad["valid"] is False
    assert "identity.json" in bad["mismatches"]


async def test_graded_channel_and_person_erasure_honesty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _reset_all()
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    b_xhs = await pi_db.bind_channel(
        identity.person_id, "alice", platform="xhs", account_ref="acc_xhs", display_name="XHS"
    )
    b_site = await pi_db.bind_channel(
        identity.person_id, "alice", platform="own_site", account_ref="blog", display_name="Blog"
    )
    asset = await create_canonical_asset(owner_user_id="alice", thesis="Retain across channel drop")
    await adapt_asset_parallel(asset, [b_xhs, b_site])

    ch_report = await erase_channel_data(owner_user_id="alice", channel_id=b_site.channel_id)
    assert ch_report["complete"] is True
    remaining_channels = await pi_db.list_channel_bindings(
        identity.person_id, owner_user_id="alice"
    )
    assert [c.channel_id for c in remaining_channels] == [b_xhs.channel_id]
    assert await ca_db.get_canonical_asset(asset.asset_id, owner_user_id="alice") is not None

    with pytest.raises(ValueError):
        await erase_person_data(owner_user_id="alice", confirm_person_id="wrong_id")

    async def warn_erase(account_id: str, **_: object) -> ErasureReport:
        return ErasureReport(
            mode="account_sweep",
            account_id=account_id,
            warnings=("external_store_unreachable",),
        )

    monkeypatch.setattr("backend.services.personal_archive.erase_account", warn_erase)
    p_report = await erase_person_data(
        owner_user_id="alice", confirm_person_id=identity.person_id
    )
    assert p_report["complete"] is False
    assert "external_store_unreachable" in p_report["warnings"]
    assert await pi_db.get_personal_identity_by_owner("alice") is None
    assert await ca_db.list_canonical_assets("alice") == []
