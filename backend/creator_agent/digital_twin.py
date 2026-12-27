"""Digital Twin Q&A grounded strictly in the active Personal Model (M3-1).

Every answer is deterministically derived from verified evidence, knowledge
claims, preferences, decision policies, and personal values/boundaries inside
the active ``CreatorModel`` (plus optional ``RelationshipMemory``). When no
supporting evidence matches the question, the twin honestly returns
``status="insufficient_evidence"`` instead of inventing facts.

When asked to propose an action, it delegates exclusively to
``CreatorAdvisor.plan_action(ActionIntentRequest(...))``, producing a durable
``pending_confirmation`` intent. It never resolves or executes actions and
refuses ``ActionCapability.PUBLISH`` proposals.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from backend.creator_agent.advisor import CreatorAdvisor
from backend.creator_agent.models import (
    ActionCapability,
    ActionIntent,
    ActionIntentRequest,
    ActionStatus,
    CreatorModel,
    Evidence,
    RelationshipMemory,
    utc_now_iso,
)
from backend.creator_agent.repository import (
    ActionValidationError,
    CreatorModelMissingError,
)

__all__ = [
    "DigitalTwinCitation",
    "DigitalTwinRequest",
    "DigitalTwinResponse",
    "DigitalTwinStatus",
    "ask_digital_twin",
]

_ASCII_WORD_RE = re.compile(r"[a-z0-9_]{2,}")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]{2,}")
_STOPWORDS = frozenset(
    {
        "what",
        "when",
        "where",
        "which",
        "that",
        "this",
        "with",
        "from",
        "have",
        "does",
        "about",
        "your",
        "their",
        "should",
        "would",
        "could",
        "into",
        "also",
    }
)


class DigitalTwinStatus(StrEnum):
    """Explicit grounding status for a Digital Twin answer."""

    GROUNDED = "grounded"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class DigitalTwinCitation(BaseModel):
    """One verified evidence citation supporting a Digital Twin answer."""

    evidence_id: str
    source_kind: str
    source_ref: str
    claim: str
    source_section: Literal[
        "knowledge",
        "preference",
        "policy",
        "value_boundary",
        "evidence",
        "relationship",
    ]


class DigitalTwinRequest(BaseModel):
    """Question (and optional non-publish intent proposal) for the Digital Twin."""

    account_id: str = Field(min_length=1, max_length=128)
    audience_id: str | None = Field(default=None, max_length=128)
    question: str = Field(min_length=1, max_length=2000)
    decision_id: str | None = Field(default=None, max_length=128)
    propose_action_kind: ActionCapability | None = None
    candidate_ids: list[str] = Field(default_factory=list, max_length=50)
    rationale: str = Field(default="", max_length=1000)
    max_citations: int = Field(default=5, ge=1, le=20)


class DigitalTwinResponse(BaseModel):
    """Grounded Digital Twin answer with citations and optional pending intent."""

    account_id: str
    model_revision: int
    status: DigitalTwinStatus
    answer: str
    citations: list[DigitalTwinCitation] = Field(default_factory=list)
    applied_boundaries: list[str] = Field(default_factory=list)
    relationship_summary: str | None = None
    proposed_action: ActionIntent | None = None
    answered_at: str


def _tokenize(text: str) -> set[str]:
    lowered = (text or "").lower()
    tokens = {tok for tok in _ASCII_WORD_RE.findall(lowered) if tok not in _STOPWORDS}
    for run in _CJK_RUN_RE.findall(lowered):
        if len(run) <= 4:
            tokens.add(run)
        for i in range(len(run) - 1):
            tokens.add(run[i : i + 2])
    return tokens


def _overlap_score(query_tokens: set[str], target_text: str) -> int:
    if not query_tokens or not target_text:
        return 0
    target_tokens = _tokenize(target_text)
    if not target_tokens:
        return 0
    return len(query_tokens & target_tokens)


def _format_relationship_summary(rel: RelationshipMemory) -> str:
    parts = [f"interactions={rel.interaction_count}"]
    if rel.accepted_candidate_ids:
        parts.append(f"accepted={','.join(rel.accepted_candidate_ids[:5])}")
    if rel.rejected_candidate_ids:
        parts.append(f"rejected={','.join(rel.rejected_candidate_ids[:5])}")
    if rel.latest_correction:
        parts.append(f"latest_correction={rel.latest_correction[:120]}")
    return "; ".join(parts)


def _collect_matches(
    model: CreatorModel,
    question: str,
    max_citations: int,
) -> tuple[list[DigitalTwinCitation], list[str], list[str]]:
    """Return (citations, summary_lines, applied_boundaries)."""
    query_tokens = _tokenize(question)
    evidence_by_id: dict[str, Evidence] = {ev.evidence_id: ev for ev in model.evidence}

    scored_citations: list[tuple[int, DigitalTwinCitation]] = []
    seen_pairs: set[tuple[str, str]] = set()
    summary_lines: list[tuple[int, str]] = []
    applied_boundaries: list[str] = []

    def add_evidence(
        evidence_id: str,
        section: Literal["knowledge", "preference", "policy", "value_boundary", "evidence"],
        score: int,
    ) -> None:
        ev = evidence_by_id.get(evidence_id)
        if ev is None:
            return
        key = (section, ev.evidence_id)
        if key in seen_pairs:
            return
        seen_pairs.add(key)
        scored_citations.append(
            (
                score,
                DigitalTwinCitation(
                    evidence_id=ev.evidence_id,
                    source_kind=ev.source_kind.value,
                    source_ref=ev.source_ref,
                    claim=ev.claim,
                    source_section=section,
                ),
            )
        )

    for claim in model.knowledge:
        score = _overlap_score(query_tokens, claim.statement)
        if score > 0:
            summary_lines.append((score + 2, f"Knowledge: {claim.statement}"))
            for eid in claim.evidence_ids:
                add_evidence(eid, "knowledge", score + 2)

    for pref in model.preferences:
        haystack = f"{pref.label} {pref.rationale} {' '.join(pref.tags)}"
        score = _overlap_score(query_tokens, haystack)
        if score > 0:
            summary_lines.append(
                (score + 1, f"Preference ({pref.stance.value}): {pref.label}")
            )
            for eid in pref.evidence_ids:
                add_evidence(eid, "preference", score + 1)

    for policy in model.policies:
        haystack = (
            f"{policy.label} {policy.rationale} "
            f"{' '.join(policy.preferred_tags)} {' '.join(policy.excluded_tags)}"
        )
        score = _overlap_score(query_tokens, haystack)
        if score > 0:
            summary_lines.append((score + 1, f"Policy: {policy.label} — {policy.rationale}"))
            for eid in policy.evidence_ids:
                add_evidence(eid, "policy", score + 1)

    for boundary in model.values_and_boundaries:
        haystack = f"{boundary.principle} {boundary.rationale} {boundary.category}"
        score = _overlap_score(query_tokens, haystack)
        if boundary.non_negotiable or score > 0:
            applied_boundaries.append(boundary.principle)
        if score > 0:
            summary_lines.append((score + 1, f"Boundary: {boundary.principle}"))
            for eid in boundary.evidence_ids:
                add_evidence(eid, "value_boundary", score + 1)

    for ev in model.evidence:
        score = _overlap_score(query_tokens, f"{ev.claim} {ev.source_ref}")
        if score > 0:
            add_evidence(ev.evidence_id, "evidence", score)
            summary_lines.append((score, f"Evidence: {ev.claim}"))

    scored_citations.sort(key=lambda item: (-item[0], item[1].evidence_id))
    citations = [cit for _, cit in scored_citations[:max_citations]]
    summary_lines.sort(key=lambda item: (-item[0], item[1]))
    deduped_lines = list(dict.fromkeys(line for _, line in summary_lines))[:max_citations]
    deduped_boundaries = list(dict.fromkeys(applied_boundaries))
    return citations, deduped_lines, deduped_boundaries


async def ask_digital_twin(
    advisor: CreatorAdvisor,
    request: DigitalTwinRequest,
) -> DigitalTwinResponse:
    """Answer a question using only verified evidence inside the active Personal Model."""
    account_id = request.account_id.strip()
    model = await advisor._repository.get_model(account_id)
    if model is None:
        raise CreatorModelMissingError(account_id)

    relationship_summary: str | None = None
    if request.audience_id and request.audience_id.strip():
        try:
            rel = await advisor.get_relationship(account_id, request.audience_id.strip())
            if rel.interaction_count > 0 or rel.latest_correction:
                relationship_summary = _format_relationship_summary(rel)
        except Exception:
            relationship_summary = None

    citations, lines, applied_boundaries = _collect_matches(
        model, request.question, request.max_citations
    )

    proposed_action: ActionIntent | None = None
    if request.propose_action_kind is not None:
        if request.propose_action_kind is ActionCapability.PUBLISH:
            raise ActionValidationError(
                "digital twin cannot propose publish intents directly"
            )
        if not request.decision_id or not request.decision_id.strip():
            raise ActionValidationError(
                "decision_id is required when proposing an action intent"
            )
        intent = await advisor.plan_action(
            ActionIntentRequest(
                account_id=account_id,
                decision_id=request.decision_id.strip(),
                action_kind=request.propose_action_kind,
                candidate_ids=list(request.candidate_ids),
                idempotency_key=(
                    f"twin:{account_id}:{request.decision_id.strip()}:"
                    f"{request.propose_action_kind.value}"
                ),
            )
        )
        if intent.status is not ActionStatus.PENDING_CONFIRMATION:
            raise ActionValidationError(
                f"expected pending_confirmation intent, got {intent.status.value}"
            )
        proposed_action = intent

    if not citations:
        answer = (
            "Insufficient verified evidence in the active Personal Model to answer "
            "this question without speculation. Add supporting evidence or submit a "
            "capture for human review first."
        )
        status = DigitalTwinStatus.INSUFFICIENT_EVIDENCE
    else:
        answer = "\n".join(lines) if lines else citations[0].claim
        if applied_boundaries:
            answer += "\nBoundaries applied: " + "; ".join(applied_boundaries[:3])
        status = DigitalTwinStatus.GROUNDED

    return DigitalTwinResponse(
        account_id=account_id,
        model_revision=model.revision,
        status=status,
        answer=answer,
        citations=citations,
        applied_boundaries=applied_boundaries,
        relationship_summary=relationship_summary,
        proposed_action=proposed_action,
        answered_at=utc_now_iso(),
    )
