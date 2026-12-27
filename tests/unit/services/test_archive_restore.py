"""Tests for Portable Personal Archive v2 restore (M8)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from backend.channels.protocol import CanonicalAsset
from backend.creator_agent import (
    CreatorModelDefinition,
    CreatorModelStore,
    DecisionRecord,
    DecisionStatus,
    Evidence,
    EvidenceSource,
    ModelRevisionSource,
)
from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import creator_agent as ca_repo_db
from backend.db import growth_scorecard as gs_db
from backend.db import personal_identity as pi_db
from backend.scheduler import store as sched_store
from backend.services.archive_restore import restore_personal_archive
from backend.services.canonical_asset_service import adapt_asset_parallel, create_canonical_asset
from backend.services.capture_service import create_capture, distill_capture
from backend.services.personal_archive import (
    ARCHIVE_FORMAT_VERSION,
    export_personal_archive,
    verify_personal_archive,
)


def _reset_all() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()
    sched_store._reset_memory_store()
    gs_db._reset_memory_store()
    ca_repo_db._reset_memory_store()


async def _seed_alice():
    identity = await pi_db.ensure_personal_identity_for_owner("alice", "Alice Creator")
    await pi_db.update_personal_identity(
        identity.person_id,
        owner_user_id="alice",
        bio="Writes calm evidence-backed essays.",
        primary_language="zh-CN",
    )
    await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="own_site",
        account_ref="blog",
        display_name="Blog",
        scopes=["channel:write"],
        config={"export_dir": "/tmp/alice-blog"},
    )
    await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="xhs",
        account_ref="acc-1",
        display_name="XHS Main",
    )
    capture = await create_capture(
        owner_user_id="alice",
        content="Long-term compounding beats chasing every trend.",
        title="Compounding",
        tags=["growth"],
    )
    await distill_capture(capture.capture_id, owner_user_id="alice")
    asset = await create_canonical_asset(
        owner_user_id="alice",
        thesis="Compounding personal growth archive",
        structured_body={"key_points": ["Own your archive", "Verify by checksum"]},
    )
    site_binding = next(
        ch
        for ch in await pi_db.list_channel_bindings(identity.person_id, owner_user_id="alice")
        if ch.platform == "own_site"
    )
    await adapt_asset_parallel(asset, [site_binding])

    repo = ca_repo_db.DurableCreatorAgentRepository()
    store = CreatorModelStore(repo)
    await store.save(
        "acc-1",
        CreatorModelDefinition(
            identity_summary="Builder v1",
            evidence=[
                Evidence(
                    evidence_id="ev_base",
                    source_kind=EvidenceSource.CREATOR_STATEMENT,
                    source_ref="note://base",
                    claim="Base claim",
                )
            ],
        ),
        expected_revision=0,
    )
    await store.save(
        "acc-1",
        CreatorModelDefinition(
            identity_summary="Builder v2",
            evidence=[
                Evidence(
                    evidence_id="ev_base",
                    source_kind=EvidenceSource.CREATOR_STATEMENT,
                    source_ref="note://base",
                    claim="Base claim",
                ),
                Evidence(
                    evidence_id="ev_next",
                    source_kind=EvidenceSource.CREATOR_CONTENT,
                    source_ref="capture://reflection/cap-1",
                    claim="Compounding claim",
                ),
            ],
        ),
        expected_revision=1,
    )
    now = datetime(2026, 12, 28, tzinfo=UTC).isoformat()
    await repo.create_decision(
        DecisionRecord(
            decision_id="dec_archive_1",
            account_id="acc-1",
            audience_id="aud-1",
            creator_id="creator_1",
            model_revision=2,
            goal="Restore test decision",
            status=DecisionStatus.RECOMMENDED,
            created_at=now,
            updated_at=now,
        )
    )
    await gs_db.insert_scorecard_snapshot(
        {
            "snapshot_id": "snap_archive_1",
            "person_id": identity.person_id,
            "owner_user_id": "alice",
            "period_days": 7,
            "scorecard": {"composite_score": None},
            "created_at": now,
        }
    )
    await gs_db.insert_periodic_review(
        {
            "review_id": "rev_archive_1",
            "snapshot_id": "snap_archive_1",
            "person_id": identity.person_id,
            "owner_user_id": "alice",
            "period_days": 7,
            "created_at": now,
            "scorecard": {"composite_score": None},
            "next_cycle_topics": ["Compounding"],
            "model_suggestions": [],
            "markdown_brief": "# Growth Review (7d)",
        }
    )
    return identity, capture, asset


async def test_export_v2_contains_raw_restore_sections() -> None:
    _reset_all()
    _identity, capture, asset = await _seed_alice()
    archive = await export_personal_archive(owner_user_id="alice")
    assert ARCHIVE_FORMAT_VERSION == 2
    assert archive["manifest"]["format_version"] == 2
    assert verify_personal_archive(archive)["valid"] is True
    files = archive["files"]
    assert "canonical_assets.jsonl" in files
    assert asset.asset_id in files["canonical_assets.jsonl"]
    assert "distribution_runs.jsonl" in files
    assert "periodic_reviews.jsonl" in files
    assert capture.capture_id in files["captures.jsonl"]


async def test_restore_into_clean_environment_is_complete_and_idempotent() -> None:
    _reset_all()
    identity, capture, asset = await _seed_alice()
    archive = await export_personal_archive(owner_user_id="alice")
    exported_ids = {row.capture_id for row in await cap_db.list_capture_items("alice", limit=200)}
    assert exported_ids == {capture.capture_id}
    exported_asset = await ca_db.get_canonical_asset(asset.asset_id, owner_user_id="alice")
    assert exported_asset is not None

    # Clean-room: drop every in-memory store, then restore into a new owner.
    _reset_all()
    expected_counts = {
        "channels": 2,
        "captures": 1,
        "canonical_assets": 1,
        "distribution_runs": 1,
        "model_revisions": 2,
        "decisions": 1,
        "scorecard_snapshots": 1,
        "periodic_reviews": 1,
    }

    dry = await restore_personal_archive(archive, owner_user_id="bob", dry_run=True)
    assert dry["dry_run"] is True
    assert dry["identity"]["created"] is True
    assert dry["valid"] is True
    for section, count in expected_counts.items():
        assert dry[section]["restored"] == count, section
        assert dry[section]["skipped_existing"] == 0, section
    # Dry run writes nothing.
    assert await pi_db.get_personal_identity_by_owner("bob") is None
    assert await ca_db.list_canonical_assets("bob") == []
    assert await ca_repo_db.DurableCreatorAgentRepository().get_model("acc-1") is None

    restored = await restore_personal_archive(archive, owner_user_id="bob", dry_run=False)
    assert restored["dry_run"] is False
    assert restored["identity"]["created"] is True
    for section, count in expected_counts.items():
        assert restored[section]["restored"] == count, section
        assert restored[section]["skipped_existing"] == 0, section
    assert restored["warnings"] == []

    bob_identity = await pi_db.get_personal_identity_by_owner("bob")
    assert bob_identity is not None
    assert bob_identity.person_id == restored["person_id"]
    assert bob_identity.person_id != identity.person_id
    assert bob_identity.display_name == "Alice Creator"
    assert bob_identity.bio == "Writes calm evidence-backed essays."

    bob_channels = await pi_db.list_channel_bindings(bob_identity.person_id, owner_user_id="bob")
    assert {(ch.platform, ch.account_ref) for ch in bob_channels} == {
        ("own_site", "blog"),
        ("xhs", "acc-1"),
    }
    blog_binding = next(ch for ch in bob_channels if ch.platform == "own_site")
    assert blog_binding.scopes == ("channel:write",)
    assert blog_binding.config == {"export_dir": "/tmp/alice-blog"}

    bob_capture = await cap_db.get_capture_item(capture.capture_id, owner_user_id="bob")
    assert bob_capture is not None
    assert bob_capture.owner_user_id == "bob"
    assert bob_capture.person_id == bob_identity.person_id
    assert bob_capture.content == "Long-term compounding beats chasing every trend."
    assert bob_capture.status.value == "distilled"
    assert bob_capture.distilled_card is not None

    bob_asset = await ca_db.get_canonical_asset(asset.asset_id, owner_user_id="bob")
    assert bob_asset is not None
    assert isinstance(bob_asset, CanonicalAsset)
    assert bob_asset.owner_user_id == "bob"
    assert bob_asset.person_id == bob_identity.person_id
    assert bob_asset.thesis == exported_asset.thesis
    assert bob_asset.structured_body == exported_asset.structured_body

    bob_runs = await ca_db.list_distribution_runs("bob", limit=50)
    assert len(bob_runs) == 1
    assert bob_runs[0].asset_id == asset.asset_id
    assert bob_runs[0].owner_user_id == "bob"
    assert bob_runs[0].channel_id == blog_binding.channel_id

    repo = ca_repo_db.DurableCreatorAgentRepository()
    page = await repo.list_model_revisions("acc-1", limit=10)
    assert [item.revision for item in page.items] == [2, 1]
    assert {item.source for item in page.items} == {ModelRevisionSource.CREATOR_EDIT}
    current = await repo.get_model("acc-1")
    assert current is not None and current.revision == 2
    assert current.identity_summary == "Builder v2"
    assert [ev.evidence_id for ev in current.evidence] == ["ev_base", "ev_next"]
    decision = await repo.get_decision("acc-1", "dec_archive_1")
    assert decision is not None and decision.goal == "Restore test decision"

    snapshots = await gs_db.list_scorecard_snapshots("bob", limit=20)
    assert [row["snapshot_id"] for row in snapshots] == ["snap_archive_1"]
    assert snapshots[0]["owner_user_id"] == "bob"
    assert snapshots[0]["person_id"] == bob_identity.person_id
    reviews = await gs_db.list_periodic_reviews("bob", limit=20)
    assert [row["review_id"] for row in reviews] == ["rev_archive_1"]

    # Re-importing the same archive skips everything and creates no duplicates.
    again = await restore_personal_archive(archive, owner_user_id="bob", dry_run=False)
    for section, count in expected_counts.items():
        assert again[section]["restored"] == 0, section
        assert again[section]["skipped_existing"] == count, section
    assert len(await ca_db.list_canonical_assets("bob")) == 1
    assert len(await ca_db.list_distribution_runs("bob", limit=50)) == 1
    assert len(await gs_db.list_scorecard_snapshots("bob", limit=20)) == 1
    assert len(await gs_db.list_periodic_reviews("bob", limit=20)) == 1
    assert len((await repo.list_model_revisions("acc-1", limit=10)).items) == 2
    assert len(await cap_db.list_capture_items("bob", limit=50)) == 1


async def test_restore_rejects_tampered_archive_and_unsupported_version() -> None:
    _reset_all()
    await _seed_alice()
    archive = await export_personal_archive(owner_user_id="alice")

    tampered = {
        "manifest": archive["manifest"],
        "files": {**archive["files"], "identity.json": archive["files"]["identity.json"] + " "},
    }
    with pytest.raises(ValueError, match="integrity verification failed"):
        await restore_personal_archive(tampered, owner_user_id="bob", dry_run=True)

    bad_version = {
        "manifest": {**archive["manifest"], "format_version": 99},
        "files": archive["files"],
    }
    report = verify_personal_archive(bad_version)
    assert report["valid"] is False
    assert "unsupported_format_version:99" in report["mismatches"]
    with pytest.raises(ValueError, match="integrity verification failed"):
        await restore_personal_archive(bad_version, owner_user_id="bob", dry_run=True)
