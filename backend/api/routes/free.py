"""Free creation API routes — thread-less standalone creation/evaluation/publish.

The free creation mode (`/tui?mode=free`) lets the omp agent drive creation
conversationally without a LangGraph workflow thread. These routes back the
`xhs_free_draft_create` / `xhs_free_evaluate` / `xhs_free_publish` omp host
tools (see backend/services/omp_bridge.py).

Persistence: free drafts live in the BaseStore under
`("accounts", account_id, "free_drafts")`, keyed by draft_id (uuid). They do
NOT enter the LangGraph checkpoint and never participate in workflow
resume/retry — free mode is fully isolated from the fixed workflow.

Reuse: evaluation delegates to `EvaluatorAgent.execute` (fed a synthesized
minimal state), publish delegates to the control-plane entry
`execute_mainline_publish` (the same real-publish path
the PublisherAgent uses). Neither primitive is thread-bound; only the
checkpoint storage was.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, field_validator

if TYPE_CHECKING:
    # Annotation-only; deferring state.schema keeps langgraph.graph.message
    # (~0.3s) off the app cold-start import chain.
    from langgraph.store.base import BaseStore

    from backend.state.schema import XHSGrowthState

from backend.agents.evaluator import EvaluatorAgent
from backend.api.account_scope import (  # noqa: F401
    require_owned_account,  # tests patch this name here
    resolve_required_account_id,
)
from backend.api.deps import get_current_user
from backend.api.errors import DraftRevisionConflictError, ValidationError
from backend.api.responses import ApiResponse, success
from backend.creator_agent.mainline_publish import execute_mainline_publish

logger = logging.getLogger("xhs_growth.api.free")

router = APIRouter()

_evaluator = EvaluatorAgent()


class FreeDraft(BaseModel):
    """A free-mode content draft — title/body/hashtags/images, no workflow."""

    account_id: str = Field(default="", description="账号 ID（必填，禁止 default）")
    title: str = Field(default="", description="标题")
    body: str = Field(default="", description="正文")
    hashtags: list[str] = Field(default_factory=list, description="话题标签")
    image_paths: list[str] = Field(default_factory=list, description="图片路径")
    niche: str = Field(
        default="",
        description="垂类赛道；空/省略=根据历史笔记自动推断，非空=手动指定",
    )
    content_angle: str = Field(default="", description="内容角度（评估用）")
    target_audience: str = Field(default="", description="目标受众（评估用）")
    # Creative-memory anchors (task 08-25-free-style-anchors): when the draft
    # builds on a recalled Style DNA / Conversion Play, the agent echoes its id
    # back so post-publish engagement can calibrate that record's effectiveness.
    style_id: str = Field(default="", description="锚定的 Style DNA ID（可选，用于效果校准）")
    play_id: str = Field(default="", description="锚定的 Conversion Play ID（可选，用于效果校准）")
    material_ids: list[str] = Field(
        default_factory=list,
        description="引用的素材库条目 ID 列表（可选，用于效果校准）",
    )

    @field_validator("niche", mode="before")
    @classmethod
    def _niche_normalize(cls, v: Any) -> str:
        """Empty/None/whitespace niche → "" (auto-infer), never silent 母婴.

        Auto-infer runs in create_draft via resolve_account_niche. Cold-start
        default 母婴 is applied only after resolve when no history/manual.
        """
        if v is None:
            return ""
        if isinstance(v, str):
            return v.strip()
        return str(v).strip()


class FreeDraftRef(BaseModel):
    """Reference to a stored free draft."""

    account_id: str = Field(default="", description="账号 ID（必填）")
    draft_id: str = Field(description="草稿 ID")


class FreeDraftUpdate(BaseModel):
    """Partial update for a free draft — all fields optional (PATCH semantics)."""

    title: str | None = None
    body: str | None = None
    hashtags: list[str] | None = None
    image_paths: list[str] | None = None
    niche: str | None = None
    content_angle: str | None = None
    target_audience: str | None = None
    style_id: str | None = None
    play_id: str | None = None
    material_ids: list[str] | None = None
    expected_revision: int | None = Field(
        default=None,
        ge=0,
        description="CAS guard: reject the patch if the draft revision moved on.",
    )

    @field_validator("niche", mode="before")
    @classmethod
    def _niche_normalize(cls, v: Any) -> str:
        """PATCH niche: None/empty/whitespace → "" (re-resolve auto on update).

        Omitted field (exclude_unset) leaves existing niche unchanged.
        """
        if v is None:
            return ""
        if isinstance(v, str):
            return v.strip()
        return str(v).strip()


def _draft_ns(account_id: str) -> tuple[str, str, str]:
    """BaseStore namespace for a free draft."""
    return ("accounts", account_id, "free_drafts")


def _now_iso() -> str:
    """Current UTC time as an ISO 8601 string (for draft timestamps)."""
    return datetime.now(UTC).isoformat()


# Publish status values that count as a successful publish. Real publishes
# return "published" (services/xhs_publisher.py), mock dry-runs return
# "mock_published" (agents/publisher.py); anything else is a failure.
_PUBLISH_SUCCESS_STATUSES = frozenset({"published", "mock_published"})


def _publish_summary(draft: dict[str, Any]) -> dict[str, Any] | None:
    """Project the safe publish-attempt fields exposed by the list route.

    Draft detail keeps the full persisted error for the account owner, but a
    list response only needs enough metadata for status badges and filters.
    In particular, never copy the raw publisher error into a summary payload.
    """
    raw = draft.get("last_publish")
    if not isinstance(raw, dict):
        return None
    status = str(raw.get("status") or "").strip()
    if not status:
        return None
    error_type = raw.get("error_type")
    at = raw.get("at")
    return {
        "status": status,
        "error_type": str(error_type) if error_type else None,
        "at": str(at) if at else None,
    }


def _to_copy_content(draft: dict[str, Any]) -> dict[str, Any]:
    """Map a free draft to the copy_content shape EvaluatorAgent/publisher read."""
    return {
        "selected_title": draft.get("title", ""),
        "body_text": draft.get("body", ""),
        "hashtags": draft.get("hashtags", []),
        # Material anchors (task 08-26-free-material-anchors): feeds
        # build_calibration_payload's used_material_ids extraction.
        "used_material_ids": [str(m) for m in (draft.get("material_ids") or []) if m],
    }


def _build_eval_state(draft: dict[str, Any]) -> XHSGrowthState:
    """Synthesize a minimal XHSGrowthState for EvaluatorAgent.execute.

    EvaluatorAgent reads copy_content / content_plan / niche / account_id —
    only the content fields matter; the rest default. No thread involved.
    """
    state: XHSGrowthState = cast(
        "XHSGrowthState",
        {
            "account_id": draft.get("account_id", "default"),
            "niche": draft.get("niche", "母婴"),
            "copy_content": _to_copy_content(draft),
            "content_plan": {
                "selected_topic": draft.get("title", ""),
                "content_angle": draft.get("content_angle", ""),
                "target_audience": draft.get("target_audience", ""),
            },
        },
    )
    return state


def _build_publish_state(draft: dict[str, Any]) -> XHSGrowthState:
    """Synthesize a minimal XHSGrowthState for the publish attempt.

    The publish attempt reads copy_content / content_plan / visual_plan / account_id /
    publish_options.account_id. We thread account_id through publish_options so
    the attempt's per-account CDP resolution kicks in.
    """
    account_id = draft.get("account_id", "default")
    state: XHSGrowthState = cast(
        "XHSGrowthState",
        {
            "account_id": account_id,
            "copy_content": _to_copy_content(draft),
            "content_plan": {
                "selected_topic": draft.get("title", ""),
                "content_angle": draft.get("content_angle", ""),
                # Creative-memory anchor (task 08-25-free-style-anchors):
                # the attempt's ContentHistory record reads play_id from here.
                "play_id": str(draft.get("play_id", "") or ""),
            },
            "visual_plan": {
                "image_paths": draft.get("image_paths", []),
                # Same anchor chain — style_id lands in the ContentHistory record.
                "style_id": str(draft.get("style_id", "") or ""),
            },
            "publish_options": {"account_id": account_id},
        },
    )
    return state


async def _load_draft(request: Request, account_id: str, draft_id: str) -> dict[str, Any]:
    """Fetch a free draft from BaseStore; raise ValidationError if missing."""
    if not draft_id or not draft_id.strip():
        raise ValidationError("draft_id", "draft_id cannot be empty")
    graph = getattr(request.app.state, "graph", None)
    store = getattr(graph, "store", None)
    if store is None:
        raise ValidationError("store", "Memory store unavailable; cannot load draft")
    item = await store.aget(_draft_ns(account_id), key=draft_id)
    if item is None:
        raise ValidationError(
            "draft_id", f"Free draft {draft_id} not found for account {account_id}"
        )
    value = item.value
    if not isinstance(value, dict):
        raise ValidationError("draft_id", f"Free draft {draft_id} is corrupt")
    return value


@router.post("/draft")
async def create_draft(
    draft: FreeDraft,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """Create (or overwrite) a free-mode draft. Returns the draft_id.

    The agent calls this with conversational content it produced, then feeds
    the draft_id to /evaluate and /publish.
    """
    account_id = await resolve_required_account_id(str(user["id"]), draft.account_id)
    draft.account_id = account_id
    graph = getattr(request.app.state, "graph", None)
    store = getattr(graph, "store", None)
    if store is None:
        raise ValidationError("store", "Memory store unavailable; cannot save draft")

    draft_id = str(uuid.uuid4())
    record = draft.model_dump()
    # Niche resolve: only treat client-provided *non-empty* niche as manual.
    # Omitted / "" / null → auto-infer from imported notes (not default 母婴).
    from backend.services.niche_resolver import resolve_account_niche

    client_set_niche = "niche" in draft.model_fields_set
    raw_niche = (draft.niche or "").strip()
    manual_niche = raw_niche if client_set_niche and raw_niche else ""
    niche_res = await resolve_account_niche(
        account_id,
        manual_niche=manual_niche,
        cold_start_default="母婴",
        # Never persist cold_start default as "manual". Only bind when the
        # client deliberately set niche or we inferred from history.
        persist=False,
    )
    if niche_res.source in ("manual", "inferred") and niche_res.niche:
        try:
            from backend.db.accounts import update_account as db_update_account

            await db_update_account(
                account_id,
                niche=niche_res.niche,
                niche_source=niche_res.source,
            )
        except Exception as e:
            logger.debug("persist free-draft niche skipped: %s", e)
    record["niche"] = niche_res.niche or "母婴"
    record["niche_resolution"] = niche_res.to_dict()
    record["draft_id"] = draft_id
    now = _now_iso()
    record["created_at"] = now
    record["updated_at"] = now
    record["last_evaluation"] = None
    record["published"] = False
    record["revision"] = 0
    await store.aput(_draft_ns(account_id), key=draft_id, value=record)
    logger.info("free draft created: account=%s draft=%s", account_id, draft_id)

    # Attach free-mode creative suggestions + durable style DNA context
    # (shared recall surface with trend/brief). Never fail draft create on this.
    creative_suggestions: list[dict[str, Any]] = []
    creative_context = ""
    try:
        from backend.services.creator_stats.suggestions import get_suggestions_for_mode

        sugs = await get_suggestions_for_mode(account_id, "free", store=store)
        creative_suggestions = [s.to_dict() for s in sugs]
    except Exception as e:
        logger.debug("free draft creative suggestions skipped: %s", e)
    try:
        from backend.memory.creative import CreativeMemory

        cm = CreativeMemory(account_id, store=store)
        niche = str(record.get("niche") or "")
        styles, plays, materials = await asyncio.gather(
            cm.recall_style(query=f"free draft {niche}".strip()),
            cm.recall_plays(condition="free creation", niche=niche),
            cm.recall_materials(category="文案片段", tags=["高转化", "爆款标题", "开头"]),
        )
        creative_context = cm.build_creative_context(styles, plays, materials)
    except Exception as e:
        logger.debug("free draft creative_context skipped: %s", e)

    return success(
        data={
            "draft_id": draft_id,
            "draft": record,
            "niche_resolution": niche_res.to_dict(),
            "creative_suggestions": creative_suggestions,
            "creative_suggestions_count": len(creative_suggestions),
            "creative_context": creative_context,
        }
    )


@router.post("/evaluate")
async def evaluate_draft(
    ref: FreeDraftRef,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """Evaluate a free draft via the RQGM agent-as-a-judge panel (thread-less).

    Loads the draft from BaseStore, synthesizes a minimal state, and calls
    EvaluatorAgent.execute. The result is NOT written to a checkpoint (free
    mode has no thread); it is returned to the agent directly.
    """
    account_id = await resolve_required_account_id(str(user["id"]), ref.account_id)
    draft = await _load_draft(request, account_id, ref.draft_id)

    graph = getattr(request.app.state, "graph", None)
    store = getattr(graph, "store", None)
    eval_state = _build_eval_state(draft)
    # store may be None on compiled graphs without a store attached; EvaluatorAgent
    # tolerates None (skips memory recall), same as evaluation.py:run_evaluation.
    result = await _evaluator(eval_state, store=store)  # type: ignore[arg-type]
    evaluation = result.get("evaluation_result") or {}

    # Persist the last evaluation summary back onto the draft so list_drafts can
    # surface the score + decision. The full evaluation_result is still returned
    # to the agent; the {overall_score, decision, revision_hints} triple + the
    # degradation marker are written back. `degraded` (truthy) marks a
    # pass-through fallback (LLM timeout) — the 100/approved is fake, not a real
    # score; `summary` carries the cause so /draft + /drafts + the agent render
    # can surface it instead of presenting a misleading "100 approved".
    if store is not None:
        draft["last_evaluation"] = {
            "overall_score": evaluation.get("overall_score"),
            "decision": evaluation.get("decision"),
            "revision_hints": evaluation.get("revision_hints") or [],
            "degraded": evaluation.get("degraded", False),
            "summary": evaluation.get("summary"),
        }
        draft["updated_at"] = _now_iso()
        await store.aput(_draft_ns(account_id), key=ref.draft_id, value=draft)

    logger.info("free draft evaluated: account=%s draft=%s", account_id, ref.draft_id)
    # Feed the RQGM verdict into the evaluator training pool under the synthetic
    # thread key `free:{draft_id}` — degraded verdicts never enter (see helper).
    await _collect_free_evaluator_sample(account_id, ref.draft_id, draft, evaluation)
    return success(
        data={
            "draft_id": ref.draft_id,
            "account_id": account_id,
            "evaluation_result": evaluation,
        }
    )


@router.post("/publish")
async def publish_draft(
    ref: FreeDraftRef,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """Publish a free draft to Xiaohongshu (thread-less).

    Loads the draft, synthesizes a minimal state, and calls the control-plane entry — the
    same real-publish path PublisherAgent uses (CDP resolution, account
    validation, the ``xhs.publish`` capability through the Tool Gateway —
    ``xhs_publisher`` → ``XHSPublisher.publish_note``, not the deleted
    ``XHSClient.publish_post`` — ContentHistory recording). Publish
    results are recorded to account memory by the publish attempt itself.
    """
    account_id = await resolve_required_account_id(str(user["id"]), ref.account_id)
    draft = await _load_draft(request, account_id, ref.draft_id)

    graph = getattr(request.app.state, "graph", None)
    store = getattr(graph, "store", None)
    if store is None:
        raise ValidationError("store", "Memory store unavailable; cannot publish")
    pub_state = _build_publish_state(draft)
    # 票 5bg: free publish has no review; the authenticated operator's call is
    # the decision, and the control-plane entry records that identity explicitly.
    result = await execute_mainline_publish(pub_state, store, operator_id=str(user["id"]))
    publish_result = result.get("publish_result") or {}
    pub_status = publish_result.get("status", "unknown")

    # Persist the latest publish outcome on every attempt (success + failure)
    # so /draft <id> and the agent list render can surface a failed publish's
    # cause after the turn ends (#239 only surfaces it for the single tool call).
    draft["last_publish"] = {
        "status": pub_status,
        "error": publish_result.get("error"),
        "error_type": publish_result.get("error_type"),
        "at": _now_iso(),
    }
    # On a successful publish, mark the draft as published, persist the post_id
    # + post_url (so /analytics can fetch engagement later). Failures (failed /
    # auth_expired / unknown) do NOT flip published — they only record the
    # attempt via last_publish above. A publish attempt always refreshes
    # updated_at (it is a meaningful update to the record).
    if pub_status in _PUBLISH_SUCCESS_STATUSES:
        draft["published"] = True
        draft["post_id"] = publish_result.get("post_id", "")
        draft["post_url"] = publish_result.get("post_url", "")
    draft["updated_at"] = _now_iso()
    await store.aput(_draft_ns(account_id), key=ref.draft_id, value=draft)

    logger.info(
        "free draft published: account=%s draft=%s status=%s",
        account_id,
        ref.draft_id,
        pub_status,
    )
    return success(
        data={
            "draft_id": ref.draft_id,
            "account_id": account_id,
            "publish_result": publish_result,
        }
    )


_DRAFT_STATUS_FILTERS = {
    "all",
    "published",
    "unpublished",
    "publish_failed",
    "evaluated",
    "unevaluated",
}


def _draft_matches_status(draft: dict[str, Any], status: str) -> bool:
    """Post-filter predicate for the `status` query param.

    Runs over the capped asearch page (no extra store call). `evaluated` is
    "has a last_evaluation record", not a field-value match — so we can't
    push it into asearch's `filter=` dict; post-filter is the portable call.
    `publish_failed` matches drafts whose last publish attempt failed
    (`last_publish.status` present and not a success status).
    """
    if status == "all":
        return True
    if status == "published":
        return bool(draft.get("published"))
    if status == "unpublished":
        return not draft.get("published", False)
    if status == "publish_failed":
        lp = draft.get("last_publish") or {}
        lp_status = lp.get("status") or ""
        return bool(lp_status) and lp_status not in _PUBLISH_SUCCESS_STATUSES
    if status == "evaluated":
        return draft.get("last_evaluation") is not None
    if status == "unevaluated":
        return draft.get("last_evaluation") is None
    return True  # unreachable — status is whitelisted upstream


@router.get("/drafts/{account_id}")
async def list_drafts(
    account_id: str,
    request: Request,
    status: str = Query(
        default="all",
        description="过滤草稿: all|published|unpublished|publish_failed|evaluated|unevaluated",
    ),
    q: str = Query(default="", description="标题子串 (case-insensitive contains)"),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """List free-mode drafts for an owned account (thread-less).

    Returns a summary list (draft_id + title + hashtags + safe publish
    metadata) — no full body or raw publish error, to keep payloads small.
    Uses BaseStore.asearch with an empty query (returns
    all items in the namespace). asearch is on BaseStore; alist is NOT (only
    on some concrete stores), so asearch is the correct portable call.
    Wrapped in try/except — degrades to empty list if the store lacks a
    semantic index.

    Optional `status` (publish/eval state) and `q` (title substring) are
    post-filtered over the capped asearch page — no extra store call, no
    dependency on BaseStore's `filter=` exact-match semantics (which can't
    express "has last_evaluation" or substring match). `count` reflects the
    filtered set; `truncated` reflects the pre-filter 100-cap (whether the
    store likely holds more than 100 drafts total), independent of filter.
    """
    account_id = await resolve_required_account_id(str(user["id"]), account_id)
    if status not in _DRAFT_STATUS_FILTERS:
        raise ValidationError(
            "status",
            f"invalid status filter: {status!r} — expected one of {sorted(_DRAFT_STATUS_FILTERS)}",
        )
    q_norm = q.strip().lower()

    graph = getattr(request.app.state, "graph", None)
    store = getattr(graph, "store", None)
    if store is None:
        raise ValidationError("store", "Memory store unavailable; cannot list drafts")

    drafts: list[dict[str, Any]] = []
    # Parallel to `drafts`: the store's own updated_at as text, kept separate so
    # it never leaks into the response payload.
    store_timestamps: list[str] = []
    hit_limit = False
    try:
        items = await store.asearch(_draft_ns(account_id), query="", limit=100)
        # asearch limit is page size, not total — if it returns exactly limit
        # items, more likely exist (heuristic; no portable total-count on
        # BaseStore). Surfaced as `truncated` so the list isn't silently capped.
        hit_limit = len(items) >= 100
        for item in items:
            value = item.value
            if not isinstance(value, dict):
                continue
            last_eval = value.get("last_evaluation")
            title = value.get("title", "")
            # post-filter: status (publish/eval state) + q (title substring)
            if status != "all" and not _draft_matches_status(value, status):
                continue
            if q_norm and q_norm not in str(title).lower():
                continue
            store_updated_at = getattr(item, "updated_at", None)
            # isinstance guard: real stores return datetimes, and anything else
            # must not smuggle a mock's repr into a sort key.
            store_timestamps.append(
                store_updated_at.isoformat() if isinstance(store_updated_at, datetime) else ""
            )
            drafts.append(
                {
                    "draft_id": item.key,
                    "title": title,
                    "hashtags": value.get("hashtags", []),
                    "created_at": value.get("created_at"),
                    "updated_at": value.get("updated_at"),
                    "last_evaluation": last_eval,
                    "last_publish": _publish_summary(value),
                    "published": value.get("published", False),
                    "last_analytics": value.get("last_analytics"),
                    # Server-computed views movement (None before 2 captures) —
                    # keeps the trend logic in one place and list payloads tiny.
                    "engagement_trend": _views_trend(_valid_snapshots(value)),
                    # Creative-memory anchors (task 08-26-free-anchor-display):
                    # surfaced so TUI/GUI can show what the draft was built on.
                    "style_id": str(value.get("style_id", "") or ""),
                    "play_id": str(value.get("play_id", "") or ""),
                    "material_ids": [str(m) for m in (value.get("material_ids") or []) if m],
                }
            )
    except Exception:
        logger.warning("store.alist failed for account %s; returning empty list", account_id)
    # Newest-first, as a total order rather than a by-product of whatever
    # sequence the store yielded: the app's ISO updated_at sorts chronologically,
    # then the store's own finer updated_at and the durable draft_id settle
    # records that tie. The review queue derives its "N / M" position and
    # prev/next bounds from this order, and Postgres leaves equal updated_at rows
    # unordered, so without these legs a position could move between two GETs of
    # unchanged data. Drafts without updated_at (old records) still sort last.
    order = sorted(
        range(len(drafts)),
        key=lambda i: (
            drafts[i].get("updated_at") or "",
            store_timestamps[i],
            str(drafts[i].get("draft_id") or ""),
        ),
        reverse=True,
    )
    drafts = [drafts[i] for i in order]
    if hit_limit:
        logger.info(
            "free drafts list hit 100-cap for account %s — older drafts hidden "
            "(status filter applied: %s, q: %r)",
            account_id,
            status,
            q_norm,
        )
    return success(
        data={
            "account_id": account_id,
            "drafts": drafts,
            "count": len(drafts),
            "truncated": hit_limit,
            "status": status,
            "q": q_norm,
        }
    )


@router.get("/draft/{draft_id}")
async def get_draft(
    draft_id: str,
    request: Request,
    account_id: str = Query(default="", description="账号 ID"),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """Fetch a single free draft's full record (thread-less).

    Thin wrapper over `_load_draft` — returns the complete draft record
    (title, body, hashtags, image_paths, niche/angle/audience + any
    server-set metadata like created_at/updated_at/last_evaluation/published).
    Raises ValidationError → 400 if the draft is missing or corrupt.
    """
    account_id = await resolve_required_account_id(str(user["id"]), account_id)
    draft = await _load_draft(request, account_id, draft_id)
    return success(data={"draft_id": draft_id, "draft": draft})


@router.patch("/draft/{draft_id}")
async def update_draft(
    draft_id: str,
    update: FreeDraftUpdate,
    request: Request,
    account_id: str = Query(..., description="账号 ID"),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """Update a free-mode draft (thread-less). Overwrites specified fields,
    keeps the draft_id unchanged.
    """
    account_id = await resolve_required_account_id(str(user["id"]), account_id)
    existing = await _load_draft(request, account_id, draft_id)
    graph = getattr(request.app.state, "graph", None)
    store = getattr(graph, "store", None)
    if store is None:
        raise ValidationError("store", "Memory store unavailable; cannot update draft")

    merged = dict(existing)
    # exclude_unset=True: only fields the client explicitly provided in the
    # PATCH body. Omitted niche preserves existing; empty/null niche re-infers.
    provided = update.model_dump(exclude_unset=True)
    expected_revision = provided.pop("expected_revision", None)
    current_revision = int(existing.get("revision", 0) or 0)
    if expected_revision is not None and int(expected_revision) != current_revision:
        raise DraftRevisionConflictError(int(expected_revision), current_revision)
    for field, val in provided.items():
        merged[field] = val
    if "niche" in provided:
        from backend.services.niche_resolver import resolve_account_niche

        raw = (provided.get("niche") or "").strip()
        manual = raw  # non-empty = manual; empty = auto
        niche_res = await resolve_account_niche(
            account_id,
            manual_niche=manual,
            cold_start_default="母婴",
            persist=False,
        )
        if niche_res.source in ("manual", "inferred") and niche_res.niche:
            try:
                from backend.db.accounts import update_account as db_update_account

                await db_update_account(
                    account_id,
                    niche=niche_res.niche,
                    niche_source=niche_res.source,
                )
            except Exception as e:
                logger.debug("persist free-draft niche on patch skipped: %s", e)
        merged["niche"] = niche_res.niche or "母婴"
        merged["niche_resolution"] = niche_res.to_dict()
    merged["draft_id"] = draft_id
    merged["revision"] = current_revision + 1
    merged["updated_at"] = _now_iso()
    await store.aput(_draft_ns(account_id), key=draft_id, value=merged)
    logger.info("free draft updated: account=%s draft=%s", account_id, draft_id)
    return success(data={"draft_id": draft_id, "draft": merged})


@router.delete("/draft/{draft_id}")
async def delete_draft(
    draft_id: str,
    request: Request,
    account_id: str = Query(..., description="账号 ID"),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """Delete a free-mode draft (thread-less). Idempotent — deleting a
    non-existent draft returns success.
    """
    account_id = await resolve_required_account_id(str(user["id"]), account_id)
    graph = getattr(request.app.state, "graph", None)
    store = getattr(graph, "store", None)
    if store is None:
        raise ValidationError("store", "Memory store unavailable; cannot delete draft")

    await store.adelete(_draft_ns(account_id), key=draft_id)
    logger.info("free draft deleted: account=%s draft=%s", account_id, draft_id)
    return success(data={"draft_id": draft_id, "deleted": True})


async def _resolve_free_cdp_endpoint(account_id: str) -> str:
    """Resolve the CDP endpoint for a free-mode account (thread-less).

    Mirrors the publish attempt's per-account CDP resolution: start from the global
    _resolve_cdp_endpoint(settings), then override with the per-account
    endpoint if one is bound. Returns "" when no endpoint is available.
    """
    from backend.agents.publisher import _resolve_cdp_endpoint_async
    from backend.config.settings import Settings
    from backend.db.accounts import get_account_cdp_endpoint

    settings = Settings()
    # Blocking DNS/connect probe — must stay off the event loop.
    cdp_endpoint = await _resolve_cdp_endpoint_async(settings)
    per_account = await get_account_cdp_endpoint(account_id)
    if per_account:
        cdp_endpoint = per_account
    return cdp_endpoint


def _engagement_fraction(snapshot: dict[str, Any]) -> float:
    """Interaction rate as a 0–1 fraction computed from raw counts.

    Mirrors analyst.py's ContentHistory convention (round(total/views, 4)) and
    the evaluator-config weak-label rate. Deliberately NOT the display-scale
    `engagement_rate` returned by XHSAnalytics — that one is rendered as a
    percentage in the TUI, so it must never leak into fraction-typed fields.
    """
    views = int(snapshot.get("views", 0) or 0)
    if views <= 0:
        return 0.0
    total = (
        int(snapshot.get("likes", 0) or 0)
        + int(snapshot.get("collects", 0) or 0)
        + int(snapshot.get("comments", 0) or 0)
        + int(snapshot.get("shares", 0) or 0)
    )
    return round(total / views, 4)


# Trend series cap (task 08-26-free-snapshot-trend): the draft keeps its last
# 10 captures; older entries fall off. Bounds record size for finetune/archive
# volume while covering a meaningful observation window.
_SNAPSHOT_SERIES_CAP = 10


def _valid_snapshots(draft: dict[str, Any]) -> list[dict[str, Any]]:
    """Type-checked analytics_snapshots list (corrupt entries dropped)."""
    return [s for s in (draft.get("analytics_snapshots") or []) if isinstance(s, dict)]


def _views_trend(snapshots: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Views movement between the last two captures, None before 2 points."""
    if len(snapshots) < 2:
        return None
    latest, prev = snapshots[-1], snapshots[-2]
    latest_views = int(latest.get("views", 0) or 0)
    prev_views = int(prev.get("views", 0) or 0)
    return {
        "views": latest_views,
        "delta_views": latest_views - prev_views,
        "captured_at": latest.get("fetched_at"),
    }


async def _backfill_content_history(
    store: BaseStore, account_id: str, post_id: str, snapshot: dict[str, Any]
) -> None:
    """Attach real engagement onto the draft's ContentHistory record.

    Same aget→mutate→aput pattern as backend/agents/analyst.py — free posts
    enter the same content-history memory the fixed workflow writes. Skips
    silently when no record exists for the post_id (the record is created by
    the publish attempt at publish time; its absence means nothing to label).
    """
    from backend.memory.store import MemoryManager

    mm = MemoryManager(account_id)
    existing = await store.aget(mm.content_history_ns, key=post_id)
    if existing is None or not isinstance(existing.value, dict):
        return
    record = dict(existing.value)
    record["views"] = int(snapshot.get("views", 0) or 0)
    record["likes"] = int(snapshot.get("likes", 0) or 0)
    record["collects"] = int(snapshot.get("collects", 0) or 0)
    record["comments"] = int(snapshot.get("comments", 0) or 0)
    record["shares"] = int(snapshot.get("shares", 0) or 0)
    record["engagement_rate"] = _engagement_fraction(snapshot)
    await store.aput(mm.content_history_ns, key=post_id, value=record)


async def _store_free_performance_insight(
    store: BaseStore, account_id: str, draft_id: str, title: str, snapshot: dict[str, Any]
) -> None:
    """Deterministic performance insight (no LLM) into the insights namespace.

    Closes G3 of the free-mode feedback loop: without this, free-mode outcomes
    never reach memory recall. Threshold matches calibrator's play_success
    (engagement fraction >= 0.03). Skipped when there is no signal (no views).
    """
    views = int(snapshot.get("views", 0) or 0)
    rate = _engagement_fraction(snapshot)
    if views <= 0 or rate <= 0:
        return
    likes = int(snapshot.get("likes", 0) or 0)
    collects = int(snapshot.get("collects", 0) or 0)
    comments = int(snapshot.get("comments", 0) or 0)
    shares = int(snapshot.get("shares", 0) or 0)
    verdict = (
        "表现达到基准(≥3%)，该模式值得复用"
        if rate >= 0.03
        else "低于 3% 基准，标题/封面/受众匹配可再优化"
    )
    insight = (
        f"自由创作《{title}》互动率 {rate:.1%}"
        f"（浏览 {views}，赞 {likes}，藏 {collects}，评 {comments}，转发 {shares}）——{verdict}"
    )
    from backend.memory.store import MemoryManager

    mm = MemoryManager(account_id)
    await mm.store_insight(
        store,
        insight,
        {"source": "free_analytics", "post_id": snapshot.get("post_id", ""), "draft_id": draft_id},
        source_turn_ids=(f"free:{draft_id}",) if draft_id else (),
    )


# Body cap — same bound as the workflow's evaluator content snapshot (keeps
# sample rows bounded ~1-3KB for finetune data volume).
_FREE_SAMPLE_BODY_TRUNCATE = 2000


async def _collect_free_evaluator_sample(
    account_id: str, draft_id: str, draft: dict[str, Any], evaluation: dict[str, Any]
) -> None:
    """Feed the free-mode RQGM verdict into the evaluator training sample pool.

    Mirrors backend/agents/nodes/evaluator.py::_collect_sample using a synthetic
    thread key: evaluator_samples.thread_id is plain TEXT, so `free:{draft_id}`
    reuses insert_sample / backfill_engagement / maybe_evolve unchanged (no
    schema migration). Degraded / scoreless results are NEVER recorded — a fake
    100/approved fallback would contaminate pass-rate aggregates and weight
    training. Best-effort: every failure is swallowed so the evaluate response
    is unaffected.
    """
    status = str(evaluation.get("status") or "ready").lower()
    score = evaluation.get("overall_score")
    if (
        status in {"degraded", "failed", "running", "unavailable"}
        or evaluation.get("degraded")
        or score is None
    ):
        return
    try:
        from backend.db.evaluator_config import EvaluatorSample, insert_sample
        from backend.db.pool import is_pool_ready

        if not is_pool_ready():
            return
        await insert_sample(
            EvaluatorSample(
                account_id=account_id,
                thread_id=f"free:{draft_id}",
                dimensions=evaluation.get("dimensions") or [],
                overall_score=float(score),
                decision=str(evaluation.get("decision") or ""),
                label_source="evaluator",
                content_snapshot={
                    "title": str(draft.get("title", "") or ""),
                    "body": str(draft.get("body", "") or "")[:_FREE_SAMPLE_BODY_TRUNCATE],
                    "hashtags": list(draft.get("hashtags") or []),
                    "niche": str(draft.get("niche", "") or ""),
                    "content_angle": str(draft.get("content_angle", "") or ""),
                    "target_audience": str(draft.get("target_audience") or ""),
                },
            )
        )
    except Exception as e:
        logger.debug("free evaluator sample collection failed (non-blocking): %s", e)


async def _safe_free_evolve(account_id: str) -> None:
    """Fire-and-forget evaluator evolution check (mirror of analyst._safe_evolve).

    maybe_evolve is re-entry-guarded per account and non-blocking internally;
    this wrapper additionally guarantees no stray traceback escapes the task.
    """
    try:
        from backend.db.evaluator_config import maybe_evolve

        await maybe_evolve(account_id)
    except Exception as e:
        logger.debug("free evaluator evolve failed (non-blocking): %s", e)


def _schedule_free_evolve(account_id: str) -> None:
    """Schedule the evolution check as a background task (test seam)."""
    asyncio.create_task(
        _safe_free_evolve(account_id),
        name=f"free_evolve_{account_id}",
    )


@router.get("/analytics/{draft_id}")
async def get_analytics(
    draft_id: str,
    request: Request,
    account_id: str = Query(default="default", description="账号 ID"),
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """Fetch post-publish engagement analytics for a free draft (thread-less).

    Loads the draft, reads its persisted post_id, and calls
    XHSClient.get_post_analytics(post_id) — the same thread-agnostic method
    the fixed workflow's analyst uses. Returns views/likes/collects/comments/
    shares/engagement_rate. Raises ValidationError → 400 if the draft hasn't
    been published (no post_id) or no CDP endpoint is available.

    On success the metrics are also persisted back onto the draft as
    `last_analytics` (server-set metadata, same pattern as last_publish), the
    draft's ContentHistory record is backfilled with the raw counts, and a
    deterministic performance insight is written to the insights namespace —
    closing the free-mode publish→feedback loop (memory calibration is NOT
    done here: free drafts carry no style_id/play_id, see task
    08-24-free-post-feedback-loop).
    """
    account_id = await resolve_required_account_id(str(user["id"]), account_id)
    draft = await _load_draft(request, account_id, draft_id)
    post_id = draft.get("post_id", "")
    if not post_id:
        raise ValidationError(
            "post_id",
            "draft not published / no post_id — publish the draft first",
        )
    # Mock-published (dry-run) drafts carry a "mock_*" post_id — no real XHS
    # note exists, so analytics can't be fetched. Fail fast with a clear error
    # rather than returning a zero-engagement snapshot.
    if post_id.startswith("mock_"):
        raise ValidationError(
            "post_id",
            "draft was mock-published (dry-run) — no real post_id, "
            "analytics unavailable. Re-publish without dry-run for real data.",
        )

    cdp_endpoint = await _resolve_free_cdp_endpoint(account_id)
    if not cdp_endpoint:
        raise ValidationError(
            "cdp_endpoint",
            "no CDP endpoint available for this account — "
            "start the account browser and scan-login first",
        )

    from backend.services.xhs_client import client_for_account

    # Read as *this account* — the same credential owner every read capability
    # uses. A cookie-less XHSClient here answered with a zero-analytics snapshot
    # ("this post has 0 views") whenever the fetch failed; see
    # XHSClient.get_post_analytics, which now refuses to answer at all without
    # a credential instead of transcribing zeros.
    client = await client_for_account(account_id)
    try:
        analytics_obj = await client.get_post_analytics(post_id)
        # XHSAnalytics is a dataclass — convert to a plain dict for the API
        # response (JSON-serializable, no dataclass schema on the wire).
        from dataclasses import asdict

        analytics = asdict(analytics_obj)
    except Exception as e:
        logger.warning(
            "free analytics fetch failed: account=%s draft=%s err=%s", account_id, draft_id, e
        )
        raise ValidationError("analytics", f"failed to fetch analytics: {e}") from e
    finally:
        await client.close()

    logger.info(
        "free analytics fetched: account=%s draft=%s post=%s", account_id, draft_id, post_id
    )

    # ── Post-publish feedback loop (task 08-24-free-post-feedback-loop) ──
    # The live fetch is worthless once the CDP browser closes — persist the
    # snapshot so /drafts, /draft <id> and the GUI History tab can show the
    # engagement offline. _load_draft above already raises when the graph has
    # no store; the explicit check keeps that invariant enforced (and visible
    # to mypy) instead of assumed for the persist/backfill/insight writes.
    graph = getattr(request.app.state, "graph", None)
    store = getattr(graph, "store", None)
    if store is None:
        raise ValidationError("store", "Memory store unavailable; cannot persist analytics")
    fetched_at = _now_iso()
    snapshot: dict[str, Any] = {
        "post_id": post_id,
        "views": int(analytics.get("views", 0) or 0),
        "likes": int(analytics.get("likes", 0) or 0),
        "collects": int(analytics.get("collects", 0) or 0),
        "comments": int(analytics.get("comments", 0) or 0),
        "shares": int(analytics.get("shares", 0) or 0),
        # Display scale as returned by XHSAnalytics (TUI renders it as %);
        # fraction-typed consumers recompute from counts via
        # _engagement_fraction instead of reusing this value.
        "engagement_rate": float(analytics.get("engagement_rate", 0.0) or 0.0),
        "fetched_at": fetched_at,
    }
    draft["last_analytics"] = snapshot
    # Trend series: keep the last N captures so /draft <id> and the History
    # tab can show movement over time; oldest entries fall off the cap.
    snapshots = _valid_snapshots(draft)
    snapshots.append(snapshot)
    draft["analytics_snapshots"] = snapshots[-_SNAPSHOT_SERIES_CAP:]
    # OranSim-style account calibration: the ten cumulative captures are the
    # event series the Hawkes fit needs.  The fit is pure and best-effort — a
    # malformed historical snapshot must never fail the analytics response.
    try:
        from backend.tools.analysis.collect_first import fit_hawkes

        snapshot["hawkes"] = fit_hawkes(draft["analytics_snapshots"]).as_dict()
    except Exception:
        logger.debug("free analytics hawkes fit skipped", exc_info=True)
    # The embedded series is capped for display; the full sequence lives in its
    # own append-only namespace so analytics never mutates a draft CAS revision.
    try:
        from backend.db.draft_analytics import append_draft_analytics_snapshot
        from backend.services.temporal_contracts import build_analytics_snapshot

        seq_no = int(draft.get("analytics_seq", 0) or 0) + 1
        draft["analytics_seq"] = seq_no
        previous_reads = int(snapshots[-2].get("views", 0) or 0) if len(snapshots) > 1 else 0
        physical = build_analytics_snapshot(
            draft_id,
            seq_no,
            reads=snapshot["views"],
            likes=snapshot["likes"],
            collects=snapshot["collects"],
            comments=snapshot["comments"],
            previous_reads=previous_reads,
            captured_at=datetime.now(UTC),
        )
        await append_draft_analytics_snapshot(store, account_id, physical)
    except Exception:
        logger.debug("free analytics physical snapshot skipped", exc_info=True)
    draft["updated_at"] = fetched_at
    draft["revision"] = int(draft.get("revision", 0) or 0) + 1
    try:
        await store.aput(_draft_ns(account_id), key=draft_id, value=draft)
    except Exception:
        logger.warning(
            "free analytics snapshot persist failed: account=%s draft=%s",
            account_id,
            draft_id,
            exc_info=True,
        )
    title = str(draft.get("title", "") or "")
    try:
        await _backfill_content_history(store, account_id, post_id, snapshot)
    except Exception:
        logger.warning(
            "free analytics content-history backfill failed: account=%s post=%s",
            account_id,
            post_id,
            exc_info=True,
        )
    try:
        await _store_free_performance_insight(store, account_id, draft_id, title, snapshot)
    except Exception:
        logger.warning(
            "free analytics insight write failed: account=%s draft=%s",
            account_id,
            draft_id,
            exc_info=True,
        )
    # Weak-label backfill onto this draft's latest evaluator sample (thread key
    # `free:{draft_id}`, written by evaluate_draft) — raw counts only; the rate
    # is computed inside backfill_engagement. Non-blocking on DB absence.
    try:
        from backend.db.evaluator_config import backfill_engagement
        from backend.db.pool import is_pool_ready

        if is_pool_ready():
            engagement = {
                key: snapshot[key] for key in ("views", "likes", "collects", "comments", "shares")
            }
            await backfill_engagement(f"free:{draft_id}", engagement)
            # New weak label arrived → fire-and-forget an evolution check so
            # free-mode samples alone can cross the fit threshold without
            # waiting for a workflow analyst run (mirrors analyst.py:211).
            _schedule_free_evolve(account_id)
    except Exception:
        logger.warning(
            "free analytics engagement backfill failed: account=%s draft=%s",
            account_id,
            draft_id,
            exc_info=True,
        )
    # Creative-memory calibration (task 08-25-free-style-anchors): when the
    # draft anchors a recalled Style DNA / Conversion Play, feed the real
    # engagement back so that record's effectiveness stats learn. Reuses the
    # workflow analyst's exact payload builder + fire-and-forget scheduler —
    # play_success (≥3% fraction) is decided inside build_calibration_payload.
    style_id = str(draft.get("style_id", "") or "")
    play_id = str(draft.get("play_id", "") or "")
    views = int(snapshot["views"])
    if (style_id or play_id) and store is not None and views > 0:
        try:
            from backend.memory.calibrator import build_calibration_payload, schedule_calibration

            cal_state = dict(_build_publish_state(draft))
            cal_state["publish_result"] = {"post_id": post_id}
            save_rate = round(int(snapshot["collects"]) / views, 4)
            payload = build_calibration_payload(
                cal_state,
                _engagement_fraction(snapshot),
                save_rate,
            )
            await schedule_calibration(store, payload)
        except Exception:
            logger.warning(
                "free analytics calibration schedule failed: account=%s draft=%s",
                account_id,
                draft_id,
                exc_info=True,
            )

    return success(
        data={
            "draft_id": draft_id,
            "post_id": post_id,
            "analytics": analytics,
        }
    )


@router.get("/suggestions/{account_id}")
async def free_mode_suggestions(
    account_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """Free-mode creative suggestions from imported creator-center stats.

    Shares the same recall/advice surface as trend/brief modes.
    """
    from backend.services.creator_stats.suggestions import get_suggestions_for_mode

    account_id = await resolve_required_account_id(str(user["id"]), account_id)
    graph = getattr(request.app.state, "graph", None)
    store = getattr(graph, "store", None) if graph is not None else None
    suggestions = await get_suggestions_for_mode(account_id, "free", store=store)
    return success(
        data={
            "account_id": account_id,
            "mode": "free",
            "suggestions": [s.to_dict() for s in suggestions],
            "count": len(suggestions),
            "cold_start": bool(suggestions)
            and all(s.category == "cold_start" for s in suggestions),
        }
    )
