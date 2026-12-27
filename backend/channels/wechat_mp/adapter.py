"""Tier 1 WeChat Official Account (公众号图文草稿箱) Channel Adapter (M2-2)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.channels.protocol import (
    CanonicalAsset,
    ChannelComplianceResult,
    ChannelDraft,
    ChannelMetrics,
    ChannelPlatform,
    ChannelPublishResult,
    ReconcileOutcome,
    compute_draft_digest,
)
from backend.services.compliance.lexicon import scan_text

__all__ = ["WechatMpChannelAdapter"]


class WechatMpChannelAdapter:
    """Native long-form essay adapter for WeChat Official Account drafts."""

    platform: ChannelPlatform = "wechat_mp"
    capabilities: frozenset[str] = frozenset(
        {"adapt", "compliance", "publish", "sync", "reconcile"}
    )

    async def read_signals(
        self, binding_id: str, query: Mapping[str, Any]
    ) -> list[dict[str, Any]]:
        _ = (binding_id, query)
        return []

    async def adapt_preview(
        self,
        asset: CanonicalAsset,
        binding_id: str,
        context: Mapping[str, Any],
    ) -> ChannelDraft:
        _ = context
        title = str(asset.structured_body.get("title") or asset.thesis).strip()[:64]
        digest = str(asset.structured_body.get("summary") or asset.thesis).strip()[:120]
        raw_points = asset.structured_body.get("key_points")
        points = (
            [str(p).strip() for p in raw_points if str(p).strip()]
            if isinstance(raw_points, list)
            else [asset.thesis]
        )
        parts = [f"摘要：{digest}", "", f"## 引言\n{asset.thesis}", ""]
        for idx, pt in enumerate(points[:6], start=1):
            parts.extend([f"## {idx:02d}｜{pt[:24]}", pt, ""])
        if asset.audience_intent:
            parts.extend(["## 写在最后", f"本文写给：{asset.audience_intent}"])
        body = "\n".join(parts).strip()
        return ChannelDraft(
            platform="wechat_mp",
            binding_id=binding_id,
            asset_id=asset.asset_id,
            asset_version=asset.version,
            title=title,
            body=body,
            sections=[f"0{i}" for i in range(1, min(len(points), 6) + 1)],
            tags=[
                str(t).strip()
                for t in (asset.structured_body.get("tags") or [])
                if str(t).strip()
            ],
            format_kind="wechat_longform_draft",
            metadata={"digest": digest, "cover_brief": asset.thesis[:40]},
            content_digest=compute_draft_digest(title, body),
        )

    async def check_compliance(
        self, draft: ChannelDraft, binding_id: str
    ) -> ChannelComplianceResult:
        _ = binding_id
        lexicon = scan_text(f"{draft.title}\n{draft.body}")
        blocking: list[str] = []
        warnings: list[str] = []
        if lexicon.is_blocking:
            blocking.append(f"lexicon_hit:{', '.join(h.term for h in lexicon.hits)}")
        if len(draft.title) > 64:
            blocking.append("wechat_title_exceeds_64_chars")
        if len(str(draft.metadata.get("digest") or "")) > 120:
            warnings.append("wechat_digest_exceeds_120_chars")
        return ChannelComplianceResult(
            allowed=not blocking,
            platform="wechat_mp",
            blocking_reasons=blocking,
            warnings=warnings,
            rules_checked=["compliance_lexicon", "wechat_title_limit", "wechat_digest_limit"],
        )

    async def publish_asset(
        self,
        draft: ChannelDraft,
        effect_key: str,
        binding_id: str,
        *,
        config: Mapping[str, Any] | None = None,
        dry_run: bool = False,
    ) -> ChannelPublishResult:
        _ = (binding_id, config)
        digest = draft.content_digest or compute_draft_digest(draft.title, draft.body)
        if dry_run:
            return ChannelPublishResult(
                status="confirmed",
                platform="wechat_mp",
                effect_key=effect_key,
                external_id=f"dryrun_wechat_{effect_key}",
                content_digest=digest,
            )
        return ChannelPublishResult(
            status="failed",
            platform="wechat_mp",
            effect_key=effect_key,
            content_digest=digest,
            error="wechat_mp draftbox API credentials not configured",
        )

    async def sync_metrics(
        self, binding_id: str, cursor: str | None = None
    ) -> ChannelMetrics:
        return ChannelMetrics(
            platform="wechat_mp",
            binding_id=binding_id,
            has_data=False,
            cursor=cursor,
        )

    async def reconcile_effect(
        self,
        effect_key: str,
        binding_id: str,
        *,
        config: Mapping[str, Any] | None = None,
        expected_digest: str = "",
    ) -> ReconcileOutcome:
        _ = (binding_id, config, expected_digest)
        return ReconcileOutcome(
            status="unknown",
            effect_key=effect_key,
            platform="wechat_mp",
            detail="remote draftbox reconcile requires configured API gateway",
        )
