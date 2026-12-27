"""Tier 2 knowledge-vault adapter for Notion and Obsidian (M5-4).

Exports a portable Markdown knowledge card with YAML frontmatter (asset
lineage, model revision, sensitivity, evidence ids) so personal knowledge can
be imported into either vault without vendor lock-in.  Writes stay local.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from typing import Any

from backend.channels.local_bundle import LocalBundleChannelAdapter
from backend.channels.protocol import (
    CanonicalAsset,
    ChannelDraft,
    ChannelPlatform,
    compute_draft_digest,
)

__all__ = ["KnowledgeVaultAdapter"]


class KnowledgeVaultAdapter(LocalBundleChannelAdapter):
    """Markdown knowledge card exporter for Notion / Obsidian vaults."""

    def __init__(self, platform: ChannelPlatform = "obsidian") -> None:
        if platform not in {"notion", "obsidian", "github"}:
            raise ValueError(
                "KnowledgeVaultAdapter only supports 'notion', 'obsidian' or 'github', "
                f"got {platform}"
            )
        super().__init__(platform)
        self.format_kind = f"{platform}_knowledge_note"

    async def read_signals(self, binding_id: str, query: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Read markdown notes from an explicitly configured local directory.

        ``source_dir`` (or ``vault_dir``) must be present in the query; the
        import route builds it from the owner-scoped channel binding config.
        This adapter never scans implicit user directories or follows symlinks.
        """
        _ = binding_id
        source_dir = str(query.get("source_dir") or query.get("vault_dir") or "").strip()
        if not source_dir:
            return []
        try:
            max_files = int(query.get("max_files", 50))
        except (TypeError, ValueError):
            max_files = 50
        from backend.channels.knowledge.reader import scan_local_markdown

        return await asyncio.to_thread(
            scan_local_markdown,
            source_dir,
            max_files=max_files,
        )

    async def adapt_preview(
        self,
        asset: CanonicalAsset,
        binding_id: str,
        context: Mapping[str, Any],
    ) -> ChannelDraft:
        _ = context
        title = str(asset.structured_body.get("title") or asset.thesis).strip()[:120]
        raw_points = asset.structured_body.get("key_points")
        points = (
            [str(item).strip() for item in raw_points if str(item).strip()]
            if isinstance(raw_points, list)
            else []
        )
        tags = [str(t).strip() for t in (asset.structured_body.get("tags") or []) if str(t).strip()]
        frontmatter = [
            "---",
            f'title: "{title.replace(chr(34), "")}"',
            f"asset_id: {asset.asset_id}",
            f"model_revision: {asset.model_revision}",
            f"sensitivity: {asset.sensitivity}",
            f"source_captures: {json.dumps(list(asset.source_capture_ids), ensure_ascii=False)}",
            f"evidence_ids: {json.dumps(list(asset.evidence_ids), ensure_ascii=False)}",
            f"tags: {json.dumps(tags, ensure_ascii=False)}",
            "---",
            "",
        ]
        lines = [f"# {title}", "", f"> {asset.thesis}", ""]
        if points:
            lines.extend(["## 核心论点", "", *[f"- {point}" for point in points], ""])
        if asset.evidence_ids:
            lines.extend(["## 证据索引", "", *[f"- `{eid}`" for eid in asset.evidence_ids], ""])
        if asset.source_capture_ids:
            lines.extend(
                [
                    "## 来源捕获",
                    "",
                    *[f"- `{cid}`" for cid in asset.source_capture_ids],
                    "",
                ]
            )
        if asset.audience_intent:
            lines.extend(["## 目标读者", "", asset.audience_intent, ""])
        if self.platform == "obsidian":
            if tags:
                lines.extend(["## 标签", "", " ".join(f"#[[{tag}]]" for tag in tags), ""])
            lines.extend(
                [
                    "## 返回链接",
                    "",
                    "[[Personal Brain]] · [[Canonical Assets]]",
                    "",
                ]
            )
        elif self.platform == "github":
            lines.extend(
                [
                    "## GitHub 归档提示",
                    "",
                    "将本文件放入仓库 `docs/knowledge/` 目录；frontmatter 保留 "
                    "asset_id 与 evidence_ids，便于文档站点或 Actions 反向追溯。",
                    "",
                ]
            )
        else:
            lines.extend(
                [
                    "## Notion 导入提示",
                    "",
                    "将本 Markdown 粘贴到 Notion 页面；frontmatter 字段会映射为页面属性。",
                    "",
                ]
            )
        body = "\n".join([*frontmatter, *lines]).strip() + "\n"
        return ChannelDraft(
            platform=self.platform,
            binding_id=binding_id,
            asset_id=asset.asset_id,
            asset_version=asset.version,
            title=title,
            body=body,
            sections=["frontmatter", "thesis", "key_points", "evidence"],
            tags=tags,
            format_kind=self.format_kind,
            metadata={
                "backlinks": ["Personal Brain", "Canonical Assets"]
                if self.platform == "obsidian"
                else [],
                "evidence_ids": list(asset.evidence_ids),
            },
            content_digest=compute_draft_digest(title, body),
        )

    def _extra_compliance_checks(self, draft: ChannelDraft) -> list[str]:
        if not draft.body.startswith("---\n"):
            return ["missing_yaml_frontmatter"]
        return []
