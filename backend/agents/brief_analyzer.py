"""Brief Analyzer agent — parses commercial brief text/documents into structured data.

P1b-S4 迁移第五批销号（consumer-map §六.5，creative_ctx 类批）：本 agent 无
管线 ns recall（仅 CreativeMemory），creative_ctx 经 compile_prompt 渲染到
`<!-- ctx:l4_memory -->` 标记位（占位符原位替换，无跨层顺序变化）。
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.store.base import BaseStore

from backend.agents.base import BaseAgent
from backend.config.models import TaskType
from backend.context.compiler import ContextCompiler
from backend.context.models import (
    ContextItem,
    PromptLayer,
    RetrievalMode,
    RetrievalResult,
    RunContext,
)
from backend.models.outputs import (
    BriefAnalysisOutput,
    BriefClarificationOutput,
    normalize_brief_analysis,
    normalize_brief_clarification,
)
from backend.models.structured import StructuredOutputError
from backend.services.amortized_questions import (
    amortized_questions_enabled,
    prioritize_questions,
)
from backend.state.enums import WorkflowPhase
from backend.state.schema import XHSGrowthState

logger = logging.getLogger("xhs_growth.agents.brief_analyzer")

_compiler = ContextCompiler()

# Confidence threshold below which we flag the brief as vague
_CLARIFICATION_THRESHOLD = 0.6


async def _noop_benchmark() -> None:
    """Return None without a lookup — preserves the ``if niche else None`` guard
    inside a gather (avoids a pointless ``recall_benchmark("")`` DB call when
    niche is empty)."""
    return None


def _l4_memory(l4_extra: str) -> RetrievalResult:
    """Wrap the creative-ctx text as the L4 layer item (empty → EMPTY mode)."""
    if l4_extra:
        return RetrievalResult(
            namespace="brief_analyzer_memory",
            layer=PromptLayer.L4_MEMORY,
            mode=RetrievalMode.HIT,
            items=(ContextItem(body=l4_extra, source="memory:brief_analyzer"),),
        )
    return RetrievalResult(
        namespace="brief_analyzer_memory",
        layer=PromptLayer.L4_MEMORY,
        mode=RetrievalMode.EMPTY,
    )


class BriefAnalyzerAgent(BaseAgent):
    task_type = TaskType.BRIEF_ANALYSIS
    agent_name = "brief_analyzer"
    prompt_file = "brief_analyzer.yaml"

    def _compile_system_prompt(self, state: XHSGrowthState, l4_extra: str) -> str:
        """System prompt via ContextCompiler（S4-5 迁移）。niche 默认 ""
        为 consumer-map §五 既有隐式默认，统一切换留 S4-7。"""
        run_context = RunContext(
            thread_id=str(state.get("session_id") or ""),
            account_id=str(state.get("account_id", "default")),
            niche=str(state.get("niche", "") or ""),
            values=state,
        )
        return _compiler.compile_prompt(
            run_context, self.prompt_template["system"], retrievals=(_l4_memory(l4_extra),)
        ).render()

    async def execute(self, state: XHSGrowthState, store: BaseStore) -> dict[str, Any]:
        self._reset_llm_perf()
        account_id = state.get("account_id", "default")
        brief_content = state.get("brief_content", {})
        raw_text = brief_content.get("raw_text", "")
        niche = state.get("niche", "")

        if not raw_text:
            # Brief content not yet available (e.g. PDF still uploading) —
            # stay in BRIEFING phase; brief_gate will interrupt and wait
            return {
                "phase": WorkflowPhase.BRIEFING,
                "brief_clarification": {"questions": [], "resolved": False},
            }

        # ── Creative Memory: 读取风格指纹 + 行业基准 ──
        from backend.memory.creative import CreativeMemory

        cm = CreativeMemory(account_id, store=store)
        styles, benchmark = await asyncio.gather(
            cm.recall_style(query="商单 brief 风格"),
            cm.recall_benchmark(niche) if niche else _noop_benchmark(),
        )

        creative_ctx = cm.build_creative_context(styles, [], [], benchmark)
        system_prompt = self._compile_system_prompt(state, creative_ctx)
        user_msg = f"""请解析以下商单 brief，提取结构化信息：

---
{raw_text}
---

请输出 JSON 格式，包含以下字段：
- brand_name: 品牌名称
- product_name: 产品名称
- product_specs: 产品规格列表
- selling_points: 必提卖点列表
- required_keywords: 必含关键词列表
- required_hashtags: 必带话题列表
- optional_hashtags: 选带话题列表
- content_direction: 内容方向
- target_audience: 目标受众
- style_requirements: 风格/视觉要求
- shooting_requirements: 拍摄要求
- notes: 特殊注意事项列表
- confidence: 解析置信度 (0-1，信息越模糊越低)"""

        try:
            output = await self._llm_structured(
                [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_msg),
                ],
                BriefAnalysisOutput,
            )
        except StructuredOutputError as exc:
            # 旧实现把解析失败变成 `{"raw_content": ...}`，13 个字段于是全部落到默认值；
            # 而 confidence 的默认值 0.5 低于澄清阈值，所以这条 brief 仍然会去问用户。
            # 空解析确实该问用户 —— 降级语义原样保留，改的只是它现在明确地叫"降级"，
            # 而不是"模型给了一个带 raw_content 键的对象"。
            logger.warning(
                "%s: no usable brief payload (%d attempt(s)); continuing with an empty parse",
                self.agent_name,
                len(exc.attempts),
            )
            output = BriefAnalysisOutput()

        # Merge with existing brief_content (preserves raw_text, source_type)
        # —— 那两个键是"文本从哪来"的事实，模型无从陈述，所以合并依然由这里做。
        brief_result = {**brief_content, **normalize_brief_analysis(output)}
        from backend.services.temporal_contracts import (
            validate_commercial_brief_contract,
        )

        contract = validate_commercial_brief_contract(brief_result)
        brief_result["contract_report"] = contract.as_dict()
        if not contract.ready and not brief_result.get("contract_missing_fields"):
            brief_result["contract_missing_fields"] = list(contract.missing_fields)

        result: dict[str, Any] = {
            "brief_content": brief_result,
            "phase": WorkflowPhase.BRIEFING,
        }

        # If confidence is low, generate clarification questions
        confidence = brief_result["confidence"]
        if confidence < _CLARIFICATION_THRESHOLD:
            clarification = await self._generate_clarification(brief_result, raw_text, state)
            result["brief_clarification"] = clarification
        else:
            result["brief_clarification"] = {"questions": [], "resolved": True}

        # ── Creative Memory: 沉淀商单风格偏好 ──
        style_req = brief_result.get("style_requirements", "")
        if style_req:
            from backend.memory.types import StyleDNA

            await cm.deposit_style(
                StyleDNA(
                    tone=style_req,
                )
            )

        return result

    async def _generate_clarification(
        self, brief_result: dict[str, Any], raw_text: str, state: XHSGrowthState
    ) -> dict[str, Any]:
        """Generate clarification questions for vague briefs."""
        system_prompt = self._compile_system_prompt(state, "")
        user_msg = f"""以下商单 brief 解析置信度较低，请生成澄清问题：

已解析的信息：
{brief_result}

原始 brief：
{raw_text[:1000]}

请输出 JSON 格式的澄清问题列表，每个问题包含：
- field: 需要澄清的字段名
- question: 向用户提问的问题
- options: 2-3个建议选项列表
- inferred_value: LLM 推断的默认值"""

        try:
            output = await self._llm_structured(
                [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_msg),
                ],
                BriefClarificationOutput,
            )
        except StructuredOutputError as exc:
            # 旧实现到这里也是退化成"没有可解析的 JSON"：`parsed` 是个带 raw_content
            # 的 dict，`isinstance(parsed, list)` 为假 → `parsed.get("questions", [])`
            # → 空列表。空问题列表不是错答案（用户本来就可以跳过澄清），保留。
            logger.warning(
                "%s: no usable clarification payload (%d attempt(s)); asking nothing",
                self.agent_name,
                len(exc.attempts),
            )
            output = BriefClarificationOutput()

        questions = normalize_brief_clarification(output)
        deferred: list[dict[str, Any]] = []
        if amortized_questions_enabled():
            questions, deferred = prioritize_questions(questions)
        result: dict[str, Any] = {"questions": questions, "resolved": False}
        if deferred:
            result["deferred_question_count"] = len(deferred)
        return result


__all__ = ["BriefAnalyzerAgent"]
