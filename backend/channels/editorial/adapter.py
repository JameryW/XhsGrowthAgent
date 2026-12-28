"""Native editorial bundles for Douyin, Bilibili, Zhihu and Weibo (M21).

These platforms have no public write credentials in this repository, so the
adapters stay honest: each produces a platform-native Markdown + JSON bundle
through ``LocalBundleChannelAdapter`` with digest reconciliation and an
explicit manual-upload checklist.  No external publish is faked.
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

__all__ = [
    "BilibiliChannelAdapter",
    "DouyinChannelAdapter",
    "WeiboChannelAdapter",
    "ZhihuChannelAdapter",
]

BILIBILI_TITLE_LIMIT = 80
WEIBO_BODY_LIMIT = 2000


def _points(asset: CanonicalAsset, limit: int = 5) -> list[str]:
    raw = asset.structured_body.get("key_points")
    if isinstance(raw, list):
        values = [str(item).strip() for item in raw if str(item).strip()]
        if values:
            return values[:limit]
    fallback = str(asset.structured_body.get("summary") or asset.thesis).strip()
    return [fallback] if fallback else []


def _tags(asset: CanonicalAsset, context: Mapping[str, Any]) -> list[str]:
    raw = asset.structured_body.get("tags") or context.get("tags") or []
    if not isinstance(raw, list):
        return []
    return [str(tag).lstrip("#").strip() for tag in raw if str(tag).strip()]


def _ai_state(asset: CanonicalAsset, context: Mapping[str, Any]) -> tuple[bool | None, bool]:
    if "ai_generated" in asset.structured_body:
        raw = asset.structured_body.get("ai_generated")
        return (bool(raw) if raw is not None else None), True
    if "ai_generated" in context:
        raw = context.get("ai_generated")
        return (bool(raw) if raw is not None else None), True
    return None, False


def _ai_note(ai_generated: bool | None) -> str:
    if ai_generated is True:
        return "是（按平台规则完成 AI 生成标注）"
    if ai_generated is False:
        return "否（若后期加入 AI 生成内容需重新核对）"
    return "未声明（上传前确认；如含 AI 生成内容需标注）"


def _timestamp(seconds: int) -> str:
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def _merge_compliance(
    base: ChannelComplianceResult,
    *,
    platform: ChannelPlatform,
    blocking: list[str],
    warnings: list[str] | None = None,
    extra_rules: list[str],
) -> ChannelComplianceResult:
    merged_blocking = list(dict.fromkeys([*base.blocking_reasons, *blocking]))
    merged_warnings = list(dict.fromkeys([*base.warnings, *(warnings or [])]))
    return ChannelComplianceResult(
        allowed=not merged_blocking,
        platform=platform,
        blocking_reasons=merged_blocking,
        warnings=merged_warnings,
        rules_checked=[*base.rules_checked, *extra_rules],
    )


def _validate_platform(platform: ChannelPlatform, expected: str, class_name: str) -> None:
    if platform != expected:
        raise ValueError(f"{class_name} only supports {expected!r}, got {platform!r}")


class DouyinChannelAdapter(LocalBundleChannelAdapter):
    """Douyin short-video script, caption and cover bundle."""

    format_kind = "douyin_video_script"
    capabilities: frozenset[str] = frozenset(
        {"adapt", "compliance", "publish", "sync", "reconcile", "local_export"}
    )

    def __init__(self, platform: ChannelPlatform = "douyin") -> None:
        _validate_platform(platform, "douyin", "DouyinChannelAdapter")
        super().__init__(platform)

    async def adapt_preview(
        self,
        asset: CanonicalAsset,
        binding_id: str,
        context: Mapping[str, Any],
    ) -> ChannelDraft:
        raw_title = str(asset.structured_body.get("title") or asset.thesis).strip()
        title = raw_title[:30]
        points = _points(asset, limit=4)
        tags = _tags(asset, context)
        ai_generated, ai_declared = _ai_state(asset, context)
        ai_note = _ai_note(ai_generated)
        scenes: list[dict[str, Any]] = [
            {
                "start_seconds": 0,
                "end_seconds": 3,
                "voiceover": asset.thesis[:80],
                "visual": "近景直对镜头，抛出核心问题或结论（9:16 竖屏）",
            }
        ]
        cursor = 3
        for index, point in enumerate(points, start=1):
            scenes.append(
                {
                    "start_seconds": cursor,
                    "end_seconds": cursor + 8,
                    "voiceover": point[:100],
                    "visual": f"要点 {index} 字幕卡 + 对应实拍/B-roll 画面",
                }
            )
            cursor += 8
        scenes.append(
            {
                "start_seconds": cursor,
                "end_seconds": cursor + 4,
                "voiceover": (f"写给{asset.audience_intent or '想一起成长的你'}：先收藏，再实践。"),
                "visual": "结尾定格 + 关注/评论引导",
            }
        )
        cursor += 4
        caption = "\n".join(
            [
                title,
                asset.thesis,
                " ".join(f"#{tag}" for tag in tags) if tags else "",
            ]
        ).strip()
        cover_text = title
        lines = [
            f"# {title}",
            "",
            "> 抖音短视频 · 口播脚本与发布包（本地导出；真实发布需在抖音创作者中心/开放平台完成）",
            "",
            "## 发布文案",
            "",
            caption,
            "",
            f"## 口播与镜头（目标约 {cursor} 秒 · 9:16 竖屏）",
            "",
            "| 时间 | 口播 | 画面 |",
            "| --- | --- | --- |",
        ]
        for scene in scenes:
            lines.append(
                f"| {scene['start_seconds']}–{scene['end_seconds']}s "
                f"| {scene['voiceover']} | {scene['visual']} |"
            )
        lines.extend(
            [
                "",
                "## 封面文案",
                "",
                cover_text,
                "",
                "## 发布前核对",
                "",
                f"- AI 内容标注：{ai_note}",
                "- [ ] 使用已获授权的素材、人物肖像与音乐",
                "- [ ] 字幕校对，无第三方平台水印",
                "- [ ] 话题标签与发布时间按账号定位确认",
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
            sections=[str(scene["voiceover"]) for scene in scenes],
            tags=tags,
            format_kind=self.format_kind,
            metadata={
                "aspect_ratio": "9:16",
                "target_duration_seconds": cursor,
                "scenes": scenes,
                "caption": caption,
                "cover_text": cover_text,
                "hashtags": [f"#{tag}" for tag in tags],
                "ai_generated": ai_generated,
                "ai_generated_declared": ai_declared,
                "ai_disclosure_note": ai_note,
                "delivery_mode": "manual_upload_required",
            },
            content_digest=compute_draft_digest(title, body),
        )

    async def check_compliance(
        self, draft: ChannelDraft, binding_id: str
    ) -> ChannelComplianceResult:
        base = await super().check_compliance(draft, binding_id)
        metadata = dict(draft.metadata)
        blocking: list[str] = []
        warnings: list[str] = []
        if metadata.get("aspect_ratio") != "9:16":
            blocking.append("douyin_requires_9_16_aspect_ratio")
        if not metadata.get("scenes"):
            blocking.append("douyin_missing_script_scenes")
        if not str(metadata.get("caption") or "").strip():
            blocking.append("douyin_missing_caption")
        if metadata.get("ai_generated") is None:
            warnings.append("douyin_ai_disclosure_unconfirmed")
        return _merge_compliance(
            base,
            platform=self.platform,
            blocking=blocking,
            warnings=warnings,
            extra_rules=[
                "douyin_vertical_9_16",
                "douyin_script_scenes",
                "douyin_ai_disclosure_check",
            ],
        )


class BilibiliChannelAdapter(LocalBundleChannelAdapter):
    """Bilibili video title, description, chapters and script bundle."""

    format_kind = "bilibili_video_kit"
    capabilities: frozenset[str] = frozenset(
        {"adapt", "compliance", "publish", "sync", "reconcile", "local_export"}
    )

    def __init__(self, platform: ChannelPlatform = "bilibili") -> None:
        _validate_platform(platform, "bilibili", "BilibiliChannelAdapter")
        super().__init__(platform)

    async def adapt_preview(
        self,
        asset: CanonicalAsset,
        binding_id: str,
        context: Mapping[str, Any],
    ) -> ChannelDraft:
        raw_title = str(asset.structured_body.get("title") or asset.thesis).strip()
        title = raw_title[:BILIBILI_TITLE_LIMIT]
        points = _points(asset, limit=5)
        tags = _tags(asset, context)
        ai_generated, ai_declared = _ai_state(asset, context)
        summary = str(asset.structured_body.get("summary") or asset.thesis).strip()
        chapters: list[dict[str, Any]] = [
            {"timestamp": "00:00", "label": "开场与核心结论", "voiceover": asset.thesis}
        ]
        cursor = 60
        for index, point in enumerate(points, start=1):
            chapters.append(
                {
                    "timestamp": _timestamp(cursor),
                    "label": f"论点 {index}：{point[:30]}",
                    "voiceover": point,
                }
            )
            cursor += 60
        chapters.append(
            {
                "timestamp": _timestamp(cursor),
                "label": "总结与互动",
                "voiceover": (
                    f"总结：{asset.thesis}。如果这期对你有帮助，欢迎点赞、投币、收藏并关注。"
                ),
            }
        )
        cursor += 30
        description_lines = [
            summary,
            "",
            "本期围绕以下要点展开：",
            *[f"· {point}" for point in points],
            "",
            "如果这期对你有帮助，欢迎一键三连并在评论区留下你的问题。",
        ]
        if tags:
            description_lines.extend(["", " ".join(f"#{tag}" for tag in tags)])
        description = "\n".join(description_lines).strip()
        cover_text = title[:18]
        lines = [
            f"# {title}",
            "",
            "> 哔哩哔哩视频 · 标题、简介、章节与口播脚本包"
            "（本地导出；真实投稿需在 B 站创作中心完成）",
            "",
            f"## 视频标题（不超过 {BILIBILI_TITLE_LIMIT} 字符）",
            "",
            title,
            "",
            "## 视频简介",
            "",
            description,
            "",
            "## 章节时间戳",
            "",
            *[f"- {chapter['timestamp']} {chapter['label']}" for chapter in chapters],
            "",
            "## 口播脚本",
            "",
        ]
        for chapter in chapters:
            lines.extend(
                [
                    f"### {chapter['timestamp']} {chapter['label']}",
                    "",
                    str(chapter["voiceover"]),
                    "",
                ]
            )
        lines.extend(
            [
                "## 封面与互动",
                "",
                f"- 封面文案：{cover_text}",
                "- 置顶评论：你最想先解决哪一个问题？",
                f"- AI 内容标注：{_ai_note(ai_generated)}",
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
            sections=list(points),
            tags=tags,
            format_kind=self.format_kind,
            metadata={
                "title_limit": BILIBILI_TITLE_LIMIT,
                "target_duration_seconds": cursor,
                "chapters": chapters,
                "description": description,
                "cover_text": cover_text,
                "ai_generated": ai_generated,
                "ai_generated_declared": ai_declared,
                "ai_disclosure_note": _ai_note(ai_generated),
                "delivery_mode": "manual_upload_required",
            },
            content_digest=compute_draft_digest(title, body),
        )

    async def check_compliance(
        self, draft: ChannelDraft, binding_id: str
    ) -> ChannelComplianceResult:
        base = await super().check_compliance(draft, binding_id)
        blocking: list[str] = []
        if len(draft.title) > BILIBILI_TITLE_LIMIT:
            blocking.append(f"bilibili_title_over_{BILIBILI_TITLE_LIMIT}_chars")
        chapters = draft.metadata.get("chapters")
        if not isinstance(chapters, list) or not chapters:
            blocking.append("bilibili_missing_chapters")
        return _merge_compliance(
            base,
            platform=self.platform,
            blocking=blocking,
            extra_rules=["bilibili_title_limit", "bilibili_chapter_outline"],
        )


class ZhihuChannelAdapter(LocalBundleChannelAdapter):
    """Zhihu long-form answer/column argument bundle."""

    format_kind = "zhihu_answer_essay"
    capabilities: frozenset[str] = frozenset(
        {"adapt", "compliance", "publish", "sync", "reconcile", "local_export"}
    )

    def __init__(self, platform: ChannelPlatform = "zhihu") -> None:
        _validate_platform(platform, "zhihu", "ZhihuChannelAdapter")
        super().__init__(platform)

    async def adapt_preview(
        self,
        asset: CanonicalAsset,
        binding_id: str,
        context: Mapping[str, Any],
    ) -> ChannelDraft:
        raw_title = str(asset.structured_body.get("title") or asset.thesis).strip()
        question = raw_title if raw_title.endswith(("？", "?")) else f"如何理解「{raw_title}」？"
        points = _points(asset, limit=5)
        raw_details = asset.structured_body.get("point_details")
        details = (
            [str(detail).strip() for detail in raw_details if str(detail).strip()]
            if isinstance(raw_details, list)
            else []
        )
        tags = _tags(asset, context)
        ai_generated, ai_declared = _ai_state(asset, context)
        summary = str(asset.structured_body.get("summary") or asset.thesis).strip()
        lines = [
            f"# {question}",
            "",
            "> 知乎回答 / 专栏 · 论证结构与发布包（本地导出；真实发布需在知乎创作中心完成）",
            "",
            "## 开篇结论",
            "",
            asset.thesis,
            "",
            "## 背景与问题",
            "",
            summary,
            "",
            "## 论证",
            "",
        ]
        for index, point in enumerate(points, start=1):
            detail = details[index - 1] if index - 1 < len(details) else ""
            lines.extend(
                [
                    f"### {index}. {point}",
                    "",
                    detail or "（请在此补充亲身案例、反例或可核验证据，避免空泛下结论。）",
                    "",
                ]
            )
        if asset.audience_intent:
            lines.extend(["## 适用边界", "", f"本文语境面向：{asset.audience_intent}。", ""])
        lines.extend(
            [
                "## 收束",
                "",
                f"如果只记住一句话：{asset.thesis}",
                "",
            ]
        )
        if tags:
            lines.extend(["## 话题标签", "", " ".join(f"#{tag}" for tag in tags), ""])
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
            title=question,
            body=body,
            sections=list(points),
            tags=tags,
            format_kind=self.format_kind,
            metadata={
                "question": question,
                "argument_count": len(points),
                "arguments": points,
                "ai_generated": ai_generated,
                "ai_generated_declared": ai_declared,
                "ai_disclosure_note": _ai_note(ai_generated),
                "delivery_mode": "manual_upload_required",
            },
            content_digest=compute_draft_digest(question, body),
        )

    async def check_compliance(
        self, draft: ChannelDraft, binding_id: str
    ) -> ChannelComplianceResult:
        base = await super().check_compliance(draft, binding_id)
        blocking: list[str] = []
        if not draft.title.strip():
            blocking.append("zhihu_missing_question")
        if not draft.metadata.get("arguments"):
            blocking.append("zhihu_missing_arguments")
        return _merge_compliance(
            base,
            platform=self.platform,
            blocking=blocking,
            extra_rules=["zhihu_question_present", "zhihu_argument_outline"],
        )


class WeiboChannelAdapter(LocalBundleChannelAdapter):
    """Weibo microblog / long-post bundle with native #topic# markers."""

    format_kind = "weibo_microblog"
    capabilities: frozenset[str] = frozenset(
        {"adapt", "compliance", "publish", "sync", "reconcile", "local_export"}
    )

    def __init__(self, platform: ChannelPlatform = "weibo") -> None:
        _validate_platform(platform, "weibo", "WeiboChannelAdapter")
        super().__init__(platform)

    async def adapt_preview(
        self,
        asset: CanonicalAsset,
        binding_id: str,
        context: Mapping[str, Any],
    ) -> ChannelDraft:
        raw_title = str(asset.structured_body.get("title") or asset.thesis).strip()
        title = raw_title[:40]
        points = _points(asset, limit=5)
        tags = _tags(asset, context)
        topics = " ".join(f"#{tag}#" for tag in tags)
        ai_generated, ai_declared = _ai_state(asset, context)
        paragraphs = [asset.thesis]
        paragraphs.extend(points)
        if asset.audience_intent:
            paragraphs.append(f"写给{asset.audience_intent}。")
        if topics:
            paragraphs.append(topics)
        sections: list[str] = []
        current: list[str] = []
        current_len = 0
        for paragraph in paragraphs:
            addition = len(paragraph) + (2 if current else 0)
            if current and current_len + addition > WEIBO_BODY_LIMIT:
                sections.append("\n\n".join(current))
                current = [paragraph]
                current_len = len(paragraph)
            else:
                current.append(paragraph)
                current_len += addition
        if current:
            sections.append("\n\n".join(current))
        body = "\n\n---\n\n".join(sections)
        lines = [
            f"# {title}",
            "",
            "> 微博 · 正文与话题发布包（本地导出；真实发布需在微博创作者平台完成）",
            "",
            "## 微博正文",
            "",
            body,
            "",
            "## 发布前核对",
            "",
            f"- AI 内容标注：{_ai_note(ai_generated)}",
            "- [ ] 话题标签、@ 对象与配图授权已确认",
            "- [ ] 如需配图：优先九宫格信息卡或实拍图，保持统一视觉风格",
            "",
        ]
        if asset.evidence_ids:
            lines.extend(
                [
                    "## 证据索引",
                    "",
                    *[f"- {evidence_id}" for evidence_id in asset.evidence_ids],
                    "",
                ]
            )
        final_body = "\n".join(lines).strip() + "\n"
        return ChannelDraft(
            platform=self.platform,
            binding_id=binding_id,
            asset_id=asset.asset_id,
            asset_version=asset.version,
            title=title,
            body=final_body,
            sections=sections,
            tags=tags,
            format_kind=self.format_kind,
            metadata={
                "body_limit": WEIBO_BODY_LIMIT,
                "post_count": len(sections),
                "topics": tags,
                "topic_text": topics,
                "ai_generated": ai_generated,
                "ai_generated_declared": ai_declared,
                "ai_disclosure_note": _ai_note(ai_generated),
                "delivery_mode": "manual_upload_required",
            },
            content_digest=compute_draft_digest(title, final_body),
        )

    async def check_compliance(
        self, draft: ChannelDraft, binding_id: str
    ) -> ChannelComplianceResult:
        base = await super().check_compliance(draft, binding_id)
        blocking: list[str] = []
        sections = list(draft.sections) or ([draft.body] if draft.body.strip() else [])
        for index, section in enumerate(sections, start=1):
            if len(section) > WEIBO_BODY_LIMIT:
                blocking.append(f"weibo_post_{index}_exceeds_{WEIBO_BODY_LIMIT}_chars")
        return _merge_compliance(
            base,
            platform=self.platform,
            blocking=blocking,
            extra_rules=["weibo_body_limit"],
        )
