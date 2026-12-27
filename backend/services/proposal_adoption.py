"""Human-approved adoption of a Capture EvidenceProposal into the PersonalModel (M7-1).

Distillation only projects a read-only :class:`EvidenceProposal`.  This module
is the explicit, optimistic-concurrency-guarded step a creator takes to adopt
that proposal as durable Evidence in a new append-only Model Revision.  It
never runs automatically: only the authenticated adopt endpoint invokes it.
"""

from __future__ import annotations

from typing import Any

from backend.creator_agent.models import (
    CreatorModelDefinition,
    EvidenceProposal,
    ModelRevisionSource,
)
from backend.creator_agent.repository import (
    CreatorModelMissingError,
    CreatorModelRevisionConflictError,
)
from backend.db.captures import CaptureStatus, get_capture_item
from backend.db.creator_agent import get_repository
from backend.services.capture_service import capture_to_evidence_proposal

__all__ = ["adopt_capture_proposal"]


def _definition_with_proposal(model: Any, proposal: EvidenceProposal) -> CreatorModelDefinition:
    data = model.model_dump(
        exclude={"account_id", "creator_id", "revision", "created_at", "updated_at"}
    )
    evidence = list(data.get("evidence") or [])
    evidence.append(proposal.evidence.model_dump(mode="json"))
    data["evidence"] = evidence
    if proposal.draft_preference is not None:
        preferences = list(data.get("preferences") or [])
        preferences.append(proposal.draft_preference.model_dump(mode="json"))
        data["preferences"] = preferences
    return CreatorModelDefinition.model_validate(data)


async def adopt_capture_proposal(
    *,
    owner_user_id: str,
    capture_id: str,
    account_id: str,
    expected_revision: int,
) -> dict[str, Any] | None:
    """Adopt one distilled capture's proposal into a new model revision.

    Returns ``None`` when the capture does not exist for this owner.  Raises
    :class:`ValueError` when the capture has not been distilled yet,
    :class:`CreatorModelMissingError` when the target account has no model,
    and :class:`CreatorModelRevisionConflictError` on a stale
    ``expected_revision``.  Adopting the same evidence twice is idempotent and
    does not create a redundant revision.
    """
    owner = (owner_user_id or "").strip()
    cid = (capture_id or "").strip()
    aid = (account_id or "").strip()
    if not owner or not cid or not aid:
        raise ValueError("owner_user_id, capture_id and account_id are required")

    capture = await get_capture_item(cid, owner_user_id=owner)
    if capture is None:
        return None
    if capture.status is not CaptureStatus.DISTILLED:
        raise ValueError("capture must be distilled before its proposal can be adopted")

    proposal = capture_to_evidence_proposal(capture)
    repo = get_repository()
    current = await repo.get_model(aid)
    if current is None:
        raise CreatorModelMissingError(aid)
    if int(expected_revision) != current.revision:
        raise CreatorModelRevisionConflictError(int(expected_revision), current.revision)

    if any(item.evidence_id == proposal.evidence.evidence_id for item in current.evidence):
        return {
            "adopted": False,
            "already_present": True,
            "revision": current.revision,
            "model": current.model_dump(mode="json"),
            "proposal": proposal.model_dump(mode="json"),
        }

    definition = _definition_with_proposal(current, proposal)
    saved = await repo.save_model(
        aid,
        definition,
        expected_revision=int(expected_revision),
        source=ModelRevisionSource.PROPOSAL_ADOPTION,
    )
    return {
        "adopted": True,
        "already_present": False,
        "revision": saved.revision,
        "model": saved.model_dump(mode="json"),
        "proposal": proposal.model_dump(mode="json"),
    }
