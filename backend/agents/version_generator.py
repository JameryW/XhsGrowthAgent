"""版本生成 Agent.

Two modes of operation:
1. Standard (no style_selected): uses draft_content + optimization_analysis
   to generate conservative/balanced/aggressive A/B/C variants.
2. Style-selected (style_selected=True): uses draft_content (from the
   user's style choice) as the base, generating A/B/C variants that
   preserve the selected style while varying optimization intensity.
"""

from __future__ import annotations

import logging
from typing import Any, cast

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.store.base import BaseStore

from backend.agents.base import BaseAgent
from backend.config.models import TaskType
from backend.context.compiler import ContextCompiler
from backend.context.models import RunContext
from backend.models.outputs import ContentVersionsOutput, normalize_content_versions
from backend.models.structured import StructuredOutputError
from backend.services.evaluation_contracts import CandidateScore, evaluate_groupwise
from backend.services.temporal_contracts import NarrativeAnchor, narrative_anchors
from backend.state.schema import WorkflowPhase, XHSGrowthState

logger = logging.getLogger(__name__)

_compiler = ContextCompiler()


def _versions_present(output: ContentVersionsOutput) -> str | None:
    """Empty versions get one corrective retry, then are accepted as empty.

    Same disposition as ``copywriter._variants_present``, and the two are not
    merged into one factory: they answer different prompts, so each one's
    correction says what *its* model left out. ``accept_last_valid`` is what
    keeps the old outcome — ``content_versions: []`` in the update — reachable,
    because an empty version list is a shape the node already handles.
    """
    if output.versions:
        return None
    return (
        "上一次回答里 versions 是空的。请严格按 JSON 规范输出 versions 数组，"
        "其中含 A/B/C 三个版本。"
    )


def _narrative_anchor_prompt() -> str:
    """Render the three orthogonal narrative anchors for the A/B/C prompt."""
    lines = ["叙事锚点（A/B/C 依次对应，不要三个版本用同一种结构）："]
    for index, anchor in enumerate(narrative_anchors()):
        letter = "ABC"[index] if index < 3 else str(index + 1)
        lines.append(
            f"- {letter}版｜{anchor.label}：标题={anchor.title_pattern}；"
            f"结构={' → '.join(anchor.structure)}；语气={anchor.tone}"
        )
    return "\n".join(lines)


def _attach_narrative_anchors(versions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Tag each generated version with the anchor its A/B/C slot represents."""
    anchors: tuple[NarrativeAnchor, ...] = narrative_anchors()
    tagged: list[dict[str, Any]] = []
    for index, version in enumerate(versions):
        if not isinstance(version, dict):
            tagged.append(version)
            continue
        item = dict(version)
        anchor = anchors[index % len(anchors)]
        item["narrative_anchor"] = anchor.as_dict()
        tagged.append(item)
    return tagged


def _attach_groupwise(versions: list[dict[str, Any]]) -> dict[str, Any]:
    """Rank the A/B/C versions relative to one another (GRS/GAR).

    The three dimensions deliberately mirror the version prompt: judged quality
    (``predicted_score``), concrete copy depth, and whether the visual plan is
    specified. Group-relative ranking is advisory — the caller's existing
    selected version is untouched; only ``version_groupwise`` and per-version
    ``groupwise_rank`` are added.
    """
    candidates: list[CandidateScore] = []
    for index, version in enumerate(versions):
        if not isinstance(version, dict):
            continue
        candidate_id = str(version.get("version_id") or version.get("id") or f"v{index + 1}")
        body = str(version.get("body") or "")
        prompts = version.get("image_prompts") or []
        candidates.append(
            CandidateScore(
                candidate_id=candidate_id,
                scores={
                    "quality": _clamp_score(version.get("predicted_score")),
                    "copy_depth": min(100.0, len(body) / 3.0),
                    "visual_readiness": min(100.0, len(prompts) * 25.0)
                    if isinstance(prompts, (list, tuple))
                    else 0.0,
                },
            )
        )
    report = evaluate_groupwise(candidates).as_dict()
    ranking = [str(row.get("candidate_id") or "") for row in report.get("ranking") or []]
    ranks = {candidate_id: index + 1 for index, candidate_id in enumerate(ranking)}
    leader = str(report.get("leader") or "")
    supporting = next((candidate_id for candidate_id in ranking if candidate_id != leader), "")
    by_id = {candidate.candidate_id: candidate for candidate in candidates}
    merge_hints: list[str] = []
    if leader in by_id and supporting in by_id:
        leader_scores = by_id[leader].scores
        support_scores = by_id[supporting].scores
        for dimension, value in support_scores.items():
            if value > leader_scores.get(dimension, 0.0):
                merge_hints.append(
                    f"{dimension}: 参考 {supporting}（{value:.1f} > "
                    f"{leader_scores.get(dimension, 0.0):.1f}）"
                )
    report["recommended_version_id"] = leader
    report["synthesis"] = {
        "strategy": "leader_with_runner_up_hints",
        "base_version_id": leader,
        "supporting_version_id": supporting,
        "merge_hints": merge_hints,
    }
    roles = {leader: "base", supporting: "support"}
    for index, version in enumerate(versions):
        if not isinstance(version, dict):
            continue
        candidate_id = str(version.get("version_id") or version.get("id") or f"v{index + 1}")
        version["groupwise_rank"] = ranks.get(candidate_id)
        version["synthesis_role"] = roles.get(candidate_id, "candidate")
    return report


def _clamp_score(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(100.0, number))


class VersionGeneratorAgent(BaseAgent):
    """版本生成 Agent."""

    task_type = TaskType.VERSION_GEN
    agent_name = "version_generator"
    prompt_file = "version_generator.yaml"

    def _compile_system_prompt(self, state: XHSGrowthState) -> str:
        """System prompt via ContextCompiler（S4-6 纯模板批，主/变体两拼装点
        共用）。本 agent 不读 niche（不在 consumer-map §五隐式默认清单），
        传 "" 不新造默认值。"""
        run_context = RunContext(
            thread_id=str(state.get("session_id") or ""),
            account_id=str(state.get("account_id", "default")),
            niche=str(state.get("niche", "")),
            values=state,
        )
        return _compiler.compile_prompt(run_context, self.prompt_template["system"]).render()

    async def execute(self, state: XHSGrowthState, store: BaseStore) -> dict[str, Any]:
        """执行版本生成."""
        self._reset_llm_perf()
        style_selected = state.get("style_selected", False)
        draft = cast("dict[str, Any] | None", state.get("draft_content"))
        analysis = cast("dict[str, Any] | None", state.get("optimization_analysis"))

        # Style-selected mode: draft_content comes from selected style variant
        if style_selected and draft and draft.get("text"):
            return await self._generate_from_selected_style(state, draft, analysis)

        # Standard mode: build synthetic draft from shooting_plan when draft_content is empty
        if not draft or not draft.get("text"):
            draft = self._build_draft_from_shooting_plan(state)
            if draft:
                logger.info("Using synthetic draft from shooting_plan for version generation")

        # 缺少草稿时返回空版本
        if not draft or not draft.get("text"):
            logger.info("No draft content available, skipping version generation")
            return {
                "content_versions": [],
                "phase": WorkflowPhase.CREATING,
            }

        if not analysis:
            logger.info("No optimization analysis provided, skipping version generation")
            return {
                "content_versions": [],
                "phase": WorkflowPhase.CREATING,
            }

        return await self._generate_from_analysis(state, draft, analysis)

    async def _generate_from_selected_style(
        self,
        state: XHSGrowthState,
        draft: dict[str, Any],
        analysis: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Generate A/B/C variants based on the user-selected style.

        The draft_content already contains the style the user chose.
        Generate conservative/balanced/aggressive versions that keep
        the style but vary optimization intensity.
        """
        system_prompt = self._compile_system_prompt(state)

        # Build analysis context (may be partial for brief mode)
        analysis_ctx = ""
        if analysis:
            gaps = analysis.get("gaps", [])
            suggestions = analysis.get("suggestions", [])
            viral_patterns = analysis.get("viral_patterns", [])
            gaps_str = (
                "\n".join(
                    [
                        f"- [{g.get('severity', '中')}] "
                        f"{g.get('dimension', '')}: {g.get('description', '')}"
                        for g in gaps[:5]
                    ]
                )
                or "无差距分析"
            )
            suggestions_str = (
                "\n".join(
                    [
                        f"- [P{s.get('priority', 3)}] {s.get('dimension', '')}: "
                        f"{s.get('action', '')} ({s.get('reasoning', '')})"
                        for s in suggestions[:5]
                    ]
                )
                or "无优化建议"
            )
            patterns_str = "\n".join([f"- {p}" for p in viral_patterns[:5]]) or "无爆款模式"
            analysis_ctx = f"""
差距分析：
{gaps_str}

优化建议：
{suggestions_str}

爆款模式：
{patterns_str}"""

        user_msg = f"""用户已选择一种笔记风格，请基于该风格生成3个优化版本。

选中的风格草稿标题：{draft.get("title", "未提供")}
选中的风格草稿正文：{(draft.get("text") or "")[:800]}
选中的风格标签：{", ".join(draft.get("hashtags") or []) or "无"}
选中的风格视觉建议：{draft.get("style_suggestion", "未提供")}
{analysis_ctx}

请保持选中风格的整体调性，生成3个版本：
- A版：保守优化 — 微调标题钩子、少量增删、保持原文节奏
- B版：平衡优化 — 适度强化爆款特征、优化结构、增强CTA
- C版：激进优化 — 大幅重组开头、最大化互动触发点、强化争议性

{_narrative_anchor_prompt()}

请输出JSON：
{{
  "versions": [
    {{
      "version_id": "a",
      "version_type": "conservative",
      "title": "标题（含emoji，≤20字）",
      "body": "正文内容",
      "hashtags": ["#标签1", "#标签2"],
      "tone": "语气描述",
      "style_suggestion": "视觉风格建议",
      "visual_style": "视觉风格关键词",
      "color_palette": {{ "primary": "#hex", "secondary": "#hex", "accent": "#hex" }}
    }},
    ...
  ]
}}"""

        return await self._write_versions(
            state,
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_msg),
            ],
            label="from selected style (A/B/C)",
        )

    async def _generate_from_analysis(
        self,
        state: XHSGrowthState,
        draft: dict[str, Any],
        analysis: dict[str, Any],
    ) -> dict[str, Any]:
        """Standard A/B/C generation from optimization analysis (original logic)."""
        # 构建差距和建议字符串
        gaps = analysis.get("gaps", [])
        gaps_str = (
            "\n".join(
                [
                    f"- [{g.get('severity', '中')}]"
                    f" {g.get('dimension', '')}: {g.get('description', '')}"
                    for g in gaps[:5]
                ]
            )
            or "无差距分析"
        )

        suggestions = analysis.get("suggestions", [])
        suggestions_str = (
            "\n".join(
                [
                    f"- [P{s.get('priority', 3)}] {s.get('dimension', '')}: "
                    f"{s.get('action', '')} ({s.get('reasoning', '')})"
                    for s in suggestions[:5]
                ]
            )
            or "无优化建议"
        )

        viral_patterns = analysis.get("viral_patterns", [])
        patterns_str = "\n".join([f"- {p}" for p in viral_patterns[:5]]) or "无爆款模式"

        # 构建系统提示
        system_prompt = self._compile_system_prompt(state)

        # 构建用户消息
        user_msg = f"""原始草稿标题：{draft.get("title", "未提供")}
原始草稿正文：{(draft.get("text") or "")[:800]}
原始标签：{", ".join(draft.get("hashtags") or []) or "无"}
原始风格建议：{draft.get("style_suggestion", "未提供")}

差距分析：
{gaps_str}

优化建议：
{suggestions_str}

爆款模式：
{patterns_str}

{_narrative_anchor_prompt()}
"""

        return await self._write_versions(
            state,
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_msg),
            ],
            label="A/B/C",
        )

    async def _write_versions(
        self,
        state: XHSGrowthState,
        messages: list[Any],
        *,
        label: str,
    ) -> dict[str, Any]:
        """Ask once, normalise, assemble the update — shared by both entry points.

        The two call sites were the same twenty-five lines twice: parse, mint
        missing ids, log a count, build ``updates``, and auto-apply a lone
        version onto ``copy_content``/``visual_plan``. The only difference was
        one log word, which meant a fix to the auto-apply block had to be found
        in both. ``label`` is what keeps the two log lines distinguishable.
        """
        try:
            versions = normalize_content_versions(
                await self._llm_structured(
                    messages,
                    ContentVersionsOutput,
                    validator=_versions_present,
                    accept_last_valid=True,
                )
            )
        except StructuredOutputError as exc:
            # No payload ever satisfied the schema — degrade to the old
            # "zero versions" outcome, which the node already handles.
            logger.warning(
                "version_generator: no usable versions after %d attempt(s): %s",
                len(exc.attempts),
                exc,
            )
            versions = []

        versions = _attach_narrative_anchors(versions)
        groupwise = _attach_groupwise(versions)
        logger.info(f"Generated {len(versions)} content versions ({label})")

        updates: dict[str, Any] = {
            "content_versions": versions,
            "version_groupwise": groupwise,
            "phase": WorkflowPhase.CREATING,
        }
        # Ledger #61 (opt-in): challenge repeated claims that no source material
        # supports.  The report rides state so review/API surfaces can show it;
        # the publish gate is what refuses an unattended publish.
        from backend.services.claim_audit import evaluate_variant_claims

        claims = evaluate_variant_claims(state, variants=versions)
        if claims.checked:
            updates["claim_audit"] = claims.as_dict()
        # When only 1 version is generated, auto-apply it
        if len(versions) == 1:
            version = versions[0]
            updates["copy_content"] = {
                **(state.get("copy_content") or {}),
                "selected_title": version.get("title", ""),
                "title_candidates": [version.get("title", "")],
                "body_text": version.get("body", ""),
                "hashtags": version.get("hashtags", []),
                "tone": version.get("tone", ""),
            }
            updates["visual_plan"] = {
                "cover_prompt": version.get("style_suggestion", ""),
                "style": version.get("visual_style", ""),
                "color_palette": version.get("color_palette", {}),
            }

        return updates

    def _build_draft_from_shooting_plan(self, state: XHSGrowthState) -> dict[str, Any] | None:
        """Build a synthetic draft_content from shooting_plan (brief mode)."""
        sp = state.get("shooting_plan")
        if not sp or not sp.get("body_copy"):
            return None
        titles = sp.get("title_candidates", [])
        return {
            "title": titles[0] if titles else "",
            "text": sp.get("body_copy", ""),
            "hashtags": (sp.get("required_hashtags", []) or [])
            + (sp.get("optional_hashtags", []) or []),
        }
