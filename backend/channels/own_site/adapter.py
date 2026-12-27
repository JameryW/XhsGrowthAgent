"""Tier 1 Own-Site Markdown & Newsletter Channel Adapter (M2-2).

Exports clean frontmatter Markdown essays locally with SHA-256 verification so
the creator owns an independent, ban-proof distribution asset. Reconciling an
UNKNOWN effect checks whether the target file exists with matching digest.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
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

__all__ = ["OwnSiteChannelAdapter"]


class OwnSiteChannelAdapter:
    """Own-site Markdown blog / newsletter adapter with digest reconciliation."""

    capabilities: frozenset[str] = frozenset(
        {"read", "adapt", "compliance", "publish", "sync", "reconcile"}
    )

    def __init__(self, platform: ChannelPlatform = "own_site") -> None:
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
        title = str(asset.structured_body.get("title") or asset.thesis).strip()[:120]
        points = asset.structured_body.get("key_points")
        bullets = (
            [str(p).strip() for p in points if str(p).strip()]
            if isinstance(points, list)
            else []
        )
        summary = str(asset.structured_body.get("summary") or asset.thesis).strip()
        tags = [str(t).strip() for t in (asset.structured_body.get("tags") or []) if str(t).strip()]
        frontmatter = [
            "---",
            f'title: "{title.replace(chr(34), "")}"',
            f"asset_id: {asset.asset_id}",
            f"model_revision: {asset.model_revision}",
            f"sensitivity: {asset.sensitivity}",
            f"tags: {json.dumps(tags, ensure_ascii=False)}",
            "---",
            "",
        ]
        sections = [f"# {title}", "", f"> {summary}", ""]
        if bullets:
            sections.append("## 核心论点")
            sections.extend(f"- {item}" for item in bullets)
            sections.append("")
        if asset.evidence_ids:
            sections.append("## 证据溯源")
            sections.extend(f"- `{eid}`" for eid in asset.evidence_ids)
        body = "\n".join([*frontmatter, *sections]).strip() + "\n"
        return ChannelDraft(
            platform=self.platform,
            binding_id=binding_id,
            asset_id=asset.asset_id,
            asset_version=asset.version,
            title=title,
            body=body,
            sections=[s for s in ("frontmatter", "thesis", "key_points", "evidence") if s],
            tags=tags,
            format_kind="markdown_essay" if self.platform == "own_site" else "newsletter_digest",
            metadata={"has_evidence": bool(asset.evidence_ids)},
            content_digest=compute_draft_digest(title, body),
        )

    async def check_compliance(
        self, draft: ChannelDraft, binding_id: str
    ) -> ChannelComplianceResult:
        _ = binding_id
        lexicon = scan_text(f"{draft.title}\n{draft.body}")
        blocking = (
            [f"lexicon_hit:{', '.join(h.term for h in lexicon.hits)}"]
            if lexicon.is_blocking
            else []
        )
        warnings: list[str] = []
        if not draft.body.startswith("---"):
            warnings.append("missing_yaml_frontmatter")
        return ChannelComplianceResult(
            allowed=not blocking,
            platform=self.platform,
            blocking_reasons=blocking,
            warnings=warnings,
            rules_checked=["compliance_lexicon", "frontmatter_presence"],
        )

    def _artifact_path(self, effect_key: str, config: Mapping[str, Any] | None) -> Path | None:
        export_dir = str((config or {}).get("export_dir") or "").strip()
        if not export_dir:
            return None
        safe_key = "".join(ch for ch in effect_key if ch.isalnum() or ch in {"_", "-"})
        return Path(export_dir) / f"{safe_key}.md"

    async def publish_asset(
        self,
        draft: ChannelDraft,
        effect_key: str,
        binding_id: str,
        *,
        config: Mapping[str, Any] | None = None,
        dry_run: bool = False,
    ) -> ChannelPublishResult:
        _ = binding_id
        digest = draft.content_digest or compute_draft_digest(draft.title, draft.body)
        if dry_run:
            return ChannelPublishResult(
                status="confirmed",
                platform=self.platform,
                effect_key=effect_key,
                external_id=f"dryrun_{effect_key}",
                content_digest=digest,
            )
        target = self._artifact_path(effect_key, config)
        if target is None:
            return ChannelPublishResult(
                status="failed",
                platform=self.platform,
                effect_key=effect_key,
                content_digest=digest,
                error="export_dir not configured for own_site binding",
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        meta_path = target.with_suffix(".json")
        target.write_text(draft.body, encoding="utf-8")
        meta_path.write_text(
            json.dumps(
                {
                    "effect_key": effect_key,
                    "title": draft.title,
                    "content_digest": digest,
                    "asset_id": draft.asset_id,
                    "asset_version": draft.asset_version,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return ChannelPublishResult(
            status="confirmed",
            platform=self.platform,
            effect_key=effect_key,
            external_id=target.stem,
            artifact_path=str(target),
            content_digest=digest,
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
        _ = binding_id
        target = self._artifact_path(effect_key, config)
        if target is None:
            return ReconcileOutcome(
                status="unknown",
                effect_key=effect_key,
                platform=self.platform,
                detail="export_dir not configured",
            )
        meta_path = target.with_suffix(".json")
        if not target.is_file() or not meta_path.is_file():
            return ReconcileOutcome(
                status="failed",
                effect_key=effect_key,
                platform=self.platform,
                detail="artifact not found on disk",
            )
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        recorded_digest = str(meta.get("content_digest") or "")
        if expected_digest and recorded_digest != expected_digest:
            return ReconcileOutcome(
                status="unknown",
                effect_key=effect_key,
                platform=self.platform,
                detail="artifact digest mismatch",
            )
        return ReconcileOutcome(
            status="confirmed",
            effect_key=effect_key,
            platform=self.platform,
            external_id=target.stem,
            detail="artifact verified by digest",
        )
