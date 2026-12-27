"""Restore a Portable Personal Archive into the authenticated owner's stores (M8).

The archive checksum is verified before any write.  Restore is additive and
idempotent: existing captures/assets/runs/revisions/snapshots/reviews are
skipped rather than overwritten, and ``dry_run=True`` reports what would be
restored without touching storage.  Channel bindings are re-created for the
target owner; archived distribution runs and captures are remapped to the
target person and, for runs, to the newly bound channel ids.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from backend.channels.protocol import CanonicalAsset
from backend.creator_agent.models import DecisionRecord, ModelRevision
from backend.db.canonical_assets import (
    ChannelDistributionRun,
    insert_canonical_asset,
    insert_distribution_run,
    list_canonical_assets,
    list_distribution_runs,
)
from backend.db.captures import CaptureItem, insert_capture_item, list_capture_items
from backend.db.creator_agent import get_repository
from backend.db.growth_scorecard import (
    insert_periodic_review,
    insert_scorecard_snapshot,
    list_periodic_reviews,
    list_scorecard_snapshots,
)
from backend.db.personal_identity import (
    bind_channel,
    ensure_personal_identity_for_owner,
    get_personal_identity_by_owner,
    list_channel_bindings,
    update_personal_identity,
)
from backend.services.personal_archive import verify_personal_archive

__all__ = ["restore_personal_archive"]


def _counts() -> dict[str, int]:
    return {"restored": 0, "skipped_existing": 0}


def _jsonl(files: Mapping[str, Any], name: str, warnings: list[str]) -> list[dict[str, Any]]:
    if name not in files:
        warnings.append(f"missing_section:{name}")
        return []
    text = files.get(name)
    if not isinstance(text, str):
        raise ValueError(f"{name} must be text")
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            parsed = json.loads(line)
        except ValueError as exc:
            raise ValueError(f"invalid JSON in {name} line {line_number}: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError(f"{name} line {line_number} must be an object")
        rows.append(parsed)
    return rows


def _identity_payload(files: Mapping[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    raw = files.get("identity.json")
    if not isinstance(raw, str):
        raise ValueError("archive is missing identity.json")
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise ValueError(f"invalid identity.json: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("identity.json must be an object")
    identity = parsed.get("identity") if isinstance(parsed.get("identity"), dict) else {}
    raw_channels = parsed.get("channels") if isinstance(parsed.get("channels"), list) else []
    channels = [dict(item) for item in raw_channels if isinstance(item, dict)]
    return dict(identity), channels


async def restore_personal_archive(
    archive: Mapping[str, Any],
    *,
    owner_user_id: str,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Verify and restore a portable archive into ``owner_user_id``'s stores."""
    owner = (owner_user_id or "").strip()
    if not owner:
        raise ValueError("owner_user_id is required")
    if not isinstance(archive, Mapping):
        raise ValueError("archive must be an object")
    verification = verify_personal_archive(archive)
    if not verification.get("valid"):
        raise ValueError(
            "archive integrity verification failed: "
            + ", ".join(str(item) for item in verification.get("mismatches", []))
        )
    manifest = archive.get("manifest") or {}
    files = archive.get("files") or {}
    if not isinstance(manifest, Mapping) or not isinstance(files, Mapping):
        raise ValueError("archive manifest/files must be objects")
    warnings: list[str] = []

    archive_identity, archived_channels = _identity_payload(files)
    existing_identity = await get_personal_identity_by_owner(owner)
    identity_created = existing_identity is None
    identity_updated = False
    target = existing_identity
    if target is None and not dry_run:
        target = await ensure_personal_identity_for_owner(
            owner,
            str(archive_identity.get("display_name") or ""),
        )
    if target is not None and archive_identity:
        desired_name = str(archive_identity.get("display_name") or target.display_name)
        desired_bio = str(archive_identity.get("bio") or target.bio)
        desired_lang = str(archive_identity.get("primary_language") or target.primary_language)
        if (
            desired_name != target.display_name
            or desired_bio != target.bio
            or desired_lang != target.primary_language
        ):
            identity_updated = True
            if not dry_run:
                updated = await update_personal_identity(
                    target.person_id,
                    owner_user_id=owner,
                    display_name=desired_name,
                    bio=desired_bio,
                    primary_language=desired_lang,
                )
                target = updated or target
    target_person_id = target.person_id if target is not None else ""

    channel_counts = _counts()
    existing_channels = (
        await list_channel_bindings(target_person_id, owner_user_id=owner)
        if target_person_id
        else []
    )
    existing_channel_by_key = {(row.platform, row.account_ref): row for row in existing_channels}
    old_to_new_channel: dict[str, str] = {}
    seen_channel_keys: set[tuple[str, str]] = set()
    for channel in archived_channels:
        platform = str(channel.get("platform") or "").strip().lower()
        account_ref = str(channel.get("account_ref") or "").strip()
        if not platform or not account_ref:
            raise ValueError("archive channel entry requires platform and account_ref")
        key = (platform, account_ref)
        old_channel_id = str(channel.get("channel_id") or "")
        if key in seen_channel_keys:
            channel_counts["skipped_existing"] += 1
            continue
        seen_channel_keys.add(key)
        existing_row = existing_channel_by_key.get(key)
        if existing_row is not None:
            channel_counts["skipped_existing"] += 1
            if old_channel_id:
                old_to_new_channel[old_channel_id] = existing_row.channel_id
            continue
        channel_counts["restored"] += 1
        if not dry_run and target_person_id:
            config = channel.get("config")
            scopes = channel.get("scopes")
            created = await bind_channel(
                target_person_id,
                owner,
                platform=platform,
                account_ref=account_ref,
                display_name=str(channel.get("display_name") or account_ref),
                scopes=[str(s) for s in (scopes or []) if str(s).strip()]
                if isinstance(scopes, list)
                else (),
                config=dict(config) if isinstance(config, Mapping) else {},
            )
            if old_channel_id:
                old_to_new_channel[old_channel_id] = created.channel_id

    capture_counts = _counts()
    capture_rows = _jsonl(files, "captures.jsonl", warnings)
    existing_capture_ids = {row.capture_id for row in await list_capture_items(owner, limit=200)}
    seen_captures: set[str] = set()
    for row in capture_rows:
        try:
            item = CaptureItem.model_validate(row)
        except Exception as exc:  # noqa: BLE001 - wrap pydantic validation errors
            raise ValueError(f"invalid captures.jsonl entry: {exc}") from exc
        if item.capture_id in existing_capture_ids or item.capture_id in seen_captures:
            capture_counts["skipped_existing"] += 1
            continue
        seen_captures.add(item.capture_id)
        capture_counts["restored"] += 1
        if not dry_run:
            await insert_capture_item(
                item.model_copy(
                    update={
                        "person_id": target_person_id or item.person_id,
                        "owner_user_id": owner,
                    }
                )
            )

    asset_counts = _counts()
    asset_rows = _jsonl(files, "canonical_assets.jsonl", warnings)
    existing_asset_ids = {row.asset_id for row in await list_canonical_assets(owner, limit=200)}
    seen_assets: set[str] = set()
    for row in asset_rows:
        try:
            asset = CanonicalAsset.model_validate(row)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"invalid canonical_assets.jsonl entry: {exc}") from exc
        if asset.asset_id in existing_asset_ids or asset.asset_id in seen_assets:
            asset_counts["skipped_existing"] += 1
            continue
        seen_assets.add(asset.asset_id)
        asset_counts["restored"] += 1
        if not dry_run:
            await insert_canonical_asset(
                asset.model_copy(
                    update={
                        "person_id": target_person_id or asset.person_id,
                        "owner_user_id": owner,
                    }
                )
            )

    run_counts = _counts()
    run_rows = _jsonl(files, "distribution_runs.jsonl", warnings)
    existing_run_ids = {row.run_id for row in await list_distribution_runs(owner, limit=200)}
    seen_runs: set[str] = set()
    for row in run_rows:
        try:
            run = ChannelDistributionRun.model_validate(row)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"invalid distribution_runs.jsonl entry: {exc}") from exc
        if run.run_id in existing_run_ids or run.run_id in seen_runs:
            run_counts["skipped_existing"] += 1
            continue
        seen_runs.add(run.run_id)
        run_counts["restored"] += 1
        if not dry_run:
            await insert_distribution_run(
                run.model_copy(
                    update={
                        "person_id": target_person_id or run.person_id,
                        "owner_user_id": owner,
                        "channel_id": old_to_new_channel.get(run.channel_id, run.channel_id),
                    }
                )
            )

    revision_counts = _counts()
    revision_rows = _jsonl(files, "personal_model_revisions.jsonl", warnings)
    repo = get_repository()
    known_revisions: dict[str, set[int]] = {}
    seen_revisions: set[tuple[str, int]] = set()
    for row in revision_rows:
        try:
            snapshot = ModelRevision.model_validate(row)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"invalid personal_model_revisions.jsonl entry: {exc}") from exc
        key = (snapshot.account_id, snapshot.revision)
        if key in seen_revisions:
            revision_counts["skipped_existing"] += 1
            continue
        seen_revisions.add(key)
        if snapshot.account_id not in known_revisions:
            page = await repo.list_model_revisions(snapshot.account_id, limit=100)
            known_revisions[snapshot.account_id] = {item.revision for item in page.items}
        if snapshot.revision in known_revisions[snapshot.account_id]:
            revision_counts["skipped_existing"] += 1
            continue
        revision_counts["restored"] += 1
        if not dry_run:
            inserted = await repo.restore_model_revision(snapshot)
            if inserted:
                known_revisions[snapshot.account_id].add(snapshot.revision)
            else:
                revision_counts["restored"] -= 1
                revision_counts["skipped_existing"] += 1

    decision_counts = _counts()
    decision_rows = _jsonl(files, "decisions.jsonl", warnings)
    seen_decisions: set[tuple[str, str]] = set()
    for row in decision_rows:
        entry = row.get("decision") if isinstance(row.get("decision"), Mapping) else row
        try:
            decision = DecisionRecord.model_validate(entry)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"invalid decisions.jsonl entry: {exc}") from exc
        linked_signals = row.get("learning_signal_ids")
        if isinstance(linked_signals, list) and linked_signals:
            warning = "learning_signal_ids_not_restored"
            if warning not in warnings:
                warnings.append(warning)
        key = (decision.account_id, decision.decision_id)
        if key in seen_decisions or await repo.get_decision(*key) is not None:
            decision_counts["skipped_existing"] += 1
            continue
        seen_decisions.add(key)
        decision_counts["restored"] += 1
        if not dry_run:
            await repo.create_decision(decision)

    snapshot_counts = _counts()
    snapshot_rows = _jsonl(files, "growth_scorecards.jsonl", warnings)
    existing_snapshot_ids = {
        str(row.get("snapshot_id") or "")
        for row in await list_scorecard_snapshots(owner, limit=100)
    }
    seen_snapshots: set[str] = set()
    for row in snapshot_rows:
        snapshot_id = str(row.get("snapshot_id") or "").strip()
        if not snapshot_id:
            raise ValueError("growth_scorecards.jsonl entry is missing snapshot_id")
        if snapshot_id in existing_snapshot_ids or snapshot_id in seen_snapshots:
            snapshot_counts["skipped_existing"] += 1
            continue
        seen_snapshots.add(snapshot_id)
        snapshot_counts["restored"] += 1
        if not dry_run:
            remapped = dict(row)
            remapped["person_id"] = target_person_id or str(row.get("person_id") or "")
            remapped["owner_user_id"] = owner
            await insert_scorecard_snapshot(remapped)

    review_counts = _counts()
    review_rows = _jsonl(files, "periodic_reviews.jsonl", warnings)
    existing_review_ids = {
        str(row.get("review_id") or "") for row in await list_periodic_reviews(owner, limit=100)
    }
    seen_reviews: set[str] = set()
    for row in review_rows:
        review_id = str(row.get("review_id") or "").strip()
        if not review_id:
            raise ValueError("periodic_reviews.jsonl entry is missing review_id")
        if review_id in existing_review_ids or review_id in seen_reviews:
            review_counts["skipped_existing"] += 1
            continue
        seen_reviews.add(review_id)
        review_counts["restored"] += 1
        if not dry_run:
            remapped = dict(row)
            remapped["person_id"] = target_person_id or str(row.get("person_id") or "")
            remapped["owner_user_id"] = owner
            await insert_periodic_review(remapped)

    return {
        "dry_run": dry_run,
        "format_version": manifest.get("format_version"),
        "valid": True,
        "source_owner_user_id": str(manifest.get("owner_user_id") or ""),
        "source_person_id": str(manifest.get("person_id") or ""),
        "person_id": target_person_id,
        "identity": {"created": identity_created, "updated": identity_updated},
        "channels": channel_counts,
        "captures": capture_counts,
        "canonical_assets": asset_counts,
        "distribution_runs": run_counts,
        "model_revisions": revision_counts,
        "decisions": decision_counts,
        "scorecard_snapshots": snapshot_counts,
        "periodic_reviews": review_counts,
        "warnings": warnings,
    }
