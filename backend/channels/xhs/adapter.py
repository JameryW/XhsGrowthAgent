"""Tier 0 Reference Channel Adapter: Xiaohongshu (XHS).

Wraps existing compliance lexicon rules without altering legacy XHS graph or
browser publishing paths. Direct external writes remain gated by ToolGateway
and explicit dry-run / export safety.
"""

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

__all__ = ["XhsChannelAdapter"]


def _extract_points(asset: CanonicalAsset) -> list[str]:
    points = asset.structured_body.get("key_points")
    if isinstance(points, list):
        return [str(p).strip() for p in points if str(p).strip()]
    body = str(asset.structured_body.get("summary") or asset.thesis).strip()
    return [body] if body else []


class XhsChannelAdapter:
    """First-class reference adapter preserving Xiaohongshu native structure."""

    platform: ChannelPlatform = "xhs"
    capabilities: frozenset[str] = frozenset(
        {"read", "adapt", "compliance", "publish", "sync", "reconcile", "engage"}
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
        raw_title = str(asset.structured_body.get("title") or asset.thesis).strip()
        # XHS native headline discipline: compact <= 20 chars.
        title = raw_title[:20]
        points = _extract_points(asset)
        raw_tags = asset.structured_body.get("tags") or context.get("tags") or []
        tags = [str(t).lstrip("#").strip() for t in raw_tags if str(t).strip()][:8]
        if not tags:
            tags = ["个人成长", "认知复利"]

        lines = [f"先说结论：{asset.thesis}", ""]
        for idx, point in enumerate(points[:5], start=1):
            lines.append(f"{idx}. {point}")
        if asset.audience_intent:
            lines.extend(["", f"适合谁看：{asset.audience_intent}"])
        lines.extend(["", " ".join(f"#{tag}" for tag in tags)])
        body = "\n".join(lines).strip()

        slides = [
            f"封面：{title}",
            *[f"内页{i}：{p[:36]}" for i, p in enumerate(points[:4], start=1)],
        ]
        return ChannelDraft(
            platform="xhs",
            binding_id=binding_id,
            asset_id=asset.asset_id,
            asset_version=asset.version,
            title=title,
            body=body,
            sections=slides,
            tags=tags,
            format_kind="xhs_carousel",
            metadata={"slide_count": len(slides), "niche": str(context.get("niche") or "")},
            content_digest=compute_draft_digest(title, body),
        )

    async def check_compliance(
        self, draft: ChannelDraft, binding_id: str
    ) -> ChannelComplianceResult:
        _ = binding_id
        niche = str(draft.metadata.get("niche") or "")
        lexicon = scan_text(f"{draft.title}\n{draft.body}", niche=niche)
        blocking: list[str] = []
        warnings: list[str] = []
        if lexicon.is_blocking:
            terms = ", ".join(hit.term for hit in lexicon.hits)
            blocking.append(f"lexicon_hit:{terms}")
        if len(draft.title) > 20:
            blocking.append("xhs_title_exceeds_20_chars")
        if len(draft.body) > 1000:
            warnings.append("xhs_body_exceeds_1000_chars")
        return ChannelComplianceResult(
            allowed=not blocking,
            platform="xhs",
            blocking_reasons=blocking,
            warnings=warnings,
            rules_checked=["compliance_lexicon", "xhs_title_limit", "xhs_body_length"],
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
                platform="xhs",
                effect_key=effect_key,
                external_id=f"dryrun_{effect_key}",
                content_digest=digest,
            )
        # Live XHS publishes must run through the existing CreatorAgent publish
        # gateway + CDP session lock, never silently from the generic adapter.
        return ChannelPublishResult(
            status="failed",
            platform="xhs",
            effect_key=effect_key,
            content_digest=digest,
            error="live xhs publish requires CreatorAgent ToolGateway approval workflow",
        )

    async def sync_metrics(
        self, binding_id: str, cursor: str | None = None
    ) -> ChannelMetrics:
        return ChannelMetrics(
            platform="xhs",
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
            platform="xhs",
            detail="reconcile live xhs effects via creator_stats readback",
        )
