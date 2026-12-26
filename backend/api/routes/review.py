"""Review API routes — human-in-the-loop content review with version tracking."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

if TYPE_CHECKING:
    # Annotation-only; deferring langgraph.types + state.schema keeps them off
    # the app cold-start import chain. Command is imported locally where
    # constructed.
    from langgraph.types import StateSnapshot

    from backend.state.schema import XHSGrowthState

from backend.agents.evaluator import EvaluatorAgent
from backend.api.account_scope import assert_thread_owned
from backend.api.deps import get_current_user
from backend.api.errors import APIError, ErrorCode, ReviewNotPendingError
from backend.api.responses import ApiResponse, success
from backend.api.routes import _runner
from backend.state.enums import ContentStatus

logger = logging.getLogger("xhs_growth.api.review")

router = APIRouter()

# Reuse a single EvaluatorAgent instance (same pattern as evaluation routes).
_evaluator = EvaluatorAgent()


def _is_at_ripple_gate(state: StateSnapshot) -> bool:
    """Check if workflow is paused at ripple_gate.

    Handles both interrupt_before (next_nodes contains 'ripple_gate')
    and dynamic interrupt() (snapshot.interrupts has gate='ripple').
    """
    if "ripple_gate" in (state.next or []):
        return True
    if state.interrupts:
        for intr in state.interrupts:
            if isinstance(intr.value, dict) and intr.value.get("gate") == "ripple":
                return True
    return False


def _is_at_review_gate(state: StateSnapshot) -> bool:
    """Check if workflow is paused at review_gate.

    review_gate now uses dynamic interrupt() (like ripple_gate), so the pause
    shows up as snapshot.interrupts with gate='review'. The next_nodes check is
    kept as a fallback for any interrupt_before legacy path.
    """
    if "review_gate" in (state.next or []):
        return True
    if state.interrupts:
        for intr in state.interrupts:
            if isinstance(intr.value, dict) and intr.value.get("gate") == "review":
                return True
    return False


class PublishOptions(BaseModel):
    dry_run: bool = False
    auto_publish: bool = False
    account_id: str | None = None  # publish as this account; None = global active account
    # P0-5: commercial brief disclosure checkbox from Review publish confirm.
    # Must be an explicit field — Pydantic otherwise strips the key and
    # publish_gate never sees the human confirmation.
    disclosure_confirmed: bool = False
    # P1-4: "contains AI-generated content" declaration (default ON in UI).
    ai_content_declared: bool = True


class ReviewDecision(BaseModel):
    decision: ContentStatus
    comments: str = ""
    revisions: list[str] = []
    # Optional human edit captured at the review gate. PORT learns only from
    # this explicit text, never from an AI rewrite, so a later draft can reuse
    # repeatedly confirmed local corrections.
    edited_title: str = ""
    edited_body: str = ""
    publish_options: PublishOptions | None = None
    # Ledger #39/#48: optional optimistic-lock fields. Old clients that omit
    # them keep the exact pre-existing behaviour.
    expected_account_id: str = ""
    expected_review_etag: str = ""
    # Ledger #108: optional task/context pair from the pending-review payload.
    expected_task_id: str = ""
    expected_context_id: str = ""


class RippleDecision(BaseModel):
    action: str  # "accept" | "reangle" | "retopic"


def _build_version_entry(
    copy_content: dict[str, Any], visual_plan: dict[str, Any], label: str = "draft"
) -> dict[str, Any]:
    """Build a version entry from current content state."""
    return {
        "version_id": uuid.uuid4().hex[:8],
        "title": copy_content.get("selected_title", ""),
        "body": copy_content.get("body_text", ""),
        "hashtags": copy_content.get("hashtags", []),
        "image_prompts": visual_plan.get("image_prompts", []),
        "style_suggestion": visual_plan.get("layout_style", ""),
        "changes_summary": label,
        "predicted_score": 0.0,
        "created_at": datetime.now(UTC).isoformat(),
    }


def _mainline_publish_decision(
    values: dict[str, Any],
    publish_options: PublishOptions,
    thread_id: str,
    user: dict[str, Any],
) -> dict[str, Any]:
    """The durable mainline decision identity for one approved real publish (P1b-2).

    This is an **identity**, not an option: a client cannot set it, a dry-run never
    gets one, and it is bound to the content it approved by ``content_hash`` (not
    by a time-windowed publish id, so a publish that crosses a window boundary is
    still the approved content).  the publish entry consumes it to construct an
    ``origin=mainline`` ActionIntent; it does not change what the publish does.
    """
    from backend.services.publish_intent import publish_content_body
    from backend.state.artifacts import content_hash

    return {
        "decision_id": f"mainline:{uuid.uuid4().hex}",
        "source": "mainline_review",
        "thread_id": thread_id,
        "account_id": str(publish_options.account_id or "").strip(),
        "content_hash": content_hash(publish_content_body(values)),
        "approved_by": str(user.get("id") or ""),
        "approved_at": datetime.now(UTC).isoformat(),
    }


@router.get("/pending/{thread_id}")
async def get_pending_review(
    thread_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """获取待审核内容 — includes version history if available."""
    await assert_thread_owned(str(user["id"]), thread_id)

    graph = request.app.state.graph
    config = {"configurable": {"thread_id": thread_id}}

    state = await graph.aget_state(config)

    # P1a-S4 read seam: copy_content / visual_plan / content_versions may live
    # in the Artifact Store on a ref'd thread; legacy threads pay nothing.
    from backend.state.artifacts import resolve_state

    values = await resolve_state(getattr(graph, "store", None), thread_id, state.values)

    # 检查是否在审核门等待（动态 interrupt 或 interrupt_before 兜底）
    if _is_at_review_gate(state):
        from backend.services.interaction_contracts import compute_review_etag
        from backend.services.publish_intent import publish_content_body
        from backend.state.artifacts import content_hash

        configurable = (state.config or {}).get("configurable") or {}
        review_etag = compute_review_etag(
            thread_id,
            str(configurable.get("checkpoint_ns") or ""),
            content_hash(publish_content_body(values)),
        )
        # Ledger #101 (opt-in): advisory only — missing brief keywords and
        # numbers no source supports; the human still decides, copy is untouched.
        from backend.services.gap_hints import evaluate_gap_hints
        from backend.services.long_article import evaluate_long_article
        from backend.services.surface_print import evaluate_surface_print

        gap_hints = evaluate_gap_hints(values)
        long_article = evaluate_long_article(values)
        surface_print = evaluate_surface_print(values)
        from backend.services.collision_guard import evaluate_matrix_collisions
        from backend.services.interrupt_identity import review_interrupt_context
        from backend.services.streaming_memory import scan_pulse_memory
        from backend.services.workspace_snapshot import snapshot_from_values

        interrupt_context = review_interrupt_context(thread_id=thread_id, state=values)

        memory_interventions = await scan_pulse_memory(values, getattr(graph, "store", None))
        matrix_collision = await evaluate_matrix_collisions(values, getattr(graph, "store", None))
        payload: dict[str, Any] = {
            "status": "awaiting_review",
            "content_plan": values.get("content_plan", {}),
            "copy_content": values.get("copy_content", {}),
            "visual_plan": values.get("visual_plan", {}),
            "version_history": values.get("content_versions", []),
            "review_etag": review_etag,
            "account_id": str(values.get("account_id") or ""),
            "interrupt_context": interrupt_context,
            "workspace_snapshot": snapshot_from_values(values),
        }
        if gap_hints.checked:
            payload["gap_hints"] = gap_hints.as_dict()
        if long_article.checked:
            payload["long_article_plan"] = long_article.as_dict()
        if surface_print.checked:
            payload["surface_print"] = surface_print.as_dict()
        if memory_interventions.get("interventions"):
            payload["memory_interventions"] = memory_interventions
        if matrix_collision.checked:
            payload["matrix_collision"] = matrix_collision.as_dict()
        trend_data = values.get("trend_data")
        if isinstance(trend_data, dict):
            conflicts = trend_data.get("conflicting_claims")
            if isinstance(conflicts, list) and conflicts:
                payload["conflicting_claims"] = conflicts
            tool_evidence = trend_data.get("tool_evidence")
            if isinstance(tool_evidence, dict) and tool_evidence:
                payload["tool_evidence"] = tool_evidence
        return success(data=payload)

    # No pending review - raise exception
    current_phase = values.get("phase", "unknown")
    raise ReviewNotPendingError(thread_id=thread_id, current_phase=current_phase)


@router.post("/submit/{thread_id}")
async def submit_review(
    thread_id: str,
    decision: ReviewDecision,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """提交审核决定 — saves version before resuming on 'needs_revision'."""
    await assert_thread_owned(str(user["id"]), thread_id)

    graph = request.app.state.graph
    config = {"configurable": {"thread_id": thread_id}}

    # Verify workflow is awaiting review before resuming (dynamic interrupt or
    # interrupt_before fallback).
    state = await graph.aget_state(config)
    if not _is_at_review_gate(state):
        current_phase = (state.values or {}).get("phase", "unknown")
        raise ReviewNotPendingError(thread_id=thread_id, current_phase=current_phase)

    # P1a-S4 read seam: the version save below reads copy/visual/versions,
    # which are store-backed on a ref'd thread.
    from backend.state.artifacts import refify_updates, resolve_state

    store = getattr(graph, "store", None)
    values = await resolve_state(store, thread_id, state.values or {})

    # Ledger #39/#48: optional account binding + review ETag optimistic lock.
    # Empty values keep the pre-existing behaviour for old clients/tests.
    from backend.services.interaction_contracts import (
        StaleReviewETagError,
        assert_review_etag,
        compute_review_etag,
    )
    from backend.services.publish_intent import publish_content_body
    from backend.services.visibility_contracts import (
        AccountBindingError,
        assert_account_binding,
    )
    from backend.state.artifacts import content_hash

    # The binding being asserted is "this review belongs to the account I am
    # looking at", i.e. the workflow's own account — NOT the publish target.
    # The publish-account picker deliberately allows publishing to another
    # account; comparing against it would turn the guard into a false 409.
    bound_account_id = str(values.get("account_id") or "")
    configurable = (state.config or {}).get("configurable") or {}
    checkpoint_ns = str(configurable.get("checkpoint_ns") or "")
    current_review_etag = compute_review_etag(
        thread_id, checkpoint_ns, content_hash(publish_content_body(values))
    )
    from backend.services.interrupt_identity import review_interrupt_context

    current_context = review_interrupt_context(thread_id=thread_id, state=values)
    if decision.expected_task_id and decision.expected_task_id != current_context["task_id"]:
        raise APIError(
            ErrorCode.REVIEW_DECISION_INVALID,
            "Review decision rejected: interrupt task context mismatch",
            details={
                "code": "interrupt_context_mismatch",
                "expected_task_id": decision.expected_task_id,
                "current_task_id": current_context["task_id"],
            },
            status_code=409,
        )
    if (
        decision.expected_context_id
        and decision.expected_context_id != current_context["context_id"]
    ):
        raise APIError(
            ErrorCode.REVIEW_DECISION_INVALID,
            "Review decision rejected: interrupt context mismatch",
            details={
                "code": "interrupt_context_mismatch",
                "expected_context_id": decision.expected_context_id,
                "current_context_id": current_context["context_id"],
            },
            status_code=409,
        )
    try:
        assert_account_binding(decision.expected_account_id, bound_account_id)
        assert_review_etag(decision.expected_review_etag, current_review_etag)
    except (AccountBindingError, StaleReviewETagError) as exc:
        raise APIError(
            ErrorCode.REVIEW_DECISION_INVALID,
            "Review decision rejected: account binding or review version mismatch",
            details=exc.as_dict(),
            status_code=409,
        ) from exc

    # Side updates written via aupdate_state before resuming. human_feedback is
    # NOT written here — review_gate_node reads the decision from the
    # Command(resume=...) value and writes human_feedback itself (mirrors
    # ripple_gate). review_outcome routes on human_feedback in state.
    updates: dict[str, Any] = {}

    # On 'needs_revision', save current content as a version before resuming
    if decision.decision == "needs_revision":
        copy_content = values.get("copy_content") or {}
        visual_plan = values.get("visual_plan") or {}
        label = "AI 初稿" if not values.get("content_versions") else "修改版本"
        version_entry = _build_version_entry(copy_content, visual_plan, label=label)
        updates["content_versions"] = [version_entry]

    # On 'approved', write publish options to state so publisher can read them
    if decision.decision == "approved":
        pub_opts = decision.publish_options or PublishOptions(dry_run=True)
        updates["publish_options"] = pub_opts.model_dump()
        # P1b-2: a real publish approval is also a durable decision identity.
        # Dry-run approvals never produce one (no intent is ever executed).
        if not pub_opts.dry_run:
            updates["publish_decision"] = _mainline_publish_decision(
                values, pub_opts, thread_id, user
            )

    # ponytail: record how long the user waited at review_gate (PRD 节点级指标).
    # entered_at = last node completion before the gate. P1a-S2: written to the
    # Event store, not merged into the checkpoint.
    from backend.agents.nodes._base import record_human_wait
    from backend.state.events import emit_events

    await emit_events(
        thread_id,
        [
            await record_human_wait(values, "review_gate"),
            # Ledger #97 data half: one durable human decision per submit, so a
            # later rehearsal gate can pair it with the evaluator's decision.
            {
                "kind": "review_submitted",
                "timestamp": datetime.now(UTC).isoformat(),
                "thread_id": thread_id,
                "decision": decision.decision.value,
                "account_id": bound_account_id,
                "user_id": str(user.get("id") or ""),
                "task_id": current_context["task_id"],
                "context_id": current_context["context_id"],
                "dry_run": bool(
                    decision.publish_options.dry_run
                    if decision.decision == "approved" and decision.publish_options
                    else False
                ),
            },
        ],
    )

    # Side updates (versions / publish_options) must ride the SAME Command as the
    # resume.  Writing them with aupdate_state(as_node=<pending gate>) first marks
    # the interrupted gate node as executed: it is popped from state.tasks, the
    # dynamic interrupt is consumed, and the node never runs — review_outcome then
    # sees no human_feedback and ends the graph (observed as publish_result={}).
    # Command(resume=..., update=...) applies the update and still resumes the
    # interrupted node.  Refify through the write seam so a ref'd thread's
    # content_versions lands in the Artifact Store instead of a shadowed inline write.
    refified_updates: dict[str, Any] | None = None
    if updates:
        refified_updates = await refify_updates(store, thread_id, updates, prev_values=values)

    # Resume the dynamic interrupt() inside review_gate_node with the decision.
    # The node reads this value, writes human_feedback, and sets phase.
    from langgraph.types import Command

    command: Any = Command(resume=decision.model_dump(), update=refified_updates)
    result = await _runner._run_graph_and_persist(
        thread_id,
        graph,
        config,
        command,
        source="review",
    )

    next_phase = result.get("phase", "unknown") if result else "unknown"

    response_data = {
        "thread_id": thread_id,
        "status": "resumed",
        "decision": decision.decision.value,
        "next_phase": next_phase,
    }

    return success(data=response_data)


@router.get("/versions/{thread_id}")
async def get_version_history(
    thread_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """获取内容版本历史 — all revisions for a workflow."""
    await assert_thread_owned(str(user["id"]), thread_id)

    graph = request.app.state.graph
    config = {"configurable": {"thread_id": thread_id}}

    state = await graph.aget_state(config)

    from backend.state.artifacts import resolve_state

    values = await resolve_state(getattr(graph, "store", None), thread_id, state.values)

    if not values or values.get("session_id") is None:
        from backend.api.errors import WorkflowNotFoundError

        raise WorkflowNotFoundError(thread_id)

    versions = values.get("content_versions") or []
    current_copy = values.get("copy_content") or {}

    return success(
        data={
            "thread_id": thread_id,
            "versions": versions,
            "current": {
                "title": current_copy.get("selected_title", ""),
                "body": current_copy.get("body_text", ""),
                "hashtags": current_copy.get("hashtags", []),
            },
        }
    )


@router.get("/ripple-pending/{thread_id}")
async def get_pending_ripple_decision(
    thread_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """获取 Ripple 决策等待状态 — Ripple 结果 + 决策选项"""
    await assert_thread_owned(str(user["id"]), thread_id)

    graph = request.app.state.graph
    config = {"configurable": {"thread_id": thread_id}}

    state = await graph.aget_state(config)

    if not _is_at_ripple_gate(state):
        from backend.api.errors import ValidationError

        raise ValidationError(
            "ripple_gate",
            f"Workflow is not awaiting Ripple decision (next: {state.next})",
        )

    values = state.values
    # P1a-S4-2: ripple_prediction/ripple_pmf live in the Artifact Store on
    # ref'd threads — resolve before reading (same contract as
    # get_pending_review). Legacy threads come back unchanged.
    from backend.state.artifacts import resolve_state

    values = await resolve_state(getattr(graph, "store", None), thread_id, values)
    prediction = values.get("ripple_prediction") or {}
    pmf = values.get("ripple_pmf") or {}
    reselect_count = values.get("reselect_count", 0)

    return success(
        data={
            "status": "awaiting_ripple_decision",
            "ripple_prediction": prediction,
            "ripple_pmf": pmf,
            "ripple_reason": values.get("ripple_reason", ""),
            "reselect_count": reselect_count,
            "max_reselect": 2,
            "options": ["accept", "reangle", "retopic"],
        }
    )


@router.post("/ripple-decision/{thread_id}")
async def submit_ripple_decision(
    thread_id: str,
    decision: RippleDecision,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """提交 Ripple 决策 — 用户选择接受/换角度/换话题"""
    await assert_thread_owned(str(user["id"]), thread_id)

    graph = request.app.state.graph
    config = {"configurable": {"thread_id": thread_id}}

    # Verify workflow is awaiting ripple gate decision
    state = await graph.aget_state(config)
    if not _is_at_ripple_gate(state):
        from backend.api.errors import ValidationError

        raise ValidationError(
            "ripple_gate",
            f"Workflow is not awaiting Ripple decision (next: {state.next})",
        )

    action = decision.action
    if action not in ("accept", "reangle", "retopic"):
        from backend.api.errors import ValidationError

        raise ValidationError(
            "action",
            f"Invalid action: {action}. Must be accept, reangle, or retopic",
        )

    values = state.values or {}
    reselect_count = values.get("reselect_count", 0)

    # Enforce reselect limit
    if action in ("reangle", "retopic") and reselect_count >= 2:
        logger.warning(f"Reselect limit reached for {thread_id}, forcing accept")
        action = "accept"

    # Updates for reangle/retopic ride the same Command as the resume: writing
    # them with aupdate_state(as_node=<pending ripple_gate>) would mark the
    # interrupted node as executed, consume the dynamic interrupt, and skip
    # ripple_gate's own reselect bookkeeping.
    ripple_updates: dict[str, Any] | None = None
    if action in ("reangle", "retopic"):
        ripple_updates = {
            "ripple_progress": {},
        }
        if action == "retopic":
            ripple_updates.update(
                {
                    "content_plan": {},
                }
            )
            # P1a-S4-1/S4-2: trend_data / ripple_prediction / ripple_pmf are
            # refable fields — their clears must go through the write seam.
            # A bare inline {} write would be shadowed by the stale artifact
            # ref on the next resolve (old bodies resurfacing); refify writes
            # the inline {} AND tombstones each stale ref (and resets the
            # trend_summary routing meta) in one step.
            from backend.state.artifacts import refify_updates, resolve_state

            store = getattr(graph, "store", None)
            values = await resolve_state(store, thread_id, state.values or {})
            ripple_updates.update(
                await refify_updates(
                    store,
                    thread_id,
                    {"trend_data": {}, "ripple_prediction": {}, "ripple_pmf": {}},
                    prev_values=values,
                )
            )

    # Resume the graph with the user's decision
    from langgraph.types import Command

    result = await _runner._run_graph_and_persist(
        thread_id,
        graph,
        config,
        Command(resume={"action": action}, update=ripple_updates),
        source="ripple_gate",
    )

    next_phase = result.get("phase", "unknown") if result else "unknown"

    return success(
        data={
            "thread_id": thread_id,
            "status": "resumed",
            "action": action,
            "next_phase": next_phase,
        }
    )


class CopyUpdateRequest(BaseModel):
    """Partial copy_content update — only provided fields are overwritten."""

    title: str | None = None  # maps to copy_content.selected_title
    body_text: str | None = None
    hashtags: list[str] | None = None


@router.post("/update-copy/{thread_id}")
async def update_copy_content(
    thread_id: str,
    body: CopyUpdateRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """手动覆盖文案 — 部分更新 copy_content，保存后自动重跑 evaluator.

    仅 awaiting_review (review_gate 在 next) 工作流允许编辑。部分覆盖：
    只更新提供的字段，保留 selected_title 之外的字段 (tone/cta 等)。
    保存 copy_content 后用更新后的 state 调 EvaluatorAgent，将
    evaluation_result 写回。evaluator 失败时降级：copy_content 仍保存，
    evaluation_result 为空，返回带 warning。
    """
    if not thread_id or not thread_id.strip():
        from backend.api.errors import ValidationError

        raise ValidationError("thread_id", "thread_id cannot be empty")

    await assert_thread_owned(str(user["id"]), thread_id)

    graph = request.app.state.graph
    config = {"configurable": {"thread_id": thread_id}}

    state = await graph.aget_state(config)

    # P1a-S4: resolve through the read seam — the merge base and the evaluator
    # input must see stored bodies, not the checkpoint's ref-only view.
    from backend.state.artifacts import refify_updates, resolve_state

    store = getattr(graph, "store", None)
    values = await resolve_state(store, thread_id, state.values or {})

    # 校验 awaiting_review：review_gate 暂停中（动态 interrupt 或 next 兜底）
    if not _is_at_review_gate(state):
        current_phase = values.get("phase", "unknown")
        return success(
            data={
                "thread_id": thread_id,
                "status": "skipped",
                "message": f"仅待审核工作流可编辑文案 (当前: {current_phase})",
                "evaluation_result": {},
            }
        )

    if values.get("session_id") is None:
        from backend.api.errors import WorkflowNotFoundError

        raise WorkflowNotFoundError(thread_id)

    existing_copy: dict[str, Any] = dict(values.get("copy_content") or {})

    # 部分覆盖：只更新提供的字段
    if body.title is not None:
        existing_copy["selected_title"] = body.title
    if body.body_text is not None:
        existing_copy["body_text"] = body.body_text
    if body.hashtags is not None:
        existing_copy["hashtags"] = body.hashtags

    # 1) 持久化 copy_content（merge：保留未提供字段）— 走写缝：ref 线程的
    #    裸 inline 写会在下次 resolve 时被旧 ref body 覆盖（用户编辑静默丢失）。
    refified = await refify_updates(
        store, thread_id, {"copy_content": existing_copy}, prev_values=values
    )
    await graph.aupdate_state(config, refified)

    # 2) 重跑 evaluator（用更新后的 state 快照）
    evaluation: dict[str, Any] = {}
    warning: str | None = None
    try:
        eval_state = cast("XHSGrowthState", {**values, "copy_content": existing_copy})
        result = await _evaluator(eval_state, store=store)  # type: ignore[arg-type]
        evaluation = result.get("evaluation_result") or {}

        # 持久化 evaluation_result（不推进工作流）
        await graph.aupdate_state(config, {"evaluation_result": evaluation})
    except Exception as exc:  # noqa: BLE001 — 降级：evaluator 失败不阻断文案保存
        warning = f"evaluator 降级放行：{exc}"
        logger.warning(
            "update_copy: evaluator failed for thread %s, degrading: %s",
            thread_id,
            exc,
        )

    response: dict[str, Any] = {
        "thread_id": thread_id,
        "status": "updated",
        "evaluation_result": evaluation,
    }
    if warning:
        response["warning"] = warning
    return success(data=response)
