"""Copywriter agent — generates titles, body text, hashtags.

When blogger_notes are available, generates multiple style variants
(e.g. professional review, lifestyle seeding, tutorial) so the user
can choose a preferred style before optimization.

P1b-S4 迁移第二个销号 agent（consumer-map §六.2）：content_history +
audience_preferences 双 ns recall 走 S2 管线（RetrievalResult.mode 降级
信号 + kind=context 事件面，``raw_items`` 携带原始记录以逐字保留
``- {title} (互动率: {rate})`` 旧格式），prompt 组装走
ContextCompiler.compile_prompt（YAML 分段 schema，`<!-- ctx:l4_memory -->`
标记替代 {memory_context} 占位符；L4 记忆段落按层序渲染到 L0 尾部，
跨层顺序变化符合 D3' 段落内容集合等价口径）。``{ripple_context}`` 占位符
按 consumer-map 暂保留 post-render .replace（P1b 不动）。
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Mapping
from typing import Any, cast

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
    require_niche,
)
from backend.context.retrieval import RecallRequest, recall_namespaces
from backend.models.outputs import (
    CopyContentOutput,
    StyleVariantsOutput,
    normalize_copy_content,
    normalize_style_variants,
)
from backend.models.structured import StructuredOutputError
from backend.services.evaluation_contracts import build_swa_sandwich
from backend.services.intent_flow import intent_directive_for_branch
from backend.services.port import apply_port_memory, load_port_memory
from backend.state.modes import mode_spec
from backend.state.schema import WorkflowPhase, XHSGrowthState

logger = logging.getLogger("xhs_growth.agents.copywriter")

_compiler = ContextCompiler()


def _polish_gate_on() -> bool:
    """Return True when the opt-in risk-aware polish gate (ledger #56) is on."""

    return os.environ.get("XHS_POLISH_GATE", "").strip().lower() in {"1", "true", "yes", "on"}


def _audience_pref_query(plan: Mapping[str, Any], brief: Mapping[str, Any]) -> str:
    """Build the audience-preference recall query from plan/brief."""
    kind = plan.get("content_type", "note") or brief.get("style_requirements", "note")
    return f"audience preference for {kind}"


async def _recall_memories(
    store: BaseStore | None,
    account_id: str,
    *,
    plan: Mapping[str, Any],
    brief: Mapping[str, Any],
    thread_id: str,
) -> dict[str, RetrievalResult]:
    """Batch recall of the two pipeline namespaces through the S2 pipeline.

    Same namespaces / queries / limits as the two pre-migration
    ``BaseAgent._recall_memory`` calls (分段等价), but every outcome now
    carries a ``mode`` and — with a ``thread_id`` — lands in the
    workflow_events tier as ``kind="context"`` instead of degrading silently.
    """
    return await recall_namespaces(
        store,
        account_id=account_id,
        requests=[
            RecallRequest(
                namespace="content_history",
                query=str(plan.get("selected_topic", "") or brief.get("product_name", "")),
                limit=3,
            ),
            RecallRequest(
                namespace="audience_preferences",
                query=_audience_pref_query(plan, brief),
                limit=3,
            ),
        ],
        thread_id=thread_id,
        emit_events=True,
    )


def _format_memory_context(history: RetrievalResult, prefs: RetrievalResult) -> str:
    """L4 text for the recalled namespaces, format identical to the
    pre-migration block (分段等价): multi-field bullets come from
    ``raw_items`` so ``- {title} (互动率: {rate})`` survives verbatim.

    EMPTY/DEGRADED outcomes render as an empty string — the same prompt text
    the old swallow-and-return-``[]`` path produced, except the degradation
    is now visible as a ``mode`` (and a workflow_events entry).
    """
    memory_context = ""
    if history.mode is RetrievalMode.HIT and history.raw_items:
        memory_context += "\n历史爆款参考：\n"
        for pc in history.raw_items:
            title = pc.get("title", "")
            rate = pc.get("engagement_rate", "N/A")
            memory_context += f"- {title} (互动率: {rate})\n"
    if prefs.mode is RetrievalMode.HIT and prefs.raw_items:
        memory_context += "\n受众偏好：\n"
        for ap in prefs.raw_items:
            memory_context += f"- {ap.get('preference', '')}\n"
    return memory_context


def _attach_tag_plan(
    copy_content: dict[str, Any],
    plan: Mapping[str, Any],
    *,
    niche: str,
) -> dict[str, Any]:
    """Attach a TagLLM-style 5–8 tag plan without changing generated copy.

    The LLM still owns the draft. This pass audits the chosen hashtags against
    the three layers and records gaps; existing hashtags are preserved unless
    the model returned none, in which case the distilled plan becomes the
    fallback so downstream publish has a usable tag set.
    """
    from backend.services.content_launch import build_tag_plan, tag_plan_errors

    topic = str(plan.get("selected_topic") or "").strip()
    content_type = str(plan.get("content_type") or "").strip()
    raw_tags = [
        str(tag).lstrip("#").strip()
        for tag in (copy_content.get("hashtags") or [])
        if str(tag).lstrip("#").strip()
    ]

    core = raw_tags[:2] or ([topic] if topic else [])
    entity = raw_tags[2:5] or [value for value in (content_type, niche) if value][:3]
    long_tail = raw_tags[5:] or ([f"{topic}推荐", f"{topic}攻略"] if topic else [])
    if not (core or entity or long_tail):
        return copy_content

    plan_result = build_tag_plan(core, entity, long_tail)
    out = dict(copy_content)
    out["tag_plan"] = plan_result.as_dict()
    out["tag_plan_errors"] = tag_plan_errors(plan_result)
    if not raw_tags and plan_result.tags:
        out["hashtags"] = [f"#{tag}" for tag in plan_result.tags]
    return out


def _copy_has_content(output: CopyContentOutput) -> str | None:
    """Reject a payload that answered but said nothing.

    S2c measured the assumption this hinges on: ``_parse_json_response`` does
    *not* fail on prose — it returns ``{"raw_content": …}``, a perfectly legal
    dict, and every-default-plus-``extra="ignore"`` models accept any dict, so
    the schema blocks nothing. Letting that through leaves ``copy_content`` at
    seven empty fields: downstream ``if selected_title`` goes false, no material
    is deposited and the node reports success — byte-for-byte the shape of "the
    model really did write nothing this time". A retry with the problem named is
    the only thing that tells those two apart.

    Any one of the three content-bearing fields is enough to pass. This is not a
    quality bar — it is the line between "answered, with something" and
    "answered, with nothing", and a lone title candidate is firmly on the first
    side of it.
    """
    if output.selected_title.strip() or output.body_text.strip() or output.title_candidates:
        return None
    return "上一次回答里 selected_title 与 body_text 都是空的。请严格按 JSON 规范重新输出完整文案。"


def _variants_present(output: StyleVariantsOutput) -> str | None:
    """Empty variants get one corrective retry, then are accepted as empty.

    The old code hand-rolled "retry once, verbatim, if there were no variants";
    the retry now belongs to ``attempts_per_level=2`` and the only difference is
    that the second attempt carries a correction instead of repeating the same
    prompt. Accepting an empty list afterwards is deliberate
    (``accept_last_valid``): ``content_versions`` empty means the call site does
    not write that key at all, so this emptiness has nothing to compete with —
    unlike the main draft, where an empty result would be read as a real one.
    """
    if output.variants:
        return None
    return (
        "上一次回答里 variants 是空的。请严格按 JSON 规范输出 variants 数组，"
        "其中含 3 个风格明显不同的版本。"
    )


class CopywriterAgent(BaseAgent):
    task_type = TaskType.WRITING
    agent_name = "copywriter"
    prompt_file = "copywriter.yaml"
    tool_capabilities = ("content.algorithmic_de_ai", "content.polish_copy")

    async def execute(self, state: XHSGrowthState, store: BaseStore) -> dict[str, Any]:
        self._reset_llm_perf()
        account_id = state.get("account_id", "default")
        plan = state.get("content_plan", {})
        brief = state.get("brief_content") or {}
        writes_from_the_brief = not mode_spec(state).runs_blogger_selection and bool(brief)

        # ── Creative Memory: 读取 ──
        from backend.memory.creative import CreativeMemory

        cm = CreativeMemory(account_id, store=store)
        recall_query = plan.get("selected_topic", "") or brief.get("product_name", "")
        thread_id = str(state.get("session_id") or "")
        niche = require_niche(state)
        # 3 independent read-only calls with disjoint sources → one concurrent
        # wave instead of serial awaits. CreativeMemory recalls swallow their
        # own exceptions internally; the pipeline recall carries explicit
        # degradation modes. Precedent: trend_scout (S4-1, PR #580).
        styles, materials, memory_results = await asyncio.gather(
            cm.recall_style(query=recall_query),
            cm.recall_materials(category="文案片段", tags=["高转化", "爆款标题"]),
            _recall_memories(
                store,
                account_id,
                plan=plan,
                brief=brief,
                thread_id=thread_id,
            ),
        )

        # 构建完整 memory context（ recalled ns 走 S2 管线格式化）
        memory_context = _format_memory_context(
            memory_results["content_history"], memory_results["audience_preferences"]
        )

        # 拼接 creative memory 上下文
        creative_ctx = cm.build_creative_context(styles, [], materials)
        if creative_ctx:
            memory_context += f"\n{creative_ctx}"

        # 创作者中心导入数据建议（trend / brief 共用召回面）
        try:
            from backend.services.creator_stats.suggestions import (
                build_mode_creative_context,
            )
            from backend.services.creator_stats.types import CreativeMode

            mode: CreativeMode = "brief" if writes_from_the_brief else "trend"
            stats_ctx = await build_mode_creative_context(account_id, mode, store=store)
            if stats_ctx:
                memory_context += f"\n{stats_ctx}"
        except Exception as e:
            logger.debug("creator_stats suggestions skipped: %s", e)

        # L4 记忆段（recall 管线 + creative_ctx + 创作者中心建议）打包成单个
        # ContextItem，经 compile_prompt 按 `<!-- ctx:l4_memory -->` 标记位渲染
        if memory_context:
            memory = RetrievalResult(
                namespace="copywriter_memory",
                layer=PromptLayer.L4_MEMORY,
                mode=RetrievalMode.HIT,
                items=(ContextItem(body=memory_context, source="memory:copywriter"),),
            )
        else:
            memory = RetrievalResult(
                namespace="copywriter_memory",
                layer=PromptLayer.L4_MEMORY,
                mode=RetrievalMode.EMPTY,
            )

        run_context = RunContext(
            thread_id=thread_id,
            account_id=account_id,
            niche=niche,
            values=state,
            tool_schema=self.tool_schema_layer(),
        )
        compiled_prompt = _compiler.compile_prompt(
            run_context,
            self.prompt_template["system"],
            retrievals=(memory,),
        )

        # SWA (sandwich) context: the stable L0-L2 prefix stays cacheable while
        # the active revision constraints live in a bounded L5 tail anchor.
        feedback = state.get("human_feedback") or {}
        revisions = feedback.get("revisions") or []
        active_constraints = "\n".join(f"- {h}" for h in revisions if h)
        if active_constraints:
            system_prompt = build_swa_sandwich(
                compiled_prompt,
                active_constraints,
            )["prompt"]
        elif os.getenv("XHS_CONTEXT_CACHE_BREAKPOINT", "").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }:
            system_prompt = compiled_prompt.render_with_cache_breakpoint()
        else:
            system_prompt = compiled_prompt.render()

        # 构建 Ripple 传播预测上下文
        ripple_context = self._build_ripple_context(dict(plan))
        system_prompt = system_prompt.replace("{ripple_context}", ripple_context)

        if writes_from_the_brief:
            # Brief mode: build user message from brief_content + blogger references
            selected_blogger = state.get("selected_blogger") or {}
            blogger_notes = state.get("blogger_notes") or []
            notes_context = ""
            for i, note in enumerate(blogger_notes[:3], 1):
                notes_context += (
                    f"\n参考笔记{i}：{note.get('title', '')}\n{(note.get('body') or '')[:500]}\n"
                )

            user_msg = f"""品牌：{brief.get("brand_name", "")}
产品：{brief.get("product_name", "")}
卖点：{", ".join((brief.get("selling_points") or [])[:5])}
内容方向：{brief.get("content_direction", "")}
目标受众：{brief.get("target_audience", "")}
风格要求：{brief.get("style_requirements", "")}
注意事项：{brief.get("notes", "")}
参考博主：{selected_blogger.get("nickname", "")}
垂类赛道：{niche}
{notes_context}"""
        else:
            # Trend mode: build from content_plan
            intent_line = intent_directive_for_branch(str(plan.get("intent_branch") or ""))
            intent_suffix = f"\n{intent_line}" if intent_line else ""
            user_msg = f"""选题：{plan.get("selected_topic", "")}
角度：{plan.get("content_angle", "")}
目标受众：{plan.get("target_audience", "")}
内容类型：{plan.get("content_type", "note")}
垂类赛道：{niche}{intent_suffix}"""

        copy_content = normalize_copy_content(
            await self._llm_structured(
                [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_msg),
                ],
                CopyContentOutput,
                validator=_copy_has_content,
                temperature=self._ptgs_generation_temperature(state),
            )
        )

        # ── De-AI-taste polish (workflow post-pass) ──
        # RQGM ai_taste feedback lands in human_feedback.revisions; always run a
        # polish so first drafts and revision loops both drop template-y AI copy.
        copy_content = await self._apply_de_ai_taste(
            copy_content,
            niche=str(niche or ""),
            revision_hints=[str(h) for h in revisions if h],
        )
        copy_content = _attach_tag_plan(
            copy_content,
            dict(plan),
            niche=str(niche or ""),
        )
        copy_content = await self._apply_learned_port(copy_content, store, account_id)

        # ── Multi-style generation when blogger_notes exist ──
        blogger_notes = state.get("blogger_notes") or []
        content_versions: list[dict[str, Any]] = []
        if blogger_notes:
            content_versions = await self._generate_style_variants(
                state,
                copy_content,
                cast(list[dict[str, Any]], blogger_notes),
                system_prompt,
                niche,
            )
            # Variants: algorithmic only (cost control); main draft already LLM-polished.
            content_versions = await self._algorithmic_de_ai_variants(content_versions)

        # ── Creative Memory: 沉淀 ──
        from backend.memory.types import MaterialEntry

        deposited_material_ids: list[str] = []

        # 标题 + 开头素材并发沉淀（写-gather 变体 #512）。durable 失败上抛（票 5ae）；
        # store dual-write 仍 best-effort。entry 各自独立 mutate material_id。
        selected_title = copy_content.get("selected_title", "")
        body_text = copy_content.get("body_text", "")
        title_entry = (
            MaterialEntry(
                category="标题模板",
                content=selected_title,
                source_post_id="",
                tags=["auto_deposit", "标题"],
            )
            if selected_title
            else None
        )
        opening_entry = (
            MaterialEntry(
                category="文案片段",
                content=body_text[:100],
                source_post_id="",
                tags=["auto_deposit", "开头"],
            )
            if body_text
            else None
        )
        await asyncio.gather(
            *(
                cm.deposit_material(entry)
                for entry in (title_entry, opening_entry)
                if entry is not None
            )
        )
        for entry in (title_entry, opening_entry):
            if entry is not None:
                mid = entry.get("material_id", "")
                if mid:
                    deposited_material_ids.append(mid)

        # Write material IDs back to copy_content for calibration chain
        if deposited_material_ids:
            copy_content["used_material_ids"] = deposited_material_ids

        result: dict[str, Any] = {
            "copy_content": copy_content,
            "phase": WorkflowPhase.CREATING,
        }
        if content_versions:
            result["content_versions"] = content_versions
        return result

    async def _apply_learned_port(
        self,
        copy_content: dict[str, Any],
        store: BaseStore,
        account_id: str,
    ) -> dict[str, Any]:
        """Apply only corrections that humans confirmed at least twice."""
        body = str(copy_content.get("body_text") or "")
        title = str(copy_content.get("selected_title") or copy_content.get("title") or "")
        if not body and not title:
            return copy_content
        try:
            memory = await load_port_memory(store, account_id)
        except Exception as exc:  # noqa: BLE001 - memory is not critical path
            logger.debug("PORT memory load skipped: %s", exc)
            return copy_content
        if not memory:
            return copy_content
        applied: list[Any] = []
        if body:
            result = apply_port_memory(body, memory, field="body")
            if result.applied:
                copy_content["body_text"] = result.text
                applied.extend(result.applied)
        if title:
            result = apply_port_memory(title, memory, field="title")
            if result.applied:
                copy_content["selected_title"] = result.text
                applied.extend(result.applied)
        if not applied:
            return copy_content
        copy_content["port_applied"] = [span.as_dict() for span in applied]
        return copy_content

    async def _generate_style_variants(
        self,
        state: XHSGrowthState,
        base_copy: dict[str, Any],
        blogger_notes: list[dict[str, Any]],
        system_prompt: str,
        niche: str,
    ) -> list[dict[str, Any]]:
        """Generate multiple style variants based on blogger reference notes.

        Returns a list of content versions, each with a distinct style
        derived from the blogger notes' characteristics.
        """
        brief = state.get("brief_content") or {}
        plan = state.get("content_plan") or {}
        writes_from_the_brief = not mode_spec(state).runs_blogger_selection and bool(brief)

        # Build blogger notes context
        notes_context = ""
        for i, note in enumerate(blogger_notes[:3], 1):
            notes_context += (
                f"\n参考笔记{i}：{note.get('title', '')}\n{(note.get('body') or '')[:300]}\n"
            )

        # Build context string
        if writes_from_the_brief:
            context_info = f"""品牌：{brief.get("brand_name", "")}
产品：{brief.get("product_name", "")}
卖点：{", ".join((brief.get("selling_points") or [])[:5])}
内容方向：{brief.get("content_direction", "")}
目标受众：{brief.get("target_audience", "")}
风格要求：{brief.get("style_requirements", "")}"""
        else:
            context_info = f"""选题：{plan.get("selected_topic", "")}
角度：{plan.get("content_angle", "")}
目标受众：{plan.get("target_audience", "")}
垂类赛道：{niche}"""

        variant_prompt = f"""基于以上参考博主笔记，请生成3个不同风格的笔记版本。

{context_info}

参考博主笔记：
{notes_context}

每个版本必须风格明显不同，建议参考以下风格维度（可根据博主笔记特征调整）：
- 风格A：专业测评风 — 数据驱动、理性分析、对比测评
- 风格B：生活种草风 — 沉浸体验、情感共鸣、场景代入
- 风格C：教程干货风 — 步骤清晰、实用技巧、避坑指南

请输出JSON：
{{
  "variants": [
    {{
      "version_id": "style_a",
      "style_name": "风格名称",
      "title": "标题（含emoji，≤20字）",
      "body": "正文（400-600字）",
      "hashtags": ["#标签1", "#标签2"],
      "tone": "语气描述",
      "style_suggestion": "视觉风格建议",
      "visual_style": "视觉风格关键词",
      "color_palette": {{"primary": "#hex", "secondary": "#hex", "accent": "#hex"}}
    }},
    ...
  ]
}}"""

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=variant_prompt),
        ]

        try:
            variants = normalize_style_variants(
                await self._llm_structured(
                    messages,
                    StyleVariantsOutput,
                    validator=_variants_present,
                    accept_last_valid=True,
                    temperature=self._ptgs_generation_temperature(state),
                )
            )
        except StructuredOutputError as exc:
            # Nothing ever satisfied the schema, so there was no payload to
            # correct — zero variants, as before, but now the reason is logged
            # instead of being inferred from a raw-text snippet.
            logger.warning(
                "copywriter: no usable style variants after %d attempt(s): %s",
                len(exc.attempts),
                exc,
            )
            return []

        return variants

    @staticmethod
    def _ptgs_generation_temperature(state: Mapping[str, Any]) -> float | None:
        """PTGS temperature for the next generation call, when evidence exists.

        The evaluator's overall score is the quality pressure (``s_max``); the
        current draft's PLAD AI-likelihood is the humanisation pressure
        (``r_plad``).  Without an evaluation result this is a normal draft, so we
        return ``None`` and keep the routed model's configured temperature.
        """
        evaluation = state.get("evaluation_result") or {}
        overall = evaluation.get("overall_score") if isinstance(evaluation, dict) else None
        if not isinstance(overall, (int, float)):
            return None
        copy = state.get("copy_content") or {}
        plad: dict[str, Any] = {}
        if isinstance(copy, dict):
            plad = copy.get("plad_after") or copy.get("plad_before") or {}
        r_plad = 0.0
        if isinstance(plad, dict):
            try:
                r_plad = float(plad.get("ai_likelihood", 0.0) or 0.0)
            except (TypeError, ValueError):
                r_plad = 0.0
        from backend.services.evaluation_contracts import ptgs_temperature

        return ptgs_temperature(max(0.0, min(1.0, float(overall) / 100.0)), r_plad)

    @staticmethod
    def _build_ripple_context(plan: dict[str, Any]) -> str:
        """从 content_plan 中提取 Ripple 数据构建 prompt 上下文"""
        prediction = plan.get("ripple_prediction")
        pmf = plan.get("ripple_pmf")

        if not prediction and not pmf:
            return ""

        lines = ["\nRipple 传播预测数据："]
        if prediction:
            lines.append(f"- 预计触达: {prediction.get('estimated_reach', 'N/A')}")
            lines.append(f"- 预计互动: {prediction.get('estimated_engagement', 'N/A')}")
            lines.append(f"- 爆发概率: {prediction.get('viral_probability', 'N/A')}")
        if pmf:
            if pmf.get("risk_factors"):
                lines.append(f"- PMF 风险: {', '.join(pmf['risk_factors'])}")
            if pmf.get("improvement_strategies"):
                lines.append(f"- 改进建议: {', '.join(pmf['improvement_strategies'])}")

        return "\n".join(lines)

    async def _apply_de_ai_taste(
        self,
        copy_content: dict[str, Any],
        *,
        niche: str = "",
        revision_hints: list[str] | None = None,
    ) -> dict[str, Any]:
        """Run de_ai_taste polish on generated copy; never fail the node."""
        if not isinstance(copy_content, dict):
            return copy_content
        title = str(copy_content.get("selected_title") or copy_content.get("title") or "").strip()
        body = str(copy_content.get("body_text") or copy_content.get("body") or "").strip()
        if not title and not body:
            return copy_content

        # Ledger #56 (opt-in XHS_POLISH_GATE): a deterministic PLAD stage-0
        # assessment can prove the draft is already human-like and clean, in
        # which case the billable polish call is pure downside risk
        # (arXiv:2609.35832v1: up to 19.1% C->W harmful flips).
        stage0 = None
        if _polish_gate_on():
            from backend.services.polish_gate import (
                assess_stage,
                decide_after_polish,
                decide_before_polish,
            )

            stage0 = assess_stage(title, body)
            pre_decision = decide_before_polish(stage0)
            if pre_decision.action == "skip":
                out = dict(copy_content)
                out["de_ai_polish_gate"] = pre_decision.as_dict()
                out["de_ai_polished"] = False
                out["de_ai_method"] = "skipped_stage0_human_like"
                return out

        try:
            # P1c-S3b: through the Tool Gateway — this is the billable call in
            # this agent (one LLM polish), so its timeout, retry policy and
            # trace event matter rather than being left to the call site.
            polished_result = await self.tools.invoke(
                "content.polish_copy",
                {
                    "selected_title": title,
                    "body_text": body,
                    "cta": str(copy_content.get("cta") or ""),
                    "tone": str(copy_content.get("tone") or ""),
                    "niche": niche,
                    "revision_hints": list(revision_hints or []),
                    "use_llm": True,
                },
            )
        except Exception as e:
            logger.warning("de_ai_taste polish skipped: %s", e)
            return copy_content

        if not polished_result.ok:
            logger.warning("de_ai_taste polish skipped: %s", polished_result.error)
            return copy_content

        polished = polished_result.value
        if not isinstance(polished, dict):
            return copy_content

        out = dict(copy_content)
        if polished.get("selected_title"):
            out["selected_title"] = polished["selected_title"]
            # Keep title_candidates coherent when first candidate matched old title.
            candidates = out.get("title_candidates")
            if isinstance(candidates, list) and candidates and str(candidates[0]) == title:
                candidates = [polished["selected_title"], *candidates[1:]]
                out["title_candidates"] = candidates
        if polished.get("body_text"):
            out["body_text"] = polished["body_text"]
        if polished.get("cta") is not None and str(polished.get("cta") or "").strip():
            out["cta"] = polished["cta"]
        if polished.get("tone"):
            out["tone"] = polished["tone"]
        if polished.get("changes"):
            out["de_ai_changes"] = polished["changes"]
        if polished.get("ai_signals_found"):
            out["de_ai_signals"] = polished["ai_signals_found"]
        out["de_ai_polished"] = bool(polished.get("polished"))
        out["de_ai_method"] = str(polished.get("method") or "")

        if stage0 is not None:
            polished_stage = assess_stage(
                str(out.get("selected_title") or title),
                str(out.get("body_text") or body),
            )
            post_decision = decide_after_polish(stage0, polished_stage)
            if post_decision.action != "accept":
                kept = dict(copy_content)
                kept["de_ai_polish_gate"] = post_decision.as_dict()
                kept["de_ai_polished"] = False
                kept["de_ai_method"] = f"reverted_{post_decision.reason}"
                return kept
            out["de_ai_polish_gate"] = post_decision.as_dict()
        return out

    async def _algorithmic_de_ai_variants(
        self,
        variants: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Cheap cliché scrub for multi-style variants (no extra LLM calls).

        P1c-S3: routed through the Tool Gateway (``PassStyle.MAPPING`` — the
        payload *is* the mapping this tool reads). A failed scrub keeps the
        variant as generated rather than dropping it.
        """
        if not variants:
            return variants

        polished_variants: list[dict[str, Any]] = []
        for variant in variants:
            if not isinstance(variant, dict):
                polished_variants.append(variant)
                continue
            scrubbed = await self.tools.invoke(
                "content.algorithmic_de_ai",
                {
                    "selected_title": variant.get("title") or "",
                    "body_text": variant.get("body") or "",
                    "cta": variant.get("cta") or "",
                    "tone": variant.get("tone") or "",
                },
            )
            result = scrubbed.value
            if not scrubbed.ok or not isinstance(result, dict):
                logger.warning(
                    "algorithmic_de_ai 跳过 (%s): %s", variant.get("title"), scrubbed.error
                )
                polished_variants.append(variant)
                continue
            item = dict(variant)
            if result.get("selected_title"):
                item["title"] = result["selected_title"]
            if result.get("body_text"):
                item["body"] = result["body_text"]
            if result.get("cta"):
                item["cta"] = result["cta"]
            polished_variants.append(item)
        return polished_variants
