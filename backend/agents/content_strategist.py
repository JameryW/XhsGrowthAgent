"""Content Strategist agent — selects topics and plans content, with Ripple spread prediction.

P1b-S4 迁移第三个销号 agent（consumer-map §六.3）：performance_insights
recall 走 S2 管线（RetrievalResult.mode 降级信号 + kind=context 事件面），
prompt 组装走 ContextCompiler.compile_prompt（YAML 分段 schema，
`<!-- ctx:l4_memory -->` 标记替代 {memory_context} 占位符）。三个拼装点
（主 prompt / 漂移纠偏 retry / 低传播 retry）各自以对应 L4 文本编译；
`{ripple_context}` 占位符按 consumer-map 暂保留 post-render .replace
（P1b 不动）。分段等价口径（info.md D3'）：L0 policy 文本逐字不变，
L4 段内容集合与迁移前相等（层序渲染到 L0 尾部）。

P1d-S1：主调用点 + 主题漂移纠偏迁到 ``_llm_structured`` +
``ContentPlanOutput``（validator ``_topic_within_candidates``，
``accept_last_valid=True``，标志位由 validator 自己置）。
P1d-S2b：低传播重生成（第三个拼装点）随之迁入，S1 的 `_llm_ainvoke` +
`_parse_json_response` 残留清零。
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any, cast

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.store.base import BaseStore

from backend.agents.base import BaseAgent
from backend.config.models import TaskType
from backend.config.settings import Settings
from backend.context.compiler import ContextCompiler
from backend.context.models import (
    ContextItem,
    PromptLayer,
    RetrievalMode,
    RetrievalResult,
    RunContext,
    require_niche,
)
from backend.context.retrieval import RecallRequest, recall_namespaces
from backend.memory.hy.recall import decorate_hy_recall, format_hy_section, recall_hy_memory
from backend.models.outputs import ContentPlanOutput, normalize_content_plan
from backend.services.conflicting_claims import format_conflicts
from backend.services.evidence_descriptor import format_evidence_block
from backend.services.intent_flow import (
    IntentBranch,
    classify_intent,
    intent_directive,
    intent_flow_enabled,
)
from backend.state.enums import WorkflowPhase
from backend.state.schema import XHSGrowthState
from backend.tools.runtime.models import ErrorKind, ToolResult

logger = logging.getLogger("xhs_growth.agents.content_strategist")

_compiler = ContextCompiler()

# Ripple workflow wait timeout (seconds). Real jobs commonly exceed 900s.
_DEFAULT_RIPPLE_TIMEOUT = 1800


@dataclass(frozen=True)
class _RippleCall:
    """One Ripple capability call, read in the terms the call sites branch on.

    Ripple answers in a vocabulary of its own — a prediction, or "still
    running, job id X", or "service unavailable" — and both call sites (the
    blocking path in :meth:`execute` and the background task) have to read it
    the same way. Reading it *once*, here, is what retires the marker the old
    code used: success was recognised by the **absence** of a
    ``"ripple_reason"`` key, so the meaning lived in a missing key and every
    site re-derived it (and one of them got it wrong — a zeroed fallback body
    read as a genuine forecast).
    """

    data: dict[str, Any] = field(default_factory=dict)
    """The body to store, already in the shape callers store it."""
    reason: str = ""
    """``""`` when ok; otherwise ``timeout`` / ``unavailable`` / ``skipped``."""
    job_id: str = ""
    """The simulation id, on success *and* on timeout (``""`` if unknown)."""

    @property
    def ok(self) -> bool:
        """Whether a body came back.

        Derived from ``data`` rather than stored beside it: a call that
        produced a body succeeded and there is no third state, so a field of
        its own could only ever disagree with the payload it describes.
        Failure is what you get by naming a reason, which is the safe default.
        """
        return bool(self.data)

    @classmethod
    def read(cls, result: ToolResult, *, body_key: str) -> _RippleCall:
        """Read one Gateway result in Ripple's terms.

        Everything that is not a usable body reads as a failure, and the two
        failures the caller can act on differently are told apart by the
        runtime's own vocabulary rather than by inspecting strings: a domain
        outcome with ``reason="timeout"`` carries a job id worth cancelling or
        resuming, while everything else (degraded service, Gateway timeout,
        tool exception) leaves nothing to recover.
        """
        if result.ok:
            envelope = result.value if isinstance(result.value, Mapping) else {}
            body = envelope.get(body_key)
            if isinstance(body, Mapping) and body:
                return cls(data=dict(body), job_id=str(envelope.get("ripple_job_id", "")))
            # A call that succeeded at producing no body is not a prediction.
            return cls(reason="unavailable")
        if result.error_kind is ErrorKind.DOMAIN and result.domain.get("reason") == "timeout":
            return cls(reason="timeout", job_id=str(result.domain.get("ripple_job_id", "")))
        return cls(reason="unavailable")


async def _recall_insights(
    store: BaseStore | None, account_id: str, thread_id: str
) -> RetrievalResult:
    """performance_insights recall through the S2 pipeline (D6').

    Same namespace / query / limit as the pre-migration ``_recall_memory``
    call; a store failure now degrades with an explicit ``mode`` instead of
    silently returning ``[]``, and — with a ``thread_id`` — lands in the
    workflow_events tier as ``kind="context"``.
    """
    if store is None:
        return RetrievalResult(
            namespace="performance_insights",
            mode=RetrievalMode.DEGRADED,
            error="store_unavailable",
        )
    results = await recall_namespaces(
        store,
        account_id=account_id,
        requests=[
            RecallRequest(namespace="performance_insights", query="content strategy", limit=5)
        ],
        thread_id=thread_id,
        emit_events=True,
    )
    return results["performance_insights"]


def _format_memory_context(result: RetrievalResult) -> str:
    """L4 text, format identical to the pre-migration block (分段等价)."""
    if result.mode is RetrievalMode.HIT and result.items:
        text = "\n历史表现洞察：\n"
        for item in result.items:
            text += f"- {item.body}\n"
        return text
    return ""


class ContentStrategistAgent(BaseAgent):
    task_type = TaskType.STRATEGY
    agent_name = "content_strategist"
    prompt_file = "content_strategist.yaml"
    tool_capabilities = (
        "analysis.topic_scorer",
        "ripple.predict_spread",
        "ripple.validate_pmf",
    )
    # Per-execute cache of TimePop recommendations keyed by candidate topic.
    _topic_time_slots: dict[str, list[dict[str, Any]]] = {}

    async def execute(self, state: XHSGrowthState, store: BaseStore) -> dict[str, Any]:
        self._reset_llm_perf()
        account_id = state.get("account_id", "default")
        thread_id = state.get("session_id")

        # ── Creative Memory: 读取 ──
        from backend.memory.creative import CreativeMemory

        cm = CreativeMemory(account_id, store=store)
        niche = require_niche(state)
        # 4 independent read-only recalls with disjoint sources → one
        # concurrent wave instead of 4 serial ones. CreativeMemory recalls
        # swallow their own exceptions internally; the pipeline recall carries
        # explicit degradation modes (same arity as pre-migration: 3 cm
        # recalls + 1 batched-ns pipeline helper).
        # hy-memory 画像召回与这 4 个并发：ensure_future 建 task 立即开跑，
        # 本 gather 保持 4-awaitable 形状（既有测试以该形状钉并发契约）。
        # 功能关闭时 recall_hy_memory 立即返回 EMPTY，零成本。
        hy_recall_task = asyncio.ensure_future(
            recall_hy_memory(
                f"{niche} 受众偏好 内容策略 历史经验",
                account_id=account_id,
                scene="chat",
                thread_id=str(thread_id or ""),
            )
        )
        styles, plays, benchmark, insights_result = await asyncio.gather(
            cm.recall_style(query=f"content strategy {niche}"),
            cm.recall_plays(condition="content strategy", niche=niche),
            cm.recall_benchmark(niche),
            _recall_insights(store, account_id, str(thread_id or "")),
        )
        hy_chat = await hy_recall_task
        # 台账 #49：把学到的逐字改稿挂到画像事实下（开关默认关，关时返回原对象）。
        hy_chat = await decorate_hy_recall(hy_chat, account_id=account_id, store=store)
        memory_context = _format_memory_context(insights_result)
        hy_section = format_hy_section([hy_chat])
        if hy_section:
            memory_context += f"\n{hy_section}"

        # 拼接 creative memory 上下文
        creative_ctx = cm.build_creative_context(styles, plays, [], benchmark)
        if creative_ctx:
            memory_context += f"\n{creative_ctx}"

        # 创作者中心导入数据建议（trend 模式选题策略）
        try:
            from backend.services.creator_stats.suggestions import build_mode_creative_context

            stats_ctx = await build_mode_creative_context(account_id, "trend", store=store)
            if stats_ctx:
                memory_context += f"\n{stats_ctx}"
        except Exception as e:
            logger.debug("creator_stats suggestions skipped: %s", e)

        # 先用基础 prompt 生成初版策略（暂无 Ripple 数据）。topic 打分在下方
        # 追加进 L4 文本后才编译——旧路径在此处的首次 _build_system_prompt 构建是
        # 死代码（构建结果立即被 104 行重建覆盖），迁移后不再保留。
        trend_data: dict[str, Any] = cast(dict[str, Any], state.get("trend_data", {}))

        # User-provided topic override. Stored in state["topic"] by /workflow/start
        # but previously dead data — no agent read it, and the drift-guard below
        # actively pulled the LLM back to the trend candidate set. When set, the
        # user's topic becomes the selection core; trend data degrades to a
        # "borrow momentum / angle reference" and the candidate-set guard is skipped.
        user_topic = str(state.get("topic") or "").strip()

        # ponytail: 对候选话题打分（topic_scorer 已注册但此前从未调用——死代码）
        # 评分结果拼入 extra_context，让 LLM 基于热度/增长/竞争度选话题。
        # topic_scorer 现在会因**读不到平台**而失败（以前它会回一个 heat_score=50
        # 的假分数）。这里逐条跳过并记日志，绝不把"没读到"写成"分数是 50"。
        # account_id 传原始值：空 = 用部署级凭据，不要拿本地那个 "default"
        # 兜底值去冒充账号（它只是 CreativeMemory 的键）。
        history_records = await self._recent_published_notes(store, account_id)
        history_titles = [
            title for record in history_records if (title := self._record_title(record))
        ]
        self._topic_time_slots = {}
        topic_scores_ctx = await self._score_trend_topics(
            trend_data,
            niche,
            account_id=str(state.get("account_id") or ""),
            history_titles=history_titles,
            history_records=history_records,
        )
        if topic_scores_ctx:
            memory_context += f"\n{topic_scores_ctx}"
        # When the user pinned a topic, inject the user-topic branch so the
        # hard constraint (select from trend candidates) is lifted for this turn.
        if user_topic:
            memory_context = (
                f"\n【用户指定主题】{user_topic}"
                "\n用户已明确指定选题主题。selected_topic 必须围绕该用户主题为核心，"
                "趋势数据仅作为借势角度与热点参考，不得用候选话题替换用户主题。" + memory_context
            )
        system_prompt = self._compile_system_prompt(
            state,
            thread_id=str(thread_id or ""),
            account_id=account_id,
            niche=niche,
            l4_extra=memory_context,
        )
        system_prompt = system_prompt.replace("{ripple_context}", "")

        user_msg = f"""趋势数据：{trend_data}
账号定位：{account_id}
垂类赛道：{niche}
用户指定主题：{user_topic or "（未指定，从趋势候选中选取）"}
历史表现洞察：{memory_context}"""
        raw_evidence = trend_data.get("tool_evidence")
        evidence_block = (
            format_evidence_block(raw_evidence) if isinstance(raw_evidence, Mapping) else ""
        )
        if evidence_block:
            user_msg = f"{user_msg}\n\n{evidence_block}"
        conflicts = trend_data.get("conflicting_claims")
        if isinstance(conflicts, list) and conflicts:
            user_msg = f"{user_msg}\n\n{format_conflicts(conflicts)}"

        # 主题漂移防护（P1d）：从手写的"重生成分支"改为 semantic validator。
        # 候选为空时不判（prompt 已指示输出空）；用户指定主题时不判——用户主题是
        # selected_topic 的核心，不在候选集是预期而非漂移。
        #
        # accept_last_valid=True 保留了旧实现的口径：纠偏是**建议性**的，重试两次
        # （旧实现只重试一次）后仍漂移就照收，并用 topic_revised 如实记录。这里若
        # 取默认的 fail-fast，等于把"候选集是偏好"悄悄改成"候选集是硬约束"——一个
        # 固执的模型就能让整个节点失败，而这是本片不做的事。
        candidates = self._extract_candidate_topics(trend_data)
        intent = classify_intent(" ".join([user_topic or "", niche, *candidates[:3]]))
        if intent_flow_enabled() and intent.branch is not IntentBranch.GENERAL:
            user_msg = f"{user_msg}\n\n{intent_directive(intent)}"
        if user_topic:
            logger.info(
                f"user topic override active: '{user_topic}' — skipping candidate-set drift guard"
            )
        topic_revised = False

        def _topic_within_candidates(plan: ContentPlanOutput) -> str | None:
            """拒收漂移的主题，并给出模型下一次必须遵守的约束。

            标志位在这里置，而不是在调用点从结果反推：只有 validator 知道这次
            拒收是因为主题漂移（而不是某个字段写错），所以只有它能诚实地记录它。
            """
            nonlocal topic_revised
            if user_topic or not candidates:
                return None
            if plan.selected_topic in candidates:
                return None
            topic_revised = True
            logger.info(f"selected_topic '{plan.selected_topic}' 不在候选集，触发纠偏重试")
            return (
                f"selected_topic='{plan.selected_topic}' 不在候选话题内。"
                f"候选话题为：{candidates}。必须从中选取一个，不得自创或改写措辞。"
            )

        output = await self._llm_structured(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_msg),
            ],
            ContentPlanOutput,
            validator=_topic_within_candidates,
            accept_last_valid=True,
        )
        content_plan = normalize_content_plan(output)
        if intent_flow_enabled():
            content_plan["intent_branch"] = intent.branch.value
        if topic_revised:
            content_plan["topic_revised"] = True
        selected_slots = self._topic_time_slots.get(str(content_plan.get("selected_topic") or ""))
        if selected_slots:
            content_plan["recommended_posting_slot"] = dict(selected_slots[0])
            content_plan["recommended_posting_slots"] = [dict(slot) for slot in selected_slots[:3]]

        # 使用 Ripple 预测传播效果 + PMF 验证（并行调用，带超时保护）
        ripple_timeout = Settings().ripple.workflow_timeout or _DEFAULT_RIPPLE_TIMEOUT

        # Build environment context from trend data to improve Ripple's
        # input_completeness and evidence_balance (P1 optimization).
        ripple_env: dict[str, Any] | None = None
        if trend_data or niche:
            ripple_env = {}
            if niche:
                ripple_env["niche"] = niche
            hot_topics = trend_data.get("hot_topics") or trend_data.get("trending_topics") or []
            if hot_topics:
                ripple_env["competing_topics"] = hot_topics[:5]
            if trend_data.get("market_saturation"):
                ripple_env["market_saturation"] = trend_data["market_saturation"]

        result: dict[str, Any] = {
            "content_plan": content_plan,
            "phase": WorkflowPhase.PLANNING,
        }

        if Settings().ripple.background and thread_id:
            # 后台模式：fire-and-forget Ripple，不阻塞主链
            await self._schedule_ripple_background(
                store, thread_id, content_plan, ripple_timeout, ripple_env
            )
            content_plan["ripple_pending"] = True
            result["ripple_pending"] = True
            result["ripple_reason"] = "pending"
            # ── Creative Memory: 沉淀策略 ──
            await self._deposit_creative_memory(cm, content_plan, niche)
            return result

        async def _predict() -> _RippleCall:
            call = await self._ripple_predict(
                content_plan,
                max_wait=ripple_timeout,
                thread_id=thread_id,
                environment=ripple_env,
                allow_local_fallback=True,
            )
            if call.reason == "timeout":
                logger.warning(f"Ripple spread prediction timed out: job_id={call.job_id}")
                # 尝试取消任务（job_id 为空时 _ripple_cancel 直接返回）
                await self._ripple_cancel(call.job_id)
            return call

        async def _validate_pmf() -> _RippleCall:
            call = await self._ripple_validate_pmf(
                content_plan,
                max_wait=ripple_timeout,
                thread_id=thread_id,
            )
            if call.reason == "timeout":
                logger.warning(f"Ripple PMF validation timed out: job_id={call.job_id}")
                await self._ripple_cancel(call.job_id)
            return call

        ripple_prediction, ripple_pmf = await asyncio.gather(_predict(), _validate_pmf())

        # Set Ripple data (including fallback when unavailable)
        if ripple_prediction.ok:
            # 成功获取预测（本地兜底也走这里，但仍保留超时遥测与 job_id）
            content_plan["ripple_prediction"] = ripple_prediction.data
            result["ripple_prediction"] = ripple_prediction.data
            if ripple_prediction.data.get("local_fallback"):
                result["ripple_reason"] = "timeout"
                if ripple_prediction.job_id:
                    result["ripple_job_id"] = ripple_prediction.job_id
                    await self._ripple_cancel(ripple_prediction.job_id)
        else:
            # 超时或无数据
            fallback_pred: dict[str, Any] = {
                "estimated_reach": 0,
                "estimated_engagement": 0,
                "viral_probability": 0.0,
                "confidence": 0.0,
                "spread_path": [],
                "key_influencers": [],
            }
            # 保存超时时的 job_id 以便后续恢复
            if ripple_prediction.job_id:
                fallback_pred["ripple_job_id"] = ripple_prediction.job_id
                result["ripple_job_id"] = ripple_prediction.job_id
            content_plan["ripple_prediction"] = fallback_pred
            result["ripple_prediction"] = fallback_pred
            result["ripple_reason"] = (
                "timeout" if ripple_prediction.reason == "timeout" else "unreachable"
            )

        if ripple_pmf.ok:
            # 成功获取 PMF
            content_plan["ripple_pmf"] = ripple_pmf.data
            result["ripple_pmf"] = ripple_pmf.data
        else:
            # 超时或无数据
            is_pmf_timeout = ripple_pmf.reason == "timeout"
            fallback_pmf: dict[str, Any] = {
                "pmf_score": 0.0,
                "risk_factors": [
                    "Ripple 模拟超时，结果不可用" if is_pmf_timeout else "Ripple 服务不可用"
                ],
                "improvement_strategies": [],
                "confidence": 0.0,
            }
            # 保存超时时的 job_id 以便后续恢复
            if ripple_pmf.job_id:
                fallback_pmf["ripple_job_id"] = ripple_pmf.job_id
                if not result.get("ripple_job_id"):
                    result["ripple_job_id"] = ripple_pmf.job_id
            content_plan["ripple_pmf"] = fallback_pmf
            result["ripple_pmf"] = fallback_pmf
            if result.get("ripple_reason") is None:
                result["ripple_reason"] = "timeout" if is_pmf_timeout else "unreachable"

        # 如果传播预测偏低，注入 Ripple 数据重新生成策略
        if (
            ripple_prediction.ok
            and ripple_prediction.data.get("viral_probability", 1.0)
            < Settings().ripple.low_viral_threshold
        ):
            logger.info(
                f"Low viral probability "
                f"({ripple_prediction.data['viral_probability']:.2f}), "
                f"regenerating strategy with Ripple insights"
            )
            ripple_context = self._build_ripple_context(
                ripple_prediction.data, ripple_pmf.data or None
            )
            retry_prompt = self._compile_system_prompt(
                state,
                thread_id=str(thread_id or ""),
                account_id=account_id,
                niche=niche,
                l4_extra=memory_context,
            )
            # 将 ripple_context 直接拼入 system prompt
            retry_prompt = retry_prompt.replace("{ripple_context}", ripple_context)

            # P1d-S2b: 低传播重生成也走结构化链（同一模型、同一提示词字节）。
            # 刻意不挂 ``_topic_within_candidates``：漂移门禁是给"模型自主选题"
            # 用的，这一次是拿 Ripple 洞察重做决策；而且重生成会整份替换
            # content_plan，接过门禁就得同时把 ``topic_revised`` 标志搬过来 ——
            # 那是另一处改动，不在本切片里顺手做。
            retry_response = await self._llm_structured(
                [
                    SystemMessage(content=retry_prompt),
                    HumanMessage(content=user_msg),
                ],
                ContentPlanOutput,
            )
            revised_plan = normalize_content_plan(retry_response)
            # 保留 Ripple 数据
            revised_plan["ripple_prediction"] = ripple_prediction.data
            revised_plan["ripple_pmf"] = ripple_pmf.data
            revised_plan["ripple_revised"] = True
            content_plan = revised_plan

        result["content_plan"] = content_plan
        # Also set top-level Ripple fields for API exposure
        if ripple_prediction.ok and "ripple_prediction" not in result:
            result["ripple_prediction"] = ripple_prediction.data
        if ripple_pmf.ok and "ripple_pmf" not in result:
            result["ripple_pmf"] = ripple_pmf.data

        # ── Creative Memory: 沉淀策略 ──
        await self._deposit_creative_memory(cm, content_plan, niche)

        return result

    def _compile_system_prompt(
        self,
        state: XHSGrowthState,
        *,
        thread_id: str,
        account_id: str,
        niche: str,
        l4_extra: str,
    ) -> str:
        """Compile the system prompt via ContextCompiler (S4-3 迁移).

        L4 extra context（历史表现洞察 + creative_ctx + 创作者中心建议 +
        话题评分 + 用户主题前缀）作为单个 ContextItem 渲染到
        `<!-- ctx:l4_memory -->` 标记位。``{ripple_context}`` 占位符仍由
        调用方 post-render replace（consumer-map 口径，P1b 不动）。
        """
        run_context = RunContext(
            thread_id=thread_id,
            account_id=account_id,
            niche=niche,
            values=state,
            tool_schema=self.tool_schema_layer(),
        )
        if l4_extra:
            memory = RetrievalResult(
                namespace="strategist_memory",
                layer=PromptLayer.L4_MEMORY,
                mode=RetrievalMode.HIT,
                items=(ContextItem(body=l4_extra, source="memory:content_strategist"),),
            )
        else:
            memory = RetrievalResult(
                namespace="strategist_memory",
                layer=PromptLayer.L4_MEMORY,
                mode=RetrievalMode.EMPTY,
            )
        return _compiler.compile_prompt(
            run_context, self.prompt_template["system"], retrievals=(memory,)
        ).render()

    async def _deposit_creative_memory(
        self, cm: Any, content_plan: dict[str, Any], niche: str
    ) -> None:
        """Deposit conversion play from content plan to creative memory."""
        angle = content_plan.get("content_angle", "")
        topic = content_plan.get("selected_topic", "")
        if not (angle or topic):
            return
        from backend.memory.types import ConversionPlay

        play = ConversionPlay(
            trigger_condition=topic,
            title_formula=content_plan.get("title_formula", ""),
            opening_hook=content_plan.get("opening_hook", ""),
            niche=niche,
            content_type=str(content_plan.get("content_type", "note")),
        )
        await cm.deposit_play(play)
        play_id = play.get("play_id", "")
        if play_id:
            content_plan["play_id"] = play_id

    async def _schedule_ripple_background(
        self,
        store: BaseStore,
        thread_id: str,
        content_plan: dict[str, Any],
        ripple_timeout: float,
        ripple_env: dict[str, Any] | None,
    ) -> None:
        """Fire-and-forget Ripple in background mode.

        Background task runs predict_spread + validate_pmf, writes results to
        store namespace ``ripple/{thread_id}`` key ``result``, and emits a
        WORKFLOW_DATA_UPDATED event. Exceptions are isolated — logged via done
        callback, never crash the main workflow chain.

        Clears any stale result from a prior run (e.g. a reangle cycle) before
        scheduling, so ``ripple_finalize`` / ``ripple_late_recheck`` never read
        the previous angle's prediction as if it were fresh.
        """

        await self._safe_store_delete(store, thread_id)

        async def _run() -> None:
            stored: dict[str, Any] = {"ripple_pending": False}
            try:
                prediction, pmf = await asyncio.gather(
                    self._ripple_predict(
                        content_plan,
                        max_wait=ripple_timeout,
                        thread_id=thread_id,
                        environment=ripple_env,
                    ),
                    self._ripple_validate_pmf(
                        content_plan,
                        max_wait=ripple_timeout,
                        thread_id=thread_id,
                    ),
                )
            except Exception as e:
                # Safety net only. The Gateway reports tool failures as
                # results, so anything arriving here is a defect in the
                # agent's own reading of them — and a background task must
                # never die silently.
                stored["ripple_reason"] = "unreachable"
                await self._safe_store_put(store, thread_id, stored)
                logger.warning(f"Ripple background failed: {e}", exc_info=True)
                return

            if prediction.reason == "timeout":
                # Surface the reason so finalize won't wait forever. Attempt
                # cancel (best-effort), persist, and stop here — the same
                # shape the pre-migration code had, since a timed-out run has
                # no predictions worth announcing.
                stored["ripple_reason"] = "timeout"
                if prediction.job_id:
                    stored["ripple_job_id"] = prediction.job_id
                await self._safe_store_put(store, thread_id, stored)
                logger.warning(
                    f"Ripple background timed out (job_id={prediction.job_id}), cancel attempted"
                )
                await self._ripple_cancel_safely(prediction.job_id)
                return

            if prediction.ok:
                stored["ripple_prediction"] = prediction.data
            else:
                stored["ripple_reason"] = "unreachable"
            if pmf.ok:
                stored["ripple_pmf"] = pmf.data
            await self._safe_store_put(store, thread_id, stored)

            # 发事件通知 Ripple 结果就绪
            from backend.realtime import EventBusService, EventType

            EventBusService.get_instance().emit(
                EventType.WORKFLOW_DATA_UPDATED,
                thread_id=thread_id,
                payload={"data_type": "ripple_ready", "data": stored},
            )

        def _on_done(task: asyncio.Task[None]) -> None:
            if task.cancelled():
                return
            exc = task.exception()
            if exc:
                logger.error(f"Ripple background task failed: {exc}", exc_info=True)

        task = asyncio.create_task(_run())
        task.add_done_callback(_on_done)

    @staticmethod
    async def _safe_store_put(store: BaseStore, thread_id: str, value: dict[str, Any]) -> None:
        """Persist Ripple background result; swallow store errors (best-effort)."""
        try:
            await store.aput(("ripple", thread_id), "result", value=value)
        except Exception as e:
            logger.error(f"Failed to persist Ripple background result: {e}", exc_info=True)

    @staticmethod
    async def _safe_store_delete(store: BaseStore, thread_id: str) -> None:
        """Clear a stale Ripple result before re-scheduling (reangle/retopic).

        Best-effort: a missing key or store error must not block the new run.
        """
        try:
            await store.adelete(("ripple", thread_id), "result")
        except Exception as e:
            logger.warning(f"Failed to clear stale Ripple result for {thread_id}: {e}")

    async def _ripple_cancel_safely(self, job_id: str) -> None:
        """Best-effort cancel — never raises into the background task."""
        try:
            await self._ripple_cancel(job_id)
        except Exception as e:
            logger.warning(f"Ripple background cancel failed for {job_id}: {e}")

    @staticmethod
    def _extract_candidate_topics(trend_data: dict[str, Any], limit: int = 10) -> list[str]:
        """从 trend_data 提取候选话题标题列表（兼容 dict/str 元素）。"""
        raw = (
            trend_data.get("hot_topics")
            or trend_data.get("trending_topics")
            or trend_data.get("topics")
            or []
        )
        topics: list[str] = []
        for t in raw[:limit]:
            topic = t.get("topic") if isinstance(t, dict) else t
            if topic and topic not in topics:
                topics.append(str(topic))
        return topics

    @staticmethod
    async def _recent_published_notes(
        store: BaseStore, account_id: str, limit: int = 30
    ) -> list[dict[str, Any]]:
        """Return recent published records for novelty and calibration.

        The strategist must not repeat the account's recent angles, and the
        collect-first forecast should learn from this account's actual
        outcomes.  Both signals come from one ``content_history`` read.  A
        store failure degrades to no history instead of blocking topic
        selection.
        """
        if store is None:
            return []
        from backend.memory.store import MemoryManager

        try:
            items = await store.asearch(
                MemoryManager(account_id or "default").content_history_ns,
                limit=limit,
            )
        except Exception as e:
            logger.debug("content_history recall for novelty skipped: %s", e)
            return []
        records: list[dict[str, Any]] = []
        for item in items or []:
            value = getattr(item, "value", None)
            if isinstance(value, dict):
                records.append(dict(value))
        return records

    @staticmethod
    def _record_title(record: dict[str, Any]) -> str:
        title = record.get("title") or record.get("selected_title")
        return str(title) if title else ""

    @classmethod
    async def _recent_published_titles(
        cls, store: BaseStore, account_id: str, limit: int = 30
    ) -> list[str]:
        records = await cls._recent_published_notes(store, account_id, limit=limit)
        return [title for record in records if (title := cls._record_title(record))]

    async def _score_trend_topics(
        self,
        trend_data: dict[str, Any],
        niche: str,
        limit: int = 5,
        account_id: str = "",
        history_titles: list[str] | None = None,
        history_records: list[dict[str, Any]] | None = None,
    ) -> str:
        """对候选话题调用 topic_scorer 打分，返回可注入 prompt 的上下文字符串。

        hot_topics 元素可能是 dict（含 topic 字段）或纯字符串，统一兼容。
        任一话题评分失败则跳过，不阻断主流程。

        P1c-S3: goes through the Tool Gateway, so the call carries a timeout
        (LatencyClass.SLOW → 120s), the declared retry policy and a trace
        event. A tool failure arrives as ``ok=False`` instead of an
        exception — the failure mode is the runtime's to define now.
        """
        topics = self._extract_candidate_topics(trend_data, limit=limit)
        if not topics:
            return ""

        # ── 票 5g / §9.6：topic_scorer 声明的 auth_scope 在这里开始被执行 ──
        # 归属跟 payload.account_id 同一个身份（空 = 部署级凭据，与工具侧
        # client_for_account 的口径一致）。一次解析、逐条透传同一元组：判定与
        # 运行时检查用同一个答案。
        # 缺授权时整段不打分（今天它是每条各发一次注定 XHSAuthError 的请求），
        # 出口与"逐条失败全跳过"是同一个 —— 返回空串，不阻断主流程。
        from backend.services.xhs_credentials import XHS_READ_SCOPE, granted_scopes

        granted = await granted_scopes(account_id)
        if XHS_READ_SCOPE not in granted:
            logger.warning(
                "topic_scorer skipped: account %r holds no %s",
                account_id or "(deployment)",
                XHS_READ_SCOPE,
            )
            # 票 5j：跳过本身也要留痕 —— 与 trend_scout._fetch_real_data 同款。
            await self.tools.trace_skipped(
                "analysis.topic_scorer", granted=granted, account_id=account_id
            )
            return ""

        entries: list[tuple[float, float, float, int, str]] = []
        for index, topic in enumerate(topics):
            try:
                scored = await self.tools.invoke(
                    "analysis.topic_scorer",
                    {
                        "topic": topic,
                        "niche": niche,
                        "account_id": account_id,
                        "history_titles": history_titles or [],
                        "history_records": history_records or [],
                    },
                    granted_scopes=granted,
                )
                if not scored.ok:
                    logger.warning(f"topic_scorer 失败 ({topic}): {scored.error}")
                    continue
                result = scored.value
                if not isinstance(result, dict):
                    continue
                predicted_collect = result.get("predicted_collect")
                novelty = result.get("novelty")
                novelty_note = ""
                if isinstance(novelty, dict) and novelty.get("is_duplicate_risk"):
                    novelty_note = "，历史相似度高（建议换角度）"
                calibration_note = ""
                collect_first = result.get("collect_first")
                if isinstance(collect_first, dict):
                    calibration = collect_first.get("calibration")
                    if isinstance(calibration, dict) and calibration.get("sample_size"):
                        calibration_note = f"，账号校准 {calibration['sample_size']} 篇"
                time_pop = result.get("time_pop")
                time_note = ""
                if isinstance(time_pop, dict):
                    slots = time_pop.get("recommended_slots")
                    if isinstance(slots, list) and slots and isinstance(slots[0], dict):
                        time_note = f"，建议时段 {slots[0].get('label', 'N/A')}"
                        self._topic_time_slots[topic] = slots
                inhibition = result.get("inhibition")
                inhibition_note = ""
                if isinstance(inhibition, dict) and inhibition.get("active"):
                    inhibition_note = "，近期相似笔记冷却中"
                # GEO-CiteScore (ledger #37): present only when the scorer's
                # switch is on, so a default deployment appends nothing.
                geo_note = ""
                geo_value = -1.0
                geo = result.get("geo")
                if isinstance(geo, dict):
                    best_score = geo.get("best_score")
                    best_keyword = geo.get("best_keyword")
                    if isinstance(best_score, (int, float)):
                        geo_value = float(best_score)
                        if isinstance(best_keyword, str) and best_keyword:
                            geo_note = f"，GEO空白 {geo_value:.2f}（{best_keyword}）"
                entry = (
                    f"{topic}: 热度 {result.get('heat_score', 'N/A')}，"
                    f"趋势 {result.get('growth_trend', 'N/A')}，"
                    f"竞争 {result.get('competition_level', 'N/A')}，"
                    f"收藏预测 {predicted_collect if predicted_collect is not None else 'N/A'}，"
                    f"推荐 {result.get('recommendation', 'N/A')}"
                    f"{novelty_note}{calibration_note}{time_note}{inhibition_note}{geo_note}"
                )
                collect_value = (
                    float(predicted_collect)
                    if isinstance(predicted_collect, (int, float))
                    else -1.0
                )
                heat_value = result.get("heat_score")
                entries.append(
                    (
                        collect_value,
                        float(heat_value) if isinstance(heat_value, (int, float)) else -1.0,
                        geo_value,
                        index,
                        entry,
                    )
                )
            except Exception as e:
                logger.warning(f"topic_scorer 失败 ({topic}): {e}")

        if not entries:
            return ""
        # Collect-First objective: the LLM sees the highest predicted-collect
        # candidate first, not merely the order trend_scout happened to return.
        # GEO blank-ness only breaks ties (all -1.0 unless the switch is on), so
        # the default order is exactly the pre-#37 order.
        entries.sort(key=lambda item: (-item[0], -item[1], -item[2], item[3]))
        lines = []
        for rank, (_collect, _heat, _geo, _index, entry) in enumerate(entries, start=1):
            marker = "【主推】" if rank == 1 else f"{rank}. "
            lines.append(f"- {marker}{entry}")
        return "## 话题热度评分（topic_scorer，收藏优先排序）\n" + "\n".join(lines)

    async def _ripple_predict(
        self,
        content_plan: dict[str, Any],
        max_wait: float = _DEFAULT_RIPPLE_TIMEOUT,
        thread_id: str | None = None,
        environment: dict[str, Any] | None = None,
        allow_local_fallback: bool = False,
    ) -> _RippleCall:
        """调用 Ripple 预测内容传播效果（经 Tool Gateway）

        Args:
            max_wait: 最大等待时间（秒），传给 RippleService.submit_and_wait。
                Gateway 自身的超时是它的上一级兜底，见 catalog 的
                ``_RIPPLE_SAFETY_NET_S`` —— 那不是这个调用等待多久的地方。
            environment: 环境上下文（竞争格局、季节性、平台趋势）
            allow_local_fallback: 超时且无 partial 时是否使用本地回归兜底；
                仅完整工作流 opt-in，直接调用默认仍报 timeout

        Returns:
            读数；没有可测话题时 ``reason="skipped"``
        """
        topic = content_plan.get("selected_topic", "")
        if not topic:
            return _RippleCall(reason="skipped")

        ripple_cfg = Settings().ripple
        result = await self.tools.invoke(
            "ripple.predict_spread",
            {
                "topic": topic,
                "content_type": content_plan.get("content_type", "note"),
                "tags": content_plan.get("hashtags", []),
                "tone": content_plan.get("content_angle", ""),
                "description": content_plan.get("content_angle", ""),
                "max_waves": ripple_cfg.default_max_waves,
                "simulation_horizon": ripple_cfg.default_simulation_horizon,
                "max_wait": max_wait,
                "thread_id": thread_id,
                "environment": environment,
                "allow_local_fallback": allow_local_fallback,
            },
            thread_id=thread_id or "",
        )

        call = _RippleCall.read(result, body_key="ripple_prediction")
        if not call.ok:
            logger.warning(f"Ripple prediction unavailable for '{topic}': {result.error}")
            return call

        logger.info(f"Ripple prediction for '{topic}': {call.data}")
        # 下游恢复（ripple_finalize / ripple_late_recheck）从预测体内部读
        # job_id —— 迁移前就是那个形状 —— 所以它跟着数据走，而不是并排存放。
        return replace(call, data={"ripple_job_id": call.job_id, **call.data})

    async def _ripple_validate_pmf(
        self,
        content_plan: dict[str, Any],
        max_wait: float = _DEFAULT_RIPPLE_TIMEOUT,
        thread_id: str | None = None,
    ) -> _RippleCall:
        """调用 Ripple 验证产品市场契合度（经 Tool Gateway）

        Args:
            max_wait: 最大等待时间（秒），传给 RippleService.submit_and_wait

        Returns:
            读数；没有可测话题时 ``reason="skipped"``
        """
        topic = content_plan.get("selected_topic", "")
        if not topic:
            return _RippleCall(reason="skipped")

        ripple_cfg = Settings().ripple
        result = await self.tools.invoke(
            "ripple.validate_pmf",
            {
                "product_name": topic,
                "category": content_plan.get("content_type", "note"),
                "description": content_plan.get("content_angle", ""),
                "differentiators": content_plan.get("key_points", []),
                "max_waves": ripple_cfg.default_max_waves,
                "simulation_horizon": ripple_cfg.default_simulation_horizon,
                "ensemble_runs": ripple_cfg.default_ensemble_runs,
                "max_wait": max_wait,
                "thread_id": thread_id,
            },
            thread_id=thread_id or "",
        )

        call = _RippleCall.read(result, body_key="ripple_pmf")
        if not call.ok:
            logger.warning(f"Ripple PMF unavailable for '{topic}': {result.error}")
            return call

        logger.info(f"Ripple PMF for '{topic}': {call.data}")
        return call

    async def _ripple_cancel(self, job_id: str) -> dict[str, Any] | None:
        """尝试取消 Ripple 模拟任务

        Args:
            job_id: 模拟任务 ID

        Returns:
            取消结果 dict，或 None（如果调用失败）
        """
        if not job_id:
            return None

        try:
            from backend.services.ripple_service import RippleService

            service = RippleService.get_instance()
            result = await service.cancel_simulation(job_id)
            logger.info(f"Ripple cancel result for {job_id}: {result}")
            return result

        except Exception as e:
            logger.warning(f"Ripple cancel failed for {job_id}: {e}")
            return None

    @staticmethod
    def _build_ripple_context(prediction: dict[str, Any], pmf: dict[str, Any] | None) -> str:
        """构建 Ripple 数据的 prompt 上下文"""
        lines = ["\nRipple 传播预测数据："]
        lines.append(f"- 预计触达: {prediction.get('estimated_reach', 'N/A')}")
        lines.append(f"- 预计互动: {prediction.get('estimated_engagement', 'N/A')}")
        lines.append(f"- 爆发概率: {prediction.get('viral_probability', 'N/A')}")
        lines.append(f"- 置信度: {prediction.get('confidence', 'N/A')}")
        collect_first = prediction.get("collect_first")
        if isinstance(collect_first, dict):
            lines.append(
                f"- 收藏优先预测: 收藏 {collect_first.get('predicted_collect', 'N/A')} / "
                f"阅读 {collect_first.get('predicted_read', 'N/A')} / "
                f"点赞 {collect_first.get('predicted_like', 'N/A')}"
            )
            hawkes = collect_first.get("hawkes")
            if isinstance(hawkes, dict):
                lines.append(
                    f"- Hawkes 扩散参数: μ={hawkes.get('mu', 'N/A')} "
                    f"α={hawkes.get('alpha', 'N/A')} β={hawkes.get('beta', 'N/A')}"
                )
            paired = collect_first.get("paired_variants")
            if isinstance(paired, list) and paired:
                best = paired[0] if isinstance(paired[0], dict) else {}
                lines.append(
                    "- 配对反事实（收藏优先）: "
                    + "；".join(
                        f"{item.get('variant', '?')} 收藏 {item.get('predicted_collect', 'N/A')}"
                        for item in paired
                        if isinstance(item, dict)
                    )
                    + (f"；优先 {best.get('variant')}" if best.get("variant") else "")
                )

        if pmf:
            lines.append("\nPMF 验证结果：")
            lines.append(f"- PMF 评分: {pmf.get('pmf_score', 'N/A')}")
            if pmf.get("risk_factors"):
                lines.append(f"- 风险因素: {', '.join(pmf['risk_factors'])}")
            if pmf.get("improvement_strategies"):
                lines.append(f"- 改进建议: {', '.join(pmf['improvement_strategies'])}")

        return "\n".join(lines)
