"""Domain models for creator-owned, evidence-backed decisions."""

from __future__ import annotations

import base64
import binascii
import json
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_serializer, model_validator


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class EvidenceSource(StrEnum):
    CREATOR_STATEMENT = "creator_statement"
    CREATOR_CONTENT = "creator_content"
    PRODUCT_FACT = "product_fact"
    EXTERNAL_FACT = "external_fact"
    USER_FEEDBACK = "user_feedback"


class EvidenceReferenceType(StrEnum):
    """Durable Creator Agent object types that can cite Evidence."""

    MODEL = "model"
    PREFERENCE = "preference"
    KNOWLEDGE_CLAIM = "knowledge_claim"
    DECISION_POLICY = "decision_policy"
    DECISION = "decision"
    CANDIDATE = "candidate"
    LEARNING_SIGNAL = "learning_signal"


class PreferenceStance(StrEnum):
    PREFER = "prefer"
    AVOID = "avoid"
    REQUIRE = "require"


class DecisionStatus(StrEnum):
    RECOMMENDED = "recommended"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    NO_ELIGIBLE_CANDIDATE = "no_eligible_candidate"


class ActionCapability(StrEnum):
    """Capabilities an Action Executor may perform on a confirmed intent.

    ``PUBLISH`` (P2a) is the first **side-effecting** capability: unlike the other
    three it reaches outside the process through the Tool Gateway, so its intent
    carries an artifact reference + content hash instead of ranked candidate IDs.
    """

    COMPARE_OPTIONS = "compare_options"
    SAVE_SHORTLIST = "save_shortlist"
    REQUEST_MORE_EVIDENCE = "request_more_evidence"
    PUBLISH = "publish"


# Publish payload (P2a-S1).  The ref format is validated locally instead of
# importing ``backend.state.artifacts.parse_ref``: that module imports
# ``langgraph.store.base`` at module level and the domain-models layer stays
# pydantic-only.  ``tests/unit/creator_agent/test_action_publish_payload.py`` pins
# the two definitions against each other so they cannot drift apart silently.
_ARTIFACT_REF_PREFIX = "artifact://"
_SHA256_HEX_LENGTH = 64
_PUBLISH_PAYLOAD_KEYS = ("artifact_ref", "content_hash", "thread_id")


def _validate_publish_payload(
    *,
    action_kind: ActionCapability,
    artifact_ref: str | None,
    content_hash: str | None,
    thread_id: str | None,
    candidate_ids: list[str],
    require_thread: bool = False,
) -> None:
    """Enforce the publish payload shape; every other capability must omit it.

    A mismatched combination is refused rather than silently ignored: a caller
    that attaches a publish payload to ``compare_options`` has a bug, and
    accepting it would hide that bug until execution time.

    ``thread_id`` is the one publish key that is *required at the creation
    boundary but optional on the stored row*.  An artifact ref is thread-scoped
    (``artifact://<kind>/<id>`` is only resolvable together with the thread it
    was stored under), so without it a durable intent cannot locate its own
    content -- P2a-S3 found that gap and closed it here.  It stays optional on
    ``ActionIntent`` so that a row written before this slice remains readable
    instead of turning every read into a 500; the executor refuses to publish
    when it is absent, which is where the refusal belongs."""
    if action_kind is ActionCapability.PUBLISH:
        if artifact_ref is None or not artifact_ref.strip():
            raise ValueError("publish requires artifact_ref")
        if content_hash is None or not content_hash.strip():
            raise ValueError("publish requires content_hash")
        if candidate_ids:
            raise ValueError("publish does not accept candidate IDs")
        if thread_id is not None and not thread_id.strip():
            raise ValueError("thread_id cannot be blank")
        if require_thread and thread_id is None:
            raise ValueError("publish requires thread_id")
        ref = artifact_ref.strip()
        if not ref.startswith(_ARTIFACT_REF_PREFIX):
            raise ValueError("artifact_ref must look like artifact://<kind>/<id>")
        kind, sep, artifact_id = ref[len(_ARTIFACT_REF_PREFIX) :].partition("/")
        if not sep or not kind or not artifact_id:
            raise ValueError("artifact_ref must look like artifact://<kind>/<id>")
        digest = content_hash.strip()
        if len(digest) != _SHA256_HEX_LENGTH or any(
            char not in "0123456789abcdef" for char in digest
        ):
            raise ValueError("content_hash must be a sha256 hexdigest")
        return

    if artifact_ref is not None or content_hash is not None or thread_id is not None:
        raise ValueError(f"{action_kind.value} does not accept a publish payload")


class ActionStatus(StrEnum):
    """Lifecycle state of a durable Action Intent."""

    PENDING_CONFIRMATION = "pending_confirmation"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class ActionOrigin(StrEnum):
    """Who produced an intent — and therefore which identities it must carry.

    ``CREATOR`` intents come from a creator decision: a :class:`DecisionRecord`
    names the creator and the audience, so both halves are required.  ``MAINLINE``
    intents (P1b, 票 5bb) come from the workflow's own human review approval,
    which has neither concept; filling them with a creator's identity would be
    borrowing an identity the mainline never had.  The origin is part of the
    durable row rather than something inferred from blank strings, because the
    two halves of the executor read different things.
    """

    CREATOR = "creator"
    MAINLINE = "mainline"


class ActionResolutionDisposition(StrEnum):
    """Explicit user disposition; neither disposition executes an action."""

    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class FeedbackOutcome(StrEnum):
    CONSIDERED = "considered"
    ACCEPTED = "accepted"
    PURCHASED = "purchased"
    SATISFIED = "satisfied"
    REJECTED = "rejected"
    DISSATISFIED = "dissatisfied"


class LearningStatus(StrEnum):
    OBSERVED = "observed"
    PENDING_CREATOR_REVIEW = "pending_creator_review"


class LearningSignalStatus(StrEnum):
    """Lifecycle of a feedback-derived signal awaiting creator judgement."""

    PENDING_CREATOR_REVIEW = "pending_creator_review"
    APPROVED = "approved"
    DISMISSED = "dismissed"


class CreatorReviewDisposition(StrEnum):
    """Explicit creator decision on a Learning Signal."""

    APPROVED = "approved"
    DISMISSED = "dismissed"


class ModelRevisionSource(StrEnum):
    """Which durable event caused a Creator Model revision to exist."""

    CREATOR_EDIT = "creator_edit"
    LEARNING_REVIEW = "learning_review"
    IMPORTED_HISTORY = "imported_history"
    PROPOSAL_ADOPTION = "proposal_adoption"


class ContentObservationKind(StrEnum):
    """Durable Creative Memory row families that can ground an Evidence Proposal."""

    STYLE = "style"
    PLAY = "play"
    MATERIAL = "material"


class Evidence(BaseModel):
    evidence_id: str = Field(min_length=1, max_length=128)
    source_kind: EvidenceSource
    source_ref: str = Field(min_length=1, max_length=500)
    claim: str = Field(min_length=1, max_length=2000)
    observed_at: str = ""
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class EvidenceReference(BaseModel):
    """A typed, account-scoped edge from Evidence to a durable object."""

    reference_type: EvidenceReferenceType
    target_id: str = Field(min_length=1, max_length=300)
    model_revision: int | None = Field(default=None, ge=1)


class EvidenceGraphEntry(BaseModel):
    """One Evidence node and its deduplicated provenance references."""

    evidence: Evidence
    references: list[EvidenceReference] = Field(default_factory=list, max_length=1000)


class Preference(BaseModel):
    preference_id: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=300)
    stance: PreferenceStance = PreferenceStance.PREFER
    tags: list[str] = Field(default_factory=list, max_length=50)
    applies_when: dict[str, str] = Field(default_factory=dict)
    strength: float = Field(default=0.5, ge=0.0, le=1.0)
    rationale: str = Field(default="", max_length=2000)
    evidence_ids: list[str] = Field(min_length=1, max_length=50)


class ContentObservation(BaseModel):
    """One durable Creative Memory observation, already scoped to one account.

    Carried into the Creator Agent core through an injected read seam so the
    model layer never imports the content-production storage it came from.
    """

    kind: ContentObservationKind
    source_id: str = Field(min_length=1, max_length=128)
    description: str = Field(min_length=1, max_length=300)
    measured_rate: float = Field(ge=0.0, le=1.0)
    sample_count: int = Field(default=0, ge=0)
    observed_at: str = Field(default="", max_length=64)


class EvidenceProposal(BaseModel):
    """A traceable, read-only suggestion of one Evidence node.

    Adopting a proposal still requires the creator to approve a new Model
    Revision; this object exists only to make that decision informed.
    """

    proposal_id: str = Field(min_length=1, max_length=64)
    evidence: Evidence
    draft_preference: Preference | None = None

    @model_validator(mode="after")
    def validate_draft_provenance(self) -> EvidenceProposal:
        draft = self.draft_preference
        if draft is None:
            return self
        if draft.evidence_ids != [self.evidence.evidence_id]:
            raise ValueError("draft preference must cite exactly its own evidence")
        if draft.stance is not PreferenceStance.PREFER:
            raise ValueError("draft proposals never assert an aversion")
        return self


class ContentObservationScan(BaseModel):
    """One bounded pass over an account's content observations.

    ``saturated`` records that some family filled its whole candidate window, so
    storage may hold rows that were never examined. It keeps a short result from
    being read as "there is nothing else".
    """

    observations: list[ContentObservation] = Field(default_factory=list, max_length=1000)
    saturated: bool = False


class EvidenceProposalPage(BaseModel):
    """A page of Evidence Proposals that states how completely it scanned."""

    items: list[EvidenceProposal] = Field(default_factory=list, max_length=100)
    total: int = Field(default=0, ge=0)
    limit: int = Field(default=50, ge=1, le=100)
    truncated: bool = Field(
        default=False,
        description="The candidate window filled at least one family; total is a scanned floor.",
    )


class KnowledgeClaim(BaseModel):
    claim_id: str = Field(min_length=1, max_length=128)
    statement: str = Field(min_length=1, max_length=2000)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    evidence_ids: list[str] = Field(min_length=1, max_length=50)


class DecisionPolicy(BaseModel):
    policy_id: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=300)
    applies_when: dict[str, str] = Field(default_factory=dict)
    signal_weights: dict[str, float] = Field(default_factory=dict)
    preferred_tags: list[str] = Field(default_factory=list, max_length=50)
    excluded_tags: list[str] = Field(default_factory=list, max_length=50)
    rationale: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[str] = Field(min_length=1, max_length=50)

    @field_validator("signal_weights")
    @classmethod
    def validate_signal_weights(cls, value: dict[str, float]) -> dict[str, float]:
        for key, weight in value.items():
            if not key.strip():
                raise ValueError("signal weight names cannot be empty")
            if not -1.0 <= weight <= 1.0:
                raise ValueError("signal weights must be between -1 and 1")
        return value


class ValueBoundary(BaseModel):
    """A durable personal value, non-negotiable boundary, or editorial red line."""

    boundary_id: str = Field(min_length=1, max_length=128)
    principle: str = Field(min_length=1, max_length=1000)
    category: str = Field(default="editorial", max_length=64)
    non_negotiable: bool = True
    rationale: str = Field(default="", max_length=2000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)


class GrowthGoal(BaseModel):
    """A time-boxed personal growth OKR or cadence commitment."""

    goal_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=300)
    horizon: Literal["weekly", "monthly", "quarterly", "yearly"] = "quarterly"
    target_audience: str = Field(default="", max_length=300)
    metric_target: str = Field(default="", max_length=300)
    cadence: str = Field(default="", max_length=120)
    status: Literal["active", "paused", "achieved"] = "active"


class SkillNode(BaseModel):
    """One capability node in the creator's personal skill graph."""

    skill_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=200)
    domain: str = Field(default="", max_length=120)
    proficiency: float = Field(default=0.5, ge=0.0, le=1.0)
    signature_works: list[str] = Field(default_factory=list, max_length=20)
    blind_spots: list[str] = Field(default_factory=list, max_length=20)


class CreatorModelDefinition(BaseModel):
    identity_summary: str = Field(min_length=1, max_length=2000)
    domains: list[str] = Field(default_factory=list, max_length=50)
    preferences: list[Preference] = Field(default_factory=list, max_length=200)
    knowledge: list[KnowledgeClaim] = Field(default_factory=list, max_length=500)
    policies: list[DecisionPolicy] = Field(default_factory=list, max_length=200)
    evidence: list[Evidence] = Field(default_factory=list, max_length=1000)
    values_and_boundaries: list[ValueBoundary] = Field(default_factory=list, max_length=100)
    growth_goals: list[GrowthGoal] = Field(default_factory=list, max_length=50)
    skill_graph: list[SkillNode] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def validate_identity_and_evidence(self) -> CreatorModelDefinition:
        collections = (
            ("preference", [item.preference_id for item in self.preferences]),
            ("knowledge claim", [item.claim_id for item in self.knowledge]),
            ("decision policy", [item.policy_id for item in self.policies]),
            ("evidence", [item.evidence_id for item in self.evidence]),
            ("value boundary", [item.boundary_id for item in self.values_and_boundaries]),
            ("growth goal", [item.goal_id for item in self.growth_goals]),
            ("skill node", [item.skill_id for item in self.skill_graph]),
        )
        for label, identifiers in collections:
            if len(identifiers) != len(set(identifiers)):
                raise ValueError(f"duplicate {label} id")

        known_evidence = {item.evidence_id for item in self.evidence}
        references = [
            ("preference", item.preference_id, item.evidence_ids) for item in self.preferences
        ]
        references.extend(
            ("knowledge claim", item.claim_id, item.evidence_ids) for item in self.knowledge
        )
        references.extend(
            ("decision policy", item.policy_id, item.evidence_ids) for item in self.policies
        )
        references.extend(
            ("value boundary", item.boundary_id, item.evidence_ids)
            for item in self.values_and_boundaries
            if item.evidence_ids
        )
        for kind, item_id, evidence_ids in references:
            unknown = sorted(set(evidence_ids) - known_evidence)
            if unknown:
                raise ValueError(f"{kind} {item_id!r} references unknown evidence: {unknown}")
        return self


class CreatorModel(CreatorModelDefinition):
    account_id: str = Field(min_length=1, max_length=128)
    creator_id: str = Field(min_length=1, max_length=128)
    revision: int = Field(ge=1)
    created_at: str
    updated_at: str


class ModelRevision(BaseModel):
    """One immutable snapshot of a complete, creator-approved Model Revision.

    The embedded Creator Model is stored verbatim so a historical Decision
    Record or Action Execution Receipt can always be resolved to the exact
    judgement it used, independent of the current model.
    """

    account_id: str = Field(min_length=1, max_length=128)
    revision: int = Field(ge=1)
    recorded_at: str = Field(min_length=1, max_length=64)
    source: ModelRevisionSource
    source_signal_id: str | None = Field(default=None, max_length=128)
    model: CreatorModel

    @model_validator(mode="after")
    def validate_snapshot_identity(self) -> ModelRevision:
        if self.model.account_id != self.account_id:
            raise ValueError("revision snapshot account mismatch")
        if self.model.revision != self.revision:
            raise ValueError("revision snapshot revision mismatch")
        if (
            self.source is not ModelRevisionSource.LEARNING_REVIEW
            and self.source_signal_id is not None
        ):
            raise ValueError("only learning_review snapshots may name a signal")
        return self


class ModelRevisionPage(BaseModel):
    """A stable, account-scoped page of immutable Model Revision snapshots."""

    items: list[ModelRevision] = Field(default_factory=list, max_length=100)
    total: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)
    next_cursor: str | None = None


def encode_model_revision_cursor(revision: int) -> str:
    """Encode the Model Revision History keyset key as an opaque cursor.

    History is ordered newest revision first, so only ``revision`` is encoded.
    A cursor never captures an account identifier that could be replayed
    against another creator.
    """

    payload = json.dumps(
        {"v": 1, "revision": int(revision)},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def decode_model_revision_cursor(cursor: str) -> int:
    """Decode and validate a versioned Model Revision cursor.

    Invalid tokens are rejected rather than silently restarting at the newest
    page, which keeps stale links observable to API clients.
    """

    token = (cursor or "").strip()
    if not token:
        raise ValueError("cursor cannot be empty")
    try:
        padded = token + "=" * (-len(token) % 4)
        raw = json.loads(base64.b64decode(padded.encode("ascii"), altchars=b"-_", validate=True))
    except (ValueError, TypeError, UnicodeDecodeError, binascii.Error, json.JSONDecodeError) as exc:
        raise ValueError("invalid model revision cursor") from exc
    if not isinstance(raw, dict) or type(raw.get("v")) is not int or raw.get("v") != 1:
        raise ValueError("unsupported model revision cursor")
    if set(raw) != {"v", "revision"}:
        raise ValueError("invalid model revision cursor fields")
    revision = raw.get("revision")
    if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
        raise ValueError("invalid model revision cursor fields")
    return revision


class HardConstraint(BaseModel):
    field: str = Field(min_length=1, max_length=128)
    value: Any


class DecisionCandidate(BaseModel):
    candidate_id: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=300)
    attributes: dict[str, Any] = Field(default_factory=dict)
    signals: dict[str, float] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list, max_length=100)
    evidence: list[Evidence] = Field(default_factory=list, max_length=100)

    @field_validator("signals")
    @classmethod
    def validate_signals(cls, value: dict[str, float]) -> dict[str, float]:
        for key, signal in value.items():
            if not key.strip():
                raise ValueError("signal names cannot be empty")
            if not 0.0 <= signal <= 1.0:
                raise ValueError("candidate signals must be between 0 and 1")
        return value


class DecisionRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=128)
    audience_id: str = Field(min_length=1, max_length=128)
    goal: str = Field(min_length=1, max_length=2000)
    context: dict[str, str] = Field(default_factory=dict)
    hard_constraints: list[HardConstraint] = Field(default_factory=list, max_length=50)
    candidates: list[DecisionCandidate] = Field(min_length=2, max_length=100)

    @model_validator(mode="after")
    def validate_candidate_ids(self) -> DecisionRequest:
        candidate_ids = [candidate.candidate_id for candidate in self.candidates]
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ValueError("duplicate candidate id")
        return self


class RankedCandidate(BaseModel):
    candidate_id: str
    label: str
    score: float
    rationale: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)


class ExcludedCandidate(BaseModel):
    candidate_id: str
    label: str
    reasons: list[str]


class FeedbackInput(BaseModel):
    feedback_id: str = Field(default="", max_length=128)
    audience_id: str = Field(min_length=1, max_length=128)
    outcome: FeedbackOutcome
    selected_candidate_id: str = Field(default="", max_length=128)
    note: str = Field(default="", max_length=2000)
    correction: str = Field(default="", max_length=2000)


class UserFeedback(FeedbackInput):
    feedback_id: str = Field(min_length=1, max_length=128)
    created_at: str


class DecisionRecord(BaseModel):
    """One creator decision, pinned to the model revision that produced it.

    A record freezes when it is written.  Everything that **judged** the
    decision — ``model_revision``, ``goal``/``context``, ``recommendations``,
    ``excluded_candidates``, ``evidence``, ``evidence_coverage``,
    ``confidence``, ``status`` and the identity fields — is never rewritten, so
    a question asked later ("what was this decided on, and against which
    model?") reads the same answer as the moment it was asked.  The publish
    executor relies on exactly that: it refuses an ``ActionExecution`` receipt
    whose ``model_revision`` does not match this record's.

    One thing moves, and only one: ``feedback`` grows (append-only) together
    with the ``updated_at`` that records when a reaction arrived.  A creator's
    reaction is not part of the basis the decision was made on — it arrives
    *after* it — so appending one does not rewrite the judgment.  The single
    permitted writer is ``backend.db.creator_agent._append_feedback``; both
    storage adapters route through it so they cannot drift into rewriting
    different fields.
    """

    decision_id: str
    account_id: str
    audience_id: str
    creator_id: str
    model_revision: int
    goal: str
    context: dict[str, str] = Field(default_factory=dict)
    status: DecisionStatus
    matched_policy_ids: list[str] = Field(default_factory=list)
    recommendations: list[RankedCandidate] = Field(default_factory=list)
    excluded_candidates: list[ExcludedCandidate] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    evidence_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    feedback: list[UserFeedback] = Field(default_factory=list)
    created_at: str
    updated_at: str


def encode_decision_dataset_cursor(created_at: str, decision_id: str) -> str:
    """Encode the canonical Decision Dataset sort key as an opaque cursor.

    The dataset is ordered newest-first by ``created_at`` and then
    ``decision_id``.  Only that key is encoded so a cursor never captures a
    filter or account identifier that could be replayed across queries.
    """

    payload = json.dumps(
        {
            "v": 1,
            "created_at": str(created_at or ""),
            "decision_id": str(decision_id or ""),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def decode_decision_dataset_cursor(cursor: str) -> tuple[str, str]:
    """Decode and validate a versioned Decision Dataset cursor.

    Invalid tokens are deliberately rejected instead of silently restarting
    at page one.  This keeps stale links observable to API clients and makes
    future cursor format changes safe to roll out.
    """

    token = (cursor or "").strip()
    if not token:
        raise ValueError("cursor cannot be empty")
    try:
        padded = token + "=" * (-len(token) % 4)
        raw = json.loads(base64.b64decode(padded.encode("ascii"), altchars=b"-_", validate=True))
    except (ValueError, TypeError, UnicodeDecodeError, binascii.Error, json.JSONDecodeError) as exc:
        raise ValueError("invalid decision dataset cursor") from exc
    if not isinstance(raw, dict) or type(raw.get("v")) is not int or raw.get("v") != 1:
        raise ValueError("unsupported decision dataset cursor")
    if set(raw) != {"v", "created_at", "decision_id"}:
        raise ValueError("invalid decision dataset cursor fields")
    created_at = raw.get("created_at")
    decision_id = raw.get("decision_id")
    if not isinstance(created_at, str) or not isinstance(decision_id, str) or not decision_id:
        raise ValueError("invalid decision dataset cursor fields")
    return created_at, decision_id


# Short aliases keep the cursor contract discoverable to generic pagination
# callers while retaining an explicitly namespaced canonical implementation.
encode_dataset_cursor = encode_decision_dataset_cursor
decode_dataset_cursor = decode_decision_dataset_cursor


class DecisionDatasetEntry(BaseModel):
    """Read-only projection of one revision-pinned Decision Record.

    "Immutable" here means the *judgment* — see
    :class:`DecisionRecord` — not the whole record: the projection carries
    ``feedback`` too, which is append-only by design.
    """

    decision: DecisionRecord
    learning_signal_ids: list[str] = Field(default_factory=list, max_length=1000)


class DecisionDatasetPage(BaseModel):
    """A stable, account-scoped page of Decision Dataset entries."""

    items: list[DecisionDatasetEntry] = Field(default_factory=list, max_length=100)
    total: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)
    next_cursor: str | None = None


class ActionIntentRequest(BaseModel):
    """Request to create an account-scoped, confirmation-gated action."""

    account_id: str = Field(min_length=1, max_length=128)
    decision_id: str = Field(min_length=1, max_length=128)
    action_kind: ActionCapability
    candidate_ids: list[str] = Field(default_factory=list, max_length=100)
    idempotency_key: str = Field(min_length=1, max_length=256)
    # Publish payload — only meaningful for ActionCapability.PUBLISH.  Declared
    # with None defaults so every other capability keeps its existing shape;
    # ``_validate_publish_payload`` refuses a mismatched combination.
    artifact_ref: str | None = None
    content_hash: str | None = None
    thread_id: str | None = None

    @field_validator("account_id", "decision_id", "idempotency_key")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("value cannot be blank")
        return value

    @field_validator("candidate_ids")
    @classmethod
    def validate_candidate_ids(cls, value: list[str]) -> list[str]:
        normalized = [item.strip() for item in value]
        if any(not item for item in normalized):
            raise ValueError("candidate IDs cannot be blank")
        if len(normalized) != len(set(normalized)):
            raise ValueError("candidate IDs must be unique")
        return normalized

    @model_validator(mode="after")
    def validate_publish_payload(self) -> ActionIntentRequest:
        _validate_publish_payload(
            action_kind=self.action_kind,
            artifact_ref=self.artifact_ref,
            content_hash=self.content_hash,
            thread_id=self.thread_id,
            candidate_ids=self.candidate_ids,
            require_thread=True,
        )
        return self


class ActionResolution(BaseModel):
    """Explicit confirmation/cancellation; resolution has no side effects."""

    disposition: ActionResolutionDisposition


class ActionIntent(BaseModel):
    """Durable hand-off between a Decision Record and a future executor."""

    action_id: str = Field(min_length=1, max_length=128)
    account_id: str = Field(min_length=1, max_length=128)
    # ``origin`` decides whether the creator/audience pair is required (P1b,
    # 票 5bb): creator intents must name both; mainline intents must leave them
    # blank rather than borrow a creator's identity.  The default keeps every
    # pre-P1b row and every existing construction path on creator semantics.
    origin: ActionOrigin = ActionOrigin.CREATOR
    creator_id: str = Field(default="", max_length=128)
    audience_id: str = Field(default="", max_length=128)
    decision_id: str = Field(min_length=1, max_length=128)
    action_kind: ActionCapability
    candidate_ids: list[str] = Field(default_factory=list, max_length=100)
    idempotency_key: str = Field(min_length=1, max_length=256)
    status: ActionStatus = ActionStatus.PENDING_CONFIRMATION
    resolved_at: str | None = None
    created_at: str
    updated_at: str
    # Publish payload; see ``_validate_publish_payload``.
    artifact_ref: str | None = None
    content_hash: str | None = None
    thread_id: str | None = None

    @model_validator(mode="after")
    def validate_origin_identity(self) -> ActionIntent:
        """The origin and the identity pair must agree.

        A creator-origin row without a creator/audience would be an intent the
        executor cannot attribute; a mainline-origin row carrying them would be
        the mainline pretending to be a creator.  Neither is a warning: the row
        is durable, so it is refused at the boundary.
        """
        creator = (self.creator_id or "").strip()
        audience = (self.audience_id or "").strip()
        if self.origin is ActionOrigin.CREATOR:
            if not creator or not audience:
                raise ValueError("creator-origin intents require creator_id and audience_id")
        elif creator or audience:
            raise ValueError("mainline-origin intents must not carry creator/audience ids")
        return self

    @model_validator(mode="after")
    def validate_publish_payload(self) -> ActionIntent:
        # ``require_thread`` stays False here on purpose: rows written before
        # P2a-S3 carry no thread, and a read must not fail because a *new* key
        # was added.  The creation boundary (``ActionIntentRequest``) does
        # require it, so every row written from now on has one.
        _validate_publish_payload(
            action_kind=self.action_kind,
            artifact_ref=self.artifact_ref,
            content_hash=self.content_hash,
            thread_id=self.thread_id,
            candidate_ids=self.candidate_ids,
        )
        return self

    @model_serializer(mode="wrap")
    def _omit_unset_publish_payload(self, handler: Any) -> Any:
        """Key-level three-state: emit the publish keys only if they were set.

        ``backend/db/creator_agent._dumps`` calls ``model_dump(mode="json")``
        without ``exclude_none``, so a plain ``None`` default would add
        ``"artifact_ref": null`` to every non-publish intent's stored payload —
        a shape change for capabilities that have nothing to do with publishing.
        Dropping keys that were never *set* keeps those payloads byte-identical,
        while an explicit ``None`` from a caller is still honoured.
        """
        data = handler(self)
        for key in _PUBLISH_PAYLOAD_KEYS:
            if key not in self.model_fields_set:
                data.pop(key, None)
        return data


class ActionExecutionStatus(StrEnum):
    """Durable result state emitted by an Action Intent executor."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ActionExecution(BaseModel):
    """Immutable, deterministic receipt for one confirmed Action Intent.

    ``origin`` decides which identity half the receipt must carry (P3b, 票 5bf):

    * **creator** executions are built from a revision-pinned ``DecisionRecord``
      and therefore carry its ``creator_id`` / ``audience_id`` /
      ``model_revision`` — the record those fields describe still exists.
    * **mainline** executions have no ``DecisionRecord``: the approval identity
      *is* ``decision_id`` (P1b-2), so the creator half must stay empty rather
      than borrow an identity the mainline never had.  ``model_revision`` is
      ``None`` for the same reason (0 would collide with a real revision).

    The validator refuses a mismatched pair at the boundary; the durable row is
    written once and must answer "under whose identity was this executed?".
    """

    execution_id: str = Field(min_length=1, max_length=128)
    account_id: str = Field(min_length=1, max_length=128)
    action_id: str = Field(min_length=1, max_length=128)
    # Receipts are attempt-scoped (票 5bq): one intent can be executed more than
    # once (a KNOWN FAILED publish is retryable; an operator force re-executes on
    # purpose), so the durable identity is (account, action, attempt) rather than
    # (account, action).  Existing single-attempt callers keep working: the field
    # defaults to 1 and reads without an attempt return the latest one.
    attempt: int = Field(default=1, ge=1)
    decision_id: str = Field(min_length=1, max_length=128)
    origin: ActionOrigin = ActionOrigin.CREATOR
    creator_id: str = Field(default="", max_length=128)
    audience_id: str = Field(default="", max_length=128)
    action_kind: ActionCapability
    model_revision: int | None = Field(default=None, ge=1)
    executor_version: str = Field(min_length=1, max_length=128)
    status: ActionExecutionStatus = ActionExecutionStatus.SUCCEEDED
    result: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str

    @model_validator(mode="after")
    def validate_origin_identity(self) -> ActionExecution:
        """The origin and the identity half must agree (same rule as ``ActionIntent``)."""
        creator = (self.creator_id or "").strip()
        audience = (self.audience_id or "").strip()
        if self.origin is ActionOrigin.CREATOR:
            if not creator or not audience or self.model_revision is None:
                raise ValueError(
                    "creator-origin executions require creator_id, audience_id and model_revision"
                )
        elif creator or audience or self.model_revision is not None:
            raise ValueError(
                "mainline-origin executions must not carry creator/audience ids or model_revision"
            )
        return self


# The domain calls this an execution receipt in prose.  Keep the shorter
# ``ActionExecution`` name as the canonical model while allowing callers to
# use the explicit receipt terminology without creating a second schema.
ActionExecutionReceipt = ActionExecution


class RelationshipMemory(BaseModel):
    account_id: str
    audience_id: str
    interaction_count: int = Field(default=0, ge=0)
    accepted_candidate_ids: list[str] = Field(default_factory=list)
    rejected_candidate_ids: list[str] = Field(default_factory=list)
    latest_correction: str = ""
    last_interaction_at: str = ""


class FeedbackResult(BaseModel):
    decision: DecisionRecord
    relationship: RelationshipMemory
    learning_status: LearningStatus
    created: bool
    learning_signal: LearningSignal | None = None


class LearningSignal(BaseModel):
    """Auditable, reviewable observation derived from one User Feedback."""

    signal_id: str = Field(min_length=1, max_length=128)
    account_id: str = Field(min_length=1, max_length=128)
    creator_id: str = Field(min_length=1, max_length=128)
    audience_id: str = Field(min_length=1, max_length=128)
    decision_id: str = Field(min_length=1, max_length=128)
    feedback_id: str = Field(min_length=1, max_length=128)
    summary: str = Field(min_length=1, max_length=2000)
    correction: str = Field(default="", max_length=2000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=1000)
    status: LearningSignalStatus = LearningSignalStatus.PENDING_CREATOR_REVIEW
    review_note: str = Field(default="", max_length=2000)
    reviewed_at: str | None = None
    applied_model_revision: int | None = Field(default=None, ge=1)
    created_at: str
    updated_at: str


class LearningSignalReview(BaseModel):
    """Request to explicitly dismiss or apply a Learning Signal."""

    disposition: CreatorReviewDisposition
    review_note: str = Field(default="", max_length=2000)
    expected_revision: int | None = Field(default=None, ge=0)
    model: CreatorModelDefinition | None = None


class LearningSignalReviewResult(BaseModel):
    """Signal disposition and the model revision produced by approval."""

    signal: LearningSignal
    model: CreatorModel | None = None


__all__ = [
    "ContentObservation",
    "ContentObservationKind",
    "ContentObservationScan",
    "CreatorModel",
    "CreatorModelDefinition",
    "DecisionCandidate",
    "DecisionDatasetEntry",
    "DecisionDatasetPage",
    "DecisionPolicy",
    "DecisionRecord",
    "DecisionRequest",
    "DecisionStatus",
    "EvidenceProposal",
    "EvidenceProposalPage",
    "decode_decision_dataset_cursor",
    "decode_dataset_cursor",
    "decode_model_revision_cursor",
    "encode_decision_dataset_cursor",
    "encode_dataset_cursor",
    "encode_model_revision_cursor",
    "ActionCapability",
    "ActionExecution",
    "ActionExecutionReceipt",
    "ActionExecutionStatus",
    "ActionIntent",
    "ActionIntentRequest",
    "ActionResolution",
    "ActionResolutionDisposition",
    "ActionStatus",
    "Evidence",
    "EvidenceGraphEntry",
    "EvidenceReference",
    "EvidenceReferenceType",
    "EvidenceSource",
    "ExcludedCandidate",
    "FeedbackInput",
    "FeedbackOutcome",
    "FeedbackResult",
    "GrowthGoal",
    "CreatorReviewDisposition",
    "HardConstraint",
    "KnowledgeClaim",
    "LearningStatus",
    "LearningSignal",
    "LearningSignalReview",
    "LearningSignalReviewResult",
    "LearningSignalStatus",
    "ModelRevision",
    "ModelRevisionPage",
    "ModelRevisionSource",
    "Preference",
    "PreferenceStance",
    "RankedCandidate",
    "RelationshipMemory",
    "SkillNode",
    "UserFeedback",
    "ValueBoundary",
    "utc_now_iso",
]
