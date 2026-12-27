"""Creator Agent persistence with Postgres and process-memory adapters."""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

from backend.creator_agent.dataset import build_decision_dataset_page
from backend.creator_agent.models import (
    ActionExecution,
    ActionIntent,
    ActionOrigin,
    ActionResolution,
    ActionStatus,
    CreatorModel,
    CreatorModelDefinition,
    CreatorReviewDisposition,
    DecisionDatasetPage,
    DecisionRecord,
    DecisionStatus,
    Evidence,
    EvidenceGraphEntry,
    EvidenceReference,
    EvidenceReferenceType,
    EvidenceSource,
    FeedbackOutcome,
    LearningSignal,
    LearningSignalReview,
    LearningSignalStatus,
    ModelRevision,
    ModelRevisionPage,
    ModelRevisionSource,
    RelationshipMemory,
    UserFeedback,
    utc_now_iso,
)
from backend.creator_agent.repository import (
    ActionExecutionNotAllowedError,
    ActionIntentMissingError,
    ActionResolutionConflictError,
    CreatorModelRevisionConflictError,
    CreatorReviewModelRequiredError,
    DecisionRecordMissingError,
    LearningSignalMissingError,
    LearningSignalReviewConflictError,
)
from backend.creator_agent.revisions import build_model_revision_page
from backend.db.pool import get_pool, is_pool_ready

_mem_models: dict[str, CreatorModel] = {}
_mem_model_revisions: dict[tuple[str, int], ModelRevision] = {}
_mem_decisions: dict[tuple[str, str], DecisionRecord] = {}
_mem_relationships: dict[tuple[str, str], RelationshipMemory] = {}
_mem_learning_signals: dict[tuple[str, str], LearningSignal] = {}
_mem_feedback_signals: dict[tuple[str, str], str] = {}
_mem_actions: dict[tuple[str, str], ActionIntent] = {}
_mem_action_idempotency: dict[tuple[str, str], str] = {}
_mem_action_executions: dict[tuple[str, str, int], ActionExecution] = {}
_mem_lock = asyncio.Lock()

_CREATE_MODELS_SQL = """
CREATE TABLE IF NOT EXISTS creator_agent_models (
    -- Creator ID is the durable identity; account_id is only its current
    -- operational binding.  Keep the account unique for the current API,
    -- while making the independent identity the row key.
    creator_id   TEXT PRIMARY KEY,
    account_id   TEXT NOT NULL UNIQUE,
    revision     INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
"""

_CREATE_DECISIONS_SQL = """
CREATE TABLE IF NOT EXISTS creator_agent_decisions (
    account_id   TEXT NOT NULL,
    decision_id  TEXT NOT NULL,
    audience_id  TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    PRIMARY KEY (account_id, decision_id)
);
"""

_CREATE_RELATIONSHIPS_SQL = """
CREATE TABLE IF NOT EXISTS creator_agent_relationships (
    account_id   TEXT NOT NULL,
    audience_id  TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    PRIMARY KEY (account_id, audience_id)
);
"""

_CREATE_LEARNING_SIGNALS_SQL = """
CREATE TABLE IF NOT EXISTS creator_agent_learning_signals (
    account_id   TEXT NOT NULL,
    signal_id    TEXT NOT NULL,
    feedback_id  TEXT NOT NULL,
    status       TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    PRIMARY KEY (account_id, signal_id),
    UNIQUE (account_id, feedback_id)
);
"""

_CREATE_ACTIONS_SQL = """
CREATE TABLE IF NOT EXISTS creator_agent_actions (
    account_id       TEXT NOT NULL,
    action_id        TEXT NOT NULL,
    idempotency_key  TEXT NOT NULL,
    status           TEXT NOT NULL,
    payload_json     TEXT NOT NULL,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL,
    PRIMARY KEY (account_id, action_id),
    UNIQUE (account_id, idempotency_key)
);
"""

_CREATE_ACTION_EXECUTIONS_SQL = """
CREATE TABLE IF NOT EXISTS creator_agent_action_executions (
    account_id    TEXT NOT NULL,
    action_id     TEXT NOT NULL,
    attempt       INTEGER NOT NULL DEFAULT 1,
    execution_id  TEXT NOT NULL UNIQUE,
    decision_id   TEXT NOT NULL,
    status        TEXT NOT NULL,
    payload_json  TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    PRIMARY KEY (account_id, action_id, attempt)
);
"""

# 票 5bq: databases created before attempt-scoped receipts have PK
# (account_id, action_id).  Additive column + PK replacement, idempotent: the
# replacement is skipped once the constraint already mentions attempt.
_ADD_EXECUTION_ATTEMPT_COL_SQL = (
    "ALTER TABLE creator_agent_action_executions "
    "ADD COLUMN IF NOT EXISTS attempt INTEGER NOT NULL DEFAULT 1"
)
_SELECT_EXECUTION_PK_SQL = """
SELECT pg_get_constraintdef(oid)
FROM pg_constraint
WHERE conrelid = 'creator_agent_action_executions'::regclass
  AND contype = 'p'
"""
_DROP_EXECUTION_PK_SQL = (
    "ALTER TABLE creator_agent_action_executions "
    "DROP CONSTRAINT IF EXISTS creator_agent_action_executions_pkey"
)
_ADD_EXECUTION_PK_SQL = (
    "ALTER TABLE creator_agent_action_executions ADD PRIMARY KEY (account_id, action_id, attempt)"
)

_CREATE_MODEL_REVISIONS_SQL = """
CREATE TABLE IF NOT EXISTS creator_agent_model_revisions (
    -- Append-only history.  A row is inserted exactly once when its revision
    -- becomes current and is never updated, so historical Decision Records
    -- and receipts can always resolve the model revision they cite.
    account_id        TEXT NOT NULL,
    creator_id        TEXT NOT NULL,
    revision          INTEGER NOT NULL,
    source            TEXT NOT NULL,
    source_signal_id  TEXT,
    payload_json      TEXT NOT NULL,
    recorded_at       TEXT NOT NULL,
    PRIMARY KEY (account_id, revision)
);
"""

_CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_creator_agent_decisions_audience
    ON creator_agent_decisions (account_id, audience_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_creator_agent_relationships_updated
    ON creator_agent_relationships (account_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_creator_agent_learning_signals_status
    ON creator_agent_learning_signals (account_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_creator_agent_actions_status
    ON creator_agent_actions (account_id, status, created_at DESC, action_id DESC);
CREATE INDEX IF NOT EXISTS idx_creator_agent_action_executions_status
    ON creator_agent_action_executions (account_id, status, created_at DESC, action_id DESC);
CREATE INDEX IF NOT EXISTS idx_creator_agent_model_revisions_history
    ON creator_agent_model_revisions (account_id, revision DESC);
"""

_SELECT_ALL_MODELS_SQL = """
SELECT payload_json FROM creator_agent_models
"""

_INSERT_MODEL_REVISION_SQL = """
INSERT INTO creator_agent_model_revisions (
    account_id, creator_id, revision, source, source_signal_id, payload_json, recorded_at
) VALUES (%s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (account_id, revision) DO NOTHING
"""


def _reset_memory_store() -> None:
    """Clear the process-memory adapter for isolated tests."""
    _mem_models.clear()
    _mem_model_revisions.clear()
    _mem_decisions.clear()
    _mem_relationships.clear()
    _mem_learning_signals.clear()
    _mem_feedback_signals.clear()
    _mem_actions.clear()
    _mem_action_idempotency.clear()
    _mem_action_executions.clear()


async def ensure_tables() -> None:
    if not is_pool_ready():
        return
    pool = get_pool()
    async with pool.connection() as conn:
        await conn.execute(_CREATE_MODELS_SQL)
        await conn.execute(_CREATE_DECISIONS_SQL)
        await conn.execute(_CREATE_RELATIONSHIPS_SQL)
        await conn.execute(_CREATE_LEARNING_SIGNALS_SQL)
        await conn.execute(_CREATE_ACTIONS_SQL)
        await conn.execute(_CREATE_ACTION_EXECUTIONS_SQL)
        # 票 5bq: attempt-scoped receipts.  Additive column first, then replace a
        # legacy (account_id, action_id) primary key; skipped once the PK already
        # names attempt, so startup stays idempotent.
        await conn.execute(_ADD_EXECUTION_ATTEMPT_COL_SQL)
        async with conn.cursor() as pk_cur:
            await pk_cur.execute(_SELECT_EXECUTION_PK_SQL)
            pk_row = await pk_cur.fetchone()
        if pk_row is not None and "attempt" not in str(pk_row[0]):
            await conn.execute(_DROP_EXECUTION_PK_SQL)
            await conn.execute(_ADD_EXECUTION_PK_SQL)
        await conn.execute(_CREATE_MODEL_REVISIONS_SQL)
        await conn.execute(_CREATE_INDEX_SQL)
        # One-time, idempotent: accounts whose current model predates revision
        # history resolve to themselves instead of citing an empty history.
        # Snapshots are built by the same constructor the live write paths use so
        # imported and recorded rows can never have different shapes.
        async with conn.cursor() as cur:
            await cur.execute(_SELECT_ALL_MODELS_SQL)
            rows = await cur.fetchall()
            for row in rows:
                model = _model_from_row(row)
                snapshot = _model_revision_snapshot(
                    model,
                    ModelRevisionSource.IMPORTED_HISTORY,
                    recorded_at=model.updated_at,
                )
                await cur.execute(
                    _INSERT_MODEL_REVISION_SQL,
                    DurableCreatorAgentRepository._model_revision_params(snapshot),
                )
    from backend.api.personal_growth_wiring import ensure_personal_growth_tables

    await ensure_personal_growth_tables()


def _dumps(
    model: CreatorModel
    | DecisionRecord
    | RelationshipMemory
    | LearningSignal
    | ActionIntent
    | ActionExecution
    | ModelRevision,
) -> str:
    return json.dumps(model.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))


def _row_value(row: Any, key: str, index: int) -> Any:
    return row[key] if isinstance(row, dict) else row[index]


def _json_text(value: Any) -> str:
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _model_from_row(row: Any) -> CreatorModel:
    return CreatorModel.model_validate_json(_json_text(_row_value(row, "payload_json", 0)))


def _model_revision_from_row(row: Any) -> ModelRevision:
    return ModelRevision.model_validate_json(_json_text(_row_value(row, "payload_json", 0)))


def _model_revision_snapshot(
    model: CreatorModel,
    source: ModelRevisionSource,
    *,
    source_signal_id: str | None = None,
    recorded_at: str | None = None,
) -> ModelRevision:
    """Freeze one just-computed Creator Model into its immutable history entry."""
    return ModelRevision(
        account_id=model.account_id,
        revision=model.revision,
        recorded_at=recorded_at or model.updated_at or utc_now_iso(),
        source=source,
        source_signal_id=source_signal_id,
        model=model.model_copy(deep=True),
    )


def _decision_from_row(row: Any) -> DecisionRecord:
    return DecisionRecord.model_validate_json(_json_text(_row_value(row, "payload_json", 0)))


def _append_feedback(decision: DecisionRecord, feedback: UserFeedback) -> None:
    """Record one creator reaction on a stored Decision Record.

    The **only** permitted mutation of a stored record, and the only place one
    happens: ``feedback`` grows by one and ``updated_at`` follows it.  Every
    field that judged the decision stays exactly as written — see
    :class:`backend.creator_agent.models.DecisionRecord` for why that matters
    (``ActionExecution`` provenance, and a dataset that answers the same
    question the same way tomorrow).

    Both storage adapters call this rather than repeating the two assignments,
    so they cannot drift into mutating different fields.  Keeping it a function
    is also what makes "one writer" a testable claim instead of a comment.
    """
    decision.feedback.append(feedback)
    decision.updated_at = feedback.created_at


def _relationship_from_row(row: Any) -> RelationshipMemory:
    return RelationshipMemory.model_validate_json(_json_text(_row_value(row, "payload_json", 0)))


def _learning_signal_from_row(row: Any) -> LearningSignal:
    return LearningSignal.model_validate_json(_json_text(_row_value(row, "payload_json", 0)))


def _action_from_row(row: Any) -> ActionIntent:
    return ActionIntent.model_validate_json(_json_text(_row_value(row, "payload_json", 0)))


def _action_execution_from_row(row: Any) -> ActionExecution:
    return ActionExecution.model_validate_json(_json_text(_row_value(row, "payload_json", 0)))


def _validate_action_execution_source(action: ActionIntent, execution: ActionExecution) -> None:
    """Reject a receipt whose provenance does not match its Action Intent."""
    mismatches = {
        "decision_id": (action.decision_id, execution.decision_id),
        "creator_id": (action.creator_id, execution.creator_id),
        "audience_id": (action.audience_id, execution.audience_id),
        "action_kind": (action.action_kind, execution.action_kind),
    }
    for field, (expected, actual) in mismatches.items():
        if expected != actual:
            raise ValueError(f"action execution {field} does not match source Action Intent")


def _updated_relationship(
    relationship: RelationshipMemory,
    feedback: UserFeedback,
    *,
    increment_interaction: bool = False,
) -> RelationshipMemory:
    updated = relationship.model_copy(deep=True)
    if increment_interaction:
        updated.interaction_count += 1
    candidate_id = feedback.selected_candidate_id
    positive = {
        FeedbackOutcome.ACCEPTED,
        FeedbackOutcome.PURCHASED,
        FeedbackOutcome.SATISFIED,
    }
    negative = {FeedbackOutcome.REJECTED, FeedbackOutcome.DISSATISFIED}
    if (
        candidate_id
        and feedback.outcome in positive
        and candidate_id not in updated.accepted_candidate_ids
    ):
        updated.accepted_candidate_ids.append(candidate_id)
    if (
        candidate_id
        and feedback.outcome in negative
        and candidate_id not in updated.rejected_candidate_ids
    ):
        updated.rejected_candidate_ids.append(candidate_id)
    if feedback.correction:
        updated.latest_correction = feedback.correction
    updated.last_interaction_at = feedback.created_at
    return updated


def _feedback_creates_signal(feedback: UserFeedback) -> bool:
    return bool(feedback.correction.strip()) or feedback.outcome is FeedbackOutcome.DISSATISFIED


def _new_learning_signal(decision: DecisionRecord, feedback: UserFeedback) -> LearningSignal:
    correction = feedback.correction.strip()
    summary = correction or f"Audience feedback outcome: {feedback.outcome.value}"
    now = feedback.created_at or utc_now_iso()
    return LearningSignal(
        signal_id=str(uuid.uuid4()),
        account_id=decision.account_id,
        creator_id=decision.creator_id,
        audience_id=decision.audience_id,
        decision_id=decision.decision_id,
        feedback_id=feedback.feedback_id,
        summary=summary,
        correction=correction,
        evidence_ids=[item.evidence_id for item in decision.evidence],
        status=LearningSignalStatus.PENDING_CREATOR_REVIEW,
        created_at=now,
        updated_at=now,
    )


def _build_evidence_graph(
    model: CreatorModel | None,
    decisions: list[DecisionRecord],
    signals: list[LearningSignal],
    *,
    source_kind: EvidenceSource | None = None,
    reference_type: EvidenceReferenceType | None = None,
) -> list[EvidenceGraphEntry]:
    """Build the deterministic read projection shared by both storage paths."""

    evidence_by_id: dict[str, Evidence] = {}
    references_by_evidence: dict[
        str, dict[tuple[EvidenceReferenceType, str, int | None], EvidenceReference]
    ] = {}

    def add_evidence(item: Evidence) -> None:
        # Evidence IDs are logical identities. Keep the first durable snapshot
        # encountered so a later model revision cannot rewrite a decision's
        # historical payload under the same ID.
        evidence_by_id.setdefault(item.evidence_id, item.model_copy(deep=True))
        references_by_evidence.setdefault(item.evidence_id, {})

    def add_reference(
        evidence_id: str,
        kind: EvidenceReferenceType,
        target_id: str,
        revision: int | None,
    ) -> None:
        if evidence_id not in evidence_by_id:
            return
        reference = EvidenceReference(
            reference_type=kind,
            target_id=target_id,
            model_revision=revision,
        )
        key = (kind, target_id, revision)
        references_by_evidence.setdefault(evidence_id, {})[key] = reference

    decisions_by_id = {decision.decision_id: decision for decision in decisions}
    # Seed immutable decision snapshots first. This preserves historical
    # provenance if a later model revision happens to reuse an evidence ID.
    for decision in sorted(decisions, key=lambda item: item.decision_id):
        for item in decision.evidence:
            add_evidence(item)

    for signal in sorted(signals, key=lambda item: item.signal_id):
        matched_decision = decisions_by_id.get(signal.decision_id)
        if matched_decision is None:
            continue
        decision_evidence = {
            evidence.evidence_id: evidence for evidence in matched_decision.evidence
        }
        for evidence_id in signal.evidence_ids:
            signal_evidence = decision_evidence.get(evidence_id)
            if signal_evidence is None:
                continue
            add_evidence(signal_evidence)
            add_reference(
                evidence_id,
                EvidenceReferenceType.LEARNING_SIGNAL,
                signal.signal_id,
                matched_decision.model_revision,
            )

    if model is not None:
        for item in model.evidence:
            add_evidence(item)
            add_reference(
                item.evidence_id,
                EvidenceReferenceType.MODEL,
                model.creator_id,
                model.revision,
            )
        for preference in model.preferences:
            for evidence_id in preference.evidence_ids:
                add_reference(
                    evidence_id,
                    EvidenceReferenceType.PREFERENCE,
                    preference.preference_id,
                    model.revision,
                )
        for claim in model.knowledge:
            for evidence_id in claim.evidence_ids:
                add_reference(
                    evidence_id,
                    EvidenceReferenceType.KNOWLEDGE_CLAIM,
                    claim.claim_id,
                    model.revision,
                )
        for policy in model.policies:
            for evidence_id in policy.evidence_ids:
                add_reference(
                    evidence_id,
                    EvidenceReferenceType.DECISION_POLICY,
                    policy.policy_id,
                    model.revision,
                )

    for decision in sorted(decisions, key=lambda item: item.decision_id):
        for item in decision.evidence:
            add_reference(
                item.evidence_id,
                EvidenceReferenceType.DECISION,
                decision.decision_id,
                decision.model_revision,
            )
        for candidate in decision.recommendations:
            candidate_ref = f"{decision.decision_id}:{candidate.candidate_id}"
            for evidence_id in candidate.evidence_ids:
                add_reference(
                    evidence_id,
                    EvidenceReferenceType.CANDIDATE,
                    candidate_ref,
                    decision.model_revision,
                )

    entries: list[EvidenceGraphEntry] = []
    for evidence_id in sorted(evidence_by_id):
        evidence = evidence_by_id[evidence_id]
        references = sorted(
            references_by_evidence.get(evidence_id, {}).values(),
            key=lambda item: (
                item.reference_type.value,
                item.target_id,
                item.model_revision if item.model_revision is not None else 0,
            ),
        )
        if source_kind is not None and evidence.source_kind != source_kind:
            continue
        if reference_type is not None and not any(
            item.reference_type == reference_type for item in references
        ):
            continue
        entries.append(EvidenceGraphEntry(evidence=evidence, references=references))
    return entries


class DurableCreatorAgentRepository:
    """One adapter that uses Postgres when ready and memory for local/test runs."""

    async def get_model(self, account_id: str) -> CreatorModel | None:
        if not is_pool_ready():
            model = _mem_models.get(account_id)
            return model.model_copy(deep=True) if model else None
        pool = get_pool()
        async with pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                "SELECT payload_json FROM creator_agent_models WHERE account_id = %s",
                (account_id,),
            )
            row = await cur.fetchone()
        return _model_from_row(row) if row else None

    async def save_model(
        self,
        account_id: str,
        definition: CreatorModelDefinition,
        *,
        expected_revision: int,
    ) -> CreatorModel:
        if not is_pool_ready():
            async with _mem_lock:
                current = _mem_models.get(account_id)
                actual_revision = current.revision if current else 0
                if actual_revision != expected_revision:
                    raise CreatorModelRevisionConflictError(expected_revision, actual_revision)
                model = self._next_model(account_id, definition, current)
                _mem_models[account_id] = model.model_copy(deep=True)
                self._remember_model_revision(model, ModelRevisionSource.CREATOR_EDIT)
                return model

        pool = get_pool()
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            # SELECT ... FOR UPDATE cannot lock a missing row.  Serialize
            # writes by account so two concurrent expected_revision=0 creates
            # cannot both pass the check and overwrite one another.
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (account_id,),
            )
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_models
                WHERE account_id = %s FOR UPDATE
                """,
                (account_id,),
            )
            row = await cur.fetchone()
            current = _model_from_row(row) if row else None
            actual_revision = current.revision if current else 0
            if actual_revision != expected_revision:
                raise CreatorModelRevisionConflictError(expected_revision, actual_revision)
            model = self._next_model(account_id, definition, current)
            await cur.execute(
                """
                INSERT INTO creator_agent_models (
                    account_id, creator_id, revision, payload_json, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (account_id) DO UPDATE SET
                    creator_id = EXCLUDED.creator_id,
                    revision = EXCLUDED.revision,
                    payload_json = EXCLUDED.payload_json,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    account_id,
                    model.creator_id,
                    model.revision,
                    _dumps(model),
                    model.created_at,
                    model.updated_at,
                ),
            )
            await self._insert_model_revision(
                cur, _model_revision_snapshot(model, ModelRevisionSource.CREATOR_EDIT)
            )
        return model

    async def restore_model_revision(self, snapshot: ModelRevision) -> bool:
        """Insert one archived revision snapshot without rewriting history.

        Returns ``True`` when the snapshot was new. The current model pointer is
        advanced only when the restored snapshot is newer than what is stored.
        Existing history rows are never overwritten (keep-first).
        """
        if not is_pool_ready():
            async with _mem_lock:
                key = (snapshot.account_id, snapshot.revision)
                if key in _mem_model_revisions:
                    return False
                _mem_model_revisions[key] = snapshot.model_copy(deep=True)
                current = _mem_models.get(snapshot.account_id)
                if current is None or snapshot.revision > current.revision:
                    _mem_models[snapshot.account_id] = snapshot.model.model_copy(deep=True)
                return True

        pool = get_pool()
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await cur.execute(
                "SELECT 1 FROM creator_agent_model_revisions "
                "WHERE account_id = %s AND revision = %s",
                (snapshot.account_id, snapshot.revision),
            )
            if await cur.fetchone() is not None:
                return False
            await self._insert_model_revision(cur, snapshot)
            await cur.execute(
                "SELECT payload_json FROM creator_agent_models WHERE account_id = %s FOR UPDATE",
                (snapshot.account_id,),
            )
            row = await cur.fetchone()
            current = _model_from_row(row) if row else None
            if current is None or snapshot.revision > current.revision:
                model = snapshot.model
                await cur.execute(
                    """
                    INSERT INTO creator_agent_models (
                        account_id, creator_id, revision, payload_json, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (account_id) DO UPDATE SET
                        creator_id = EXCLUDED.creator_id,
                        revision = EXCLUDED.revision,
                        payload_json = EXCLUDED.payload_json,
                        updated_at = EXCLUDED.updated_at
                    """,
                    (
                        model.account_id,
                        model.creator_id,
                        model.revision,
                        _dumps(model),
                        model.created_at,
                        model.updated_at,
                    ),
                )
            return True

    @staticmethod
    def _next_model(
        account_id: str,
        definition: CreatorModelDefinition,
        current: CreatorModel | None,
    ) -> CreatorModel:
        now = utc_now_iso()
        return CreatorModel(
            **definition.model_dump(),
            account_id=account_id,
            creator_id=current.creator_id if current else f"creator_{uuid.uuid4()}",
            revision=(current.revision + 1) if current else 1,
            created_at=current.created_at if current else now,
            updated_at=now,
        )

    @staticmethod
    def _remember_model_revision(
        model: CreatorModel,
        source: ModelRevisionSource,
        *,
        source_signal_id: str | None = None,
    ) -> None:
        """Append one snapshot to the memory history.  Callers hold ``_mem_lock``.

        Keep-first mirrors the Postgres ``ON CONFLICT DO NOTHING``: history is
        never rewritten, so a replayed write cannot change what a revision said.
        """
        snapshot = _model_revision_snapshot(model, source, source_signal_id=source_signal_id)
        key = (snapshot.account_id, snapshot.revision)
        if key not in _mem_model_revisions:
            _mem_model_revisions[key] = snapshot

    @staticmethod
    def _memory_model_for_applied_revision(
        account_id: str, signal: LearningSignal
    ) -> CreatorModel | None:
        """Memory counterpart of :meth:`_model_for_applied_revision`.

        Callers already hold ``_mem_lock``, which is not reentrant.
        """
        applied = signal.applied_model_revision
        if applied is None:
            return None
        snapshot = _mem_model_revisions.get((account_id, applied))
        if snapshot is not None:
            return snapshot.model.model_copy(deep=True)
        current = _mem_models.get(account_id)
        if current is not None and current.revision == applied:
            return current.model_copy(deep=True)
        return None

    @staticmethod
    def _model_revision_params(
        snapshot: ModelRevision,
    ) -> tuple[str, str, int, str, str | None, str, str]:
        """One column order for every writer of the history table."""
        return (
            snapshot.account_id,
            snapshot.model.creator_id,
            snapshot.revision,
            snapshot.source.value,
            snapshot.source_signal_id,
            _dumps(snapshot),
            snapshot.recorded_at,
        )

    @classmethod
    async def _insert_model_revision(cls, cur: Any, snapshot: ModelRevision) -> None:
        """Append one snapshot inside the caller's transaction.

        ``ON CONFLICT DO NOTHING`` is deliberate: a retried or replayed write
        must never rewrite a historical revision, only fail to add a duplicate.
        """
        await cur.execute(_INSERT_MODEL_REVISION_SQL, cls._model_revision_params(snapshot))

    async def list_model_revisions(
        self,
        account_id: str,
        *,
        cursor: str | None = None,
        limit: int = 20,
    ) -> ModelRevisionPage:
        if not is_pool_ready():
            async with _mem_lock:
                snapshots = [
                    snapshot.model_copy(deep=True)
                    for key, snapshot in _mem_model_revisions.items()
                    if key[0] == account_id
                ]
            return build_model_revision_page(snapshots, cursor=cursor, limit=limit)

        pool = get_pool()
        async with pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_model_revisions
                WHERE account_id = %s
                """,
                (account_id,),
            )
            rows = await cur.fetchall()
        stored = [_model_revision_from_row(row) for row in rows]
        return build_model_revision_page(stored, cursor=cursor, limit=limit)

    async def get_model_revision(self, account_id: str, revision: int) -> ModelRevision | None:
        if not is_pool_ready():
            async with _mem_lock:
                snapshot = _mem_model_revisions.get((account_id, revision))
                return snapshot.model_copy(deep=True) if snapshot else None

        pool = get_pool()
        async with pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_model_revisions
                WHERE account_id = %s AND revision = %s
                """,
                (account_id, revision),
            )
            row = await cur.fetchone()
        return _model_revision_from_row(row) if row else None

    async def create_decision(self, decision: DecisionRecord) -> None:
        if not is_pool_ready():
            async with _mem_lock:
                _mem_decisions[(decision.account_id, decision.decision_id)] = decision.model_copy(
                    deep=True
                )
                key = (decision.account_id, decision.audience_id)
                relationship = _mem_relationships.get(key) or RelationshipMemory(
                    account_id=decision.account_id,
                    audience_id=decision.audience_id,
                )
                relationship = relationship.model_copy(deep=True)
                relationship.interaction_count += 1
                relationship.last_interaction_at = decision.created_at
                _mem_relationships[key] = relationship
            return

        pool = get_pool()
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO creator_agent_decisions (
                    account_id, decision_id, audience_id, payload_json, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    decision.account_id,
                    decision.decision_id,
                    decision.audience_id,
                    _dumps(decision),
                    decision.created_at,
                    decision.updated_at,
                ),
            )
            relationship = await self._get_relationship_on_cursor(
                cur, decision.account_id, decision.audience_id, lock=True
            ) or RelationshipMemory(
                account_id=decision.account_id,
                audience_id=decision.audience_id,
            )
            relationship.interaction_count += 1
            relationship.last_interaction_at = decision.created_at
            await self._upsert_relationship_on_cursor(cur, relationship)

    async def get_decision(self, account_id: str, decision_id: str) -> DecisionRecord | None:
        if not is_pool_ready():
            decision = _mem_decisions.get((account_id, decision_id))
            return decision.model_copy(deep=True) if decision else None
        pool = get_pool()
        async with pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_decisions
                WHERE account_id = %s AND decision_id = %s
                """,
                (account_id, decision_id),
            )
            row = await cur.fetchone()
        return _decision_from_row(row) if row else None

    async def list_decision_dataset(
        self,
        account_id: str,
        *,
        audience_id: str | None = None,
        status: DecisionStatus | None = None,
        feedback_outcome: FeedbackOutcome | None = None,
        has_feedback: bool | None = None,
        cursor: str | None = None,
        limit: int = 20,
    ) -> DecisionDatasetPage:
        """Read a stable Decision Dataset page from one snapshot boundary."""
        normalized_account_id = (account_id or "").strip()
        normalized_audience_id = audience_id.strip() if audience_id is not None else None

        if not is_pool_ready():
            async with _mem_lock:
                decisions = [
                    decision.model_copy(deep=True)
                    for (stored_account, _), decision in _mem_decisions.items()
                    if stored_account == normalized_account_id
                ]
                signals = [
                    signal.model_copy(deep=True)
                    for (stored_account, _), signal in _mem_learning_signals.items()
                    if stored_account == normalized_account_id
                ]
            return build_decision_dataset_page(
                decisions,
                signals,
                audience_id=normalized_audience_id,
                status=status,
                feedback_outcome=feedback_outcome,
                has_feedback=has_feedback,
                cursor=cursor,
                limit=limit,
            )

        pool = get_pool()
        conditions = ["account_id = %s"]
        params: list[Any] = [normalized_account_id]
        if normalized_audience_id is not None:
            conditions.append("audience_id = %s")
            params.append(normalized_audience_id)
        if status is not None:
            conditions.append("payload_json::jsonb ->> 'status' = %s")
            params.append(status.value)
        where = " AND ".join(conditions)
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            # Decisions and linked Learning Signals must come from the same
            # repeatable-read snapshot before the pure projection runs.
            await cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            await cur.execute(
                f"""
                SELECT payload_json FROM creator_agent_decisions
                WHERE {where}
                ORDER BY created_at DESC, decision_id DESC
                """,
                params,
            )
            decision_rows = await cur.fetchall()
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_learning_signals
                WHERE account_id = %s
                ORDER BY signal_id ASC
                """,
                (normalized_account_id,),
            )
            signal_rows = await cur.fetchall()
        return build_decision_dataset_page(
            [_decision_from_row(row) for row in decision_rows],
            [_learning_signal_from_row(row) for row in signal_rows],
            audience_id=normalized_audience_id,
            status=status,
            feedback_outcome=feedback_outcome,
            has_feedback=has_feedback,
            cursor=cursor,
            limit=limit,
        )

    async def get_action_by_idempotency_key(
        self, account_id: str, idempotency_key: str
    ) -> ActionIntent | None:
        if not is_pool_ready():
            action_id = _mem_action_idempotency.get((account_id, idempotency_key))
            if action_id is None:
                return None
            action = _mem_actions.get((account_id, action_id))
            return action.model_copy(deep=True) if action else None
        pool = get_pool()
        async with pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_actions
                WHERE account_id = %s AND idempotency_key = %s
                """,
                (account_id, idempotency_key),
            )
            row = await cur.fetchone()
        return _action_from_row(row) if row else None

    async def create_action(self, action: ActionIntent) -> ActionIntent:
        """Persist an intent, returning the original row for idempotent retries."""
        if not is_pool_ready():
            async with _mem_lock:
                key = (action.account_id, action.idempotency_key)
                existing_id = _mem_action_idempotency.get(key)
                if existing_id is not None:
                    existing = _mem_actions[(action.account_id, existing_id)]
                    return existing.model_copy(deep=True)
                stored = action.model_copy(deep=True)
                _mem_actions[(action.account_id, action.action_id)] = stored
                _mem_action_idempotency[key] = action.action_id
                return stored.model_copy(deep=True)

        pool = get_pool()
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO creator_agent_actions (
                    account_id, action_id, idempotency_key, status, payload_json,
                    created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (account_id, idempotency_key) DO NOTHING
                """,
                (
                    action.account_id,
                    action.action_id,
                    action.idempotency_key,
                    action.status.value,
                    _dumps(action),
                    action.created_at,
                    action.updated_at,
                ),
            )
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_actions
                WHERE account_id = %s AND idempotency_key = %s
                """,
                (action.account_id, action.idempotency_key),
            )
            row = await cur.fetchone()
            if row is None:
                raise RuntimeError("action intent insert did not return a durable row")
        return _action_from_row(row)

    async def get_action(self, account_id: str, action_id: str) -> ActionIntent | None:
        if not is_pool_ready():
            action = _mem_actions.get((account_id, action_id))
            return action.model_copy(deep=True) if action else None
        pool = get_pool()
        async with pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_actions
                WHERE account_id = %s AND action_id = %s
                """,
                (account_id, action_id),
            )
            row = await cur.fetchone()
        return _action_from_row(row) if row else None

    async def list_actions(
        self, account_id: str, status: ActionStatus | None = None
    ) -> list[ActionIntent]:
        if not is_pool_ready():
            actions = [
                action
                for (stored_account, _), action in _mem_actions.items()
                if stored_account == account_id and (status is None or action.status is status)
            ]
            actions.sort(key=lambda item: (item.created_at, item.action_id), reverse=True)
            return [action.model_copy(deep=True) for action in actions]

        pool = get_pool()
        async with pool.connection() as conn, conn.cursor() as cur:
            if status is None:
                await cur.execute(
                    """
                    SELECT payload_json FROM creator_agent_actions
                    WHERE account_id = %s
                    ORDER BY created_at DESC, action_id DESC
                    """,
                    (account_id,),
                )
            else:
                await cur.execute(
                    """
                    SELECT payload_json FROM creator_agent_actions
                    WHERE account_id = %s AND status = %s
                    ORDER BY created_at DESC, action_id DESC
                    """,
                    (account_id, status.value),
                )
            rows = await cur.fetchall()
        return [_action_from_row(row) for row in rows]

    async def resolve_action(
        self, account_id: str, action_id: str, resolution: ActionResolution
    ) -> ActionIntent:
        if not is_pool_ready():
            async with _mem_lock:
                action = _mem_actions.get((account_id, action_id))
                if action is None:
                    raise ActionIntentMissingError(action_id)
                action = action.model_copy(deep=True)
                if action.status is not ActionStatus.PENDING_CONFIRMATION:
                    if action.status.value != resolution.disposition.value:
                        raise ActionResolutionConflictError(
                            action_id, action.status, resolution.disposition
                        )
                    return action
                action.status = ActionStatus(resolution.disposition.value)
                action.resolved_at = utc_now_iso()
                action.updated_at = action.resolved_at
                _mem_actions[(account_id, action_id)] = action.model_copy(deep=True)
                return action

        pool = get_pool()
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_actions
                WHERE account_id = %s AND action_id = %s FOR UPDATE
                """,
                (account_id, action_id),
            )
            row = await cur.fetchone()
            if row is None:
                raise ActionIntentMissingError(action_id)
            action = _action_from_row(row)
            if action.status is not ActionStatus.PENDING_CONFIRMATION:
                if action.status.value != resolution.disposition.value:
                    raise ActionResolutionConflictError(
                        action_id, action.status, resolution.disposition
                    )
                return action
            action.status = ActionStatus(resolution.disposition.value)
            action.resolved_at = utc_now_iso()
            action.updated_at = action.resolved_at
            await cur.execute(
                """
                UPDATE creator_agent_actions
                SET status = %s, payload_json = %s, updated_at = %s
                WHERE account_id = %s AND action_id = %s
                """,
                (
                    action.status.value,
                    _dumps(action),
                    action.updated_at,
                    account_id,
                    action_id,
                ),
            )
        return action

    async def get_action_execution(
        self, account_id: str, action_id: str, attempt: int | None = None
    ) -> ActionExecution | None:
        """Read one immutable receipt inside the caller's account scope.

        ``attempt=None`` returns the **latest** attempt, preserving the original
        single-receipt contract; an explicit attempt reads exactly that receipt
        (票 5bq — receipts are attempt-scoped because a KNOWN FAILED publish may
        be retried and an operator force re-executes on purpose).
        """
        if not is_pool_ready():
            async with _mem_lock:
                if attempt is not None:
                    execution = _mem_action_executions.get((account_id, action_id, attempt))
                    return execution.model_copy(deep=True) if execution else None
                candidates = [
                    stored
                    for (stored_account, stored_action, _), stored in _mem_action_executions.items()
                    if stored_account == account_id and stored_action == action_id
                ]
                if not candidates:
                    return None
                latest = max(candidates, key=lambda stored: stored.attempt)
                return latest.model_copy(deep=True)

        pool = get_pool()
        async with pool.connection() as conn, conn.cursor() as cur:
            if attempt is None:
                await cur.execute(
                    """
                    SELECT payload_json FROM creator_agent_action_executions
                    WHERE account_id = %s AND action_id = %s
                    ORDER BY attempt DESC
                    LIMIT 1
                    """,
                    (account_id, action_id),
                )
            else:
                await cur.execute(
                    """
                    SELECT payload_json FROM creator_agent_action_executions
                    WHERE account_id = %s AND action_id = %s AND attempt = %s
                    """,
                    (account_id, action_id, attempt),
                )
            row = await cur.fetchone()
        return _action_execution_from_row(row) if row else None

    async def create_action_execution(self, execution: ActionExecution) -> ActionExecution:
        """Persist one receipt after rechecking confirmation and provenance.

        The action row is locked for the entire Postgres transaction.  This is
        important because resolving an intent and executing it are separate
        calls: a cancellation racing with execution must win or lose as one
        serialized state transition, never produce a receipt for a cancelled
        intent.
        """
        key = (execution.account_id, execution.action_id, execution.attempt)
        action_key = (execution.account_id, execution.action_id)
        if not is_pool_ready():
            async with _mem_lock:
                existing = _mem_action_executions.get(key)
                if existing is not None:
                    return existing.model_copy(deep=True)
                action = _mem_actions.get(action_key)
                if action is None:
                    raise ActionIntentMissingError(execution.action_id)
                if action.status is not ActionStatus.CONFIRMED:
                    raise ActionExecutionNotAllowedError(execution.action_id, action.status)
                _validate_action_execution_source(action, execution)
                if action.origin is not ActionOrigin.MAINLINE:
                    decision = _mem_decisions.get((execution.account_id, execution.decision_id))
                    if decision is None:
                        raise DecisionRecordMissingError(execution.decision_id)
                    if decision.model_revision != execution.model_revision:
                        raise ValueError("action execution decision snapshot does not match")
                stored = execution.model_copy(deep=True)
                _mem_action_executions[key] = stored
                return stored.model_copy(deep=True)

        pool = get_pool()
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_actions
                WHERE account_id = %s AND action_id = %s FOR UPDATE
                """,
                action_key,
            )
            action_row = await cur.fetchone()
            if action_row is None:
                raise ActionIntentMissingError(execution.action_id)
            action = _action_from_row(action_row)
            if action.status is not ActionStatus.CONFIRMED:
                raise ActionExecutionNotAllowedError(execution.action_id, action.status)
            _validate_action_execution_source(action, execution)

            # Keep the source Decision Record read in the same transaction as
            # the locked action and receipt insert.  The Decision Record is an
            # immutable snapshot, so its payload is only used for provenance
            # validation here; the Advisor already built the deterministic
            # result from this exact decision ID and model revision.  Mainline
            # receipts (票 5bf) have no Decision Record by design: their approval
            # identity is the decision_id itself, so only the source-intent
            # check applies.
            if action.origin is not ActionOrigin.MAINLINE:
                await cur.execute(
                    """
                    SELECT payload_json FROM creator_agent_decisions
                    WHERE account_id = %s AND decision_id = %s FOR SHARE
                    """,
                    (execution.account_id, execution.decision_id),
                )
                decision_row = await cur.fetchone()
                if decision_row is None:
                    raise DecisionRecordMissingError(execution.decision_id)
                decision = _decision_from_row(decision_row)
                if decision.model_revision != execution.model_revision:
                    raise ValueError("action execution decision snapshot does not match")

            await cur.execute(
                """
                INSERT INTO creator_agent_action_executions (
                    account_id, action_id, attempt, execution_id, decision_id, status,
                    payload_json, created_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (account_id, action_id, attempt) DO NOTHING
                """,
                (
                    execution.account_id,
                    execution.action_id,
                    execution.attempt,
                    execution.execution_id,
                    execution.decision_id,
                    execution.status.value,
                    _dumps(execution),
                    execution.created_at,
                    execution.updated_at,
                ),
            )
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_action_executions
                WHERE account_id = %s AND action_id = %s AND attempt = %s
                """,
                key,
            )
            row = await cur.fetchone()
            if row is None:
                raise RuntimeError("action execution insert did not return a durable row")
        return _action_execution_from_row(row)

    async def apply_feedback(
        self,
        account_id: str,
        decision_id: str,
        feedback: UserFeedback,
    ) -> tuple[DecisionRecord, RelationshipMemory, bool]:
        if not is_pool_ready():
            async with _mem_lock:
                key = (account_id, decision_id)
                current = _mem_decisions.get(key)
                if current is None:
                    raise KeyError(decision_id)
                decision = current.model_copy(deep=True)
                relationship_key = (account_id, decision.audience_id)
                relationship = _mem_relationships.get(relationship_key) or RelationshipMemory(
                    account_id=account_id,
                    audience_id=decision.audience_id,
                )
                existing_feedback = next(
                    (
                        item
                        for item in decision.feedback
                        if item.feedback_id == feedback.feedback_id
                    ),
                    None,
                )
                if existing_feedback is not None:
                    if (
                        _feedback_creates_signal(existing_feedback)
                        and (
                            account_id,
                            feedback.feedback_id,
                        )
                        not in _mem_feedback_signals
                    ):
                        signal = _new_learning_signal(decision, existing_feedback)
                        _mem_learning_signals[(account_id, signal.signal_id)] = signal.model_copy(
                            deep=True
                        )
                        _mem_feedback_signals[(account_id, feedback.feedback_id)] = signal.signal_id
                    return decision, relationship.model_copy(deep=True), False
                _append_feedback(decision, feedback)
                relationship = _updated_relationship(relationship, feedback)
                _mem_decisions[key] = decision.model_copy(deep=True)
                _mem_relationships[relationship_key] = relationship.model_copy(deep=True)
                if _feedback_creates_signal(feedback):
                    signal = _new_learning_signal(decision, feedback)
                    _mem_learning_signals[(account_id, signal.signal_id)] = signal.model_copy(
                        deep=True
                    )
                    _mem_feedback_signals[(account_id, feedback.feedback_id)] = signal.signal_id
                return decision, relationship, True

        pool = get_pool()
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_decisions
                WHERE account_id = %s AND decision_id = %s FOR UPDATE
                """,
                (account_id, decision_id),
            )
            row = await cur.fetchone()
            if row is None:
                raise KeyError(decision_id)
            decision = _decision_from_row(row)
            relationship = await self._get_relationship_on_cursor(
                cur, account_id, decision.audience_id, lock=True
            ) or RelationshipMemory(account_id=account_id, audience_id=decision.audience_id)
            existing_feedback = next(
                (item for item in decision.feedback if item.feedback_id == feedback.feedback_id),
                None,
            )
            if existing_feedback is not None:
                if _feedback_creates_signal(existing_feedback):
                    await self._ensure_learning_signal_on_cursor(cur, decision, existing_feedback)
                return decision, relationship, False

            _append_feedback(decision, feedback)
            relationship = _updated_relationship(relationship, feedback)
            await cur.execute(
                """
                UPDATE creator_agent_decisions
                SET payload_json = %s, updated_at = %s
                WHERE account_id = %s AND decision_id = %s
                """,
                (_dumps(decision), decision.updated_at, account_id, decision_id),
            )
            await self._upsert_relationship_on_cursor(cur, relationship)
            if _feedback_creates_signal(feedback):
                signal = _new_learning_signal(decision, feedback)
                await cur.execute(
                    """
                    INSERT INTO creator_agent_learning_signals (
                        account_id, signal_id, feedback_id, status, payload_json,
                        created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (account_id, feedback_id) DO NOTHING
                    """,
                    (
                        account_id,
                        signal.signal_id,
                        signal.feedback_id,
                        signal.status.value,
                        _dumps(signal),
                        signal.created_at,
                        signal.updated_at,
                    ),
                )
        return decision, relationship, True

    async def get_relationship(
        self, account_id: str, audience_id: str
    ) -> RelationshipMemory | None:
        if not is_pool_ready():
            relationship = _mem_relationships.get((account_id, audience_id))
            return relationship.model_copy(deep=True) if relationship else None
        pool = get_pool()
        async with pool.connection() as conn, conn.cursor() as cur:
            return await self._get_relationship_on_cursor(cur, account_id, audience_id)

    async def export_audience_member(
        self, account_id: str, audience_id: str
    ) -> dict[str, Any] | None:
        """P1-3: export Relationship Memory + linked learning-signal ids for one audience."""
        account_id = (account_id or "").strip()
        audience_id = (audience_id or "").strip()
        if not account_id or not audience_id:
            return None
        relationship = await self.get_relationship(account_id, audience_id)
        if relationship is None:
            return None
        signals = await self.list_learning_signals(account_id)
        linked = [
            s.model_dump(mode="json")
            for s in signals
            if str(getattr(s, "audience_id", "") or "") == audience_id
        ]
        return {
            "account_id": account_id,
            "audience_id": audience_id,
            "relationship": relationship.model_dump(mode="json"),
            "learning_signals": linked,
            "exported_at": utc_now_iso(),
        }

    async def delete_audience_member(
        self, account_id: str, audience_id: str
    ) -> dict[str, Any] | None:
        """P1-3: delete Relationship Memory (+ linked learning signals) for one audience."""
        account_id = (account_id or "").strip()
        audience_id = (audience_id or "").strip()
        if not account_id or not audience_id:
            return None
        existing = await self.get_relationship(account_id, audience_id)
        if existing is None:
            return None
        removed_signals = 0
        if not is_pool_ready():
            async with _mem_lock:
                _mem_relationships.pop((account_id, audience_id), None)
                for key in list(_mem_learning_signals.keys()):
                    if key[0] != account_id:
                        continue
                    signal = _mem_learning_signals.get(key)
                    if signal is not None and signal.audience_id == audience_id:
                        _mem_learning_signals.pop(key, None)
                        removed_signals += 1
                        fb_key = (account_id, signal.feedback_id)
                        _mem_feedback_signals.pop(fb_key, None)
            return {
                "account_id": account_id,
                "audience_id": audience_id,
                "deleted": True,
                "removed_learning_signals": removed_signals,
            }
        pool = get_pool()
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await cur.execute(
                """
                DELETE FROM creator_agent_learning_signals
                WHERE account_id = %s
                  AND payload_json::jsonb->>'audience_id' = %s
                """,
                (account_id, audience_id),
            )
            removed_signals = cur.rowcount or 0
            await cur.execute(
                """
                DELETE FROM creator_agent_relationships
                WHERE account_id = %s AND audience_id = %s
                """,
                (account_id, audience_id),
            )
        return {
            "account_id": account_id,
            "audience_id": audience_id,
            "deleted": True,
            "removed_learning_signals": int(removed_signals),
        }

    async def purge_relationships_before(self, cutoff_iso: str) -> int:
        """Delete Relationship Memory rows with last_interaction_at / updated_at < cutoff."""
        cutoff = (cutoff_iso or "").strip()
        if not cutoff:
            return 0
        removed = 0
        if not is_pool_ready():
            async with _mem_lock:
                for key, rel in list(_mem_relationships.items()):
                    stamp = (rel.last_interaction_at or "").strip()
                    if not stamp or stamp < cutoff:
                        _mem_relationships.pop(key, None)
                        removed += 1
            return removed
        pool = get_pool()
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await cur.execute(
                """
                DELETE FROM creator_agent_relationships
                WHERE COALESCE(
                    NULLIF(payload_json::jsonb->>'last_interaction_at', ''),
                    updated_at
                ) < %s
                """,
                (cutoff,),
            )
            removed = int(cur.rowcount or 0)
        return removed

    async def get_learning_signal(self, account_id: str, signal_id: str) -> LearningSignal | None:
        if not is_pool_ready():
            signal = _mem_learning_signals.get((account_id, signal_id))
            return signal.model_copy(deep=True) if signal else None
        pool = get_pool()
        async with pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_learning_signals
                WHERE account_id = %s AND signal_id = %s
                """,
                (account_id, signal_id),
            )
            row = await cur.fetchone()
        return _learning_signal_from_row(row) if row else None

    async def get_learning_signal_by_feedback(
        self, account_id: str, feedback_id: str
    ) -> LearningSignal | None:
        if not is_pool_ready():
            signal_id = _mem_feedback_signals.get((account_id, feedback_id))
            if signal_id is None:
                return None
            return await self.get_learning_signal(account_id, signal_id)
        pool = get_pool()
        async with pool.connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_learning_signals
                WHERE account_id = %s AND feedback_id = %s
                """,
                (account_id, feedback_id),
            )
            row = await cur.fetchone()
        return _learning_signal_from_row(row) if row else None

    async def list_evidence(
        self,
        account_id: str,
        source_kind: EvidenceSource | None = None,
        reference_type: EvidenceReferenceType | None = None,
    ) -> list[EvidenceGraphEntry]:
        """Return an account-scoped, deterministic Evidence Graph projection."""
        if not is_pool_ready():
            async with _mem_lock:
                model = _mem_models.get(account_id)
                decisions = [
                    decision
                    for (stored_account, _), decision in _mem_decisions.items()
                    if stored_account == account_id
                ]
                signals = [
                    signal
                    for (stored_account, _), signal in _mem_learning_signals.items()
                    if stored_account == account_id
                ]
                model_snapshot = model.model_copy(deep=True) if model else None
                decision_snapshots = [item.model_copy(deep=True) for item in decisions]
                signal_snapshots = [item.model_copy(deep=True) for item in signals]
            return _build_evidence_graph(
                model_snapshot,
                decision_snapshots,
                signal_snapshots,
                source_kind=source_kind,
                reference_type=reference_type,
            )

        pool = get_pool()
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_models
                WHERE account_id = %s
                """,
                (account_id,),
            )
            model_row = await cur.fetchone()
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_decisions
                WHERE account_id = %s
                ORDER BY decision_id ASC
                """,
                (account_id,),
            )
            decision_rows = await cur.fetchall()
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_learning_signals
                WHERE account_id = %s
                ORDER BY signal_id ASC
                """,
                (account_id,),
            )
            signal_rows = await cur.fetchall()
        return _build_evidence_graph(
            _model_from_row(model_row) if model_row else None,
            [_decision_from_row(row) for row in decision_rows],
            [_learning_signal_from_row(row) for row in signal_rows],
            source_kind=source_kind,
            reference_type=reference_type,
        )

    async def get_evidence(self, account_id: str, evidence_id: str) -> EvidenceGraphEntry | None:
        """Return one graph node without crossing the account boundary."""
        entries = await self.list_evidence(account_id)
        return next((entry for entry in entries if entry.evidence.evidence_id == evidence_id), None)

    async def list_learning_signals(
        self, account_id: str, status: LearningSignalStatus | None = None
    ) -> list[LearningSignal]:
        if not is_pool_ready():
            signals = [
                signal
                for (stored_account, _), signal in _mem_learning_signals.items()
                if stored_account == account_id and (status is None or signal.status is status)
            ]
            signals.sort(key=lambda item: (item.created_at, item.signal_id), reverse=True)
            return [signal.model_copy(deep=True) for signal in signals]

        pool = get_pool()
        async with pool.connection() as conn, conn.cursor() as cur:
            if status is None:
                await cur.execute(
                    """
                    SELECT payload_json FROM creator_agent_learning_signals
                    WHERE account_id = %s
                    ORDER BY created_at DESC, signal_id DESC
                    """,
                    (account_id,),
                )
            else:
                await cur.execute(
                    """
                    SELECT payload_json FROM creator_agent_learning_signals
                    WHERE account_id = %s AND status = %s
                    ORDER BY created_at DESC, signal_id DESC
                    """,
                    (account_id, status.value),
                )
            rows = await cur.fetchall()
        return [_learning_signal_from_row(row) for row in rows]

    async def review_learning_signal(
        self,
        account_id: str,
        signal_id: str,
        review: LearningSignalReview,
    ) -> tuple[LearningSignal, CreatorModel | None]:
        if not is_pool_ready():
            async with _mem_lock:
                signal = _mem_learning_signals.get((account_id, signal_id))
                if signal is None:
                    raise LearningSignalMissingError(signal_id)
                signal = signal.model_copy(deep=True)
                if signal.status is not LearningSignalStatus.PENDING_CREATOR_REVIEW:
                    if signal.status.value != review.disposition.value:
                        raise LearningSignalReviewConflictError(
                            signal_id, signal.status, review.disposition
                        )
                    model = self._memory_model_for_applied_revision(account_id, signal)
                    return signal, model.model_copy(deep=True) if model else None
                if review.disposition is CreatorReviewDisposition.APPROVED:
                    if review.model is None or review.expected_revision is None:
                        raise CreatorReviewModelRequiredError()
                    current = _mem_models.get(account_id)
                    actual_revision = current.revision if current else 0
                    if actual_revision != review.expected_revision:
                        raise CreatorModelRevisionConflictError(
                            review.expected_revision, actual_revision
                        )
                    model = self._next_model(account_id, review.model, current)
                    _mem_models[account_id] = model.model_copy(deep=True)
                    self._remember_model_revision(
                        model, ModelRevisionSource.LEARNING_REVIEW, source_signal_id=signal_id
                    )
                    signal.applied_model_revision = model.revision
                else:
                    model = None
                now = utc_now_iso()
                signal.status = LearningSignalStatus(review.disposition.value)
                signal.review_note = review.review_note
                signal.reviewed_at = now
                signal.updated_at = now
                _mem_learning_signals[(account_id, signal_id)] = signal.model_copy(deep=True)
                return signal, model

        pool = get_pool()
        async with pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            await cur.execute(
                """
                SELECT payload_json FROM creator_agent_learning_signals
                WHERE account_id = %s AND signal_id = %s FOR UPDATE
                """,
                (account_id, signal_id),
            )
            row = await cur.fetchone()
            if row is None:
                raise LearningSignalMissingError(signal_id)
            signal = _learning_signal_from_row(row)
            if signal.status is not LearningSignalStatus.PENDING_CREATOR_REVIEW:
                if signal.status.value != review.disposition.value:
                    raise LearningSignalReviewConflictError(
                        signal_id, signal.status, review.disposition
                    )
                model = await self._model_for_applied_revision(cur, account_id, signal)
                return signal, model

            if review.disposition is CreatorReviewDisposition.DISMISSED:
                model = None
            else:
                # Only a first approval needs a definition; a replay of an
                # already-resolved signal stays idempotent above.
                if review.model is None or review.expected_revision is None:
                    raise CreatorReviewModelRequiredError()
                assert review.model is not None
                assert review.expected_revision is not None
                await conn.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                    (account_id,),
                )
                await cur.execute(
                    """
                    SELECT payload_json FROM creator_agent_models
                    WHERE account_id = %s FOR UPDATE
                    """,
                    (account_id,),
                )
                model_row = await cur.fetchone()
                current = _model_from_row(model_row) if model_row else None
                actual_revision = current.revision if current else 0
                if actual_revision != review.expected_revision:
                    raise CreatorModelRevisionConflictError(
                        review.expected_revision, actual_revision
                    )
                model = self._next_model(account_id, review.model, current)
                await cur.execute(
                    """
                    INSERT INTO creator_agent_models (
                        account_id, creator_id, revision, payload_json, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (account_id) DO UPDATE SET
                        creator_id = EXCLUDED.creator_id,
                        revision = EXCLUDED.revision,
                        payload_json = EXCLUDED.payload_json,
                        updated_at = EXCLUDED.updated_at
                    """,
                    (
                        account_id,
                        model.creator_id,
                        model.revision,
                        _dumps(model),
                        model.created_at,
                        model.updated_at,
                    ),
                )
                await self._insert_model_revision(
                    cur,
                    _model_revision_snapshot(
                        model, ModelRevisionSource.LEARNING_REVIEW, source_signal_id=signal_id
                    ),
                )

            now = utc_now_iso()
            signal.status = LearningSignalStatus(review.disposition.value)
            signal.review_note = review.review_note
            signal.reviewed_at = now
            signal.updated_at = now
            if model is not None:
                signal.applied_model_revision = model.revision
            await cur.execute(
                """
                UPDATE creator_agent_learning_signals
                SET status = %s, payload_json = %s, updated_at = %s
                WHERE account_id = %s AND signal_id = %s
                """,
                (
                    signal.status.value,
                    _dumps(signal),
                    signal.updated_at,
                    account_id,
                    signal_id,
                ),
            )
        return signal, model

    @staticmethod
    async def _model_for_applied_revision(
        cur: Any, account_id: str, signal: LearningSignal
    ) -> CreatorModel | None:
        """Resolve the exact revision an earlier approval produced.

        History is the source of truth: a later creator edit must not erase
        what a completed Creator Review already embodied.
        """
        if signal.applied_model_revision is None:
            return None
        await cur.execute(
            """
            SELECT payload_json FROM creator_agent_model_revisions
            WHERE account_id = %s AND revision = %s
            """,
            (account_id, signal.applied_model_revision),
        )
        row = await cur.fetchone()
        if row is not None:
            return _model_revision_from_row(row).model
        # Only reachable for accounts whose applied revision predates history.
        await cur.execute(
            "SELECT payload_json FROM creator_agent_models WHERE account_id = %s",
            (account_id,),
        )
        row = await cur.fetchone()
        if row is None:
            return None
        model = _model_from_row(row)
        return model if model.revision == signal.applied_model_revision else None

    @staticmethod
    async def _get_relationship_on_cursor(
        cur: Any,
        account_id: str,
        audience_id: str,
        *,
        lock: bool = False,
    ) -> RelationshipMemory | None:
        lock_sql = " FOR UPDATE" if lock else ""
        await cur.execute(
            """
            SELECT payload_json FROM creator_agent_relationships
            WHERE account_id = %s AND audience_id = %s
            """
            + lock_sql,
            (account_id, audience_id),
        )
        row = await cur.fetchone()
        return _relationship_from_row(row) if row else None

    @staticmethod
    async def _upsert_relationship_on_cursor(cur: Any, relationship: RelationshipMemory) -> None:
        await cur.execute(
            """
            INSERT INTO creator_agent_relationships (
                account_id, audience_id, payload_json, updated_at
            ) VALUES (%s, %s, %s, %s)
            ON CONFLICT (account_id, audience_id) DO UPDATE SET
                payload_json = EXCLUDED.payload_json,
                updated_at = EXCLUDED.updated_at
            """,
            (
                relationship.account_id,
                relationship.audience_id,
                _dumps(relationship),
                relationship.last_interaction_at,
            ),
        )

    @staticmethod
    async def _ensure_learning_signal_on_cursor(
        cur: Any, decision: DecisionRecord, feedback: UserFeedback
    ) -> LearningSignal:
        await cur.execute(
            """
            SELECT payload_json FROM creator_agent_learning_signals
            WHERE account_id = %s AND feedback_id = %s
            """,
            (decision.account_id, feedback.feedback_id),
        )
        row = await cur.fetchone()
        if row:
            return _learning_signal_from_row(row)
        signal = _new_learning_signal(decision, feedback)
        await cur.execute(
            """
            INSERT INTO creator_agent_learning_signals (
                account_id, signal_id, feedback_id, status, payload_json,
                created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (account_id, feedback_id) DO NOTHING
            """,
            (
                decision.account_id,
                signal.signal_id,
                signal.feedback_id,
                signal.status.value,
                _dumps(signal),
                signal.created_at,
                signal.updated_at,
            ),
        )
        return signal


_repository = DurableCreatorAgentRepository()


def get_repository() -> DurableCreatorAgentRepository:
    return _repository


__all__ = ["DurableCreatorAgentRepository", "ensure_tables", "get_repository"]
