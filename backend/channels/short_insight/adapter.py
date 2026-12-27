"""Tier 1 Short-Insight Thread Adapter for Jike (即刻) and X (M2-2)."""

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

__all__ = ["ShortInsightChannelAdapter"]


class ShortInsightChannelAdapter:
    """Native short-form insight / thread adapter parameterized for Jike or X."""

    capabilities: frozenset[str] = frozenset(
        {"adapt", "compliance", "publish", "sync", "reconcile"}
    )

    def __init__(self, platform: ChannelPlatform = "x") -> None:
        if platform not in {"jike", "x"}:
            raise ValueError(
                f"ShortInsightChannelAdapter only supports 'jike' or 'x', got {platform}"
            )
        self.platform: ChannelPlatform = platform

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
        max_post = 280 if self.platform == "x" else 500
        raw_points = asset.structured_body.get("key_points")
        points = (
            [str(p).strip() for p in raw_points if str(p).strip()]
            if isinstance(raw_points, list)
            else []
        )
        posts = [f"1/ {asset.thesis}"[:max_post]]
        for idx, pt in enumerate(points[:5], start=2):
            posts.append(f"{idx}/ {pt}"[:max_post])
        if asset.evidence_ids:
            posts.append(f"Evidence: {', '.join(asset.evidence_ids[:3])}"[:max_post])
        body = "\n\n---\n\n".join(posts)
        title = asset.thesis[:60]
        raw_tags = asset.structured_body.get("tags") or []
        return ChannelDraft(
            platform=self.platform,
            binding_id=binding_id,
            asset_id=asset.asset_id,
            asset_version=asset.version,
            title=title,
            body=body,
            sections=posts,
            tags=[str(t).strip() for t in raw_tags if str(t).strip()],
            format_kind="thread" if self.platform == "x" else "jike_insight",
            metadata={"post_count": len(posts), "max_post_chars": max_post},
            content_digest=compute_draft_digest(title, body),
        )

    async def check_compliance(
        self, draft: ChannelDraft, binding_id: str
    ) -> ChannelComplianceResult:
        _ = binding_id
        lexicon = scan_text(f"{draft.title}\n{draft.body}")
        blocking: list[str] = []
        if lexicon.is_blocking:
            blocking.append(f"lexicon_hit:{', '.join(h.term for h in lexicon.hits)}")
        max_post = 280 if self.platform == "x" else 500
        if any(len(sec) > max_post for sec in draft.sections):
            blocking.append(f"{self.platform}_post_exceeds_{max_post}_chars")
        return ChannelComplianceResult(
            allowed=not blocking,
            platform=self.platform,
            blocking_reasons=blocking,
            warnings=[],
            rules_checked=["compliance_lexicon", f"{self.platform}_length_limit"],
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
                platform=self.platform,
                effect_key=effect_key,
                external_id=f"dryrun_{self.platform}_{effect_key}",
                content_digest=digest,
            )
        return ChannelPublishResult(
            status="failed",
            platform=self.platform,
            effect_key=effect_key,
            content_digest=digest,
            error=f"{self.platform} publishing API credentials not configured",
        )

    async def sync_metrics(
        self, binding_id: str, cursor: str | None = None
    ) -> ChannelMetrics:
        return ChannelMetrics(
            platform=self.platform,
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
            platform=self.platform,
            detail=f"remote {self.platform} reconcile requires configured API gateway",
        )
