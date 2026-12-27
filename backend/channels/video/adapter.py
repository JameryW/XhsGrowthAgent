"""Tier 2 short-video storyboard adapter (M5-4).

Turns a CanonicalAsset into a deterministic shot list with voiceover,
visual direction, and per-shot duration — a local production bundle, not a
renderer or an uploader.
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

__all__ = ["VideoChannelAdapter"]


class VideoChannelAdapter(LocalBundleChannelAdapter):
    """Short-video storyboard bundle (hook → points → CTA)."""

    format_kind = "short_video_storyboard"

    def __init__(self, platform: ChannelPlatform = "video") -> None:
        super().__init__(platform)

    async def adapt_preview(
        self,
        asset: CanonicalAsset,
        binding_id: str,
        context: Mapping[str, Any],
    ) -> ChannelDraft:
        _ = context
        title = str(asset.structured_body.get("title") or asset.thesis).strip()[:80]
        raw_points = asset.structured_body.get("key_points")
        points = (
            [str(item).strip() for item in raw_points if str(item).strip()]
            if isinstance(raw_points, list)
            else []
        )
        shots: list[dict[str, Any]] = [
            {
                "shot": 1,
                "duration_seconds": 5,
                "voiceover": asset.thesis,
                "visual": "大字钩子标题 + 人物直视镜头（9:16 竖屏）",
            }
        ]
        for idx, point in enumerate(points[:5], start=2):
            shots.append(
                {
                    "shot": idx,
                    "duration_seconds": 12,
                    "voiceover": point,
                    "visual": f"要点 {idx - 1} 字幕卡 + B-roll 佐证画面",
                }
            )
        shots.append(
            {
                "shot": len(shots) + 1,
                "duration_seconds": 6,
                "voiceover": f"写给{asset.audience_intent or '想一起成长的你'}：先收藏，再实践。",
                "visual": "收束画面 + 关注/收藏提示",
            }
        )
        lines = [
            f"# {title}",
            "",
            "> 短视频分镜脚本 · 本地导出包（9:16 竖屏，未连接外部平台）",
            "",
        ]
        for shot in shots:
            lines.extend(
                [
                    f"## Shot {shot['shot']} · {shot['duration_seconds']}s",
                    "",
                    f"- 口播：{shot['voiceover']}",
                    f"- 画面：{shot['visual']}",
                    "",
                ]
            )
        if asset.evidence_ids:
            lines.extend(["## 证据索引", "", *[f"- {eid}" for eid in asset.evidence_ids], ""])
        body = "\n".join(lines).strip() + "\n"
        total_seconds = sum(int(shot["duration_seconds"]) for shot in shots)
        return ChannelDraft(
            platform=self.platform,
            binding_id=binding_id,
            asset_id=asset.asset_id,
            asset_version=asset.version,
            title=title,
            body=body,
            sections=[str(shot["voiceover"]) for shot in shots],
            tags=[
                str(t).strip() for t in (asset.structured_body.get("tags") or []) if str(t).strip()
            ],
            format_kind=self.format_kind,
            metadata={
                "shots": shots,
                "total_duration_seconds": total_seconds,
                "aspect_ratio": "9:16",
            },
            content_digest=compute_draft_digest(title, body),
        )
