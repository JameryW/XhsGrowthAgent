"""Import local knowledge-vault signals into the Capture Inbox (M9).

Signals read from Notion/Obsidian/GitHub knowledge channels are stored as
``vault`` captures, which are always downgraded to ``EXTERNAL_DOCUMENT`` with
``verified=False`` and a bounded TTL.  The import is deterministic and
idempotent per content hash; existing source refs are skipped.
"""

from __future__ import annotations

import hashlib
from typing import Any

from backend.channels.registry import get_default_channel_registry
from backend.db.captures import CaptureSourceKind, list_capture_items
from backend.db.personal_identity import get_channel_binding
from backend.services.capture_service import create_capture

__all__ = ["KNOWLEDGE_IMPORT_PLATFORMS", "import_channel_signals"]

KNOWLEDGE_IMPORT_PLATFORMS: frozenset[str] = frozenset({"notion", "obsidian", "github"})


async def import_channel_signals(
    *,
    owner_user_id: str,
    channel_id: str,
    limit: int = 50,
) -> dict[str, Any] | None:
    """Read signals from an owned knowledge channel and create inbox captures.

    Returns ``None`` when the channel binding is missing/foreign.  Raises
    ``ValueError`` for non-knowledge platforms, missing ``source_dir`` config,
    or invalid source directories.
    """
    owner = (owner_user_id or "").strip()
    cid = (channel_id or "").strip()
    if not owner or not cid:
        return None
    binding = await get_channel_binding(cid, owner_user_id=owner)
    if binding is None:
        return None
    if binding.platform not in KNOWLEDGE_IMPORT_PLATFORMS:
        raise ValueError(f"platform {binding.platform!r} does not support local knowledge import")
    config = binding.config if isinstance(binding.config, dict) else {}
    source_dir = str(config.get("source_dir") or config.get("vault_dir") or "").strip()
    if not source_dir:
        raise ValueError("channel binding config requires source_dir for knowledge import")
    bounded_limit = max(1, min(200, int(limit)))
    adapter = get_default_channel_registry().require(binding.platform)
    signals = await adapter.read_signals(
        binding.channel_id,
        {"source_dir": source_dir, "max_files": bounded_limit},
    )

    existing_items = await list_capture_items(owner, limit=200)
    existing_refs = {item.source_ref for item in existing_items if item.source_ref}
    account_id = binding.account_ref if binding.platform == "xhs" else ""
    created_ids: list[str] = []
    skipped = 0
    for signal in signals[:bounded_limit]:
        content = str(signal.get("content") or "").strip()
        if not content:
            continue
        relative = str(signal.get("source_ref") or "unknown.md").strip()
        digest = str(
            signal.get("content_hash") or hashlib.sha256(content.encode("utf-8")).hexdigest()
        )
        source_ref = f"knowledge://{binding.platform}/{relative}#{digest[:12]}"
        if source_ref in existing_refs:
            skipped += 1
            continue
        raw_tags = signal.get("tags")
        tags = list(
            dict.fromkeys(
                [
                    *(str(tag).strip() for tag in (raw_tags if isinstance(raw_tags, list) else [])),
                    "knowledge_vault",
                    binding.platform,
                ]
            )
        )[:20]
        item = await create_capture(
            owner_user_id=owner,
            content=content,
            source_kind=CaptureSourceKind.VAULT,
            title=str(signal.get("title") or relative)[:300],
            source_ref=source_ref,
            tags=[tag for tag in tags if tag],
            account_id=account_id,
        )
        existing_refs.add(source_ref)
        created_ids.append(item.capture_id)
    return {
        "channel_id": binding.channel_id,
        "platform": binding.platform,
        "scanned": len(signals),
        "created": len(created_ids),
        "skipped_existing": skipped,
        "capture_ids": created_ids,
    }
