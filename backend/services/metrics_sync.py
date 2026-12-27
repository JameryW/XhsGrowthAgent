"""Deterministic channel metric sync and UNKNOWN effect reconciliation (M11).

``sync_owner_metrics`` is used by the ``METRICS_SYNC`` scheduler job and the
manual channel metrics route.  It first reconciles distribution runs whose
external effect is ``UNKNOWN`` via the unified EffectLedger + adapter
``reconcile_effect``, then asks each active channel adapter for a bounded
``sync_metrics`` snapshot.  Adapters without real metrics report
``has_data=False`` and are stored as honest empty snapshots rather than
invented numbers.
"""

from __future__ import annotations

from typing import Any

from backend.channels.registry import get_default_channel_registry
from backend.db.canonical_assets import list_distribution_runs
from backend.db.channel_metrics import ChannelMetricSnapshot, insert_metric_snapshot
from backend.db.personal_identity import (
    get_channel_binding,
    get_personal_identity_by_owner,
    list_channel_bindings,
)
from backend.scheduler.models import JobKind
from backend.services.canonical_asset_service import reconcile_distribution_run
from backend.services.effect_ledger_runtime import get_shared_effect_ledger

__all__ = [
    "reconcile_unknown_runs",
    "register_metrics_sync_handler",
    "sync_channel_metrics",
    "sync_owner_metrics",
]


async def reconcile_unknown_runs(
    owner_user_id: str,
    *,
    limit: int = 200,
    registry: Any | None = None,
) -> dict[str, Any]:
    """Reconcile the owner's UNKNOWN distribution runs; never invents results."""
    owner = (owner_user_id or "").strip()
    summary: dict[str, Any] = {
        "runs_scanned": 0,
        "reconciled_confirmed": 0,
        "reconciled_failed": 0,
        "still_unknown": 0,
        "errors": [],
    }
    if not owner:
        return summary
    reg = registry or get_default_channel_registry()
    runs = await list_distribution_runs(owner, limit=max(1, min(200, int(limit))))
    summary["runs_scanned"] = len(runs)
    for run in runs:
        if run.status != "unknown" or not run.effect_key:
            continue
        binding = None
        try:
            binding = await get_channel_binding(run.channel_id, owner_user_id=owner)
            updated = await reconcile_distribution_run(
                run.run_id,
                owner_user_id=owner,
                effect_ledger=get_shared_effect_ledger(),
                registry=reg,
                binding_config=binding.config if binding is not None else None,
            )
        except Exception as exc:  # noqa: BLE001 - one bad adapter must not stop the rest
            summary["still_unknown"] += 1
            summary["errors"].append(f"{run.run_id}: {exc}")
            continue
        if updated is None:
            summary["still_unknown"] += 1
            continue
        if updated.status == "published":
            summary["reconciled_confirmed"] += 1
        elif updated.status == "failed":
            summary["reconciled_failed"] += 1
        else:
            summary["still_unknown"] += 1
    return summary


async def sync_channel_metrics(
    owner_user_id: str,
    *,
    limit: int = 50,
    registry: Any | None = None,
) -> dict[str, Any]:
    """Ask every active channel adapter for metrics and persist snapshots."""
    owner = (owner_user_id or "").strip()
    summary: dict[str, Any] = {
        "bindings_scanned": 0,
        "bindings_synced": 0,
        "metrics_with_data": 0,
        "snapshot_ids": [],
        "errors": [],
    }
    if not owner:
        return summary
    identity = await get_personal_identity_by_owner(owner)
    if identity is None:
        return summary
    bindings = await list_channel_bindings(identity.person_id, owner_user_id=owner)
    bindings = [binding for binding in bindings if binding.is_active][: max(1, int(limit))]
    summary["bindings_scanned"] = len(bindings)
    reg = registry or get_default_channel_registry()
    for binding in bindings:
        adapter = reg.get(binding.platform)
        if adapter is None:
            summary["errors"].append(f"{binding.channel_id}: no adapter for {binding.platform}")
            continue
        try:
            metrics = await adapter.sync_metrics(binding.channel_id)
        except Exception as exc:  # noqa: BLE001
            summary["errors"].append(f"{binding.channel_id}: {exc}")
            continue
        snapshot = ChannelMetricSnapshot(
            owner_user_id=owner,
            person_id=identity.person_id,
            channel_id=binding.channel_id,
            platform=binding.platform,
            has_data=bool(metrics.has_data),
            impressions=metrics.impressions,
            engagements=metrics.engagements,
            saves_or_shares=metrics.saves_or_shares,
            conversions=metrics.conversions,
            cursor=metrics.cursor,
            raw=dict(metrics.raw),
        )
        await insert_metric_snapshot(snapshot)
        summary["bindings_synced"] += 1
        summary["snapshot_ids"].append(snapshot.snapshot_id)
        if snapshot.has_data:
            summary["metrics_with_data"] += 1
    return summary


async def sync_owner_metrics(
    owner_user_id: str,
    *,
    limit: int = 50,
    registry: Any | None = None,
) -> dict[str, Any]:
    """Run UNKNOWN reconciliation followed by per-channel metric snapshots."""
    reconciled = await reconcile_unknown_runs(
        owner_user_id,
        limit=max(50, int(limit)),
        registry=registry,
    )
    metrics = await sync_channel_metrics(
        owner_user_id,
        limit=limit,
        registry=registry,
    )
    return {**reconciled, **metrics}


def register_metrics_sync_handler(service: Any) -> None:
    """Register the ``JobKind.METRICS_SYNC`` handler on a SchedulerService."""

    async def _handle(job: Any) -> dict[str, Any]:
        payload = job.payload if isinstance(job.payload, dict) else {}
        try:
            limit = int(payload.get("limit", 50))
        except (TypeError, ValueError):
            limit = 50
        return await sync_owner_metrics(job.owner_user_id, limit=limit)

    service.register_handler(JobKind.METRICS_SYNC, _handle)
