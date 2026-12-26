"""小红书互动工具。

本模块仅提供人工审核后的单次、显式调用（manual-only）工具。调用前必须由
操作员确认目标账号、目标内容和待发送文本；这些工具不会被工作流 agent
调度、轮询或自动触发。票 5f 起它们经 ``xhs.comment_reply`` / ``xhs.dm_send``
在 Tool Gateway 注册（注册即可达，见迁移文档 §7.1）—— 可达不等于自动触发：
冷启动外发仍被 §7.2 的逐条审批闸门拦着。
"""

from __future__ import annotations

import logging
import os
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from langchain_core.tools import tool

from backend.services.distribution_contracts import FanProfile, FanRelationStore, build_icebreaker
from backend.services.reply_guard import guard_reply_if_enabled
from backend.tools.runtime.models import DomainOutcome

if TYPE_CHECKING:
    from backend.services.dm_uplift import DmAssessment
    from backend.services.reply_guard import ReplyGuardReport
    from backend.services.xhs_effect_ledger import EngagementApproval
    from backend.services.xhs_engagement import XHSEngagement

logger = logging.getLogger("xhs_growth.tools.engagement")

_SENT = "sent"
#: Verdict for a reply the outgoing guard refused to send (ledger #59/#94).
_BLOCKED = "blocked"
_REPLY_GUARD_ERROR_CODE = "reply_guard"
#: Verdict for a DM stopped by the JevAct hand-off gate (ledger #55).
_JEV_GATE_ERROR_CODE = "jev_gate"
#: Verdicts for a DM the quota allocator refused to send (ledger #44).
_DM_UPLIFT_ERROR_CODE = "dm_uplift_blocked"
_DM_QUOTA_ERROR_CODE = "dm_quota_preserved"

_FAN_RELATION_STORE: FanRelationStore | None = None


def _fan_relation_store() -> FanRelationStore:
    """Return the process-local fan memory, optionally backed by a JSON snapshot."""

    global _FAN_RELATION_STORE
    if _FAN_RELATION_STORE is None:
        _FAN_RELATION_STORE = FanRelationStore(os.getenv("XHS_FAN_RELATION_PATH") or None)
    return _FAN_RELATION_STORE


def reset_fan_relation_store() -> None:
    """Clear the process-local store; tests use this between isolated cases."""

    global _FAN_RELATION_STORE
    _FAN_RELATION_STORE = None


def suggest_icebreaker(user_id: str, topic: str = "") -> str:
    """Return a deterministic opener for a known fan, or an empty string."""

    profile = _fan_relation_store().get(user_id)
    return build_icebreaker(profile, topic) if profile is not None else ""


def _result_or_outcome(payload: dict[str, Any]) -> dict[str, Any]:
    """``sent`` 返回结果字典；其余判决一律作为 ``DomainOutcome`` 上报。

    与 ``backend/tools/xhs/publisher.py`` 同一条规则：平台层给出的结论
    （拒发、失败、或"提交了但结果不明"）是**答案**，不是抖动 —— 作为
    DomainOutcome 上报，Gateway 标 ``error_kind=domain`` 且永不自动重试。
    例外在工具层继续向上传（不做第二归一化站点）。
    """
    if str(payload.get("status") or "") == _SENT:
        return payload
    verdict = {str(key): value for key, value in payload.items() if str(key).isidentifier()}
    verdict.pop("reason", None)  # the positional argument owns that name
    raise DomainOutcome(
        str(payload.get("error") or payload.get("status") or "engagement rejected"),
        **verdict,
    )


def _get_engagement(
    cdp_endpoint: str = "", account_id: str = "", *, inside_capability: bool = False
) -> XHSEngagement:
    """获取 XHSEngagement 实例。

    ``inside_capability`` 是票 5av 的重入标记：这两个 ``@tool`` 是
    ``xhs.comment_reply`` / ``xhs.dm_send`` 的 capability 实现，正常由 Tool
    Gateway 调起 —— 外层那次调用已经是 Gateway 调用，因此服务层拿到这个实例时
    不再嵌套调用 Gateway（嵌套会等自己的 ``max_concurrency=1`` 名额而死锁）。
    """
    from backend.config.settings import Settings
    from backend.services.xhs_engagement import XHSEngagement

    settings = Settings()
    return XHSEngagement(
        cookie="",
        headless=False,
        cdp_endpoint=cdp_endpoint or settings.platform.cdp_endpoint,
        account_id=account_id,
        inside_capability=inside_capability,
    )


async def _resolve_engagement_cdp_endpoint(account_id: str) -> str:
    """Prefer the dedicated Chrome endpoint bound to the selected account."""
    from backend.config.settings import Settings

    settings = Settings()
    endpoint = settings.platform.cdp_endpoint.strip()
    account_id = account_id.strip()
    if account_id:
        try:
            from backend.db.accounts import get_account_cdp_endpoint

            account_endpoint = (await get_account_cdp_endpoint(account_id)).strip()
            if account_endpoint:
                endpoint = account_endpoint
        except Exception as exc:
            logger.warning("无法解析账号 %s 的互动 CDP endpoint: %s", account_id, exc)
    return endpoint


def _build_approval(
    approved_by: str = "", approved_at: str = "", thread_id: str = ""
) -> EngagementApproval | None:
    """把工具参数拼成 §7.2 审批记录；三者全空 = 无逐条审批（入站应答常态）。

    只给了部分字段就抛 ``ValueError``：半条审批记录是那个自声明 bool 换了个
    形状，宁可炸在构造里也不让它进账本。
    """
    parts = [
        str(approved_by or "").strip(),
        str(approved_at or "").strip(),
        str(thread_id or "").strip(),
    ]
    if not any(parts):
        return None
    if not all(parts):
        raise ValueError("审批记录三件套（approved_by/approved_at/thread_id）要么全给，要么全不给")
    from backend.services.xhs_effect_ledger import EngagementApproval

    return EngagementApproval(thread_id=parts[2], approved_by=parts[0], approved_at=parts[1])


def _reply_guard_blocked(guard: ReplyGuardReport, **target: Any) -> dict[str, Any]:
    """Report a refused outbound reply as a domain verdict, never a plain dict.

    与 ``_result_or_outcome`` 同一条规则：拒绝是**答案**，不是平台抖动，
    因此作为 ``DomainOutcome`` 上报（``error_kind=domain``、永不自动重试），
    把护栏报告原样带给调用方。
    """
    return _result_or_outcome(
        {
            **target,
            "reply": guard.original_text,
            "status": _BLOCKED,
            "success": False,
            "error_code": _REPLY_GUARD_ERROR_CODE,
            "error": f"出站话术护栏拦截: {'; '.join(guard.reasons) or 'unknown'}",
            "reply_guard": guard.as_dict(),
        }
    )


def _dm_uplift_blocked(assessment: DmAssessment, **target: Any) -> dict[str, Any]:
    """Report a DM held back by the quota allocator as a domain verdict.

    与 ``_reply_guard_blocked`` 同一条规则：拒绝是**答案**，不是平台抖动。
    配额与因果分层的报告随判决一起回传，便于操作员改走私信以外的路径
    （公开评论回复），而不是重试同一条被拒的私信。
    """
    hostile = bool(assessment.hostility)
    return _result_or_outcome(
        {
            **target,
            "reply": "",
            "status": _BLOCKED,
            "success": False,
            "error_code": _DM_UPLIFT_ERROR_CODE if hostile else _DM_QUOTA_ERROR_CODE,
            "error": (f"私信配额按因果增益保留: {assessment.stratum.value}（{assessment.action}）"),
            "hint": "silent_block" if hostile else "public_reply_only",
            "dm_uplift": assessment.as_dict(),
        }
    )


def _jev_blocked(report: Any, **target: Any) -> dict[str, Any]:
    """Report a DM stopped by the JevAct hand-off gate as a domain verdict.

    与 ``_reply_guard_blocked`` 同一条规则：拒绝是**答案**，不是平台抖动。
    报告随判决回传，操作员能看到是哪几个是非题未通过（缺槽位/外链/未核实
    报价/越权承诺），而不是只看到一句"发送失败"。
    """
    return _result_or_outcome(
        {
            **target,
            "reply": "",
            "status": _BLOCKED,
            "success": False,
            "error_code": _JEV_GATE_ERROR_CODE,
            "error": f"JevAct 交接门拦截: {'; '.join(report.reasons) or 'unknown'}",
            "jev_gate": report.as_dict(),
        }
    )


@tool
async def comment_replier(
    comment_id: str,
    post_id: str,
    reply_content: str,
    account_id: str = "",
    approved_by: str = "",
    approved_at: str = "",
    thread_id: str = "",
) -> dict[str, Any]:
    """人工确认后回复一条小红书评论（manual-only）。

    仅允许操作员在核对目标和回复内容后显式调用；不会由工作流 agent 自动触发。
    审批三件套（approved_by/approved_at/thread_id）随调用传入并写进 Effect
    账本的 intent 行（§5.1/§7.2）—— 与旧的 ``human_confirmed`` bool 不同，
    它记录的是**谁**批的，而不是调用方自称批过。

    Args:
        comment_id: 评论 ID
        post_id: 笔记 ID
        reply_content: 回复内容
        approved_by: 审批人标识（与 approved_at/thread_id 同给或同缺）
        approved_at: 审批时刻（ISO 8601）
        thread_id: 审批所对应的会话/工单 ID

    Returns:
        仅 ``status == "sent"``：结果字典（``status``、``success``、
        ``error_code``、``receipt_id``（仅平台回显，无则空）、``receipt_source``、
        ``verified``、``retryable``、``correlation_id``）以及本次请求的目标回显。

    Raises:
        DomainOutcome: 平台层给出了非 sent 的结论（拒发、失败、或"提交了但
            结果不明"）。结论作为**答案**上报（``ToolResult.domain`` 带全量
            判决字段），Gateway 不会自动重试 —— 与 ``publisher.xhs_publisher``
            同一条规则。
        Exception: 平台层抛出的异常**原样向上传**。这里不再把异常归一化成
            ``{"success": False}`` 字典 —— 那会让调用方看到"一次成功的调用"，
            从而分不清"没发出去"和"发了但答复丢了"。归一化只在 Tool Gateway
            一个归属地（见 ``backend/tools/xhs/publisher.py`` 的同一条规则）。
    """
    logger.info(f"Replying to comment: {comment_id}")

    approval = _build_approval(approved_by, approved_at, thread_id)
    guard = guard_reply_if_enabled(reply_content)
    if guard.blocked:
        return _reply_guard_blocked(guard, comment_id=comment_id, post_id=post_id)
    outbound = guard.text if guard.checked else reply_content
    engagement = _get_engagement(
        cdp_endpoint=await _resolve_engagement_cdp_endpoint(account_id),
        account_id=account_id,
        inside_capability=True,
    )
    try:
        verdict = await engagement.reply_to_comment(
            note_id=post_id,
            comment_id=comment_id,
            reply_content=outbound,
            approval=approval,
        )
    finally:
        await engagement.close()

    result = {
        "comment_id": comment_id,
        "post_id": post_id,
        "reply": outbound,
        **verdict,
    }
    if guard.checked:
        result["reply_guard"] = guard.as_dict()
    return _result_or_outcome(result)


@tool
async def dm_handler(
    message_id: str,
    sender_id: str,
    reply_content: str,
    account_id: str = "",
    approved_by: str = "",
    approved_at: str = "",
    thread_id: str = "",
    qualification_state: dict[str, Any] | None = None,
    known_prices: list[float] | None = None,
    sender_nickname: str = "",
    fan_interests: list[str] | None = None,
    fan_stage: str = "returning",
    fan_topic: str = "",
    inbound_message: str = "",
    jev_logprobs: list[dict[str, Any]] | None = None,
    two_hop_keyword: str = "档期",
) -> dict[str, Any]:
    """人工确认后发送一条小红书私信（manual-only）。

    仅允许操作员在核对收件人和消息内容后显式调用；不会由工作流 agent 自动触发。
    默认仅可回复未读/入站白名单内的用户；冷启动新建私信需账号策略开启 +
    逐条人工审批记录（§7.2：approved_by/approved_at/thread_id，取代旧的
    ``human_confirmed`` 自声明 bool）。

    Args:
        message_id: 入站消息 ID（原样回显，不是本次发送的回执）
        sender_id: 发送者用户 ID
        reply_content: 回复内容
        approved_by: 审批人标识（冷启动必给；与 approved_at/thread_id 同给或同缺）
        approved_at: 审批时刻（ISO 8601）
        thread_id: 审批所对应的会话/工单 ID
        qualification_state: 可选的五槽位资格状态（日期/租期/车型/预算/区域）
        known_prices: 已知报价；用于拦截未经授权的报价
        sender_nickname: 可选粉丝昵称，用于关系记忆与破冰文案
        fan_interests: 可选粉丝兴趣标签，用于关系记忆与破冰文案
        fan_stage: 粉丝阶段（new/returning/vip）
        fan_topic: 可选话题，用于生成破冰文案
        inbound_message: 可选入站原文；开启私信配额分配时用于判断意图与敌意
            （不给也能工作，只是证据更薄、不做拦截）
        jev_logprobs: 可选的单次前向探测结果（``[{"question_id", "yes_logprob",
            "no_logprob"}]``）；开启 JevAct 门时覆盖本地确定性答案，交给契约按
            概率阈值判定
        two_hop_keyword: 开启两跳私信漏斗时使用的引导关键词（默认「档期」）

    Returns:
        仅 ``status == "sent"``：结果字典（``status``、``success``、
        ``error_code``、``receipt_id``（仅平台回显，无则空）、``receipt_source``、
        ``verified``（私信暂无读回，恒为 False）、``retryable``、
        ``correlation_id``）以及本次请求的目标回显。

    Raises:
        DomainOutcome: 非 sent 的平台结论，同 ``comment_replier``。
        Exception: 平台层异常原样向上传，理由同 ``comment_replier``。

    注意 ``status == "sent"`` 的含义是"提交动作已发出且没有反证"，不是"平台已
    确认送达"；后者要等读回能力（见 docs/tool-gateway-engagement-migration.md §5.3）。
    """
    logger.info(f"Handling DM from: {sender_id}")

    from backend.services.dm_qualification import QualificationFSM
    from backend.services.dm_uplift import assess_dm_if_enabled

    approval = _build_approval(approved_by, approved_at, thread_id)
    qualification = (
        QualificationFSM.from_dict(qualification_state) if qualification_state is not None else None
    )
    guard = guard_reply_if_enabled(reply_content)
    if guard.blocked:
        return _reply_guard_blocked(guard, message_id=message_id, sender_id=sender_id)
    outbound = guard.text if guard.checked else reply_content
    # Ledger #43-48 (opt-in): strip off-platform contacts and route the answer
    # into the in-app two-hop funnel (pinned image + keyword DM).
    from backend.services.dm_two_hop import apply_dm_two_hop

    two_hop = apply_dm_two_hop(outbound, keyword=two_hop_keyword)
    outbound = two_hop.reply
    assessment = assess_dm_if_enabled(
        inbound_message=inbound_message,
        qualification=qualification,
        fan_stage=fan_stage,
        fan_interests=fan_interests,
        known_prices=known_prices,
    )
    if assessment is not None and assessment.evidence_sufficient and not assessment.may_send:
        return _dm_uplift_blocked(assessment, message_id=message_id, sender_id=sender_id)
    # Ledger #55 (opt-in): the deterministic yes/no hand-off gate runs before
    # the browser opens. A qualification hand-off must have the five slots and
    # the outbound must not leak contact/link/price/commitment; the report is
    # returned with the result either way.
    from backend.services.jev_gate import evaluate_dm_handoff

    jev = evaluate_dm_handoff(
        reply=outbound,
        qualification=qualification,
        known_prices=known_prices,
        account_id=account_id,
        logprobs=jev_logprobs,
    )
    if jev.blocked:
        return _jev_blocked(jev, message_id=message_id, sender_id=sender_id)
    engagement = _get_engagement(
        cdp_endpoint=await _resolve_engagement_cdp_endpoint(account_id),
        account_id=account_id,
        inside_capability=True,
    )
    try:
        verdict = await engagement.send_dm(
            target_user_id=sender_id,
            message=outbound,
            approval=approval,
            qualification=qualification,
            known_prices=tuple(known_prices or ()),
        )
    finally:
        await engagement.close()

    payload = {
        "message_id": message_id,
        "sender_id": sender_id,
        "reply": outbound,
        **verdict,
    }
    if guard.checked:
        payload["reply_guard"] = guard.as_dict()
    if assessment is not None:
        payload["dm_uplift"] = assessment.as_dict()
    if jev.checked:
        payload["jev_gate"] = jev.as_dict()
    if two_hop.checked:
        payload["two_hop"] = two_hop.as_dict()
    result = _result_or_outcome(payload)
    return _remember_fan_for_result(
        result,
        sender_id,
        nickname=sender_nickname,
        interests=fan_interests,
        stage=fan_stage,
        topic=fan_topic,
    )


def _remember_fan(
    sender_id: str,
    *,
    nickname: str = "",
    interests: list[str] | None = None,
    stage: str = "returning",
    topic: str = "",
) -> tuple[dict[str, Any] | None, str]:
    """Best-effort fan-memory update after a successful DM.

    Fan memory is an operator aid: a corrupted snapshot must never turn a
    successfully sent DM into a failed tool call.
    """

    if not sender_id.strip():
        return None, ""
    try:
        profile = _fan_relation_store().upsert(
            FanProfile(
                user_id=sender_id,
                nickname=nickname,
                interests=list(interests or []),
                stage=stage or "returning",
                last_interaction=datetime.now(UTC),
                interaction_count=1,
            )
        )
        return profile.as_dict(), build_icebreaker(profile, topic)
    except Exception as exc:  # noqa: BLE001 - relationship memory is best-effort
        logger.debug("fan relation update failed for %s: %s", sender_id, exc)
        return None, ""


def _remember_fan_for_result(
    result: dict[str, Any],
    sender_id: str,
    *,
    nickname: str,
    interests: list[str] | None,
    stage: str,
    topic: str,
) -> dict[str, Any]:
    profile, icebreaker = _remember_fan(
        sender_id,
        nickname=nickname,
        interests=interests,
        stage=stage,
        topic=topic,
    )
    if profile is not None:
        result["fan_profile"] = profile
        result["icebreaker"] = icebreaker
    return result


@tool
async def escalation_flagger(
    content: str,
    reason: str = "",
    severity: str = "medium",
) -> dict[str, Any]:
    """人工审核后标记需要处理的互动（manual-only）。

    仅允许操作员显式发起，供人工审核流程记录升级事项；不会由工作流 agent 自动触发。

    Args:
        content: 需要标记的内容
        reason: 标记原因
        severity: 严重程度 (low/medium/high)

    Returns:
        标记结果: escalated_id, notification_sent
    """
    logger.info(f"Escalating content: {reason}")

    import time

    escalated_id = f"esc_{int(time.time())}"

    result = {
        "escalated": True,
        "escalated_id": escalated_id,
        "content": content,
        "reason": reason,
        "severity": severity,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "status": "pending_review",
    }

    from backend.config.settings import Settings

    settings = Settings()
    if settings.notification.webhook_url:
        try:
            import httpx

            async with httpx.AsyncClient() as client:
                await client.post(
                    settings.notification.webhook_url,
                    json={
                        "type": "escalation",
                        "data": result,
                    },
                )
                result["notification_sent"] = True
        except Exception as e:
            logger.warning(f"发送通知失败: {e}")
            result["notification_sent"] = False
    else:
        result["notification_sent"] = False

    return result


@tool
async def fetch_pending_comments(
    post_id: str, limit: int = 20, account_id: str = ""
) -> list[dict[str, Any]]:
    """人工审核时获取待回复评论（manual-only）。

    必须由操作员明确发起，且结果只能用于人工审核；不会被工作流 agent 自动轮询或调度。

    **空列表只表示一件事：读到了，确实没有评论。** 读失败一律抛出。这条规则是
    后来补上的，它修的是一个比"异常信息不好看"严重得多的问题：以前这个工具用
    ``XHSClient()``（不带 cookie，``can_read`` 恒为 False）去读，``get_comments``
    在 ``_http is None`` 时**不抛异常、直接返回 ``[]``**，于是它**永远**返回空列表
    —— 一个审核队列的工具恒定回答"没有待办"，而真正的评论一条都没读过。

    Args:
        post_id: 笔记 ID
        limit: 获取数量
        account_id: 用哪个账号的身份读；空 = 部署级凭据（与 trending 侧同一口径）

    Returns:
        评论列表。

    Raises:
        XHSAuthError: 没有可用 cookie。空列表会把它说成"没有待办"，所以在这里停下。
        Exception: 平台层异常原样上抛（``comment_replier`` 同一条规则）。
    """
    from backend.services.xhs_client import client_for_account, require_readable

    logger.info(f"Fetching comments for post: {post_id}")

    client = await client_for_account(account_id)
    try:
        # Inside the ``try`` so the ``finally`` below still closes the client
        # when the guard refuses: the client was already built, and building it
        # may have opened a connection.
        require_readable(client, "fetch_pending_comments")
        comments = await client.get_comments(post_id=post_id, limit=limit)

        rows = [
            {
                "comment_id": c.comment_id,
                "post_id": c.post_id,
                "user_name": c.user_name,
                "user_id": c.user_id,
                "content": c.content,
                "like_count": c.like_count,
                "created_at": c.created_at,
            }
            for c in comments
        ]
        from backend.services.affective_threads import (
            affective_thread_enabled,
            build_thread_contexts,
        )

        if not affective_thread_enabled():
            return rows
        contexts = build_thread_contexts(
            [
                {
                    "comment_id": c.comment_id,
                    "user_name": c.user_name,
                    "content": c.content,
                    "reply_to": c.is_reply,
                }
                for c in comments
            ]
        )
        enriched: list[dict[str, Any]] = []
        for row, comment in zip(rows, comments, strict=True):
            context = contexts.get(comment.comment_id)
            if context is not None:
                row["thread_context"] = context
            enriched.append(row)
        return enriched

    finally:
        await client.close()
