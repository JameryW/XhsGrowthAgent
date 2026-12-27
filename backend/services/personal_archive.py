"""Portable Personal Archive export/verification and graded erasure (M3-3).

Exports a deterministic JSON + Markdown bundle with per-file SHA-256 checksums
that can be verified clean-room without DB access, and exposes graded erasure:
- ``erase_channel_data`` removes one channel (plus ``memory_erasure.erase_account``
  for XHS bindings) while preserving other channels and canonical assets.
- ``erase_person_data`` requires exact ``confirm_person_id`` confirmation,
  cascades account erasures, and purges all personal tables and memory stores.

Honesty invariant: if any underlying erasure step returns warnings, ``complete``
remains ``False`` and the warnings are surfaced verbatim.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from backend.db.canonical_assets import (
    delete_channel_canonical_data,
    delete_person_canonical_assets,
    list_canonical_assets,
    list_distribution_runs,
)
from backend.db.captures import delete_person_captures, list_capture_items
from backend.db.creator_agent import get_repository
from backend.db.erasure import purge_channel_rows, purge_person_rows
from backend.db.personal_identity import (
    delete_person_identity,
    ensure_personal_identity_for_owner,
    get_channel_binding,
    get_personal_identity_by_owner,
    list_channel_bindings,
    unbind_channel,
)
from backend.scheduler.store import delete_person_scheduler_data
from backend.services.memory_erasure import erase_account

__all__ = [
    "ARCHIVE_FORMAT_VERSION",
    "erase_channel_data",
    "erase_person_data",
    "export_personal_archive",
    "verify_personal_archive",
]

ARCHIVE_FORMAT_VERSION = 2


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _to_jsonl(items: Sequence[Mapping[str, Any]]) -> str:
    if not items:
        return ""
    return "\n".join(json.dumps(item, ensure_ascii=False, sort_keys=True) for item in items) + "\n"


def _render_asset_markdown(asset: Any) -> str:
    tags = asset.structured_body.get("tags") or []
    points = asset.structured_body.get("key_points") or []
    lines = [
        "---",
        f"asset_id: {asset.asset_id}",
        f"version: {asset.version}",
        f"model_revision: {asset.model_revision}",
        f"sensitivity: {asset.sensitivity}",
        f"tags: {json.dumps(tags, ensure_ascii=False)}",
        "---",
        "",
        f"# {asset.thesis}",
        "",
    ]
    summary = str(asset.structured_body.get("summary") or "").strip()
    if summary:
        lines.extend([summary, ""])
    if points:
        lines.extend(f"- {p}" for p in points if str(p).strip())
        lines.append("")
    return "\n".join(lines)


def _render_capture_markdown(item: Any) -> str:
    card = item.distilled_card or {}
    lines = [
        "---",
        f"capture_id: {item.capture_id}",
        f"source_kind: {item.source_kind.value}",
        f"trust_class: {item.trust_class}",
        f"verified: {str(item.verified).lower()}",
        f"tags: {json.dumps(item.tags, ensure_ascii=False)}",
        "---",
        "",
        f"# {item.title or item.capture_id}",
        "",
        item.content,
        "",
    ]
    summary = str(card.get("summary") or "").strip()
    if summary:
        lines.extend(["## Distilled Summary", "", summary, ""])
    return "\n".join(lines)


async def export_personal_archive(
    *,
    owner_user_id: str,
    account_ids: Sequence[str] = (),
    include_captures: bool = True,
) -> dict[str, Any]:
    """Build a portable, SHA-256-checksummed JSON+Markdown archive for one person."""
    owner = (owner_user_id or "").strip()
    if not owner:
        raise ValueError("owner_user_id is required")

    identity = await ensure_personal_identity_for_owner(owner)
    channels = await list_channel_bindings(identity.person_id, owner_user_id=owner)
    files: dict[str, str] = {
        "identity.json": json.dumps(
            {
                "identity": identity.to_dict(),
                "channels": [ch.to_dict() for ch in channels],
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    }

    target_accounts = list(
        dict.fromkeys(
            [
                *[str(a).strip() for a in account_ids if str(a).strip()],
                *[ch.account_ref for ch in channels if ch.platform == "xhs" and ch.account_ref],
            ]
        )
    )
    revisions: list[dict[str, Any]] = []
    decisions: list[dict[str, Any]] = []
    repo = get_repository()
    for account_id in target_accounts:
        try:
            rev_page = await repo.list_model_revisions(account_id, limit=100)
            for rev in rev_page.items:
                revisions.append(rev.model_dump(mode="json"))
        except Exception:
            pass
        try:
            dec_page = await repo.list_decision_dataset(account_id, limit=100)
            for dec in dec_page.items:
                decisions.append(dec.model_dump(mode="json"))
        except Exception:
            pass
    files["personal_model_revisions.jsonl"] = _to_jsonl(revisions)
    files["decisions.jsonl"] = _to_jsonl(decisions)

    capture_rows: list[dict[str, Any]] = []
    if include_captures:
        captures = await list_capture_items(owner, limit=200)
        for item in captures:
            capture_rows.append(item.model_dump(mode="json"))
            files[f"knowledge_cards/{item.capture_id}.md"] = _render_capture_markdown(item)
    files["captures.jsonl"] = _to_jsonl(capture_rows)

    assets = await list_canonical_assets(owner, limit=200)
    asset_rows: list[dict[str, Any]] = []
    for asset in assets:
        asset_rows.append(asset.model_dump(mode="json"))
        files[f"canonical_assets/{asset.asset_id}.md"] = _render_asset_markdown(asset)
    files["canonical_assets.jsonl"] = _to_jsonl(asset_rows)

    runs = await list_distribution_runs(owner, limit=200)
    files["distribution_runs.jsonl"] = _to_jsonl([run.model_dump(mode="json") for run in runs])

    scorecards: list[dict[str, Any]] = []
    try:
        from backend.db.growth_scorecard import list_scorecard_snapshots

        snaps = await list_scorecard_snapshots(owner, limit=100)
        scorecards.extend(snaps)
    except Exception:
        pass
    files["growth_scorecards.jsonl"] = _to_jsonl(scorecards)

    periodic_reviews: list[dict[str, Any]] = []
    try:
        from backend.db.growth_scorecard import list_periodic_reviews

        periodic_reviews = await list_periodic_reviews(owner, limit=100)
    except Exception:
        pass
    files["periodic_reviews.jsonl"] = _to_jsonl(periodic_reviews)

    checksums = {path: _sha256_text(content) for path, content in sorted(files.items())}
    manifest: dict[str, Any] = {
        "format_version": ARCHIVE_FORMAT_VERSION,
        "exported_at": datetime.now(UTC).isoformat(),
        "person_id": identity.person_id,
        "owner_user_id": owner,
        "file_count": len(checksums),
        "checksums": checksums,
    }
    return {"manifest": manifest, "files": files}


def verify_personal_archive(archive: Mapping[str, Any]) -> dict[str, Any]:
    """Verify every file in an exported archive against its manifest SHA-256 checksum."""
    manifest = archive.get("manifest") or {}
    files = archive.get("files") or {}
    checksums = manifest.get("checksums") or {}
    if not isinstance(files, Mapping) or not isinstance(checksums, Mapping):
        return {
            "valid": False,
            "verified_files": 0,
            "mismatches": ["manifest_or_files_invalid"],
            "missing_files": [],
            "extra_files": [],
        }

    format_version = manifest.get("format_version")
    if (
        not isinstance(format_version, int)
        or format_version < 1
        or format_version > ARCHIVE_FORMAT_VERSION
    ):
        return {
            "valid": False,
            "verified_files": 0,
            "mismatches": [f"unsupported_format_version:{format_version}"],
            "missing_files": [],
            "extra_files": [],
        }

    missing_files = sorted(path for path in checksums if path not in files)
    extra_files = sorted(path for path in files if path not in checksums)
    mismatches: list[str] = []
    verified = 0
    for path, expected in sorted(checksums.items()):
        if path not in files:
            continue
        actual = _sha256_text(str(files[path]))
        if actual != expected:
            mismatches.append(path)
        else:
            verified += 1

    valid = not missing_files and not extra_files and not mismatches
    return {
        "valid": valid,
        "verified_files": verified,
        "mismatches": mismatches,
        "missing_files": missing_files,
        "extra_files": extra_files,
    }


async def erase_channel_data(
    *,
    owner_user_id: str,
    channel_id: str,
    store: Any = None,
    checkpointer: Any = None,
) -> dict[str, Any]:
    """Erase data bound to a single channel without deleting other channels or canonical assets."""
    owner = (owner_user_id or "").strip()
    cid = (channel_id or "").strip()
    binding = await get_channel_binding(cid, owner_user_id=owner)
    if binding is None:
        raise LookupError(f"Channel binding {cid!r} not found")

    warnings: list[str] = []
    account_erasure: dict[str, Any] | None = None
    if binding.platform == "xhs" and binding.account_ref:
        report = await erase_account(
            account_id=binding.account_ref, store=store, checkpointer=checkpointer
        )
        account_erasure = report.as_dict()
        warnings.extend(report.warnings)

    db_deleted = await purge_channel_rows(binding.person_id, cid)
    mem_runs = await delete_channel_canonical_data(binding.person_id, cid, owner_user_id=owner)
    if mem_runs:
        db_deleted["memory_channel_distribution_runs"] = mem_runs
    unbound = await unbind_channel(cid, owner_user_id=owner)
    if unbound:
        db_deleted["channel_bindings"] = db_deleted.get("channel_bindings", 0) + 1

    return {
        "scope": "channel",
        "person_id": binding.person_id,
        "channel_id": cid,
        "platform": binding.platform,
        "deleted_db_rows": db_deleted,
        "account_erasure": account_erasure,
        "complete": not warnings,
        "warnings": warnings,
    }


async def erase_person_data(
    *,
    owner_user_id: str,
    confirm_person_id: str,
    store: Any = None,
    checkpointer: Any = None,
) -> dict[str, Any]:
    """Erase all data for a person after exact ``confirm_person_id`` verification."""
    owner = (owner_user_id or "").strip()
    identity = await get_personal_identity_by_owner(owner)
    if identity is None:
        identity = await ensure_personal_identity_for_owner(owner)

    if (confirm_person_id or "").strip() != identity.person_id:
        raise ValueError("confirm_person_id does not match the caller's person_id")

    channels = await list_channel_bindings(identity.person_id, owner_user_id=owner)
    warnings: list[str] = []
    erased_accounts: list[dict[str, Any]] = []
    for ch in channels:
        if ch.platform == "xhs" and ch.account_ref:
            report = await erase_account(
                account_id=ch.account_ref, store=store, checkpointer=checkpointer
            )
            erased_accounts.append(report.as_dict())
            warnings.extend(report.warnings)

    db_deleted = await purge_person_rows(identity.person_id)
    cap_removed = await delete_person_captures(identity.person_id, owner_user_id=owner)
    if cap_removed:
        db_deleted["capture_items"] = db_deleted.get("capture_items", 0) + cap_removed
    asset_removed = await delete_person_canonical_assets(identity.person_id, owner_user_id=owner)
    if asset_removed:
        db_deleted["canonical_assets_and_runs"] = asset_removed
    sched_removed = await delete_person_scheduler_data(identity.person_id, owner_user_id=owner)
    if sched_removed:
        db_deleted["scheduler"] = sched_removed
    try:
        from backend.db.growth_scorecard import (
            delete_person_growth_records,
        )

        growth_removed = await delete_person_growth_records(identity.person_id, owner_user_id=owner)
        if growth_removed:
            db_deleted["growth_scorecards"] = growth_removed
    except ImportError:
        pass
    ident_removed = await delete_person_identity(identity.person_id, owner_user_id=owner)
    if ident_removed:
        db_deleted["personal_identities_and_bindings"] = ident_removed

    return {
        "scope": "person",
        "person_id": identity.person_id,
        "erased_accounts": erased_accounts,
        "deleted_db_rows": db_deleted,
        "complete": not warnings,
        "warnings": warnings,
    }
