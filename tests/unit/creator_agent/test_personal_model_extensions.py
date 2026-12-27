"""Unit tests for M1 PersonalModel additive extensions (backward compat)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.creator_agent.models import (
    CreatorModelDefinition,
    Evidence,
    EvidenceSource,
    GrowthGoal,
    SkillNode,
    ValueBoundary,
)


def _ev(eid: str = "ev1") -> Evidence:
    return Evidence(
        evidence_id=eid,
        source_kind=EvidenceSource.CREATOR_STATEMENT,
        source_ref="brain://test",
        claim="Test evidence",
        observed_at="2026-12-27T00:00:00Z",
        confidence=0.9,
    )


def test_legacy_snapshot_without_m1_fields_still_validates() -> None:
    model = CreatorModelDefinition.model_validate(
        {
            "identity_summary": "Legacy creator",
            "domains": ["AI"],
            "evidence": [_ev().model_dump(mode="json")],
        }
    )
    assert model.values_and_boundaries == []
    assert model.growth_goals == []
    assert model.skill_graph == []


def test_m1_fields_round_trip_and_validate_evidence_refs() -> None:
    model = CreatorModelDefinition(
        identity_summary="Modern creator",
        domains=["AI", "Growth"],
        evidence=[_ev("ev1")],
        values_and_boundaries=[
            ValueBoundary(
                boundary_id="b1",
                principle="Never publish unverified claims",
                evidence_ids=["ev1"],
            )
        ],
        growth_goals=[
            GrowthGoal(goal_id="g1", title="Ship weekly essays", horizon="weekly")
        ],
        skill_graph=[
            SkillNode(
                skill_id="s1",
                name="System Architecture",
                proficiency=0.85,
                blind_spots=["short video editing"],
            )
        ],
    )
    assert model.values_and_boundaries[0].non_negotiable is True
    assert model.growth_goals[0].status == "active"
    assert model.skill_graph[0].proficiency == 0.85

    with pytest.raises(ValidationError, match="unknown evidence"):
        CreatorModelDefinition(
            identity_summary="Bad ref",
            evidence=[_ev("ev1")],
            values_and_boundaries=[
                ValueBoundary(boundary_id="b1", principle="X", evidence_ids=["missing"])
            ],
        )

    with pytest.raises(ValidationError, match="duplicate growth goal id"):
        CreatorModelDefinition(
            identity_summary="Dup goal",
            growth_goals=[
                GrowthGoal(goal_id="g1", title="A"),
                GrowthGoal(goal_id="g1", title="B"),
            ],
        )
