"""Tier 2 podcast channel adapter (M5-4).

Produces a spoken-word episode bundle: opening, chaptered talking points,
show notes, evidence callouts, and a deterministic duration estimate.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.channels.local_bundle import LocalBundleChannelAdapter
from backend.channels.protocol import (
    CanonicalAsset,
    ChannelDraft,
    ChannelPlatform,
    compute_draft_digest,
)

__all__ = ["PodcastChannelAdapter"]

_CHARS_PER_MINUTE = 240


def _points(asset: CanonicalAsset) -> list[str]:
    raw = asset.structured_body.get("key_points")
    if not isinstance(raw, list):
        return []
    return [str(item).strip() for item in raw if str(item).strip()]


class PodcastChannelAdapter(LocalBundleChannelAdapter):
    """Podcast episode script + show notes bundle."""

    format_kind = "podcast_episode_bundle"

    def __init__(self, platform: ChannelPlatform = "podcast") -> None:
        super().__init__(platform)

    async def adapt_preview(
        self,
        asset: CanonicalAsset,
        binding_id: str,
        context: Mapping[str, Any],
    ) -> ChannelDraft:
        _ = context
        title = str(asset.structured_body.get("title") or asset.thesis).strip()[:120]
        points = _points(asset)
        opening = f"今天想聊一个我反复验证过的判断：{asset.thesis}"
        chapters: list[dict[str, Any]] = [{"label": "开场", "start_seconds": 0}]
        lines = [
            f"# {title}",
            "",
            "> 播客口播稿 · 本地导出包（未连接外部平台）",
            "",
            "## 开场",
            "",
            opening,
            "",
        ]
        elapsed_chars = len(opening)
        for idx, point in enumerate(points, start=1):
            start_seconds = int(elapsed_chars / _CHARS_PER_MINUTE * 60)
            chapters.append({"label": f"要点 {idx}", "start_seconds": start_seconds})
            lines.extend([f"## 要点 {idx}", "", point, ""])
            elapsed_chars += len(point)
        lines.extend(
            [
                "## Show Notes",
                "",
                f"- 核心主张：{asset.thesis}",
                f"- 目标听众：{asset.audience_intent or '未指定'}",
            ]
        )
        if asset.evidence_ids:
            lines.append(f"- 证据索引：{', '.join(asset.evidence_ids)}")
        body = "\n".join(lines).strip() + "\n"
        estimated_seconds = max(30, int(elapsed_chars / _CHARS_PER_MINUTE * 60))
        return ChannelDraft(
            platform=self.platform,
            binding_id=binding_id,
            asset_id=asset.asset_id,
            asset_version=asset.version,
            title=title,
            body=body,
            sections=[opening, *points],
            tags=[
                str(t).strip() for t in (asset.structured_body.get("tags") or []) if str(t).strip()
            ],
            format_kind=self.format_kind,
            metadata={
                "chapters": chapters,
                "estimated_duration_seconds": estimated_seconds,
                "show_notes": True,
            },
            content_digest=compute_draft_digest(title, body),
        )
