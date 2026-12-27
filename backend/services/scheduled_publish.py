"""Scheduled publish job handler for approved channel distribution runs (M10).

Only an explicitly approved distribution run can be published; the existing
``publish_distribution_run`` guard + unified ``EffectLedger`` enforce approval,
compliance and idempotency even when the job is executed by the background
scheduler loop.  Repeated/duplicate delivery raises ``EffectBlockedError`` and
never publishes twice.
"""

from __future__ import annotations

from typing import Any

from backend.db.canonical_assets import get_distribution_run
from backend.db.personal_identity import get_channel_binding
from backend.scheduler.models import JobKind
from backend.services.canonical_asset_service import publish_distribution_run
from backend.services.effect_ledger_runtime import get_shared_effect_ledger

__all__ = ["handle_scheduled_publish", "register_scheduled_publish_handler"]


async def handle_scheduled_publish(job: Any) -> dict[str, Any]:
    """Execute one scheduled publish job for a ``payload.run_id`` distribution run."""
    payload = job.payload if isinstance(job.payload, dict) else {}
    run_id = str(payload.get("run_id") or "").strip()
    if not run_id:
        raise ValueError("publish job requires payload.run_id")
    run = await get_distribution_run(run_id, owner_user_id=job.owner_user_id)
    if run is None:
        raise ValueError(f"distribution run {run_id!r} not found for owner")
    if job.channel_id and run.channel_id and run.channel_id != job.channel_id:
        raise ValueError(f"distribution run {run_id!r} does not belong to job channel")
    binding = await get_channel_binding(run.channel_id, owner_user_id=job.owner_user_id)
    dry_run = bool(payload.get("dry_run", False))
    updated = await publish_distribution_run(
        run_id,
        owner_user_id=job.owner_user_id,
        effect_ledger=get_shared_effect_ledger(),
        binding_config=binding.config if binding is not None else None,
        dry_run=dry_run,
    )
    if updated is None:
        raise ValueError(f"distribution run {run_id!r} could not be published")
    return {
        "run_id": updated.run_id,
        "status": updated.status,
        "effect_key": updated.effect_key,
        "dry_run": dry_run,
    }


def register_scheduled_publish_handler(service: Any) -> None:
    """Register the ``JobKind.PUBLISH`` handler on a SchedulerService."""
    service.register_handler(JobKind.PUBLISH, handle_scheduled_publish)
