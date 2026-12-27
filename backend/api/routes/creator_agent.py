"""Authenticated HTTP adapter for the Creator Agent decision core."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from backend.api.account_scope import require_owned_account
from backend.api.deps import get_current_user
from backend.api.errors import (
    APIError,
    CreatorActionCapabilityNotWiredError,
    CreatorActionConflictError,
    CreatorActionCredentialUnavailableError,
    CreatorActionExecutionNotAllowedError,
    CreatorActionExecutionNotFoundError,
    CreatorActionNotFoundError,
    CreatorActionPolicyDeniedError,
    CreatorActionPublishAlreadyAttemptedError,
    CreatorActionPublishContentUnavailableError,
    CreatorActionPublishEligibilityDeniedError,
    CreatorAudienceNotFoundError,
    CreatorDecisionNotFoundError,
    CreatorEvidenceNotFoundError,
    CreatorFeedbackAudienceMismatchError,
    CreatorLearningSignalConflictError,
    CreatorLearningSignalNotFoundError,
    CreatorMemoryPromotionConflictError,
    CreatorMemoryPromotionNotFoundError,
    CreatorModelNotFoundError,
    CreatorModelRevisionNotFoundError,
    ErrorCode,
    ValidationError,
)
from backend.api.errors import (
    CreatorModelRevisionConflictError as ApiModelRevisionConflictError,
)
from backend.api.responses import ApiResponse, success
from backend.creator_agent import (
    ActionExecution,
    ActionIntentRequest,
    ActionResolution,
    ActionResolutionDisposition,
    ActionStatus,
    CreatorAdvisor,
    CreatorModelDefinition,
    CreatorModelStore,
    CreatorReviewDisposition,
    DecisionDatasetPage,
    DecisionRequest,
    DecisionStatus,
    EvidenceGraphEntry,
    EvidenceProposalPage,
    EvidenceReferenceType,
    EvidenceSource,
    FeedbackInput,
    FeedbackOutcome,
    LearningSignal,
    LearningSignalReview,
    LearningSignalStatus,
    ModelRevision,
    ModelRevisionPage,
    RelationshipMemory,
    thread_policy_context_loader,
)
from backend.creator_agent.repository import (
    ActionCapabilityNotWiredError,
    ActionCredentialUnavailableError,
    ActionExecutionNotAllowedError,
    ActionIntentMissingError,
    ActionPolicyDeniedError,
    ActionPublishAlreadyAttemptedError,
    ActionPublishContentUnavailableError,
    ActionPublishEligibilityDeniedError,
    ActionResolutionConflictError,
    ActionValidationError,
    CreatorModelMissingError,
    CreatorModelRevisionConflictError,
    CreatorReviewModelRequiredError,
    DecisionRecordMissingError,
    FeedbackAudienceMismatchError,
    LearningSignalMissingError,
    LearningSignalReviewConflictError,
    ModelRevisionMissingError,
)
from backend.db.creator_agent import get_repository
from backend.memory.creator_agent_observations import CreativeMemoryObservationSource
from backend.memory.promotion_ledger import PromotionLedger
from backend.memory.promotion_review import (
    PromotionReviewBodyUnavailableError,
    PromotionReviewConflictError,
    PromotionReviewMissingError,
    PromotionStoreUnavailableError,
    review_promotion,
)
from backend.state.events import (
    ACTION_POLICY_DENIED,
    ACTION_PUBLISH_BLOCKED,
    BLOCKED_DUPLICATE_PUBLISH,
    BLOCKED_PUBLISH_ELIGIBILITY,
)

router = APIRouter()


class SaveCreatorModelRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=128)
    expected_revision: int = Field(default=0, ge=0)
    model: CreatorModelDefinition


class RecordFeedbackRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=128)
    feedback: FeedbackInput


class ResolveActionRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=128)
    disposition: ActionResolutionDisposition


class ExecuteActionRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=128)


class ReviewLearningSignalRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=128)
    disposition: CreatorReviewDisposition
    review_note: str = Field(default="", max_length=2000)
    expected_revision: int | None = Field(default=None, ge=0)
    model: CreatorModelDefinition | None = None


class ReviewMemoryPromotionRequest(BaseModel):
    account_id: str = Field(min_length=1, max_length=128)
    disposition: CreatorReviewDisposition
    review_note: str = Field(default="", max_length=2000)


def _advisor(
    *,
    artifact_store: Any | None = None,
    policy_context_loader: Any | None = None,
) -> CreatorAdvisor:
    """The request-scoped advisor.

    ``artifact_store`` is only ever needed by the publish executor, so every
    route that does not publish keeps calling ``_advisor()`` unchanged.  The
    store is handed over rather than fetched in here because it belongs to the
    compiled graph, not to the Creator Agent domain -- the same reason the
    workflow routes read it off ``request.app.state.graph``.

    ``policy_context_loader`` is wired on the plan route so publish can
    auto-load stamped eligibility from the thread checkpoint (no artifact).
    """
    return CreatorAdvisor(
        get_repository(),
        content_observations=CreativeMemoryObservationSource(),
        artifact_store=artifact_store,
        policy_context_loader=policy_context_loader,
    )


def _model_store() -> CreatorModelStore:
    return CreatorModelStore(get_repository())


async def _record_action_refusal(
    account_id: str, thread_id: str | None, action: str, **fields: Any
) -> None:
    """Write one ``kind:"action"`` event for a refused action. Best-effort.

    A refusal is a decision, and the policy engine's denial used to live only
    in the 403 it produced (P2a-S2's own ruling said so: "可见性由 403 响应体 +
    warning 日志承担", and the durable audit was deferred to here).  Emitting
    from the route is deliberate — ``backend.state.events`` names routes as
    legitimate writers, and this is the last place the refusal is still a fact
    about a *named workflow* rather than about one HTTP caller.

    A refusal that names no thread is **not** stored, and that is the honest
    outcome rather than a shortcut: nothing here can invent a thread to
    attribute it to, and filing it under someone else's timeline would be worse
    than losing it.  ``emit_events`` already returns 0 for an empty thread id,
    so the boundary is the existing contract rather than a new special case.

    That case is a guard, not a live hole: ``ActionIntentRequest`` requires
    ``thread_id`` for a publish payload (``ActionIntent`` keeps it optional so
    pre-S3 rows stay readable), and publishing is the only capability the
    policy engine has anything to say about — so today every denial is
    attributable.  The guard is for the capability that changes that.
    """
    from backend.state.events import action_perf_entry, emit_events

    await emit_events(
        (thread_id or "").strip(),
        [action_perf_entry(action, account_id=account_id, **fields)],
    )


@router.get("/model")
async def get_creator_model(
    account_id: str = Query(..., min_length=1),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    await require_owned_account(str(user["id"]), account_id)
    model = await _model_store().get(account_id.strip())
    if model is None:
        raise CreatorModelNotFoundError(account_id.strip())
    return success(data=model.model_dump(mode="json"))


@router.put("/model")
async def save_creator_model(
    request: SaveCreatorModelRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    account_id = request.account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    try:
        model = await _model_store().save(
            account_id,
            request.model,
            expected_revision=request.expected_revision,
        )
    except CreatorModelRevisionConflictError as exc:
        raise ApiModelRevisionConflictError(exc.expected, exc.actual) from exc
    return success(data=model.model_dump(mode="json"))


@router.get("/model/revisions")
async def list_creator_model_revisions(
    account_id: str = Query(..., min_length=1),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, json_schema_extra={"minimum": 1, "maximum": 100}),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[ModelRevisionPage]:
    """List immutable Creator Model revisions, newest first, without recomputation."""
    normalized_account_id = (account_id or "").strip()
    if not normalized_account_id:
        raise ValidationError("account_id", "account_id cannot be empty")
    if not 1 <= limit <= 100:
        raise ValidationError("limit", "limit must be between 1 and 100")
    await require_owned_account(str(user["id"]), normalized_account_id)
    try:
        page = await _advisor().list_model_revisions(
            normalized_account_id, cursor=cursor, limit=limit
        )
    except ValueError as exc:
        field = "cursor" if "cursor" in str(exc) else "revisions"
        raise ValidationError(field, str(exc)) from exc
    return success(data=page.model_dump(mode="json"))


@router.get("/model/revisions/{revision}")
async def get_creator_model_revision(
    revision: int,
    account_id: str = Query(..., min_length=1),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[ModelRevision]:
    """Resolve one immutable Creator Model revision within the account scope."""
    account_id = account_id.strip()
    if revision < 1:
        raise ValidationError("revision", "revision must be 1 or greater")
    await require_owned_account(str(user["id"]), account_id)
    try:
        snapshot = await _advisor().get_model_revision(account_id, revision)
    except ModelRevisionMissingError as exc:
        raise CreatorModelRevisionNotFoundError(exc.account_id, exc.revision) from exc
    return success(data=snapshot.model_dump(mode="json"))


@router.get("/model/evidence-proposals")
async def list_creator_evidence_proposals(
    account_id: str = Query(..., min_length=1),
    min_confidence: float | None = Query(default=None),
    limit: int = Query(default=50, json_schema_extra={"minimum": 1, "maximum": 100}),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[EvidenceProposalPage]:
    """Suggest traceable Evidence from Creative Memory; never mutates the model."""
    normalized_account_id = (account_id or "").strip()
    if not normalized_account_id:
        raise ValidationError("account_id", "account_id cannot be empty")
    if not 1 <= limit <= 100:
        raise ValidationError("limit", "limit must be between 1 and 100")
    if min_confidence is not None and not 0.0 <= min_confidence <= 1.0:
        raise ValidationError("min_confidence", "min_confidence must be between 0 and 1")
    await require_owned_account(str(user["id"]), normalized_account_id)
    page = await _advisor().list_evidence_proposals(
        normalized_account_id, min_confidence=min_confidence, limit=limit
    )
    return success(data=page.model_dump(mode="json"))


@router.get("/memory-promotions")
async def list_memory_promotions(
    request: Request,
    account_id: str = Query(..., min_length=1),
    limit: int = Query(default=50, json_schema_extra={"minimum": 1, "maximum": 200}),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Read the append-only promotion ledger for one account.

    Read-only by construction: the ledger has no update/delete surface, so this
    endpoint cannot be the second way to change a memory decision. A deployment
    without a memory store answers ``available=False`` instead of "no decisions"
    — an empty page and an absent store are different facts.
    """
    normalized_account_id = (account_id or "").strip()
    if not normalized_account_id:
        raise ValidationError("account_id", "account_id cannot be empty")
    if not 1 <= limit <= 200:
        raise ValidationError("limit", "limit must be between 1 and 200")
    await require_owned_account(str(user["id"]), normalized_account_id)

    graph = getattr(request.app.state, "graph", None)
    store = getattr(graph, "store", None) if graph is not None else None
    page = await PromotionLedger(store).records(normalized_account_id, limit=limit)
    return success(
        data={
            "account_id": normalized_account_id,
            "available": page.available,
            "complete": page.complete,
            "records": [record.to_dict() for record in page.records],
        }
    )


@router.post("/memory-promotions/{promotion_id}/review")
async def review_memory_promotion(
    promotion_id: str,
    request: ReviewMemoryPromotionRequest,
    http_request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Human-close one open REVIEW ledger row (approve writes; dismiss refuses).

    ``approved`` appends a human ``PROMOTE`` then writes the target namespace in
    the same request (Slice C order). ``dismissed`` appends a human ``REFUSE``
    only. The original REVIEW row is never mutated. A deployment without a
    memory store is an explicit error — never a successful empty envelope.
    """
    account_id = request.account_id.strip()
    promotion_id = (promotion_id or "").strip()
    if not account_id:
        raise ValidationError("account_id", "account_id cannot be empty")
    if not promotion_id:
        raise ValidationError("promotion_id", "promotion_id cannot be empty")
    await require_owned_account(str(user["id"]), account_id)

    graph = getattr(http_request.app.state, "graph", None)
    store = getattr(graph, "store", None) if graph is not None else None
    ledger = PromotionLedger(store)
    try:
        result = await review_promotion(
            ledger,
            store,
            account_id,
            promotion_id,
            request.disposition,
            review_note=request.review_note,
        )
    except PromotionReviewMissingError as exc:
        raise CreatorMemoryPromotionNotFoundError(exc.promotion_id) from exc
    except PromotionReviewConflictError as exc:
        raise CreatorMemoryPromotionConflictError(
            exc.promotion_id, exc.existing_disposition
        ) from exc
    except PromotionStoreUnavailableError as exc:
        raise APIError(
            code=ErrorCode.SERVICE_UNAVAILABLE,
            message="Memory promotion store is unavailable",
            details={"available": False},
            status_code=503,
        ) from exc
    except PromotionReviewBodyUnavailableError as exc:
        raise ValidationError("promotion_id", str(exc)) from exc
    return success(
        data={
            "account_id": account_id,
            "disposition": result.disposition.value,
            "applied": result.applied,
            "review": result.review_record.to_dict(),
            "closure": result.closure_record.to_dict(),
        }
    )


@router.get("/decisions/{decision_id}/model-revision")
async def get_creator_decision_model_revision(
    decision_id: str,
    account_id: str = Query(..., min_length=1),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[ModelRevision]:
    """Return the exact Creator Model revision a decision was judged against."""
    account_id = account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    try:
        snapshot = await _advisor().get_decision_model_revision(account_id, decision_id)
    except DecisionRecordMissingError as exc:
        raise CreatorDecisionNotFoundError(exc.decision_id) from exc
    except ModelRevisionMissingError as exc:
        raise CreatorModelRevisionNotFoundError(exc.account_id, exc.revision) from exc
    return success(data=snapshot.model_dump(mode="json"))


@router.post("/decisions")
async def create_creator_decision(
    request: DecisionRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    account_id = request.account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    request.account_id = account_id
    try:
        decision = await _advisor().decide(request)
    except CreatorModelMissingError as exc:
        raise CreatorModelNotFoundError(exc.account_id) from exc
    return success(data=decision.model_dump(mode="json"))


@router.get("/decisions/{decision_id}")
async def get_creator_decision(
    decision_id: str,
    account_id: str = Query(..., min_length=1),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    await require_owned_account(str(user["id"]), account_id)
    try:
        decision = await _advisor().get_decision(account_id.strip(), decision_id.strip())
    except DecisionRecordMissingError as exc:
        raise CreatorDecisionNotFoundError(exc.decision_id) from exc
    return success(data=decision.model_dump(mode="json"))


@router.get("/dataset/decisions")
async def list_creator_decision_dataset(
    account_id: str = Query(..., min_length=1),
    audience_id: str | None = Query(default=None, json_schema_extra={"minLength": 1}),
    status: DecisionStatus | None = Query(default=None),
    feedback_outcome: FeedbackOutcome | None = Query(default=None),
    has_feedback: bool | None = Query(default=None),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, json_schema_extra={"minimum": 1, "maximum": 100}),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[DecisionDatasetPage]:
    """List revision-pinned decision records with account-scoped pagination.

    "Revision-pinned" rather than "immutable": the *judgment* never changes,
    while ``feedback`` is append-only by design — see :class:`DecisionRecord`.
    """
    normalized_account_id = (account_id or "").strip()
    if not normalized_account_id:
        raise ValidationError("account_id", "account_id cannot be empty")
    normalized_audience_id = audience_id.strip() if audience_id is not None else None
    if audience_id is not None and not normalized_audience_id:
        raise ValidationError("audience_id", "audience_id cannot be empty")
    if not 1 <= limit <= 100:
        raise ValidationError("limit", "limit must be between 1 and 100")
    await require_owned_account(str(user["id"]), normalized_account_id)
    try:
        page = await _advisor().list_decision_dataset(
            normalized_account_id,
            audience_id=normalized_audience_id,
            status=status,
            feedback_outcome=feedback_outcome,
            has_feedback=has_feedback,
            cursor=cursor,
            limit=limit,
        )
    except ValueError as exc:
        field = "cursor" if "cursor" in str(exc) else "dataset"
        raise ValidationError(field, str(exc)) from exc
    return success(data=page.model_dump(mode="json"))


@router.post("/decisions/{decision_id}/feedback")
async def record_creator_feedback(
    decision_id: str,
    request: RecordFeedbackRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    account_id = request.account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    try:
        result = await _advisor().record_feedback(account_id, decision_id.strip(), request.feedback)
    except DecisionRecordMissingError as exc:
        raise CreatorDecisionNotFoundError(exc.decision_id) from exc
    except FeedbackAudienceMismatchError as exc:
        raise CreatorFeedbackAudienceMismatchError() from exc
    return success(data=result.model_dump(mode="json"))


@router.get("/relationships/{audience_id}")
async def get_creator_relationship(
    audience_id: str,
    account_id: str = Query(..., min_length=1),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[RelationshipMemory]:
    await require_owned_account(str(user["id"]), account_id)
    relationship = await _advisor().get_relationship(account_id.strip(), audience_id.strip())
    return success(data=relationship.model_dump(mode="json"))


@router.get("/audience/{audience_id}/export")
async def export_audience_member(
    audience_id: str,
    account_id: str = Query(..., min_length=1),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """P1-3: export Audience Member (relationship + linked learning signals)."""
    await require_owned_account(str(user["id"]), account_id)
    payload = await _advisor().export_audience_member(account_id.strip(), audience_id.strip())
    if payload is None:
        raise CreatorAudienceNotFoundError(audience_id.strip())
    return success(data=payload)


@router.delete("/audience/{audience_id}")
async def delete_audience_member(
    audience_id: str,
    account_id: str = Query(..., min_length=1),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """P1-3: delete Audience Member relationship (+ linked learning signals)."""
    await require_owned_account(str(user["id"]), account_id)
    payload = await _advisor().delete_audience_member(account_id.strip(), audience_id.strip())
    if payload is None:
        raise CreatorAudienceNotFoundError(audience_id.strip())
    return success(data=payload)


@router.post("/actions")
async def plan_creator_action(
    request: ActionIntentRequest,
    http_request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """Create a pending Action Intent; no external capability is invoked.

    Publish plans with a ``thread_id`` auto-load stamped
    ``publish_eligibility`` from the workflow checkpoint (fail-closed if the
    graph/checkpointer is unreadable).  Plan never reads artifacts.
    """
    account_id = request.account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    request.account_id = account_id
    graph = getattr(http_request.app.state, "graph", None)
    advisor = _advisor(policy_context_loader=thread_policy_context_loader(graph))
    try:
        action = await advisor.plan_action(request)
    except DecisionRecordMissingError as exc:
        raise CreatorDecisionNotFoundError(exc.decision_id) from exc
    except ActionValidationError as exc:
        raise ValidationError(exc.field, exc.reason) from exc
    except ActionPolicyDeniedError as exc:
        await _record_action_refusal(
            exc.account_id,
            request.thread_id,
            ACTION_POLICY_DENIED,
            policy_id=exc.policy_id.value,
            action_kind=request.action_kind.value,
            reason=exc.reason,
            retry_after_seconds=exc.retry_after_seconds,
        )
        raise CreatorActionPolicyDeniedError(
            policy_id=exc.policy_id.value,
            reason=exc.reason,
            account_id=exc.account_id,
            retry_after_seconds=exc.retry_after_seconds,
        ) from exc
    return success(data=action.model_dump(mode="json"))


@router.get("/actions")
async def list_creator_actions(
    account_id: str = Query(..., min_length=1),
    status: ActionStatus | None = Query(default=None),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    account_id = account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    actions = await _advisor().list_actions(account_id, status)
    return success(data=[action.model_dump(mode="json") for action in actions])


@router.post("/actions/{action_id}/resolve")
async def resolve_creator_action(
    action_id: str,
    request: ResolveActionRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """Resolve an intent without executing it or contacting an external system."""
    account_id = request.account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    try:
        action = await _advisor().resolve_action(
            account_id, action_id.strip(), ActionResolution(disposition=request.disposition)
        )
    except ActionIntentMissingError as exc:
        raise CreatorActionNotFoundError(exc.action_id) from exc
    except ActionResolutionConflictError as exc:
        raise CreatorActionConflictError(exc.action_id, exc.existing_status.value) from exc
    return success(data=action.model_dump(mode="json"))


@router.post("/actions/{action_id}/execute")
async def execute_creator_action(
    action_id: str,
    request: ExecuteActionRequest,
    http_request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[ActionExecution]:
    """Execute a confirmed intent: locally, or through the Tool Gateway.

    A publish reaches the platform from here, so the graph's Artifact Store is
    handed to the advisor -- the intent names its content by ref, and a ref is
    only resolvable together with the thread it was stored under.
    """
    account_id = request.account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    graph = getattr(http_request.app.state, "graph", None)
    advisor = _advisor(artifact_store=getattr(graph, "store", None))
    try:
        execution = await advisor.execute_action(account_id, action_id.strip())
    except ActionIntentMissingError as exc:
        raise CreatorActionNotFoundError(exc.action_id) from exc
    except ActionExecutionNotAllowedError as exc:
        raise CreatorActionExecutionNotAllowedError(exc.action_id, exc.status.value) from exc
    except ActionPublishContentUnavailableError as exc:
        raise CreatorActionPublishContentUnavailableError(
            action_id=exc.action_id, reason=exc.reason
        ) from exc
    except ActionPublishEligibilityDeniedError as exc:
        await _record_action_refusal(
            exc.account_id or account_id,
            exc.thread_id,
            ACTION_PUBLISH_BLOCKED,
            reason=BLOCKED_PUBLISH_ELIGIBILITY,
            action_id=exc.action_id,
            blocking_failures=(exc.eligibility or {}).get("blocking_failures"),
            policy_version=(exc.eligibility or {}).get("policy_version"),
        )
        raise CreatorActionPublishEligibilityDeniedError(
            action_id=exc.action_id,
            reason=exc.reason,
            eligibility=exc.eligibility,
        ) from exc
    except ActionCredentialUnavailableError as exc:
        raise CreatorActionCredentialUnavailableError(
            account_id=exc.account_id,
            required_scopes=exc.required_scopes,
            reason=exc.reason,
        ) from exc
    except ActionPublishAlreadyAttemptedError as exc:
        await _record_action_refusal(
            exc.account_id,
            "",
            ACTION_PUBLISH_BLOCKED,
            reason=BLOCKED_DUPLICATE_PUBLISH,
            action_id=exc.action_id,
            prior_status=exc.prior_status,
        )
        raise CreatorActionPublishAlreadyAttemptedError(
            action_id=exc.action_id,
            account_id=exc.account_id,
            prior_status=exc.prior_status,
        ) from exc
    except ActionCapabilityNotWiredError as exc:
        raise CreatorActionCapabilityNotWiredError(exc.action_id, exc.kind_label) from exc
    except DecisionRecordMissingError as exc:
        raise CreatorDecisionNotFoundError(exc.decision_id) from exc
    return success(data=execution.model_dump(mode="json"))


@router.get("/actions/{action_id}/execution")
async def get_creator_action_execution(
    action_id: str,
    account_id: str = Query(..., min_length=1),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[ActionExecution]:
    """Read an immutable local execution receipt within the account scope."""
    account_id = account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    execution = await _advisor().get_action_execution(account_id, action_id.strip())
    if execution is None:
        raise CreatorActionExecutionNotFoundError(action_id.strip())
    return success(data=execution.model_dump(mode="json"))


@router.get("/learning-signals")
async def list_creator_learning_signals(
    account_id: str = Query(..., min_length=1),
    status: LearningSignalStatus | None = Query(default=None),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[LearningSignal]]:
    account_id = account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    signals = await _advisor().list_learning_signals(account_id, status)
    return success(data=[signal.model_dump(mode="json") for signal in signals])


@router.post("/learning-signals/{signal_id}/review")
async def review_creator_learning_signal(
    signal_id: str,
    request: ReviewLearningSignalRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    account_id = request.account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    review = LearningSignalReview(
        disposition=request.disposition,
        review_note=request.review_note,
        expected_revision=request.expected_revision,
        model=request.model,
    )
    try:
        result = await _advisor().review_learning_signal(account_id, signal_id.strip(), review)
    except LearningSignalMissingError as exc:
        raise CreatorLearningSignalNotFoundError(exc.signal_id) from exc
    except LearningSignalReviewConflictError as exc:
        raise CreatorLearningSignalConflictError(exc.signal_id, exc.existing_status.value) from exc
    except CreatorModelRevisionConflictError as exc:
        raise ApiModelRevisionConflictError(exc.expected, exc.actual) from exc
    except CreatorReviewModelRequiredError as exc:
        raise ValidationError("model", str(exc)) from exc
    return success(data=result.model_dump(mode="json"))


@router.get("/evidence")
async def list_creator_evidence(
    account_id: str = Query(..., min_length=1),
    source_kind: EvidenceSource | None = Query(default=None),
    reference_type: EvidenceReferenceType | None = Query(default=None),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[EvidenceGraphEntry]]:
    """List the account-scoped, read-only Evidence Graph projection."""
    account_id = account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    entries = await _advisor().list_evidence(account_id, source_kind, reference_type)
    return success(data=[entry.model_dump(mode="json") for entry in entries])


@router.get("/evidence/{evidence_id}")
async def get_creator_evidence(
    evidence_id: str,
    account_id: str = Query(..., min_length=1),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[EvidenceGraphEntry]:
    """Get one account-scoped Evidence Graph node and its typed references."""
    account_id = account_id.strip()
    evidence_id = evidence_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    entry = await _advisor().get_evidence(account_id, evidence_id)
    if entry is None:
        raise CreatorEvidenceNotFoundError(evidence_id)
    return success(data=entry.model_dump(mode="json"))


@router.post("/digital-twin/ask")
async def ask_creator_digital_twin(
    request: dict[str, Any],
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Query the evidence-grounded Digital Twin for an owned account."""
    from backend.creator_agent.digital_twin import DigitalTwinRequest, ask_digital_twin

    try:
        parsed = DigitalTwinRequest.model_validate(request)
    except Exception as exc:
        raise ValidationError("digital_twin", str(exc)) from exc
    account_id = parsed.account_id.strip()
    await require_owned_account(str(user["id"]), account_id)
    try:
        response = await ask_digital_twin(_advisor(), parsed)
    except CreatorModelMissingError as exc:
        raise CreatorModelNotFoundError(account_id) from exc
    except DecisionRecordMissingError as exc:
        raise CreatorDecisionNotFoundError(str(exc)) from exc
    except ActionValidationError as exc:
        raise ValidationError("propose_action_kind", str(exc)) from exc
    return success(data=response.model_dump(mode="json"))
