"""Review gate node implementation - human-in-the-loop checkpoint."""

from __future__ import annotations

import logging
from typing import Any, Literal

from langgraph.store.base import BaseStore
from langgraph.types import interrupt

from backend.agents.nodes._base import NodeResult, _check_cancelled
from backend.services.interrupt_identity import review_interrupt_context
from backend.services.streaming_memory import scan_pulse_memory
from backend.state.enums import ContentStatus, WorkflowPhase
from backend.state.schema import XHSGrowthState

logger = logging.getLogger("xhs_growth.graph.nodes")

# ── 低风险自动放行 ──
# 规则风险评估用，不调 LLM。敏感/违规风险词与高风险类目内联于此，
# 避免新增配置文件。命中即 high，永不自动放行。

_SENSITIVE_WORDS: tuple[str, ...] = (
    "处方",
    "处方药",
    "看病",
    "诊断",
    "治愈",
    "疗效",
    "投资",
    "理财",
    "荐股",
    "保证收益",
    "保本",
    "返利",
    "加微信",
    "加微",
    "私聊",
    "代购",
    "违禁",
    "黄赌毒",
    "色情",
    "赌博",
)

# High-risk niches live in compliance_policy.HIGH_RISK_NICHES (single source).
# 偏敏感但未达 high 的类目（缺免责时升 high，有免责仍 medium）
_MEDIUM_RISK_NICHES: tuple[str, ...] = (
    "母婴",
    "美妆",
    "护肤",
)

_MIN_TITLE_LEN = 5
_MIN_BODY_LEN = 20


def _auto_approve_enabled() -> bool:
    """读 AUTO_APPROVE_LOW_RISK 配置开关，默认 False（安全）。

    system_config 通过 activate_system_config() 推入 os.environ，故此处读 env。
    任何读取异常 → False（fail-safe，绝不误开自动发布）。
    """
    from backend.services.compliance_policy import auto_approve_low_risk_enabled

    return auto_approve_low_risk_enabled()


def _classify_publish_risk(
    state: XHSGrowthState | dict[str, Any],
) -> Literal["low", "medium", "high"]:
    """基于草稿内容特征算发布风险等级（纯规则，不调 LLM）。

    - high：敏感/违规词命中；或高风险类目（医疗/金融等）无免责声明
    - medium：缺图片、标题过短、正文过短、或偏敏感类目
    - low：以上均不满足（有图、标题正文合理、无敏感词、非敏感类目）
    """
    from backend.services.compliance_policy import (
        is_high_risk_niche,
        state_is_blocking,
        state_is_commercial,
    )

    copy = state.get("copy_content") or {}
    visual = state.get("visual_plan") or {}
    niche = state.get("niche") or ""

    # IDProxy-style multimodal gate: a plan that still fails after the
    # designer's one retry is never auto-approved.
    synergy = visual.get("multimodal_synergy")
    if (isinstance(synergy, dict) and synergy.get("passed") is False) or visual.get(
        "synergy_blocked"
    ):
        return "high"

    title = copy.get("selected_title") or ""
    body = copy.get("body_text") or ""
    image_paths = visual.get("image_paths") or []

    text_blob = f"{title}\n{body}"

    # high：commercial / blocking / high-risk niche never auto-approve
    if state_is_commercial(dict(state)) or state_is_blocking(dict(state)):
        return "high"
    if is_high_risk_niche(str(niche)):
        return "high"

    # high：敏感词命中
    for word in _SENSITIVE_WORDS:
        if word in text_blob:
            return "high"

    # medium：缺图片
    if not image_paths:
        return "medium"

    # medium：标题过短
    if len(title) < _MIN_TITLE_LEN:
        return "medium"

    # medium：正文过短
    if len(body) < _MIN_BODY_LEN:
        return "medium"

    # medium：偏敏感类目
    if niche in _MEDIUM_RISK_NICHES:
        return "medium"

    return "low"


def _should_auto_approve(state: XHSGrowthState | dict[str, Any]) -> bool:
    """低风险 + 配置开 → 自动放行。blocking/commercial/高风险垂类永不放行。"""
    from backend.services.compliance_policy import (
        is_high_risk_niche,
        state_is_blocking,
        state_is_commercial,
    )

    as_dict = dict(state)
    if state_is_blocking(as_dict) or state_is_commercial(as_dict):
        return False
    if is_high_risk_niche(str(state.get("niche") or "")):
        return False
    return _classify_publish_risk(state) == "low" and _auto_approve_enabled()


async def review_gate_node(state: XHSGrowthState, *, store: BaseStore) -> dict[str, Any]:
    """Human-in-the-loop review gate — dynamic interrupt() like ripple_gate.

    Flow:
    1. If low-risk + auto_approve_low_risk enabled, auto-approve → PUBLISHING
       (audit trace: human_feedback.source="auto_low_risk"). No interrupt.
    2. Otherwise, interrupt() for human review. On resume, read decision from
       the Command(resume=...) value, write human_feedback, set phase. The
       review_outcome router reads human_feedback.decision to route.

    Decision format (from Command(resume=decision)):
      {"decision": "approved", ...}       → PUBLISHING → evaluator_gate
      {"decision": "needs_revision", ...}  → CREATING → revise_content
      {"decision": "rejected", ...}        → ERROR (terminal)
    """
    _check_cancelled(state)

    rehearsal_report: dict[str, Any] | None = None
    if _should_auto_approve(state):
        from backend.services.rehearsal import rehearsal_allows_auto_approve

        allowed, rehearsal_report = await rehearsal_allows_auto_approve()
        if allowed:
            logger.info("Low-risk draft + auto_approve_low_risk enabled, auto-approving")
            return NodeResult(
                {
                    "human_feedback": {
                        "decision": ContentStatus.APPROVED,
                        "source": "auto_low_risk",
                    },
                    "phase": WorkflowPhase.PUBLISHING,
                },
                "review_gate",
            ).to_dict()
        logger.warning("auto-approve blocked by rehearsal evidence — falling back to human review")

    # 非自动放行 — 暂停等人工审核。gate 字段供 derive_status 识别 awaiting_review。
    interrupt_payload: dict[str, Any] = {
        "gate": "review",
        "interrupt_context": review_interrupt_context(
            thread_id=str(state.get("thread_id") or state.get("session_id") or ""),
            state=state,
        ),
        "review_summary": {
            "title": (state.get("copy_content") or {}).get("selected_title", ""),
            "has_images": bool((state.get("visual_plan") or {}).get("image_paths")),
            "risk": _classify_publish_risk(state),
            "multimodal_synergy": (state.get("visual_plan") or {}).get("multimodal_synergy"),
        },
    }
    pulse = await scan_pulse_memory(state, store)
    if pulse.get("interventions"):
        interrupt_payload["memory_interventions"] = pulse
    if rehearsal_report is not None:
        interrupt_payload["auto_approve_rehearsal"] = rehearsal_report

    decision = interrupt(interrupt_payload)

    # decision 来自 submit_review 的 Command(resume=...)，是 ReviewDecision.model_dump()。
    # review_outcome 路由读 human_feedback.decision，故此处写入 state。
    raw_decision: Any = ContentStatus.REJECTED
    if decision and isinstance(decision, dict):
        raw_decision = decision.get("decision", ContentStatus.REJECTED)

    if raw_decision == ContentStatus.APPROVED or raw_decision == "approved":
        phase = WorkflowPhase.PUBLISHING
    elif raw_decision == ContentStatus.NEEDS_REVISION or raw_decision == "needs_revision":
        phase = WorkflowPhase.CREATING
    else:
        phase = WorkflowPhase.ERROR

    human_feedback = decision if isinstance(decision, dict) else {"decision": raw_decision}
    updates: dict[str, Any] = {"human_feedback": human_feedback, "phase": phase}

    edited_body = str(human_feedback.get("edited_body") or "")
    edited_title = str(human_feedback.get("edited_title") or "")
    if edited_body or edited_title:
        from backend.agents.nodes.revise_content import _learn_port_edits

        await _learn_port_edits(state, human_feedback, store)
        copy_content = dict(state.get("copy_content") or {})
        if edited_title:
            copy_content["selected_title"] = edited_title
        if edited_body:
            copy_content["body_text"] = edited_body
        updates["copy_content"] = copy_content

    return NodeResult(updates, "review_gate").to_dict()
