"""Unit tests for the evidence-grounded Digital Twin (M3-1)."""

from __future__ import annotations

import pytest

from backend.creator_agent import (
    ActionCapability,
    ActionStatus,
    CreatorAdvisor,
    CreatorModelDefinition,
    CreatorModelStore,
    DecisionCandidate,
    DecisionRequest,
    DigitalTwinRequest,
    DigitalTwinStatus,
    Evidence,
    EvidenceSource,
    FeedbackInput,
    FeedbackOutcome,
    KnowledgeClaim,
    Preference,
    PreferenceStance,
    ValueBoundary,
    ask_digital_twin,
)
from backend.creator_agent.repository import ActionValidationError
from backend.db.creator_agent import DurableCreatorAgentRepository, _reset_memory_store


async def _seed_advisor() -> tuple[CreatorAdvisor, str]:
    _reset_memory_store()
    repo = DurableCreatorAgentRepository()
    store = CreatorModelStore(repo)
    advisor = CreatorAdvisor(repo)
    definition = CreatorModelDefinition(
        identity_summary="Local-first AI builder writing practical growth playbooks.",
        domains=["ai", "growth"],
        evidence=[
            Evidence(
                evidence_id="ev_tone",
                source_kind=EvidenceSource.CREATOR_STATEMENT,
                source_ref="note://brand-tone",
                claim="Prefer calm, evidence-backed writing over clickbait headlines.",
            ),
            Evidence(
                evidence_id="ev_local",
                source_kind=EvidenceSource.PRODUCT_FACT,
                source_ref="doc://arch",
                claim="Keep personal models versioned and human-approved.",
            ),
        ],
        preferences=[
            Preference(
                preference_id="pref_tone",
                label="Calm practical tone",
                stance=PreferenceStance.PREFER,
                tags=["tone", "writing"],
                evidence_ids=["ev_tone"],
            )
        ],
        knowledge=[
            KnowledgeClaim(
                claim_id="k_local",
                statement="Personal models stay versioned and require human review before updates.",
                evidence_ids=["ev_local"],
            )
        ],
        values_and_boundaries=[
            ValueBoundary(
                boundary_id="b_no_hype",
                principle="Never invent metrics or fabricate results",
                non_negotiable=True,
                evidence_ids=["ev_tone"],
            )
        ],
    )
    await store.save(
        account_id="acc_twin",
        definition=definition,
        expected_revision=0,
    )
    decision = await advisor.decide(
        DecisionRequest(
            account_id="acc_twin",
            audience_id="aud_1",
            goal="Choose writing style",
            candidates=[
                DecisionCandidate(
                    candidate_id="c_calm",
                    label="Calm essay",
                    tags=["tone"],
                    evidence=[
                        Evidence(
                            evidence_id="ev_c_calm",
                            source_kind=EvidenceSource.CREATOR_STATEMENT,
                            source_ref="note://calm",
                            claim="Calm essays retain trust.",
                        )
                    ],
                ),
                DecisionCandidate(
                    candidate_id="c_hype",
                    label="Hype thread",
                    tags=["viral"],
                    evidence=[
                        Evidence(
                            evidence_id="ev_c_hype",
                            source_kind=EvidenceSource.EXTERNAL_FACT,
                            source_ref="note://hype",
                            claim="Hype threads spike briefly.",
                        )
                    ],
                ),
            ],
        )
    )
    await advisor.record_feedback(
        "acc_twin",
        decision.decision_id,
        FeedbackInput(
            audience_id="aud_1",
            outcome=FeedbackOutcome.ACCEPTED,
            selected_candidate_id="c_calm",
            correction="Keep examples concrete.",
        ),
    )
    return advisor, decision.decision_id


async def test_digital_twin_grounded_abstention_and_relationship() -> None:
    advisor, _ = await _seed_advisor()

    grounded = await ask_digital_twin(
        advisor,
        DigitalTwinRequest(
            account_id="acc_twin",
            audience_id="aud_1",
            question="What is my writing tone and personal model principle?",
        ),
    )
    assert grounded.status is DigitalTwinStatus.GROUNDED
    assert grounded.citations
    assert any(c.evidence_id == "ev_tone" for c in grounded.citations)
    assert "Never invent metrics or fabricate results" in grounded.applied_boundaries
    assert grounded.relationship_summary is not None
    assert "Keep examples concrete." in grounded.relationship_summary

    abstained = await ask_digital_twin(
        advisor,
        DigitalTwinRequest(
            account_id="acc_twin",
            question="quantum astrophysics telescope focal length",
        ),
    )
    assert abstained.status is DigitalTwinStatus.INSUFFICIENT_EVIDENCE
    assert abstained.citations == []


async def test_digital_twin_intent_only_and_refuses_publish() -> None:
    advisor, decision_id = await _seed_advisor()

    resp = await ask_digital_twin(
        advisor,
        DigitalTwinRequest(
            account_id="acc_twin",
            question="Request more evidence on writing tone",
            decision_id=decision_id,
            propose_action_kind=ActionCapability.REQUEST_MORE_EVIDENCE,
            candidate_ids=[],
        ),
    )
    assert resp.proposed_action is not None
    assert resp.proposed_action.status is ActionStatus.PENDING_CONFIRMATION

    with pytest.raises(ActionValidationError):
        await ask_digital_twin(
            advisor,
            DigitalTwinRequest(
                account_id="acc_twin",
                question="Publish now",
                decision_id=decision_id,
                propose_action_kind=ActionCapability.PUBLISH,
            ),
        )
