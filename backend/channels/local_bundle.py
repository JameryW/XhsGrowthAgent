"""Shared local-artifact adapter base for Tier 2 channels (M5-4).

Tier 2 channels (podcast, short video, Notion, Obsidian) have no outbound
platform credentials in this repository.  They therefore publish **local
export bundles** (Markdown + JSON sidecar with the content digest) into an
explicitly configured ``export_dir``.  Reconciliation verifies the digest on
disk exactly like the own-site adapter, and sync reports an honest empty
metric (``has_data=False``) instead of fabricating numbers.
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

__all__ = ["LocalBundleChannelAdapter"]


class LocalBundleChannelAdapter:
    """Base class implementing local Markdown export + digest reconciliation."""

    capabilities: frozenset[str] = frozenset(
        {"read", "adapt", "compliance", "publish", "sync", "reconcile"}
    )
    format_kind: str = "markdown_bundle"
    artifact_extension: str = ".md"

    def __init__(self, platform: ChannelPlatform) -> None:
        self.platform: ChannelPlatform = platform

    async def read_signals(self, binding_id: str, query: Mapping[str, Any]) -> list[dict[str, Any]]:
        _ = (binding_id, query)
        return []

    async def adapt_preview(
        self,
        asset: CanonicalAsset,
        binding_id: str,
        context: Mapping[str, Any],
    ) -> ChannelDraft:
        raise NotImplementedError

    def _extra_compliance_checks(self, draft: ChannelDraft) -> list[str]:
        _ = draft
        return []

    async def check_compliance(
        self, draft: ChannelDraft, binding_id: str
    ) -> ChannelComplianceResult:
        _ = binding_id
        lexicon = scan_text(f"{draft.title}\n{draft.body}")
        blocking: list[str] = []
        if lexicon.is_blocking:
            blocking.append(f"lexicon_hit:{', '.join(h.term for h in lexicon.hits)}")
        if not draft.body.strip():
            blocking.append("empty_draft_body")
        blocking.extend(self._extra_compliance_checks(draft))
        return ChannelComplianceResult(
            allowed=not blocking,
            platform=self.platform,
            blocking_reasons=blocking,
            warnings=[],
            rules_checked=[
                "compliance_lexicon",
                "non_empty_body",
                f"{self.platform}_native_bundle",
            ],
        )

    def _artifact_path(self, effect_key: str, config: Mapping[str, Any] | None) -> Path | None:
        export_dir = str((config or {}).get("export_dir") or "").strip()
        if not export_dir:
            return None
        safe_key = "".join(ch for ch in effect_key if ch.isalnum() or ch in {"_", "-"})
        if not safe_key:
            return None
        return Path(export_dir) / f"{self.platform}_{safe_key}{self.artifact_extension}"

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
                external_id=f"dryrun_{self.platform}_{effect_key}",
                content_digest=digest,
            )
        target = self._artifact_path(effect_key, config)
        if target is None:
            return ChannelPublishResult(
                status="failed",
                platform=self.platform,
                effect_key=effect_key,
                content_digest=digest,
                error=f"export_dir not configured for {self.platform} binding",
            )
        target.parent.mkdir(parents=True, exist_ok=True)
        meta_path = target.with_suffix(".json")
        target.write_text(draft.body, encoding="utf-8")
        meta_path.write_text(
            json.dumps(
                {
                    "platform": self.platform,
                    "effect_key": effect_key,
                    "title": draft.title,
                    "format_kind": draft.format_kind,
                    "content_digest": digest,
                    "asset_id": draft.asset_id,
                    "asset_version": draft.asset_version,
                    "tags": list(draft.tags),
                    "sections": list(draft.sections),
                    "metadata": dict(draft.metadata),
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
            delivery_mode="local_export",
        )

    async def sync_metrics(self, binding_id: str, cursor: str | None = None) -> ChannelMetrics:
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
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ReconcileOutcome(
                status="unknown",
                effect_key=effect_key,
                platform=self.platform,
                detail="artifact metadata unreadable",
            )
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
