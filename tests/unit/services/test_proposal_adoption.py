"""Tests for human-approved capture proposal adoption into Model Revisions (M7-1)."""

from __future__ import annotations

import pytest

from backend.creator_agent import (
    CreatorModelDefinition,
    CreatorModelStore,
    Evidence,
    EvidenceSource,
    ModelRevisionSource,
)
from backend.creator_agent.repository import (
    CreatorModelMissingError,
    CreatorModelRevisionConflictError,
)
from backend.db import captures as caps_db
from backend.db import creator_agent as ca_repo_db
from backend.services.capture_service import (
    capture_to_evidence_proposal,
    create_capture,
    distill_capture,
)
from backend.services.proposal_adoption import adopt_capture_proposal


@pytest.fixture(autouse=True)
def _clean_stores() -> None:
    caps_db._reset_memory_store()
    ca_repo_db._reset_memory_store()


async def _seed(account_id: str = "acc-1"):
    store = CreatorModelStore(ca_repo_db.DurableCreatorAgentRepository())
    saved = await store.save(
        account_id,
        CreatorModelDefinition(
            identity_summary="Evidence-driven builder",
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
    capture = await create_capture(
        owner_user_id="alice",
        content="长期复利来自持续输出真实认知。",
        title="Compounding",
    )
    return store, saved, capture


async def test_adopt_distilled_capture_creates_new_revision_and_is_idempotent() -> None:
    store, saved, capture = await _seed()
    distilled, proposal = await distill_capture(capture.capture_id, owner_user_id="alice")
    assert proposal == capture_to_evidence_proposal(distilled)

    adopted = await adopt_capture_proposal(
        owner_user_id="alice",
        capture_id=capture.capture_id,
        account_id="acc-1",
        expected_revision=1,
    )
    assert adopted is not None
    assert adopted["adopted"] is True
    assert adopted["already_present"] is False
    assert adopted["revision"] == 2
    assert adopted["proposal"]["proposal_id"] == proposal.proposal_id
    evidence_ids = [ev["evidence_id"] for ev in adopted["model"]["evidence"]]
    assert evidence_ids == ["ev_base", f"ev_cap_{capture.capture_id}"]

    current = await store.get("acc-1")
    assert current is not None and current.revision == 2
    assert [ev.evidence_id for ev in current.evidence] == evidence_ids
    page = await ca_repo_db.DurableCreatorAgentRepository().list_model_revisions("acc-1", limit=10)
    assert [rev.revision for rev in page.items] == [2, 1]
    assert page.items[0].source is ModelRevisionSource.PROPOSAL_ADOPTION
    assert page.items[1].source is ModelRevisionSource.CREATOR_EDIT
    old = await ca_repo_db.DurableCreatorAgentRepository().get_model_revision("acc-1", 1)
    assert old is not None and old.revision == 1
    assert [ev.evidence_id for ev in old.model.evidence] == ["ev_base"]
    assert saved.revision == 1

    # Second adoption of the same proposal is idempotent: no revision 3.
    again = await adopt_capture_proposal(
        owner_user_id="alice",
        capture_id=capture.capture_id,
        account_id="acc-1",
        expected_revision=2,
    )
    assert again is not None
    assert again["adopted"] is False
    assert again["already_present"] is True
    assert again["revision"] == 2
    after = await store.get("acc-1")
    assert after is not None and after.revision == 2
    page2 = await ca_repo_db.DurableCreatorAgentRepository().list_model_revisions("acc-1", limit=10)
    assert [rev.revision for rev in page2.items] == [2, 1]
    assert len(after.evidence) == 2


async def test_adopt_rejects_stale_revision_undistilled_missing_capture_and_missing_model() -> None:
    _store, _saved, capture = await _seed()
    await distill_capture(capture.capture_id, owner_user_id="alice")

    with pytest.raises(CreatorModelRevisionConflictError):
        await adopt_capture_proposal(
            owner_user_id="alice",
            capture_id=capture.capture_id,
            account_id="acc-1",
            expected_revision=0,
        )

    undistilled = await create_capture(owner_user_id="alice", content="Still raw note.")
    with pytest.raises(ValueError, match="must be distilled"):
        await adopt_capture_proposal(
            owner_user_id="alice",
            capture_id=undistilled.capture_id,
            account_id="acc-1",
            expected_revision=1,
        )

    assert (
        await adopt_capture_proposal(
            owner_user_id="bob",
            capture_id=capture.capture_id,
            account_id="acc-1",
            expected_revision=1,
        )
        is None
    )

    with pytest.raises(CreatorModelMissingError):
        await adopt_capture_proposal(
            owner_user_id="alice",
            capture_id=capture.capture_id,
            account_id="acc-missing",
            expected_revision=0,
        )
