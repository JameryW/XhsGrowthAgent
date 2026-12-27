"""Unit tests for 4D Growth Scorecard & read-only periodic reviews (M4-1)."""

from __future__ import annotations

import pytest

from backend.creator_agent import (
    CreatorModelDefinition,
    CreatorModelStore,
    Evidence,
    EvidenceSource,
    GrowthGoal,
    SkillNode,
)
from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import channel_metrics as cm_db
from backend.db import creator_agent as ca_repo_db
from backend.db import growth_scorecard as gs_db
from backend.db import personal_identity as pi_db
from backend.scheduler import store as sched_store
from backend.services.canonical_asset_service import adapt_asset_parallel, create_canonical_asset
from backend.services.capture_service import create_capture, distill_capture
from backend.services.growth_scorecard import SCORECARD_WEIGHTS, compute_growth_scorecard
from backend.services.periodic_review import generate_periodic_review


def _reset_all() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()
    sched_store._reset_memory_store()
    gs_db._reset_memory_store()
    ca_repo_db._reset_memory_store()
    cm_db._reset_memory_store()


async def test_scorecard_weights_and_honest_empty_state() -> None:
    _reset_all()
    assert sum(SCORECARD_WEIGHTS.values()) == pytest.approx(1.0)

    card = await compute_growth_scorecard(owner_user_id="alice", period_days=7)
    assert card.has_any_data is False
    assert card.observed_dimensions == 0
    assert card.composite_score is None
    for dim in card.dimensions.values():
        assert dim.has_data is False
        assert dim.value is None
        assert dim.empty_reason is not None


async def test_scorecard_populated_and_review_never_mutates_model() -> None:
    _reset_all()
    ident = await pi_db.ensure_personal_identity_for_owner("alice")
    b_xhs = await pi_db.bind_channel(
        ident.person_id, "alice", platform="xhs", account_ref="acc_gs", display_name="XHS"
    )
    b_site = await pi_db.bind_channel(
        ident.person_id, "alice", platform="own_site", account_ref="blog", display_name="Blog"
    )

    repo = ca_repo_db.DurableCreatorAgentRepository()
    store = CreatorModelStore(repo)
    saved = await store.save(
        account_id="acc_gs",
        definition=CreatorModelDefinition(
            identity_summary="Builder",
            evidence=[
                Evidence(
                    evidence_id="ev1",
                    source_kind=EvidenceSource.CREATOR_STATEMENT,
                    source_ref="note://1",
                    claim="Compound ideas daily.",
                )
            ],
            growth_goals=[GrowthGoal(goal_id="g1", title="Ship weekly essays")],
            skill_graph=[
                SkillNode(skill_id="s1", name="Systems", blind_spots=["Distribution cadence"])
            ],
        ),
        expected_revision=0,
    )
    cap = await create_capture(owner_user_id="alice", content="Write once, distribute cleanly.")
    await distill_capture(cap.capture_id, owner_user_id="alice")
    asset = await create_canonical_asset(owner_user_id="alice", thesis="Compounding scorecard")
    await adapt_asset_parallel(asset, [b_xhs, b_site])

    review = await generate_periodic_review(owner_user_id="alice", period_days=7, persist=True)
    assert review["snapshot_id"].startswith("snap_")
    assert review["scorecard"]["has_any_data"] is True
    assert review["scorecard"]["composite_score"] is not None
    assert "Ship weekly essays" in " ".join(review["next_cycle_topics"])
    assert "Growth Review (7d)" in review["markdown_brief"]

    # Review must NEVER mutate PersonalModel revision.
    after = await store.get("acc_gs")
    assert after is not None and after.revision == saved.revision
    assert len(await gs_db.list_scorecard_snapshots("alice")) == 1
    assert len(await gs_db.list_periodic_reviews("alice")) == 1
