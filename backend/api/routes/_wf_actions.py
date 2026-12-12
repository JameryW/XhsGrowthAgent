"""Workflow actions layer: the two use cases that bypass the unified entry.

``retry_ripple_analysis`` and ``retry_publish`` are the only endpoints whose
side effect does not go through ``_runner._run_graph_and_persist``: each starts
its own task and drives its own execution. That is why they are not in the
application layer with the other sixteen use cases -- and the reason has to be
stated precisely, because "writes checkpoints without taking a lease" would also
describe the other eighteen side-writes the request handlers do.

What makes these two special is that the *execution* is theirs: the handler
hands a nested coroutine to ``asyncio.create_task`` and never looks at it again,
so no execution-plane surface would otherwise know the thread is being written.
They therefore hold the lease through ``_runner._execution_lease`` -- the same
helper the unified entry uses -- which is what puts their writes inside
``docs/execution-plane.md`` §2's guarantee instead of outside it. A store that
cannot answer is still not a gate: see that helper for ruling 2. A *live foreign
owner* is not that kind of refusal -- it is evidence, not the absence of it -- so
these two paths stand down on it instead of writing over another instance's work.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import Depends, Request

from backend.agents.publisher import (
    evaluate_unknown_publish_retry,
    reconcile_unknown_publish,
)
from backend.api.account_scope import assert_thread_owned
from backend.api.body import json_object_body
from backend.api.deps import get_current_user
from backend.api.errors import ValidationError, WorkflowNotFoundError
from backend.api.responses import ApiResponse, success
from backend.api.routes import _runner
from backend.api.routes._runner import _db_upsert, _execution_lease, _get_as_node
from backend.api.routes._wf_runtime import _on_task_done
from backend.creator_agent.mainline_publish import execute_mainline_publish
from backend.db.execution_leases import AcquireOutcome
from backend.realtime import EventBusService
from backend.realtime.events import EventType
from backend.services.rewind_guard import evaluate_publish_rewind
from backend.state.enums import WorkflowPhase

logger = logging.getLogger(__name__)


async def _record_lease_refusal(thread_id: str, *, path: str, account_id: str) -> None:
    """Record that a repair path stood down, and why, on the thread's timeline.

    The endpoint has already answered 200 ``retrying`` by the time this runs, so
    the refusal has nowhere else to surface: it cannot be a status code, and it
    must not be a state write -- not touching this thread is the entire point.
    ``state/events`` owns the refusal vocabulary for exactly that reason, and
    :data:`backend.state.events.ACTION_LEASE_REFUSED` is the third entry in it.

    Best-effort on both channels, deliberately: the log always lands, the event
    may not, and a failed event must never turn a safe refusal into an error.
    """
    from backend.state.events import ACTION_LEASE_REFUSED, action_perf_entry, emit_events

    logger.warning("%s refused for %s: a live owner holds the lease", path, thread_id)
    await emit_events(
        thread_id,
        [
            action_perf_entry(
                ACTION_LEASE_REFUSED,
                account_id=account_id,
                path=path,
                reason=AcquireOutcome.HELD_BY_LIVE_OWNER.value,
            )
        ],
    )


async def retry_ripple_analysis(
    thread_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """重新运行 Ripple 传播预测和 PMF 验证（当之前超时或不可用时）"""
    if not thread_id or thread_id.strip() == "":
        raise ValidationError("thread_id", "thread_id cannot be empty")

    await assert_thread_owned(str(user["id"]), thread_id)

    graph = request.app.state.graph
    config = {"configurable": {"thread_id": thread_id}}

    state = await graph.aget_state(config)
    if not state.values or state.values.get("session_id") is None:
        raise WorkflowNotFoundError(thread_id)

    # 并发守卫：与 retry_publish 同一条规则、同一句文案、同一组谓词。两处问的都是
    # "本进程要不要再起一份任务"，而租约答的是"有没有人在跑"，两个方向都会错（理由
    # 见 retry_publish 的同段注释与 tests/unit/api/test_serialization_guards_stay_local.py）。
    # 第二个谓词回答槽答不了的那一格：本进程是否已有一次重试在起/在跑。ripple-retry
    # 刻意不写 _runner._background_tasks（那个 dict 每 thread 一槽，写入会顶掉工作流
    # 自己的条目，把 /pause、/cancel、/resume 的 cancel() 靶子换成重试），所以槽看不见
    # 它；租约也看不见同进程的第二个持有者（owner_id 是进程，§7.1），于是由
    # _runner._retry_tasks 单独登记，且只在这两个重试入口被读——不进通用 busy 谓词。
    # 范围：只挡"重试撞本进程的执行/重试"，不挡反向的"执行撞重试"。
    if _runner.process_has_active_task(thread_id) or _runner.retry_in_flight(thread_id):
        return success(
            data={
                "thread_id": thread_id,
                "status": "skipped",
                "message": "工作流正在运行，无法重试。",
            }
        )

    # P1a-S4-2: content_plan / ripple_prediction live in the Artifact Store on
    # ref'd threads — a raw read sees neither, so the retry would always
    # "skip" for lack of selected_topic. Resolve through the read seam first.
    from backend.state.artifacts import refify_updates, resolve_state

    store = getattr(graph, "store", None)
    values = await resolve_state(store, thread_id, state.values)
    ripple_reason = values.get("ripple_reason", "")
    content_plan = values.get("content_plan") or values.get("content_plan", {})
    ripple_prediction = values.get("ripple_prediction") or {}
    # Attribution for the refusal event below; the resolved state is the only
    # place this coroutine can still read it, since the handler has returned.
    account_id = str(values.get("account_id") or "")

    # Check if Ripple previously failed — explicit flags or fallback-looking prediction
    is_fallback_prediction = (
        ripple_prediction.get("viral_probability") == 0
        and ripple_prediction.get("confidence") == 0
        and ripple_prediction.get("estimated_reach") in (0, None)
    )
    if not ripple_reason and not values.get("ripple_fallback") and not is_fallback_prediction:
        return success(
            data={
                "thread_id": thread_id,
                "status": "skipped",
                "message": "Ripple 分析之前已成功，无需重试",
            }
        )

    topic = content_plan.get("selected_topic", "") if isinstance(content_plan, dict) else ""
    if not topic:
        return success(
            data={
                "thread_id": thread_id,
                "status": "skipped",
                "message": "无法重试：缺少 content_plan 或 selected_topic",
            }
        )

    ripple_timeout = 1800.0

    async def _run_retry() -> None:
        # 取租约：这是「执行平面」看见这两条路径的唯一通道。栅栏的靶子是
        # asyncio.current_task()（_runner._fence_on_lost_lease），与 _background_tasks
        # 无关 —— 所以本条刻意不进那个槽（每 thread 一槽，写入是换靶子），照样在
        # 丢租约时被 cancel。
        # 「问不到」照跑（裁定 2），只是没有栅栏可装；「活着的外部持有者」是另一
        # 回事——那是证据，不是证据的缺席。继续跑就正是这条租约要禁止的第二个写者，
        # 而且写的是另一个实例正在改的状态之上算出来的结果。stand down + 留事件。
        try:
            async with _execution_lease(thread_id) as lease:
                if lease.outcome is AcquireOutcome.HELD_BY_LIVE_OWNER:
                    await _record_lease_refusal(
                        thread_id, path="ripple-retry", account_id=account_id
                    )
                    return
                print(f"[ripple-retry] Started for {thread_id}, topic={topic}", flush=True)
                # Retry means "run a real simulation again", so the capabilities
                # are asked with ``require_live=True``: the degraded answer is a
                # domain outcome, not data, and nothing is written unless both
                # simulations actually ran (票 5p). These used to be two direct
                # ``submit_and_wait`` calls under a comment saying the same thing
                # — the Gateway now carries that intent, so timeout/retry/trace
                # apply to these two calls like every other tool call.
                from backend.tools.runtime.bridge import shared_gateway

                gateway = shared_gateway()
                try:
                    pred_result, pmf_result = await asyncio.gather(
                        gateway.invoke(
                            "ripple.predict_spread",
                            {
                                "topic": topic,
                                "content_type": content_plan.get("content_type", "note"),
                                "tags": content_plan.get("hashtags", []),
                                "tone": content_plan.get("content_angle", ""),
                                "description": content_plan.get("content_angle", ""),
                                "max_waves": 3,
                                "simulation_horizon": "12h",
                                "ensemble_runs": 1,
                                "max_wait": ripple_timeout,
                                "thread_id": thread_id,
                                "require_live": True,
                            },
                            thread_id=thread_id,
                        ),
                        gateway.invoke(
                            "ripple.validate_pmf",
                            {
                                "product_name": content_plan.get("selected_topic", ""),
                                "category": content_plan.get("category", ""),
                                "description": content_plan.get("content_angle", ""),
                                "differentiators": content_plan.get("key_points", []),
                                "max_waves": 3,
                                "simulation_horizon": "12h",
                                "ensemble_runs": 1,
                                "max_wait": ripple_timeout,
                                "thread_id": thread_id,
                                "require_live": True,
                            },
                            thread_id=thread_id,
                        ),
                    )
                except Exception as e:
                    print(
                        f"[ripple-retry] FAILED for {thread_id}: {type(e).__name__}: {e}",
                        flush=True,
                    )
                    return
                if not pred_result.ok or not pmf_result.ok:
                    logger.warning(
                        "Ripple retry did not complete for %s: %s",
                        thread_id,
                        [
                            (
                                result.capability,
                                result.error_kind.value if result.error_kind else "",
                                result.error,
                            )
                            for result in (pred_result, pmf_result)
                            if not result.ok
                        ],
                    )
                    return
                print(f"[ripple-retry] Simulations completed for {thread_id}", flush=True)

                pred = pred_result.value if isinstance(pred_result.value, dict) else {}
                pmf_result_data = pmf_result.value if isinstance(pmf_result.value, dict) else {}

                # Update workflow state with new Ripple results
                updates: dict[str, Any] = {}
                ripple_pred_data = pred.get("ripple_prediction")
                if ripple_pred_data:
                    updates["ripple_prediction"] = ripple_pred_data
                ripple_pmf_data = pmf_result_data.get("ripple_pmf")
                if ripple_pmf_data:
                    updates["ripple_pmf"] = ripple_pmf_data

                # Both succeeded — clear fallback flags
                if ripple_pred_data and ripple_pmf_data:
                    updates["ripple_reason"] = None
                    updates["ripple_fallback"] = None
                else:
                    reason = (
                        pred.get("ripple_reason")
                        or pmf_result_data.get("ripple_reason")
                        or "unreachable"
                    )
                    updates["ripple_reason"] = reason
                    updates["ripple_fallback"] = True

                if updates:
                    ripple_state = await graph.aget_state(config)
                    # P1a-S4-2: ripple_prediction/ripple_pmf are refable — the write
                    # must go through refify_updates (a bare inline write would be
                    # shadowed by a stale artifact ref on the next resolve). Fresh
                    # resolve gives refify the state the write lands on.
                    fresh_values = await resolve_state(store, thread_id, ripple_state.values or {})
                    refified = await refify_updates(
                        store, thread_id, updates, prev_values=fresh_values
                    )
                    await graph.aupdate_state(config, refified, as_node=_get_as_node(ripple_state))
                    print(
                        f"[ripple-retry] State updated for {thread_id}: {list(updates.keys())}",
                        flush=True,
                    )

        finally:
            # Identity-guarded, like publish-retry's: a newer retry may have
            # replaced this entry, and the old one must not pop the new one's.
            if _runner._detached_tasks.get(thread_id) is asyncio.current_task():
                _runner._detached_tasks.pop(thread_id, None)

    # 领取重试闸门：在 create_task 之前同步完成，中间没有 await，所以两个并发请求
    # 不可能都领到 —— 输的那个根本不会创建任务。领不到说明另一次重试在起/在跑。
    if not _runner.claim_retry(thread_id):
        return success(
            data={
                "thread_id": thread_id,
                "status": "skipped",
                "message": "工作流正在运行，无法重试。",
            }
        )
    try:
        task = asyncio.create_task(_run_retry(), name=f"ripple-retry-{thread_id}")
    except BaseException:
        # 领取后没拿到任务就把闸门还回去，否则该线程到重启前都起不了重试。
        _runner.abandon_claim(thread_id)
        raise
    _runner.attach_retry(thread_id, task)
    # Out-of-slot registry -- declaration and reasoning in _runner.py; §7.1.
    _runner._detached_tasks[thread_id] = task
    print(f"[ripple-retry] Task created for {thread_id}: {task.get_name()}", flush=True)

    return success(
        data={
            "thread_id": thread_id,
            "status": "retrying",
            "message": "Ripple 分析正在重新运行",
        }
    )


async def retry_publish(
    thread_id: str,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[Any]:
    """重试发布：用工作流现有内容重跑发布步骤，不重走创作链路。

    用于发布失败（status=failed/error）或试运行（mock_published）后手动重发。
    已发布的（status=published/success）拒绝，避免重复发笔记。
    P0-W4：status="unknown"（结果不明）先自动对账；对账确认已发布则不重发，
    对账不确定时拒绝重试，需请求体显式 {"force": true} 才继续（真实发布侧还有
    确定性 publish_id 幂等护栏兜底）。
    """
    if not thread_id or thread_id.strip() == "":
        raise ValidationError("thread_id", "thread_id cannot be empty")

    await assert_thread_owned(str(user["id"]), thread_id)

    graph = request.app.state.graph
    config = {"configurable": {"thread_id": thread_id}}

    from backend.state.artifacts import resolve_state

    store = getattr(graph, "store", None)
    state = await graph.aget_state(config)
    values = await resolve_state(store, thread_id, state.values)
    if not values or values.get("session_id") is None:
        raise WorkflowNotFoundError(thread_id)

    # Attribution for the refusal event; same reason as retry_ripple_analysis.
    account_id = str(values.get("account_id") or "")

    # 并发守卫：工作流正在跑（含正在重试）时不允许再触发。
    # 与状态推导不同，这里问的是"本进程要不要再起一份任务"——租约答的是"有没有人
    # 在跑"，两个方向都会错：租约写入是 best-effort，存储故障时会有"活任务却查不到
    # 租约"，据此放行就起第二份执行；反过来重启后死进程的租约在 TTL 内仍算活着，据此
    # 拒绝会让用户刚点的重试静默失效（200 但什么都没跑）。
    # 第二个谓词回答槽答不了的那一格：本进程是否已有一次重试在起/在跑 —— ripple-retry
    # 不进槽，槽看不见它；租约也看不见同进程的第二个持有者（§7.1）。它只在这两个重试
    # 入口被读，不进通用 busy 谓词。
    # 两条都钉在 tests/unit/api/test_serialization_guards_stay_local.py。
    has_active = _runner.process_has_active_task(thread_id) or _runner.retry_in_flight(thread_id)
    if has_active:
        return success(
            data={
                "thread_id": thread_id,
                "status": "skipped",
                "message": "工作流正在运行，无法重试。",
            }
        )

    copy = values.get("copy_content") or {}
    if not (copy.get("selected_title") or copy.get("body_text")):
        return success(
            data={
                "thread_id": thread_id,
                "status": "skipped",
                "message": "无法重试：缺少已生成的标题/正文内容。",
            }
        )

    pr = values.get("publish_result") or {}
    if not pr:
        return success(
            data={
                "thread_id": thread_id,
                "status": "skipped",
                "message": "无法重试：工作流尚未到达发布步骤。",
            }
        )

    pr_status = pr.get("status")
    # 已发布的工作流不允许重试——防止在小红书重复发笔记
    if pr_status in ("published", "success"):
        return success(
            data={
                "thread_id": thread_id,
                "status": "skipped",
                "message": "该笔记已发布，不允许重复发布。",
            }
        )

    # P0-W4: status="unknown"（提交后超时等结果不明）的重试必须先对账；对账
    # 不确定时要求请求体显式 force=true 才继续——盲目重发可能产生重复笔记。
    body: dict[str, Any] = await json_object_body(request)
    force_retry = bool(body.get("force"))
    if pr_status != "unknown":
        # Ledger #112: a retry is a deliberate replay.  Before starting a task,
        # ask the durable effect ledger whether the previous attempt may have
        # reached the platform — state.publish_result can be stale, the record
        # cannot claim less than it wrote.  ``unknown`` keeps its richer
        # reconcile path below.
        rewind = await evaluate_publish_rewind(values, store, force=force_retry)
        if rewind.blocked:
            return success(
                data={
                    "thread_id": thread_id,
                    "status": "skipped",
                    "message": rewind.message,
                    "reason": rewind.reason,
                    "evidence": dict(rewind.evidence),
                }
            )
    if pr_status == "unknown":
        reconciled = await reconcile_unknown_publish(values, request.app.state.graph.store)
        gate = evaluate_unknown_publish_retry(pr_status, force_retry, reconciled)
        if gate is not None:
            # 票 5am：对账确认已发布时，同步 checkpoint publish_result 与账本同形
            # （status=published），避免状态 API / UI 仍显示 unknown。uncertain /
            # requires_force 不写。写失败 best-effort warn，不阻断 gate 返回。
            if gate.get("status") == "reconciled":
                evidence = gate.get("evidence") or {}
                synced_pr: dict[str, Any] = {
                    **(pr if isinstance(pr, dict) else {}),
                    "status": "published",
                    "result_known": True,
                    "reconcile_evidence": dict(evidence),
                }
                post_id = evidence.get("post_id")
                if post_id:
                    synced_pr["post_id"] = post_id
                try:
                    await graph.aupdate_state(
                        config,
                        {"publish_result": synced_pr},
                        as_node=_get_as_node(state),
                    )
                except Exception as e:
                    logger.warning("reconcile publish_result sync failed (non-blocking): %s", e)
            return success(
                data={
                    "thread_id": thread_id,
                    **gate,
                }
            )
        # 显式 force：把人工决定落到 publish_options.force_publish，run_publish
        # 的幂等护栏据此放行（并重新记录本次尝试）。
        await graph.aupdate_state(
            config,
            {
                "publish_options": {
                    **(values.get("publish_options") or {}),
                    "force_publish": True,
                }
            },
            as_node=_get_as_node(state),
        )

    def _emit_retry_event(tid: str, publish_result: dict[str, Any]) -> None:
        bus = EventBusService.get_instance()
        status = publish_result.get("status", "unknown")
        bus.emit(
            EventType.WORKFLOW_AGENT_STARTED,
            thread_id=tid,
            payload={"agent": "publisher", "retry": True},
        )
        bus.emit(
            EventType.WORKFLOW_AGENT_COMPLETED,
            thread_id=tid,
            payload={"agent": "publisher", "status": status, "retry": True},
        )
        bus.emit(
            EventType.WORKFLOW_DATA_UPDATED,
            thread_id=tid,
            payload={"publish_result": publish_result, "retry": True},
        )

    async def _run_publish_retry() -> None:
        # 取租约：见 _run_retry 的同段注释（同一个 helper、同一条规则）。
        async with _execution_lease(thread_id) as lease:
            try:
                if lease.outcome is AcquireOutcome.HELD_BY_LIVE_OWNER:
                    # 同一个理由，代价更高：publisher 是唯一的不可逆节点，第二个
                    # 写者在这里意味着重复发一篇笔记。检查放在 try 内是为了让下面
                    # 的 finally 仍然把 _background_tasks 里那条已完成的条目摘掉。
                    await _record_lease_refusal(
                        thread_id, path="publish-retry", account_id=account_id
                    )
                    return
                snap = await graph.aget_state(config)
                # Read seam: the publish entry hashes copy_content/visual_plan subfields
                # for the publish_id — a ref'd thread must feed it the resolved
                # bodies, not the checkpoint's ref-only view.
                resolved = await resolve_state(
                    getattr(graph, "store", None), thread_id, snap.values
                )
                result = await execute_mainline_publish(
                    resolved, graph.store, operator_id=str(user.get("id") or "")
                )
                publish_result = result["publish_result"]
                # ponytail: 真实 XHS 发布成功只 redirect 到 success 页，post_id 从 URL
                # regex 提取，常为空。用 status=="published" 判成功，非 post_id。
                pub_ok = publish_result.get("status") == "published"
                snap = await graph.aget_state(config)
                # A retry republishes and STOPS — the graph must end in a terminal
                # phase here. Leaving phase=publishing (plus the next node the
                # aupdate_state(as_node=...) write schedules) made /status derive
                # stale/orphan after the retry task exited, even though the DB row
                # said completed/error (observed: failed retry shown as stale).
                terminal_phase = WorkflowPhase.COMPLETED if pub_ok else WorkflowPhase.ERROR
                terminal_updates: dict[str, Any] = {
                    "publish_result": publish_result,
                    "phase": terminal_phase,
                    "error": None if pub_ok else publish_result.get("error"),
                }
                # P0-W4 (F3): the publish attempt consumes an explicit force one
                # shot and returns the cleared options — write them back so the
                # next publish on this thread is guarded again.
                if result.get("publish_options") is not None:
                    terminal_updates["publish_options"] = result["publish_options"]
                await graph.aupdate_state(
                    config,
                    terminal_updates,
                    as_node=_get_as_node(snap),
                )
                await _db_upsert(
                    thread_id,
                    status="completed" if pub_ok else "error",
                    phase=terminal_phase.value,
                    error=None if pub_ok else publish_result.get("error"),
                )
                _emit_retry_event(thread_id, publish_result)
            except Exception:
                logger.exception("publish-retry failed for %s", thread_id)
            finally:
                if _runner._background_tasks.get(thread_id) is asyncio.current_task():
                    _runner._background_tasks.pop(thread_id, None)

    # 领取重试闸门：同 _run_retry 的那一处，在 create_task 之前同步完成。
    if not _runner.claim_retry(thread_id):
        return success(
            data={
                "thread_id": thread_id,
                "status": "skipped",
                "message": "工作流正在运行，无法重试。",
            }
        )
    try:
        task = asyncio.create_task(_run_publish_retry(), name=f"publish-retry-{thread_id}")
    except BaseException:
        _runner.abandon_claim(thread_id)
        raise
    _runner.attach_retry(thread_id, task)
    task.add_done_callback(_on_task_done(thread_id))
    _runner._background_tasks[thread_id] = task

    return success(
        data={
            "thread_id": thread_id,
            "status": "retrying",
            "message": "正在重新发布",
        }
    )
