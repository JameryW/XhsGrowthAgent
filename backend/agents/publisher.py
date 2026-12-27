"""Publisher agent — handles posting workflow and A/B testing."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import socket
import tempfile
import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    # BaseStore / XHSGrowthState / Settings only appears in annotations;
    # importing langgraph.store.base + state.schema + pydantic_settings at
    # module load pulls langchain_core.runnables + langgraph.graph.message +
    # pydantic.v1 on every app import (publisher is eagerly loaded by the
    # free route singleton). Deferred to TYPE_CHECKING; runtime Settings()
    # calls use a function-local import.
    from langgraph.store.base import BaseStore

    from backend.config.settings import Settings
    from backend.creator_agent.policy import PolicyVerdict
    from backend.state.schema import XHSGrowthState

from backend.agents.base import BaseAgent
from backend.config.models import TaskType
from backend.services.text_cover import COVER_TEXT_BOX, generate_text_cover_image
from backend.state.effects import EffectBlockedError, EffectLedger, EffectStatus
from backend.state.enums import WorkflowPhase
from backend.state.events import (
    ACTION_PUBLISH_BLOCKED,
    BLOCKED_ACCOUNT_INACTIVE,
    BLOCKED_DUPLICATE_PUBLISH,
    BLOCKED_MISSING_CDP_ENDPOINT,
    BLOCKED_MISSING_CREDENTIAL,
    BLOCKED_PUBLISH_POLICY,
    action_perf_entry,
    emit_events,
    resolve_thread_id,
)

logger = logging.getLogger("xhs_growth.agents.publisher")


def _as_str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


# ── P0-W4: deterministic publish idempotency key ─────────────────────────────

# Idempotency records live in the graph store under this namespace; key =
# publish_id. Recorded BEFORE the real (non-dry-run) submit action with
# status "unknown" (result genuinely unknown until confirmed), then upgraded
# to "published" or downgraded to "failed". A record in ("published",
# "unknown") blocks any further real publish of the same key (same account +
# content + images inside the time window) unless the caller passes an
# explicit force (publish-retry force=true → publish_options.force_publish).
PUBLISH_IDEMPOTENCY_NS: tuple[str, ...] = ("publish", "idempotency")
# Time window folded into the key: after it rolls over, the same content may
# legitimately be re-published as a NEW attempt.
_PUBLISH_ID_WINDOW_SECONDS = 6 * 3600

_PUBLISH_BLOCKED_ERROR_TYPE = "duplicate_publish_blocked"
# P2 (票 5bd): the shared publish policy (creator_agent.policy) refused. Unlike
# the blocked preconditions above this one has many causes (stamped eligibility,
# account-level judgers, risk cooldown), so the verdict's own policy_id/reason
# travel on the typed result; this string only says *which* gate refused.
_PUBLISH_POLICY_DENIED = "publish_policy_denied"
# P0-W4 (F2): the submit action was initiated and the platform gave us no
# verdict (post-click timeout, dead page, "发布状态未知"). Reporting that as
# "failed" would release the idempotency guard and invite a duplicate note, so
# it flows through the pipeline as status="unknown" + this typed error.
_PUBLISH_RESULT_UNKNOWN = "publish_result_unknown"

# Structured recovery dict (spec: never a bare string) for an unknown outcome.
_UNKNOWN_OUTCOME_RECOVERY: dict[str, Any] = {
    "message": "发布提交后结果不明，发帖可能已成功",
    "action": "wait",
    "action_label": "去人工核对",
    "hint": "请先在小红书近期笔记中确认是否已发布；确认可安全重发时，"
    "在 /publish-retry 请求体中显式传 force=true。",
}


def _submit_outcome_is_unknown(result: dict[str, Any], status: str) -> bool:
    """True when the browser layer finished WITHOUT a verdict on our submit.

    Honest contract from XHSPublisher (P0-W4 F2): ``result_known=False`` or the
    typed ``publish_result_unknown`` error, and the legacy no-verdict
    ``"unknown"``/``"pending"`` statuses, all mean "the note may exist".
    Anything else (a platform rejection message, an auth failure before the
    click) is a definite outcome the guard may be released for.
    """
    if result.get("result_known") is False:
        return True
    if str(result.get("error_type") or "") == _PUBLISH_RESULT_UNKNOWN:
        return True
    return status in ("unknown", "pending")


def publish_is_dry_run(state: Mapping[str, Any]) -> bool:
    """Is this run a rehearsal — nothing that reaches the platform?

    ONE rule, two readers: ``PublisherAgent.execute`` picks the mock path with
    it, and the publish gate (P2a-S4b) decides whether a fresh human yes is
    needed with it.  Two sources, either one True wins — the workflow-level
    flag from ``/start`` and the decision-level one from ``/api/review/submit``.

    The workflow-level flag is deliberately the stronger of the two: a thread
    started as a dry run must stay one even when the approving decision asks
    for a real publish.  Reading only ``publish_options`` — which is what a
    reader who only ever saw the review path would write — would let that
    decision silently flip it.
    """
    publish_options = state.get("publish_options") or {}
    return bool(state.get("dry_run")) or bool(publish_options.get("dry_run", False))


def _publish_account_id(state: Mapping[str, Any]) -> str:
    publish_options = state.get("publish_options") or {}
    return (
        str(publish_options.get("account_id") or state.get("account_id") or "default").strip()
        or "default"
    )


def _publish_gateway_account_id(state: Mapping[str, Any]) -> str:
    """The account id to hand the platform layer — **empty when unspecified**.

    Deliberately *not* ``_publish_account_id``: that one falls back to
    ``"default"`` because ``compute_publish_id`` needs a stable string to
    hash, and changing it would silently re-key every existing idempotency
    record.  Handing ``"default"`` to the platform layer here would be a
    different mistake: it moves every unattributed publish out of the
    CDP-endpoint cool-down bucket and into ``account:default``, i.e. it
    changes the semantics of a guard that already works today.
    """
    publish_options = state.get("publish_options") or {}
    return str(publish_options.get("account_id") or state.get("account_id") or "").strip()


def _result_from_gateway(result: Any) -> dict[str, Any]:
    """One Gateway result, read back into this function's publish_result shape.

    The Gateway speaks ``ok`` / ``error_kind``; the publish_result contract
    speaks ``status`` / ``error``.  Translating here — rather than letting
    the Gateway's vocabulary leak — is what keeps everything downstream
    (unknown detection, error classification, the idempotency record,
    ContentHistory) byte-for-byte unchanged by this migration.
    """
    from backend.tools.runtime.models import ErrorKind

    if getattr(result, "ok", False):
        value = getattr(result, "value", None)
        return dict(value) if isinstance(value, Mapping) else {"status": "published"}

    error_kind = getattr(result, "error_kind", None)
    domain = getattr(result, "domain", None)
    if error_kind is ErrorKind.DOMAIN and isinstance(domain, Mapping):
        # The platform answered.  Its own ``status`` is the thing the
        # idempotency guard is armed or released on, so it survives
        # untouched -- including "unknown"/"pending", which mean a submit
        # went out and the answer was lost.
        payload = {str(key): value for key, value in domain.items()}
        payload.setdefault("status", "failed")
        return payload

    # No answer at all.  A timeout here cancels a browser flow that may
    # already have been mid-submit, so it is "unknown" rather than
    # "failed": the guard stays armed instead of inviting a duplicate post.
    error = str(getattr(result, "error", "") or "")
    return {
        "post_id": "",
        "post_url": "",
        "published_at": "",
        "status": "unknown" if error_kind is ErrorKind.TIMEOUT else "failed",
        "error": error or "publish failed",
    }


async def _execute_publish_via_executor(
    intent: Any,
    request: Any,
    *,
    force: bool,
    gateway: Any,
    granted_scopes: tuple[str, ...],
) -> Any:
    """Dispatch one mainline publish through the control-plane executor (票 5bs).

    The mainline has already resolved identity, content, policy, the PREPARED
    record and its own ``EffectLedger`` claim before this call.  What the
    executor adds is the shared execution path: receipt-backed provenance, the
    full publish judgers, and the one ``PublishRequest`` → payload builder.

    ``artifact_store=None`` is deliberate: the mainline ledger already guards
    this publish, and a second ledger with a different namespace/key would be two
    claims for one effect that could disagree after a crash.
    """
    from backend.creator_agent import CreatorAdvisor
    from backend.creator_agent.execution import gateway_publish_dispatcher
    from backend.db.creator_agent import DurableCreatorAgentRepository

    advisor = CreatorAdvisor(
        DurableCreatorAgentRepository(),
        artifact_store=None,
        publish=gateway_publish_dispatcher(gateway=gateway, granted_scopes=granted_scopes),
    )
    return await advisor.execute_action(
        intent.account_id, intent.action_id, force=force, request=request
    )


def _result_from_receipt(receipt: Any) -> dict[str, Any]:
    """Read an executor receipt back into this module's publish_result shape.

    Same contract as :func:`_result_from_gateway`: the downstream steps (unknown
    detection, error classification, idempotency record, ContentHistory) must not
    learn a second vocabulary, so the receipt's platform fields are mapped back
    to the keys they already understand.
    """
    raw: Mapping[str, Any] = (
        receipt.result if isinstance(getattr(receipt, "result", None), Mapping) else {}
    )
    result: dict[str, Any] = {
        "post_id": str(raw.get("note_id") or ""),
        "post_url": str(raw.get("note_url") or ""),
        "published_at": str(raw.get("published_at") or ""),
        "status": str(raw.get("status") or "unknown"),
    }
    if raw.get("error"):
        result["error"] = str(raw["error"])
    if raw.get("error_type"):
        result["error_type"] = str(raw["error_type"])
    if isinstance(raw.get("recovery"), Mapping):
        result["recovery"] = dict(raw["recovery"])
    if isinstance(raw.get("result_known"), bool):
        result["result_known"] = raw["result_known"]
    return result


def compute_publish_id(state: Mapping[str, Any]) -> str:
    """Deterministic idempotency key: hash(account + content + images + window).

    Same workflow content published to the same account inside the same time
    window yields the same publish_id, so accidental double-fires (node
    re-execution, naive publish-retry) can be detected before the real submit.
    """
    import hashlib
    import time

    copy = state.get("copy_content") or {}
    visual = state.get("visual_plan") or {}
    images = _as_str_list(visual.get("image_paths")) or _as_str_list(visual.get("generated_images"))
    payload = {
        "account_id": _publish_account_id(state),
        "title": str(copy.get("selected_title") or ""),
        "body": str(copy.get("body_text") or ""),
        "hashtags": _as_str_list(copy.get("hashtags")),
        "cta": str(copy.get("cta") or ""),
        "images": sorted(images),
        "window": int(time.time() // _PUBLISH_ID_WINDOW_SECONDS),
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]


def publish_effect_attribution(state: Mapping[str, Any]) -> dict[str, str]:
    """Subject/channel attribution carried into the publish EffectLedger record.

    Only includes fields when present so legacy threads (no ``person_id`` /
    ``channel_ids``) write byte-identical ledger records as before.
    """
    attrs: dict[str, str] = {}
    person_id = str(state.get("person_id") or "").strip()
    if person_id:
        attrs["person_id"] = person_id
    raw_channels = state.get("channel_ids")
    if isinstance(raw_channels, (list, tuple)):
        channel_id = next(
            (str(item).strip() for item in raw_channels if str(item).strip()),
            "",
        )
        if channel_id:
            attrs["channel_id"] = channel_id
    return attrs


def _is_timeout_error(exc: BaseException) -> bool:
    """Browser/HTTP timeout detection across playwright/httpx/asyncio shapes.

    asyncio's TimeoutError is the builtin; playwright's and some httpx
    timeouts are distinct classes — match by name as a fallback.
    """
    if isinstance(exc, TimeoutError):
        return True
    return "timeout" in type(exc).__name__.lower()


async def _read_publish_record(store: BaseStore | None, publish_id: str) -> dict[str, Any] | None:
    """Best-effort read of a prior effect record, normalised to ledger words.

    Reads through the shared Effect Ledger (P0-B) so the publish guard uses the
    same six-state vocabulary as every other external-effect tool. Legacy rows
    keep their old words on disk (``published``) and are normalised on read.
    """
    if store is None or not publish_id:
        return None
    try:
        record = await EffectLedger(store, PUBLISH_IDEMPOTENCY_NS).get(publish_id)
    except Exception as e:  # storage outage must not crash publish
        logger.warning("publish idempotency read failed (proceeding): %s", e)
        return None
    return record.to_store_dict() if record is not None else None


async def _write_publish_record(
    store: BaseStore | None, publish_id: str, record: dict[str, Any]
) -> None:
    """Best-effort write of the effect record (checkpoint/event mirror).

    Applies the ledger's transition rules; a refused transition (e.g. writing
    ``prepared`` over a ``confirmed`` row during a forced retry) is logged and
    swallowed — telemetry-grade writes must never break a publish.
    """
    if store is None or not publish_id:
        return
    status = str(record.get("status") or "").strip().lower()
    target = {
        "prepared": EffectStatus.PREPARED,
        "in_flight": EffectStatus.IN_FLIGHT,
        "unknown": EffectStatus.UNKNOWN,
        "published": EffectStatus.CONFIRMED,
        "confirmed": EffectStatus.CONFIRMED,
        "failed": EffectStatus.FAILED,
        "reconciling": EffectStatus.RECONCILING,
    }.get(status)
    if target is None:
        logger.warning("publish idempotency record skipped: unknown status %r", status)
        return
    extra = {
        k: v
        for k, v in record.items()
        if k not in {"status", "effect_id", "attempt", "version", "updated_at"}
    }
    try:
        await EffectLedger(store, PUBLISH_IDEMPOTENCY_NS).mark(
            publish_id, target, error=str(record.get("error") or ""), extra=extra
        )
    except Exception as e:  # best-effort by contract; includes ValueError/Stale
        logger.warning("publish idempotency record write failed (non-blocking): %s", e)


async def _confirm_ledger_after_reconcile(
    store: BaseStore | None,
    publish_id: str,
    evidence: Mapping[str, Any],
) -> None:
    """Best-effort: reconcile confirmed → EffectLedger CONFIRMED.

    Advances ``UNKNOWN → RECONCILING → CONFIRMED`` (or ``RECONCILING →
    CONFIRMED`` / create-via-RECONCILING when no row). Evidence is merged into
    ``extra`` as ``reconcile_evidence``. Already-``CONFIRMED`` rows only merge
    evidence. Failures warn and never block the reconcile return value — same
    contract as ``_write_publish_record``. Callers must not invoke this on the
    uncertain path (uncertain leaves the ledger untouched).
    """
    if store is None or not publish_id:
        return
    extra: dict[str, Any] = {"reconcile_evidence": dict(evidence)}
    post_id = str(evidence.get("post_id") or "")
    if post_id:
        extra["post_id"] = post_id
    try:
        ledger = EffectLedger(store, PUBLISH_IDEMPOTENCY_NS)
        prior = await ledger.get(publish_id)
        if prior is not None and prior.status is EffectStatus.CONFIRMED:
            await ledger.mark(publish_id, EffectStatus.CONFIRMED, extra=extra)
            return
        if prior is None or prior.status is EffectStatus.UNKNOWN:
            await ledger.mark(publish_id, EffectStatus.RECONCILING, extra=extra)
        elif prior.status is not EffectStatus.RECONCILING:
            logger.warning(
                "reconcile ledger confirm skipped: status=%s publish_id=%s",
                prior.status.value,
                publish_id,
            )
            return
        await ledger.mark(publish_id, EffectStatus.CONFIRMED, extra=extra)
    except Exception as e:  # best-effort by contract; includes ValueError/Stale
        logger.warning("reconcile ledger confirm failed (non-blocking): %s", e)


def _platform_note_list_title(item: Mapping[str, Any]) -> str:
    """Exact-match title from creator-center note list aliases (票 5ak).

    Alias order matches ``normalize_note`` title keys; empty values fall through
    so ``display_title`` / ``note_title`` / ``name`` still win when ``title`` is blank.
    """
    for key in ("title", "display_title", "note_title", "name"):
        val = item.get(key)
        if val is None or isinstance(val, (bool, dict, list)):
            continue
        text = str(val).strip()
        if text:
            return text
    return ""


def _platform_note_list_id(item: Mapping[str, Any]) -> str:
    """Note id from creator-center list item aliases (reuse normalize helper)."""
    from backend.services.creator_stats.normalize import _note_id_str

    for key in ("note_id", "id", "noteId", "note_id_str"):
        note_id = _note_id_str(item.get(key))
        if note_id:
            return note_id
    return ""


# 票 5al: default platform reconcile fetcher pagination (not env-configurable).
_PLATFORM_NOTE_LIST_MAX_PAGES = 3
_PLATFORM_NOTE_LIST_PAGE_SIZE = 50


async def _default_fetch_platform_notes(account_id: str) -> list[dict[str, Any]]:
    """Cookie httpx path: creator-center note list pages 1..N (票 5al).

    Fetches up to ``_PLATFORM_NOTE_LIST_MAX_PAGES`` pages of
    ``_PLATFORM_NOTE_LIST_PAGE_SIZE`` notes. Stops early when a page yields
    no items or fewer than ``page_size`` items. No usable cookie → empty list
    (caller stays uncertain). Any page fetch error propagates to the
    reconcile outer catch (warn + uncertain, never fake confirm). CDP /
    note-detail deep lookup remain out of scope.
    """
    from backend.services.creator_stats.client import CreatorStatsClient
    from backend.services.creator_stats.normalize import extract_note_items
    from backend.services.xhs_credentials import load_credential

    account = (account_id or "").strip()
    credential = await load_credential(account)
    cookie = str(credential.cookie or "").strip()
    if not cookie:
        logger.warning(
            "platform note-list reconcile skipped: no cookie account_id=%s",
            account or "<blank>",
        )
        return []

    client = CreatorStatsClient(cookie=cookie, account_id=account)
    all_notes: list[dict[str, Any]] = []
    try:
        for page in range(1, _PLATFORM_NOTE_LIST_MAX_PAGES + 1):
            raw = await client.fetch_note_list(
                page_num=page,
                page_size=_PLATFORM_NOTE_LIST_PAGE_SIZE,
            )
            items = extract_note_items(raw)
            if not items:
                break
            all_notes.extend(item for item in items if isinstance(item, dict))
            if len(items) < _PLATFORM_NOTE_LIST_PAGE_SIZE:
                break
    finally:
        await client.aclose()

    return all_notes


async def reconcile_platform_note_list(
    account_id: str,
    title: str,
    *,
    platform_note_fetcher: Callable[[str], Awaitable[list[dict[str, Any]]]] | None = None,
) -> dict[str, Any] | None:
    """Match ``title`` against creator-center note list pages (exact strip).

    Default fetcher covers up to ``_PLATFORM_NOTE_LIST_MAX_PAGES`` (票 5al).
    Returns evidence dict on hit, else ``None``. Never raises — fetch /
    credential failures warn and return ``None`` (uncertain). Empty title
    skips the fetch.
    """
    wanted = str(title or "").strip()
    if not wanted:
        return None
    fetcher = platform_note_fetcher or _default_fetch_platform_notes
    try:
        notes = await fetcher((account_id or "").strip())
    except Exception as e:
        logger.warning("platform note-list reconciliation failed: %s", e)
        return None
    if not notes:
        return None
    for item in notes:
        if not isinstance(item, Mapping):
            continue
        if _platform_note_list_title(item) != wanted:
            continue
        # PRD evidence requires a note id — title-only rows stay uncertain.
        note_id = _platform_note_list_id(item)
        if not note_id:
            continue
        return {
            "source": "platform_note_list",
            "post_id": note_id,
        }
    return None


def _blocked_duplicate_result(publish_id: str, prior: dict[str, Any]) -> dict[str, Any]:
    prior_status = str(prior.get("status") or "unknown")
    if prior_status in ("published", "confirmed"):
        message = "相同内容在近期已成功发布（幂等键命中），已阻止重复发帖。"
    elif prior_status in ("unknown", "reconciling"):
        message = (
            "相同内容近期发起过真实发布且结果不明（幂等键命中），"
            "已阻止自动重复发帖；请先人工核对小红书近期笔记。"
        )
    else:
        message = (
            "相同内容已有一条正在进行的发布（幂等键命中），已阻止并发重复发帖；请等待该次发布结束。"
        )
    return {
        "post_id": "",
        "post_url": "",
        "status": "failed",
        "error": message,
        "error_type": _PUBLISH_BLOCKED_ERROR_TYPE,
        "publish_id": publish_id,
        # Structured recovery dict (spec: never a bare string).
        "recovery": {
            "message": message,
            "action": "wait",
            "action_label": "稍后处理",
            "hint": (
                "如确认该笔记未发布成功，可使用发布重试并显式 force=true；"
                "如已发布成功，请勿重复发布。"
            ),
        },
    }


def _missing_publish_credential(
    state: XHSGrowthState | dict[str, Any], account_id: str
) -> dict[str, Any]:
    """Refuse a publish the account holds no write grant for — before any effect.

    Shape matches ``missing_cdp_endpoint``: a typed ``error_type`` plus a
    structured ``recovery`` dict, because the dashboard renders
    ``publishError.recovery.{hint,action,action_label}`` and a bare string would
    reach the operator as an unexplained failure.

    Why this is a *refusal* rather than a warning: since P2a-S5b the write grant
    is derived from the mechanisms a publish can actually use (a usable cookie,
    or a browser profile bound to the account), so having neither means the
    publish would either fail deep inside the browser layer or — worse — run on
    whichever session the account-agnostic global endpoint happens to hold.
    """
    logger.error(
        "账号 %s 未持有 xhs:write，拒绝发布（未提交任何内容）", account_id or "<未指定账号>"
    )
    return {
        "publish_result": _with_publish_link_metadata(
            {
                "post_id": "",
                "post_url": "",
                "status": "failed",
                "error": ("该账号没有发布凭据：既没有可用的登录 cookie，也没有绑定浏览器 profile"),
                "error_type": "missing_publish_credential",
                "recovery": {
                    "message": "该账号未持有发布权限（无可用 cookie，也未绑定浏览器 profile）",
                    "action": "reconfigure",
                    "action_label": "去设置",
                    "hint": (
                        "请在设置页为该账号绑定浏览器 profile 并完成扫码登录；"
                        "单账号部署可改为声明 XHS_CDP_ENDPOINT。"
                    ),
                },
            },
            state,
        ),
        "phase": WorkflowPhase.PUBLISHING,
    }


async def reconcile_unknown_publish(
    state: dict[str, Any],
    store: BaseStore,
    *,
    platform_note_fetcher: Callable[[str], Awaitable[list[dict[str, Any]]]] | None = None,
) -> dict[str, Any]:
    """Reconcile a publish whose result is unknown BEFORE any re-publish.

    Identity mechanisms, in order:
    1. the P0-W4 idempotency record (upgraded to "published" with the real
       post_id by the completing run),
    2. ContentHistory rows keyed by post_id carrying
       ``{title, status:"published"}`` — recent note matching this workflow's
       title, and
    3. 票 5ak / 5al: creator-center note list pages 1..3 (cookie httpx;
       ``_PLATFORM_NOTE_LIST_MAX_PAGES``), exact title strip match — only after
       both local paths miss and title is non-empty. Inject
       ``platform_note_fetcher`` in tests; default loads cookie via
       ``load_credential`` and skips when none is present.

    Returns {"status": "published", "evidence": {...}} when a match confirms
    the post exists, else {"status": "uncertain"} — the caller must then demand
    an explicit human force decision instead of silently re-posting.

    On confirmation (local or platform list), best-effort advances EffectLedger
    ``UNKNOWN → RECONCILING → CONFIRMED`` (evidence in ``extra``). Uncertain
    leaves the ledger untouched. Ledger / platform fetch failures do not change
    the returned reconcile dict (gate honesty; never fake-confirm).
    """
    publish_id = compute_publish_id(state)
    record = await _read_publish_record(store, publish_id)
    # Read-side normalisation maps legacy "published" to "confirmed"; both
    # spellings may appear in evidence from pre-P0-B rows.
    if record and record.get("status") in ("published", "confirmed"):
        evidence = {"source": "idempotency_record", **record}
        await _confirm_ledger_after_reconcile(store, publish_id, evidence)
        return {"status": "published", "evidence": evidence}

    copy = state.get("copy_content") or {}
    title = str(copy.get("selected_title") or "").strip()
    if title and store is not None:
        try:
            from backend.memory.store import MemoryManager

            mm = MemoryManager(_publish_account_id(state))
            items = await store.asearch(mm.content_history_ns, query=title, limit=10)
            for item in items:
                value = getattr(item, "value", None)
                if (
                    isinstance(value, dict)
                    and str(value.get("title") or "").strip() == title
                    and str(value.get("status") or "") == "published"
                ):
                    evidence = {
                        "source": "content_history",
                        "post_id": str(value.get("post_id") or getattr(item, "key", "") or ""),
                    }
                    await _confirm_ledger_after_reconcile(store, publish_id, evidence)
                    return {"status": "published", "evidence": evidence}
        except Exception as e:
            logger.warning("unknown-publish reconciliation failed: %s", e)

    # Local paths missed: optional platform note-list exact title match (票 5ak).
    platform_hit = await reconcile_platform_note_list(
        _publish_account_id(state),
        title,
        platform_note_fetcher=platform_note_fetcher,
    )
    if platform_hit is not None:
        await _confirm_ledger_after_reconcile(store, publish_id, platform_hit)
        return {"status": "published", "evidence": platform_hit}
    return {"status": "uncertain"}


async def readback_unknown_publishes(
    store: BaseStore | None,
    *,
    platform_note_fetcher: Callable[[str], Awaitable[list[dict[str, Any]]]] | None = None,
    limit: int = 200,
) -> dict[str, Any]:
    """Startup/takeover readback of publish records left UNKNOWN.

    A process killed between "submit clicked" and "verdict recorded" leaves an
    UNKNOWN effect that blocks re-publishing the same content forever unless a
    human forces it. This pass re-checks the platform's recent-note list for
    each UNKNOWN/RECONCILING publish record and upgrades a real match to
    CONFIRMED; anything it cannot prove stays UNKNOWN and keeps blocking.
    It never re-posts anything.

    Returns a small audit summary; storage failures are reported, not raised,
    because this runs during startup and must not stop the service.
    """
    result: dict[str, Any] = {
        "checked": 0,
        "confirmed": 0,
        "uncertain": 0,
        "records": [],
    }
    if store is None:
        return result
    ledger = EffectLedger(store, PUBLISH_IDEMPOTENCY_NS)
    try:
        records = await ledger.list_records(
            limit=limit,
            statuses=frozenset({EffectStatus.UNKNOWN, EffectStatus.RECONCILING}),
        )
    except Exception as e:
        logger.warning("publish readback: cannot list effect records: %s", e)
        result["error"] = f"{type(e).__name__}: {e}"
        return result

    result["checked"] = len(records)
    for record in records:
        title = str(record.extra.get("title") or record.extra.get("selected_title") or "").strip()
        account_id = str(
            record.extra.get("account_id") or record.extra.get("principal_account_id") or ""
        ).strip()
        entry: dict[str, Any] = {
            "effect_id": record.effect_id,
            "status": record.status.value,
            "title": title,
            "account_id": account_id,
        }
        if not title:
            entry["result"] = "uncertain_no_title"
            result["uncertain"] += 1
            result["records"].append(entry)
            continue
        hit = await reconcile_platform_note_list(
            account_id,
            title,
            platform_note_fetcher=platform_note_fetcher,
        )
        if hit is None:
            entry["result"] = "uncertain"
            result["uncertain"] += 1
            result["records"].append(entry)
            continue
        await _confirm_ledger_after_reconcile(
            store, record.effect_id, {**hit, "readback": "startup"}
        )
        entry["result"] = "confirmed"
        entry["evidence"] = hit
        result["confirmed"] += 1
        result["records"].append(entry)
    return result


def evaluate_unknown_publish_retry(
    pr_status: Any, force: bool, reconciled: dict[str, Any]
) -> dict[str, Any] | None:
    """Pure gate for /publish-retry against a status="unknown" publish.

    Returns an early-response payload dict when the retry must NOT run, or
    None to proceed:

    - non-unknown statuses are unaffected (None).
    - unknown + force=true → proceed (None); the caller marks the attempt as
      forced (publish_options.force_publish) so the idempotency guard lets the
      explicit human decision through.
    - unknown + no force + reconciliation CONFIRMED published → do not retry;
      report "reconciled".
    - unknown + no force + uncertain → refuse with "requires_force" and tell
      the caller an explicit force=true is needed.
    """
    if str(pr_status or "") != "unknown":
        return None
    if force:
        return None
    if (reconciled or {}).get("status") == "published":
        evidence = (reconciled or {}).get("evidence") or {}
        return {
            "status": "reconciled",
            "message": (
                "对账确认：该笔记已存在于账号近期发布记录中，未重复发布。"
                f"匹配来源: {evidence.get('source', 'unknown')}"
            ),
            "evidence": evidence,
        }
    return {
        "status": "requires_force",
        "message": (
            "上次发布结果不明（可能已发帖成功），且自动对账无法确认。"
            "请先人工核对小红书近期笔记；确认可安全重发时，请在请求体中显式传 force=true。"
        ),
    }


def _with_pending_obligations(
    publish_result: dict[str, Any], state: XHSGrowthState | dict[str, Any]
) -> dict[str, Any]:
    """Carry the approval-time obligation ledger onto a published result.

    The gate already wrote the ledger into ``publish_confirmation``; copying it
    onto ``publish_result`` (a /status key) is what makes the debt visible after
    the run ends.  Nothing is added for a failed publish — no note, no debt —
    or for a deployment whose opt-in switch never produced a ledger.
    """
    if publish_result.get("status") not in ("published", "unknown"):
        return publish_result
    confirmation = state.get("publish_confirmation")
    if not isinstance(confirmation, Mapping):
        return publish_result
    ledger = confirmation.get("pending_obligations")
    if not isinstance(ledger, Mapping) or not ledger.get("items"):
        return publish_result
    result = dict(publish_result)
    result["pending_obligations"] = dict(ledger)
    return result


def _with_publish_link_metadata(
    publish_result: dict[str, Any], state: XHSGrowthState | dict[str, Any]
) -> dict[str, Any]:
    """Attach the durable workflow-to-platform identity to a publish result.

    A workflow checkpoint is the first durable record available at publish
    time.  We keep the platform id separate from the display/synthetic id so
    analytics can only collapse an imported note after an explicit id match.
    ``mock_*`` ids are intentionally not treated as platform identities.
    """
    thread_id = str(state.get("session_id") or state.get("thread_id") or "").strip()
    raw_post_id = str(publish_result.get("post_id") or "").strip()
    platform_post_id = "" if raw_post_id.startswith("mock_") else raw_post_id
    result = dict(publish_result)
    result.update(
        {
            "workflow_thread_id": thread_id,
            "platform_post_id": platform_post_id,
            # The imported-note linker upgrades this to ``linked`` only after
            # Creator Center returns the same normalized platform id.
            "link_status": "unmatched",
        }
    )
    return result


def _normalize_scheduled_time(value: Any) -> str:
    """Return a future schedule time formatted for XHS, or empty for immediate publish."""

    if not isinstance(value, str):
        return ""
    raw = value.strip()
    if not raw:
        return ""

    parsed: datetime | None = None
    for candidate in (raw, raw.replace("Z", "+00:00")):
        try:
            parsed = datetime.fromisoformat(candidate)
            break
        except ValueError:
            continue

    if parsed is None:
        logger.warning("忽略无法解析的定时发布时间: %s", raw)
        return ""

    now = datetime.now(parsed.tzinfo) if parsed.tzinfo else datetime.now()
    if parsed <= now:
        logger.info("忽略已过期的定时发布时间: %s", raw)
        return ""

    if parsed.tzinfo:
        parsed = parsed.astimezone()
    return parsed.strftime("%Y-%m-%d %H:%M")


# Chrome on the container host can appear *after* the backend starts, so a failed
# probe must not disable publishing until the process restarts.  The answer is
# cached with a short TTL: repeated attempts are cheap, while a Chrome started
# later is picked up without a restart.
_CDP_PROBE_TTL_SECONDS = 60.0
_cdp_probe_cache: tuple[float, str] | None = None


def _probe_container_cdp_endpoint_uncached() -> str:
    """Blocking DNS + TCP probe (never call this on the event loop)."""
    host = "host.containers.internal"
    port = 9223
    try:
        address = socket.gethostbyname(host)
        with socket.create_connection((address, port), timeout=0.2):
            return f"http://{address}:{port}"
    except OSError:
        return ""


def _probe_container_cdp_endpoint() -> str:
    """Blocking probe for a Chrome published on the container host.

    ``socket.gethostbyname`` spends the full DNS timeout when
    ``host.containers.internal`` does not exist (typical local dev), so the probe
    runs in a worker thread and the answer is cached for
    :data:`_CDP_PROBE_TTL_SECONDS`.
    """
    global _cdp_probe_cache
    now = time.monotonic()
    if _cdp_probe_cache is not None and now - _cdp_probe_cache[0] < _CDP_PROBE_TTL_SECONDS:
        return _cdp_probe_cache[1]
    value = _probe_container_cdp_endpoint_uncached()
    # Measure the TTL from probe *completion*: a slow DNS timeout (up to ~12s on
    # Windows) must not eat into the window this answer is trusted for.
    _cdp_probe_cache = (time.monotonic(), value)
    return value


def _clear_cdp_probe_cache() -> None:
    """Drop the cached probe answer (test seam; the TTL expires it in production)."""
    global _cdp_probe_cache
    _cdp_probe_cache = None


def _resolve_cdp_endpoint(settings: Settings) -> str:
    """Resolve the real-Chrome CDP endpoint across old/new runtime settings."""

    platform = settings.platform
    endpoint = getattr(platform, "cdp_endpoint", "") or os.getenv("XHS_CDP_ENDPOINT", "")
    if endpoint:
        return endpoint

    return _probe_container_cdp_endpoint()


async def _resolve_cdp_endpoint_async(settings: Settings) -> str:
    """Event-loop-safe wrapper: the sync probe does blocking DNS + connect."""
    return await asyncio.to_thread(_resolve_cdp_endpoint, settings)


class PublisherAgent(BaseAgent):
    task_type = TaskType.PUBLISHING
    agent_name = "publisher"
    prompt_file = "publisher.yaml"

    #: The mainline reaches the platform through the Gateway, like every
    #: other agent (P1c-S3).  Declared because the P1c-S5 gate compares
    #: this tuple against the capability literals the module invokes:
    #: adding the invocation without the declaration fails the gate with
    #: ``undeclared``, and declaring it without invoking fails with
    #: ``unused``.  Both directions are load-bearing.
    #: NOTE: no type annotation here on purpose.  The P1c-S5 gate reads the
    #: declaration with ``ast.Assign``; an annotated class attribute is an
    #: ``ast.AnnAssign`` and is invisible to it, which fails the gate with
    #: ``UNDECLARED``.  Same spelling as every other agent.
    tool_capabilities = ("xhs.publish",)

    async def execute(self, state: XHSGrowthState, store: BaseStore) -> dict[str, Any]:
        # 获取配置
        from backend.config.settings import Settings

        settings = Settings()
        use_browser = settings.platform.use_browser

        # dry_run guard — defense in depth. Two sources of truth, both must
        # agree to allow real publish:
        #   1. Top-level state["dry_run"] — set by /start when user requests
        #      dry_run. This is the workflow-level contract: a dry_run workflow
        #      must NEVER call the real XHS publish API, regardless of what
        #      publish_options says (a user could pass publish_options.dry_run
        #      =False in the approve decision and silently flip it).
        #   2. publish_options["dry_run"] — set by review.py /approve (defaults
        #      to True when the decision omits publish_options).
        # Either being True triggers the mock path.
        publish_options = state.get("publish_options") or {}
        is_dry_run = publish_is_dry_run(state)

        if is_dry_run or not use_browser:
            if is_dry_run:
                logger.info("dry_run=True，执行试运行发布")
            else:
                logger.warning("use_browser=False，跳过真实发布")
            # 返回模拟结果。dry-run 通过 MCP-Persona 式 Context-Tree 有状态
            # 仿真器校验平台硬边界（标题 20 字/正文 1000 字/违禁词/图片/
            # 会话/日限额/签名），把结构化边界故障提前暴露给 CI。
            import datetime

            from backend.services.context_tree_sim import simulate_publish

            copy = state.get("copy_content") or {}
            visual = state.get("visual_plan") or {}
            images = (
                visual.get("images")
                or visual.get("image_paths")
                or copy.get("images")
                or copy.get("image_paths")
                or []
            )
            if isinstance(copy, dict):
                title = str(copy.get("selected_title") or copy.get("title") or "")
                body = str(copy.get("body_text") or copy.get("body") or "")
                hashtags = copy.get("hashtags") or copy.get("tags") or []
            else:
                title, body, hashtags = "", "", []
            simulation = simulate_publish(
                {
                    "account_id": publish_options.get("account_id") or state.get("account_id", ""),
                    "title": title,
                    "body": body,
                    "hashtags": hashtags,
                    "image_count": len(images) if isinstance(images, list) else 0,
                    "injected_faults": publish_options.get("injected_faults") or [],
                }
            )
            publish_result = _with_publish_link_metadata(
                {
                    "post_id": f"mock_{state.get('session_id', '0')}",
                    "post_url": "https://www.xiaohongshu.com/explore/mock",
                    "published_at": datetime.datetime.now().isoformat(),
                    "ab_variant": None,
                    "status": "mock_published",
                    "account_id": publish_options.get("account_id") or state.get("account_id", ""),
                    "simulation": simulation,
                },
                state,
            )
            return {
                "publish_result": publish_result,
                "phase": WorkflowPhase.PUBLISHING,
            }

        # 票 5bg: the workflow node reaches the single control-plane execution
        # entry; the attempt implementation below is private to this module.
        from backend.creator_agent.mainline_publish import execute_mainline_publish

        return await execute_mainline_publish(state, store, agent=self)


async def _record_publish_blocked(
    state: Mapping[str, Any],
    reason: str,
    *,
    account_id: str = "",
    **fields: Any,
) -> None:
    """Store one ``kind:"action"`` event for a publish that was never attempted.

    Four preconditions stop the publish path before any effect: the account is
    inactive, no CDP endpoint is bound, the account holds no write grant, or the
    idempotency ledger already knows a prior attempt. Each returns a
    user-visible ``publish_result`` today, so a single thread answers *what*
    happened; it is the cross-thread question — "how often is a publish
    blocked, and why" — that has no answer without an entry here.
    ``publish_gate`` closed exactly this gap for human refusals (P2a-S5b); this
    is the publisher's own half.

    ``publish_refused`` is deliberately not reused: that name means a human
    said no at the gate. These are the path's own precondition checks, so they
    get their own action name plus a closed ``reason`` vocabulary
    (:data:`BLOCKED_ACCOUNT_INACTIVE` / :data:`BLOCKED_MISSING_CDP_ENDPOINT` /
    :data:`BLOCKED_MISSING_CREDENTIAL` / :data:`BLOCKED_DUPLICATE_PUBLISH`) —
    one countable fact, four distinguishable causes.  ``fields`` stays
    machine-readable (``publish_id``, ``prior_status``); the human-facing
    explanation rides ``publish_result``.

    Best-effort by contract: ``emit_events`` swallows storage failures, because
    telemetry must never turn a safe refusal into an error.
    """
    await emit_events(
        resolve_thread_id(state),
        [
            action_perf_entry(
                ACTION_PUBLISH_BLOCKED,
                account_id=account_id,
                reason=reason,
                **fields,
            )
        ],
    )


def _evaluate_mainline_publish_policy(state: Mapping[str, Any], account_id: str) -> PolicyVerdict:
    """Run the shared publish policy on a mainline publish's state (P2, 票 5bd).

    Same module, same rule table and the same checkpoint projection the control
    plane uses — the mainline never grows a second copy of the rules.
    ``account_id`` is the explicit publish principal (not
    ``state["account_id"]``, which is only a workflow label).
    """
    from backend.creator_agent.models import ActionCapability
    from backend.creator_agent.policy import (
        build_policy_snapshot_for_capability,
        evaluate_action_policy,
    )
    from backend.creator_agent.policy_context import action_policy_context_from_values

    snapshot = build_policy_snapshot_for_capability(
        ActionCapability.PUBLISH,
        account_id,
        policy_context=action_policy_context_from_values(state),
    )
    return evaluate_action_policy(snapshot)


def _publish_policy_denied(
    state: XHSGrowthState | dict[str, Any], verdict: PolicyVerdict
) -> dict[str, Any]:
    """Typed refusal for a publish the shared policy denied — before any effect.

    No PREPARED record, no ledger claim, no intent and no receipt are written;
    the refusal is the whole outcome.  Shape matches the other refusals (typed
    ``error_type`` + structured ``recovery``) so the dashboard can render it,
    and the verdict's stable ``policy_id`` travels for operators.
    """
    retry_after = verdict.retry_after_seconds
    reason = verdict.reason or "publish policy denied"
    logger.warning("发布策略拒绝: policy_id=%s reason=%s", verdict.policy_id, reason)
    recovery: dict[str, Any]
    if retry_after:
        recovery = {
            "message": f"发布策略要求稍后重试：{reason}",
            "action": "wait",
            "action_label": "稍后重试",
            "hint": f"请等待约 {retry_after} 秒后再试；若持续被拒请检查账号状态。",
        }
    else:
        recovery = {
            "message": f"发布策略拒绝：{reason}",
            "action": "reconfigure",
            "action_label": "检查发布配置",
            "hint": "请按拒绝原因检查账号状态、商业内容披露与合规项后再试。",
        }
    return {
        "publish_result": _with_publish_link_metadata(
            {
                "post_id": "",
                "post_url": "",
                "status": "failed",
                "error": f"发布策略拒绝：{reason}",
                "error_type": _PUBLISH_POLICY_DENIED,
                "policy_id": str(verdict.policy_id),
                "retry_after_seconds": retry_after,
                "recovery": recovery,
            },
            state,
        ),
        "phase": WorkflowPhase.PUBLISHING,
    }


async def _run_publish_attempt(
    state: XHSGrowthState | dict[str, Any],
    store: BaseStore,
    *,
    agent: BaseAgent | None = None,
) -> dict[str, Any]:
    """The real-publish attempt implementation (private; 票 5bg).

    In-repo callers reach this through the control-plane execution entry
    ``creator_agent.mainline_publish.execute_mainline_publish`` — that entry owns
    the decision identity (review approval, or the operator identity of a free
    publish) and is the only sanctioned path.  This function itself is the
    extracted real-publish core: failed-publish retries can re-run just the
    publish step with the workflow's existing content, without re-running the
    creation chain or honoring dry_run. Returns the same shape as execute.

    Outcome contract (P0-W4): publish_result.status is "published" (verdict:
    posted), a definite failure status (verdict: not posted), or "unknown" —
    the submit action was initiated and the platform gave no verdict, so the
    note may exist. Only the first two rewrite the idempotency record;
    "unknown" leaves it armed until reconciliation or an explicit force.
    When this execution consumed ``publish_options.force_publish`` it also
    returns cleared ``publish_options`` (one-shot force, F3).
    """
    copy = state.get("copy_content", {})
    plan = state.get("content_plan", {})
    publish_options = state.get("publish_options") or {}
    # 票 5ba: classify the actor explicitly instead of carrying a raw mapping
    # value.  Same key the path has always used; a blank value is the
    # deployment principal (never an invented account).
    from backend.services.publish_intent import (
        publish_intent_material,
        record_mainline_publish_intent,
        resolve_publish_principal,
    )

    principal = resolve_publish_principal(publish_options)
    publish_account_id = principal.account_id or None
    from backend.config.settings import Settings

    settings = Settings()

    # CDP multi-profile: per-account endpoint takes priority over the global
    # _resolve_cdp_endpoint. Accounts without a port binding (cdp_port=0 or
    # account missing) fall back to the global endpoint — backward compat with
    # the single-account .chrome-profile/ flow.
    cdp_endpoint = await _resolve_cdp_endpoint_async(settings)
    if publish_account_id:
        # 停用账号早 fail：is_active=false 直接拒绝，避免浪费一次真实 Chrome 发布
        # 等 XHS 平台返回 auth_expired。
        from backend.db.accounts import get_account

        account = await get_account(publish_account_id)
        if account is None or not account.is_active:
            logger.warning(f"账号 {publish_account_id} 未激活或不存在，跳过发布")
            await _record_publish_blocked(
                state, BLOCKED_ACCOUNT_INACTIVE, account_id=publish_account_id
            )
            # Explicit annotation: publish_result is a heterogeneous dict
            # (str fields + nested recovery dict + bools). Without it mypy
            # joins the first literal's values to Collection[str] and rejects
            # the later `result_known: bool` writes.
            publish_result: dict[str, Any] = {
                "post_id": "",
                "post_url": "",
                "status": "failed",
                "error": f"账号 {publish_account_id} 已停用，无法发布",
                "error_type": "account_inactive",
                "recovery": {
                    "message": "该账号已停用，发布前需在设置页重新激活",
                    "action": "reconfigure",
                    "action_label": "重新激活",
                    "hint": "请在设置页将该账号重新激活后再发布",
                },
            }
            return {
                "publish_result": _with_publish_link_metadata(publish_result, state),
                "phase": WorkflowPhase.PUBLISHING,
            }

        from backend.db.accounts import get_account_cdp_endpoint

        per_account_endpoint = await get_account_cdp_endpoint(publish_account_id)
        if per_account_endpoint:
            cdp_endpoint = per_account_endpoint

        if not cdp_endpoint:
            logger.error("账号 %s 未绑定可用 CDP endpoint，无法发布", publish_account_id)
            await _record_publish_blocked(
                state, BLOCKED_MISSING_CDP_ENDPOINT, account_id=publish_account_id
            )
            publish_result = {
                "post_id": "",
                "post_url": "",
                "status": "failed",
                "error": f"账号 {publish_account_id} 未绑定 CDP profile 登录态",
                "error_type": "missing_cdp_endpoint",
                # Structured recovery dict — same shape as
                # classify_publish_error() returns, so Dashboard.vue's
                # publishError.recovery.{hint,action,action_label} renders.
                "recovery": {
                    "message": "该账号未绑定可用 CDP profile 登录态",
                    "action": "reconfigure",
                    "action_label": "去设置",
                    "hint": "请在设置页启动该账号浏览器并完成扫码登录后再发布",
                },
            }
            return {
                "publish_result": _with_publish_link_metadata(publish_result, state),
                "phase": WorkflowPhase.PUBLISHING,
            }
        logger.info("按选中账号 %s 的 CDP profile 登录态发布", publish_account_id)

    # ── 授权：声明的 scope 从这里开始被执行（P2a-S5c）──
    # 放在幂等账本之前，因为一次"根本没被授权"的发布不该留下 prepared 记录：
    # 记录一旦落下，重试路径就要先 reconcile 一个从未发生的意图。
    #
    # 归属跟**选中的账号**走，不跟 `state["account_id"]` 走：后者只是这条工作流
    # 的标签，从未被校验过（账号是否激活、是否有 CDP 绑定都只查 publish_options
    # 里那个）。没有选中账号时，行为主体就是部署本身 —— 与凭证解析器对空
    # account_id 的口径一致：读部署自己的声明，而不是读一个标签。
    from backend.services.xhs_credentials import XHS_WRITE_SCOPE, granted_scopes

    grant_account = str(publish_account_id or "").strip()
    granted = await granted_scopes(grant_account)
    if XHS_WRITE_SCOPE not in granted:
        await _record_publish_blocked(state, BLOCKED_MISSING_CREDENTIAL, account_id=grant_account)
        return _missing_publish_credential(state, grant_account)

    # ── P2 policy gate (票 5bd) ──
    # The mainline runs the same publish policy the control plane runs, from the
    # same module and the same checkpoint projection.  A denial is a typed
    # refusal BEFORE any durable effect: no PREPARED record, no ledger claim, no
    # intent, no receipt.  Deployment-principal publishes stay out of scope: the
    # rule engine is account-scoped by contract (no account = nothing to
    # evaluate), and that path already ends at the human review approval.
    if principal.is_account:
        verdict = _evaluate_mainline_publish_policy(state, principal.account_id)
        if not verdict.allowed:
            await _record_publish_blocked(
                state,
                BLOCKED_PUBLISH_POLICY,
                account_id=grant_account,
                policy_id=str(verdict.policy_id),
            )
            return _publish_policy_denied(state, verdict)

    # ── P0-W4 idempotency gate (real publish path only) ──
    # Deterministic key recorded BEFORE the real submit action. A previous
    # attempt with a known outcome ("published" or result-unknown "unknown")
    # for the same account+content+images+window blocks this publish unless
    # the caller passed an explicit force (publish-retry force=true writes
    # publish_options.force_publish — consumed ONCE, see F3 below). dry-run
    # traffic never reaches this code (guarded in PublisherAgent.execute / the
    # mock branch above).
    publish_id = compute_publish_id(state)
    force_publish = bool(publish_options.get("force_publish"))
    intent_thread_id = str(state.get("session_id") or state.get("thread_id") or "")
    # 票 5ba: the derivable half of a durable publish intent — who publishes and
    # which content — rides on the PREPARED record.  Best-effort: a storage
    # failure leaves the fields empty and changes nothing about the publish.
    material = await publish_intent_material(
        store, intent_thread_id, publish_id, state, principal=principal
    )
    # P1b-2 / branch B B2 (票 5bo): the durable decision's intent is persisted
    # BEFORE any durable effect — ahead of the PREPARED record and the ledger
    # claim — so "we decided to publish" is on the audit trail even if the
    # process dies between claim and submit.  The producer is idempotent on
    # (account, publish_id), so a retry/force retry returns the same row; a
    # refusal or storage failure still changes nothing about the publish.
    publish_decision = state.get("publish_decision")
    intent = await record_mainline_publish_intent(
        state,
        publish_id=publish_id,
        material=material,
        principal=principal,
        decision=publish_decision if isinstance(publish_decision, Mapping) else None,
    )
    # P0-B: the intent is durable BEFORE anything is submitted (PREPARED), so a
    # crash between "we decided to publish" and "we called the platform" is
    # distinguishable from "the platform may already have the note".
    await _write_publish_record(
        store,
        publish_id,
        {
            "status": "prepared",
            "publish_id": publish_id,
            "account_id": _publish_account_id(state),
            "thread_id": intent_thread_id,
            "recorded_at": datetime.now().isoformat(),
            "forced": force_publish,
            "principal_kind": material.principal.kind,
            "principal_account_id": material.principal.account_id,
            "artifact_ref": material.artifact_ref,
            "content_hash": material.content_hash,
        },
    )
    # Claim the effect: read the prior record, refuse when it may already have
    # taken effect, and move to IN_FLIGHT before the submit call. The same
    # read+judge+write used to be three separate statements here.
    try:
        await EffectLedger(store, PUBLISH_IDEMPOTENCY_NS).begin(
            publish_id,
            tool_name="publish",
            force=force_publish,
            **publish_effect_attribution(state),
        )
    except EffectBlockedError as exc:
        prior = exc.record.to_store_dict()
        logger.warning(
            "阻止重复真实发布: publish_id=%s 已有 status=%s 的幂等记录",
            publish_id,
            prior.get("status"),
        )
        await _record_publish_blocked(
            state,
            BLOCKED_DUPLICATE_PUBLISH,
            account_id=_publish_account_id(state),
            publish_id=publish_id,
            prior_status=str(prior.get("status") or ""),
        )
        return {
            "publish_result": _with_publish_link_metadata(
                _blocked_duplicate_result(publish_id, prior), state
            ),
            "phase": WorkflowPhase.PUBLISHING,
        }

    # P1b-2: intent already persisted above (branch B B2) — before the PREPARED
    # record and the ledger claim, not after them.

    # P1-B: record *why* this publish is gated. Telemetry only — the gate
    # itself stays the existing human publish_gate; this line exists so an
    # operator sees the policy's verdict instead of inferring it from the
    # gate's presence. Best-effort by contract: never fails a publish.
    try:
        from backend.services.verification_policy import (
            ActionRisk,
            VerificationInput,
            decide,
        )

        decision = decide(VerificationInput(action="publish", risk=ActionRisk.CRITICAL))
        await emit_events(
            resolve_thread_id(state),
            [decision.to_event(action="publish", account_id=_publish_account_id(state))],
        )
    except Exception:  # pragma: no cover - telemetry must not break publishing
        logger.debug("verification decision not recorded", exc_info=True)

    # P0-W4 (F3): an explicit force is ONE-SHOT. Whatever the outcome of this
    # execution, the flag is cleared out of publish_options (returned to the
    # caller / written back to state) so the NEXT publish on this thread faces
    # the idempotency guard again instead of silently bypassing it forever.
    cleared_publish_options: dict[str, Any] | None = (
        {**publish_options, "force_publish": False} if force_publish else None
    )

    # 调用真实发布服务 —— 经 Tool Gateway，和任何其他 agent 一样（P1c-S3）。
    # 直接构造 XHSClient 会把 timeout / retry / scope / tracing 全绕过。
    runtime = agent if agent is not None else PublisherAgent()

    try:
        # 从 visual_plan 提取图片路径
        visual = state.get("visual_plan", {}) or {}
        image_paths = _as_str_list(visual.get("image_paths"))
        if not image_paths:
            # 尝试从 generated_images 提取
            image_paths = _as_str_list(visual.get("generated_images"))
        if not image_paths:
            title = copy.get("selected_title") or plan.get("selected_topic") or "小红书笔记"
            output_dir = (
                Path(tempfile.gettempdir())
                / "xhs_generated_covers"
                / str(state.get("session_id") or "default")
            )
            cover_path = generate_text_cover_image(
                title=str(title),
                key_points=_as_str_list(plan.get("key_points")),
                color_palette=_as_str_list(visual.get("color_palette")),
                output_dir=output_dir,
            )
            image_paths = [cover_path]
            logger.info("无素材图，已生成文字封面: %s", cover_path)
            try:
                from backend.services.evaluation_contracts import evaluate_rendered_cover

                cover_check = evaluate_rendered_cover(
                    cover_path,
                    text_box=COVER_TEXT_BOX,
                    canvas=(1080, 1440),
                )
                visual["cover_check"] = cover_check.as_dict()
            except Exception:
                # Pixel QA is advisory: a Pillow-less runtime still publishes.
                logger.debug("rendered cover check skipped", exc_info=True)

        # 构造共享 PublishRequest（P3，票 5be）：发布载荷的定义只有
        # ``creator_agent.execution.build_publish_payload`` 一份 —— 控制面从不可变
        # intent + artifact 解析它，主链从 workflow state 解析同一结构。这是把
        # 三条直调路径接到控制面执行器上的前置条件，也是防止两份字段表漂移的
        # 唯一办法。``private`` / ``scheduled_time`` / ``cdp_endpoint`` 是主链侧
        # 事实（控制面保持默认，载荷逐字段不变）。
        from backend.creator_agent.execution import (
            PublishContent,
            PublishRequest,
            build_publish_payload,
        )

        publish_request = PublishRequest(
            account_id=_publish_gateway_account_id(state),
            thread_id=str(state.get("session_id") or state.get("thread_id") or ""),
            # 请求级幂等键 = 主链自己的内容级 publish_id。两者不是一层东西：
            # publish_id 跨请求去重（主链幂等护栏），idempotency_key 是运行时
            # 重试护栏的输入与排查关联 id（待决问题 3）。
            idempotency_key=publish_id,
            artifact_ref=material.artifact_ref,
            content_hash=material.content_hash,
            content=PublishContent(
                title=str(copy.get("selected_title") or ""),
                body=str(copy.get("body_text") or ""),
                hashtags=tuple(_as_str_list(copy.get("hashtags"))),
                image_paths=tuple(image_paths),
                category=str(plan.get("category") or ""),
                location=str(plan.get("location") or ""),
            ),
            private=False,
            scheduled_time=_normalize_scheduled_time(plan.get("suggested_timing", "")),
            # 按账号解析出的浏览器 profile —— 不给它，多账号发布会静默
            # 回到全局 endpoint（工具的默认值）。
            cdp_endpoint=cdp_endpoint,
        )
        # 执行发布（真实提交动作 —— 之后的一切超时都是结果不明，而非确定失败）
        if intent is not None:
            # Branch B B3 (票 5bs): a durable mainline intent exists, so the
            # control-plane executor performs the dispatch (receipt + policy +
            # scope checks) instead of the mainline calling the Gateway itself.
            # The mainline still owns its own effect ledger claim above — the
            # executor is built without an artifact store on purpose, so exactly
            # one ledger claim guards this publish, not two that could disagree.
            receipt = await _execute_publish_via_executor(
                intent,
                publish_request,
                force=force_publish,
                gateway=runtime.tools,
                granted_scopes=granted,
            )
            result = _result_from_receipt(receipt)
        else:
            payload = dict(build_publish_payload(publish_request))
            tool_result = await runtime.tools.invoke(
                "xhs.publish",
                payload,
                thread_id=publish_request.thread_id,
                # The scope requirement used to be decorative on this path: the
                # Gateway reads ``None`` as *unchecked*, so ``xhs.publish``'s
                # declared ``auth_scope`` cost nothing here. The tuple resolved
                # above is the same answer the precondition was judged on, so a
                # refusal cannot say one thing and the runtime do another.
                granted_scopes=granted,
            )
            result = _result_from_gateway(tool_result)

        raw_status = str(result.get("status") or "unknown")
        # P0-W4 (F2): the browser layer swallows its own exceptions into a result
        # dict, so the "unknown" case normally arrives HERE (not as a raised
        # exception). Honour its honest verdict-or-nothing contract.
        outcome_unknown = _submit_outcome_is_unknown(result, raw_status)
        status = "unknown" if outcome_unknown else raw_status

        publish_result = {
            "post_id": result.get("post_id", ""),
            "post_url": result.get("post_url", ""),
            "published_at": result.get("published_at", ""),
            "ab_variant": cast(Any, None),
            "status": status,
        }
        if result.get("error"):
            publish_result["error"] = result["error"]
            from backend.api.errors import classify_publish_error

            error_type, recovery = classify_publish_error(str(result["error"]))
            publish_result["error_type"] = result.get("error_type") or error_type.value
            publish_result["recovery"] = result.get("recovery") or recovery
        if outcome_unknown:
            # Re-label the typed error/recovery as "result unknown" even when
            # the browser reported a bare timeout string: the duplicate-post
            # risk, not the network diagnosis, is what the caller must act on.
            publish_result["error_type"] = _PUBLISH_RESULT_UNKNOWN
            publish_result["recovery"] = _UNKNOWN_OUTCOME_RECOVERY
            publish_result["result_known"] = False
            publish_result["note"] = (
                "提交动作已发起但结果不明——发布可能已成功，请先人工核对小红书近期笔记"
            )

        # P0-W4: idempotency key rides the result for events/checkpoint audit.
        publish_result["publish_id"] = publish_id

        # Outcome-known: upgrade or downgrade the claimed effect. A
        # platform-reported definite failure (status != published, verdict known)
        # releases the guard; an unknown outcome leaves it ARMED on purpose.
        if status == "published":
            await _write_publish_record(
                store,
                publish_id,
                {
                    "status": "confirmed",
                    "publish_id": publish_id,
                    "post_id": str(publish_result.get("post_id") or ""),
                    "thread_id": str(state.get("session_id") or ""),
                },
            )
        elif outcome_unknown:
            # P0-B: say it explicitly. "Submitted, no verdict" is UNKNOWN —
            # the one state that must never be read as FAILED.
            await _write_publish_record(
                store,
                publish_id,
                {
                    "status": "unknown",
                    "publish_id": publish_id,
                    "thread_id": str(state.get("session_id") or ""),
                    "account_id": _publish_account_id(state),
                    "title": str((state.get("copy_content") or {}).get("selected_title") or ""),
                },
            )
            logger.error(
                "发布结果不明（提交后无判定）: publish_id=%s 幂等护栏保持 armed，"
                "需对账或显式 force 才能再次真实发布",
                publish_id,
            )
        else:
            await _write_publish_record(
                store,
                publish_id,
                {
                    "status": "failed",
                    "publish_id": publish_id,
                    "thread_id": str(state.get("session_id") or ""),
                    "error": str(publish_result.get("error") or ""),
                },
            )

        logger.info(f"发布完成: {publish_result['post_id']}")

    except Exception as e:
        logger.error(f"发布失败: {type(e).__name__}: {e}")
        from backend.api.errors import classify_publish_error

        error_type, recovery = classify_publish_error(str(e))
        # P0-W4: distinguish "failed" (definitely not posted) from "unknown"
        # (result not observable). After the real submit action was entered, a
        # browser/HTTP timeout means the note may well have been published —
        # reporting that as "failed" invites a duplicate post. Under P0-B the
        # record is explicitly UNKNOWN (submit entered, no verdict) so the next
        # real publish is blocked until reconciliation/force.
        is_unknown = _is_timeout_error(e)
        publish_result = {
            "post_id": "",
            "post_url": "",
            "status": "unknown" if is_unknown else "failed",
            "error": str(e),
            "error_type": error_type.value,
            "recovery": recovery,
        }
        if is_unknown:
            publish_result["publish_id"] = publish_id
            publish_result["result_known"] = False
            publish_result["note"] = (
                "提交后超时，发帖结果不明——发布可能已成功，请先人工核对小红书近期笔记"
            )
            await _write_publish_record(
                store,
                publish_id,
                {
                    "status": "unknown",
                    "publish_id": publish_id,
                    "thread_id": str(state.get("session_id") or ""),
                    "error": str(e),
                    "account_id": _publish_account_id(state),
                    "title": str((state.get("copy_content") or {}).get("selected_title") or ""),
                },
            )
        else:
            await _write_publish_record(
                store,
                publish_id,
                {
                    "status": "failed",
                    "publish_id": publish_id,
                    "thread_id": str(state.get("session_id") or ""),
                    "error": str(e),
                },
            )

    # 记录到长期记忆
    account_id = state.get("account_id", "default")
    # ponytail: 真实 XHS 发布成功只 redirect 到 /publish/success，post_id 从 URL
    # regex 提取常为空（见 xhs_publisher._wait_for_success）。原 gate `post_id`
    # 非空会让真实成功跳过 ContentHistory 记录。用 status=="published" 判成功，
    # 仍把 post_id（可能为空）传下去做 key。
    pub_ok = publish_result.get("status") == "published"
    if pub_ok or publish_result.get("post_id"):
        try:
            from backend.memory.content_history import ContentHistory

            history = ContentHistory(account_id)
            # Include IDs for calibration chain and content_type for recall filtering
            visual_plan = state.get("visual_plan", {})
            turn_id = str(state.get("thread_id") or state.get("session_id") or "")
            body_text = str(copy.get("body_text") or "")
            await history.record(
                store,
                post_id=cast(str, publish_result["post_id"]),
                data={
                    "title": copy.get("selected_title", ""),
                    "topic": plan.get("selected_topic", ""),
                    "hashtags": copy.get("hashtags", []),
                    "published_at": publish_result.get("published_at", ""),
                    "status": publish_result.get("status", ""),
                    "content_type": plan.get("content_type", ""),
                    "style_id": visual_plan.get("style_id", ""),
                    "play_id": plan.get("play_id", ""),
                    # Ledger #38: the cross-account collision guard compares the
                    # matrix's own published notes.  A bounded excerpt is enough
                    # for token overlap and keeps recall prompts small.
                    "body_excerpt": body_text[:300],
                    "visual_template": (
                        visual_plan.get("style")
                        or visual_plan.get("style_id")
                        or visual_plan.get("layout_style")
                        or ""
                    ),
                },
                source_turn_ids=(turn_id,) if turn_id else (),
            )
        except Exception as e:
            logger.warning(f"记录发布历史失败: {e}")

    return {
        "publish_result": _with_pending_obligations(
            _with_publish_link_metadata(publish_result, state), state
        ),
        "phase": WorkflowPhase.PUBLISHING,
        # Only present when this execution consumed an explicit force (F3):
        # the caller writes it back to state so the bypass never sticks.
        **({"publish_options": cleared_publish_options} if cleared_publish_options else {}),
    }


# 票 5bh (P4): no public alias.  Every in-repo entry point goes through
# ``creator_agent.mainline_publish.execute_mainline_publish``; tests exercise the
# private implementation by importing ``_run_publish_attempt`` directly.
