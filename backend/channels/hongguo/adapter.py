"""Hongguo (红果短剧) short-drama production and upload bundle adapter (M21).

Hongguo's creator platform is a manual upload workflow, not a public write API.
The adapter therefore produces a deterministic, vertical 9:16 short-drama
package (episode outline, hooks/cliffhangers, >=100-character synopsis, tags and
platform checklist) and exports it through the standard local bundle path with
digest reconciliation.  It never pretends a fake live publish happened.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.channels.local_bundle import LocalBundleChannelAdapter
from backend.channels.protocol import (
    CanonicalAsset,
    ChannelComplianceResult,
    ChannelDraft,
    ChannelPlatform,
    compute_draft_digest,
)

__all__ = ["HongguoChannelAdapter"]

_DEFAULT_CHECKLIST = (
    "全剧统一 9:16 竖屏，无黑边、无第三方水印；分辨率以平台最新后台要求为准。",
    "单集成片按约 90 秒设计，实际时长、码率与分辨率以红果创作者后台最新规范为准。",
    "上传前核对视频编码（H.264/MP4）与音频参数（AAC 44.1kHz），以平台最新说明为准。",
    "字幕清晰可读；如含 AI 生成画面或剧情，片头 3 秒、封面与上传信息页同时标注。",
    "备齐剧名、不少于 100 字简介、分类、完整分集大纲、前三集摘要与海报。",
    "完成版权、素材授权、演员/制作方与签约主体确认。",
)


def _clean_tags(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [str(tag).lstrip("#").strip() for tag in raw if str(tag).strip()]


def _synopsis(asset: CanonicalAsset, points: list[str]) -> str:
    summary = str(asset.structured_body.get("summary") or "").strip()
    parts = [f"本剧围绕「{asset.thesis}」展开。"]
    if summary and summary not in asset.thesis:
        parts.append(summary)
    for index, point in enumerate(points, start=1):
        parts.append(f"第 {index} 集推进：{point}。")
    if asset.audience_intent:
        parts.append(f"面向{asset.audience_intent}，以强钩子开场、连续冲突和集尾悬念驱动追更。")
    synopsis = "".join(parts)
    if len(synopsis) < 100:
        synopsis += (
            "本剧采用竖屏短剧节奏，围绕核心冲突连续推进人物选择与关系变化；"
            "具体角色名、场景与对白由创作者在制作阶段确认。"
        )
    return synopsis


def _episodes(asset: CanonicalAsset, points: list[str]) -> list[dict[str, Any]]:
    episodes: list[dict[str, Any]] = []
    total = len(points)
    for index, point in enumerate(points, start=1):
        if index == 1:
            hook = f"开场即抛出核心冲突：{asset.thesis[:40]}"
        else:
            hook = f"承接上一集悬念，冲突继续升级：{point[:40]}"
        if index < total:
            cliffhanger = f"局势看似明朗时出现反转，引出下一集：{points[index][:40]}"
        else:
            audience = asset.audience_intent or "观众"
            cliffhanger = f"主角必须做出最终选择；把{audience}最想知道的答案留到下一集。"
        episodes.append(
            {
                "episode": index,
                "title": f"第 {index} 集",
                "target_seconds": 90,
                "hook": hook,
                "beat": point,
                "cliffhanger": cliffhanger,
            }
        )
    return episodes


def _ai_flag(asset: CanonicalAsset, context: Mapping[str, Any]) -> tuple[bool | None, bool]:
    if "ai_generated" in asset.structured_body:
        raw = asset.structured_body.get("ai_generated")
        return (bool(raw) if raw is not None else None), True
    if "ai_generated" in context:
        raw = context.get("ai_generated")
        return (bool(raw) if raw is not None else None), True
    return None, False


def _ai_note(ai_generated: bool | None) -> str:
    if ai_generated is True:
        return "是 — 按平台规则在片头 3 秒、封面与上传信息页标注 AI 生成"
    if ai_generated is False:
        return "否 — 若后期加入 AI 生成画面或剧情，需重新核对并补标"
    return "未声明 — 上传前确认；如含 AI 生成画面或剧情，必须按平台要求标注"


class HongguoChannelAdapter(LocalBundleChannelAdapter):
    """Native 9:16 short-drama production package for 红果短剧."""

    format_kind = "hongguo_short_drama_bundle"
    capabilities: frozenset[str] = frozenset(
        {"adapt", "compliance", "publish", "sync", "reconcile", "local_export"}
    )

    def __init__(self, platform: ChannelPlatform = "hongguo") -> None:
        if platform != "hongguo":
            raise ValueError(f"HongguoChannelAdapter only supports 'hongguo', got {platform!r}")
        super().__init__(platform)

    async def adapt_preview(
        self,
        asset: CanonicalAsset,
        binding_id: str,
        context: Mapping[str, Any],
    ) -> ChannelDraft:
        raw_title = str(asset.structured_body.get("title") or asset.thesis).strip()
        title = raw_title[:30]
        raw_points = asset.structured_body.get("key_points")
        points = (
            [str(point).strip() for point in raw_points if str(point).strip()]
            if isinstance(raw_points, list)
            else []
        )
        if not points:
            summary = str(asset.structured_body.get("summary") or asset.thesis).strip()
            points = [summary or asset.thesis]
        points = points[:3]
        episodes = _episodes(asset, points)
        synopsis = _synopsis(asset, points)
        ai_generated, ai_declared = _ai_flag(asset, context)
        ai_note = _ai_note(ai_generated)
        category = str(
            asset.structured_body.get("category") or context.get("category") or "剧情短剧"
        ).strip()
        tags = _clean_tags(asset.structured_body.get("tags") or context.get("tags") or [])
        if not tags:
            tags = ["短剧"]
        total_seconds = sum(int(episode["target_seconds"]) for episode in episodes)
        lines = [
            f"# {title}",
            "",
            "> 红果短剧 · 竖屏短剧生产与上线资料包（本地导出；真实上传需在红果创作者后台人工完成）",
            "",
            "## 项目概览",
            "",
            f"- 类型：{category}",
            f"- 受众：{asset.audience_intent or '大众'}",
            f"- 集数：{len(episodes)}（可在此基础上扩展）",
            "- 单集目标时长：约 90 秒（以平台最新规则为准）",
            "- 画幅：9:16 竖屏 · 建议 1080×1920",
            f"- AI 内容标注：{ai_note}",
            "",
            "## 上线资料",
            "",
            "### 剧名",
            "",
            title,
            "",
            "### 简介（建议不少于 100 字）",
            "",
            synopsis,
            "",
            "### 分类与标签",
            "",
            f"{category} · {' '.join(f'#{tag}' for tag in tags)}",
            "",
            "## 分集大纲",
            "",
        ]
        for episode in episodes:
            lines.extend(
                [
                    f"### {episode['title']} · 目标 {episode['target_seconds']}s",
                    "",
                    f"- 开场钩子：{episode['hook']}",
                    f"- 剧情推进：{episode['beat']}",
                    f"- 集尾悬念：{episode['cliffhanger']}",
                    "",
                ]
            )
        lines.extend(
            [
                "## 制作与审核核对清单",
                "",
                *[f"- [ ] {item}" for item in _DEFAULT_CHECKLIST],
                "",
            ]
        )
        if asset.evidence_ids:
            lines.extend(
                [
                    "## 证据索引",
                    "",
                    *[f"- {evidence_id}" for evidence_id in asset.evidence_ids],
                    "",
                ]
            )
        body = "\n".join(lines).strip() + "\n"
        return ChannelDraft(
            platform=self.platform,
            binding_id=binding_id,
            asset_id=asset.asset_id,
            asset_version=asset.version,
            title=title,
            body=body,
            sections=[f"{episode['title']}：{episode['beat']}" for episode in episodes],
            tags=tags,
            format_kind=self.format_kind,
            metadata={
                "aspect_ratio": "9:16",
                "recommended_resolution": "1080x1920",
                "episode_count": len(episodes),
                "episodes": episodes,
                "target_episode_seconds": 90,
                "total_target_seconds": total_seconds,
                "synopsis": synopsis,
                "category": category,
                "ai_generated": ai_generated,
                "ai_generated_declared": ai_declared,
                "ai_disclosure_note": ai_note,
                "checklist": list(_DEFAULT_CHECKLIST),
                "delivery_mode": "manual_upload_required",
            },
            content_digest=compute_draft_digest(title, body),
        )

    async def check_compliance(
        self, draft: ChannelDraft, binding_id: str
    ) -> ChannelComplianceResult:
        base = await super().check_compliance(draft, binding_id)
        blocking = list(base.blocking_reasons)
        warnings = list(base.warnings)
        metadata = dict(draft.metadata)
        if metadata.get("aspect_ratio") != "9:16":
            blocking.append("hongguo_requires_9_16_aspect_ratio")
        episodes = metadata.get("episodes")
        if not isinstance(episodes, list) or not episodes:
            blocking.append("hongguo_missing_episode_outline")
        if len(draft.title) > 40:
            blocking.append("hongguo_title_over_40_chars")
        if metadata.get("ai_generated") is None:
            warnings.append("hongguo_ai_disclosure_unconfirmed")
        elif metadata.get("ai_generated") is True:
            warnings.append("hongguo_ai_label_required")
        blocking = list(dict.fromkeys(blocking))
        return ChannelComplianceResult(
            allowed=not blocking,
            platform=self.platform,
            blocking_reasons=blocking,
            warnings=list(dict.fromkeys(warnings)),
            rules_checked=[
                *base.rules_checked,
                "hongguo_vertical_9_16",
                "hongguo_episode_outline",
                "hongguo_ai_disclosure_check",
            ],
        )
