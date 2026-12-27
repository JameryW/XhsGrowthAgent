"""Process-wide Personal Growth scheduler runtime (M5-1).

The deterministic :class:`SchedulerService` existed since M2 but was only
driven by the manual ``POST /api/scheduler/tick`` route, and the
``PERIODIC_REVIEW`` handler was never registered in production.  This module
closes that gap without adding a heavyweight queue:

- one process-wide service whose handlers are registered once;
- idempotent weekly/monthly review enqueueing keyed by ISO week / calendar
  month, so a crash or repeated tick never duplicates work;
- a lifespan-managed tick loop controlled by ``XHS_SCHEDULER_TICK_SECONDS``
  (default 60s; a non-positive value disables the loop while keeping the
  manual API available).

The loop performs deterministic database work only; it never calls an LLM.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from backend.db.personal_identity import list_personal_identities
from backend.scheduler.models import JobKind, ScheduledJob
from backend.scheduler.service import SchedulerService
from backend.scheduler.store import (
    get_job_by_idempotency_key,
    list_queued_owner_ids,
)

__all__ = [
    "DEFAULT_TICK_SECONDS",
    "enqueue_due_capture_digests",
    "enqueue_due_metrics_sync",
    "enqueue_due_periodic_reviews",
    "get_runtime_service",
    "reset_runtime_service",
    "run_once",
    "runtime_loop",
    "scheduler_tick_seconds",
    "start_scheduler_runtime",
    "stop_scheduler_runtime",
]

logger = logging.getLogger("xhs_growth.personal_growth.scheduler")

DEFAULT_TICK_SECONDS = 60.0
MIN_TICK_SECONDS = 5.0
MAX_TICK_SECONDS = 3600.0

_runtime_service: SchedulerService | None = None


def scheduler_tick_seconds() -> float:
    """Read ``XHS_SCHEDULER_TICK_SECONDS``; ``<= 0`` disables the loop."""
    raw = os.environ.get("XHS_SCHEDULER_TICK_SECONDS", "").strip()
    if not raw:
        return DEFAULT_TICK_SECONDS
    try:
        value = float(raw)
    except ValueError:
        logger.warning(
            "invalid XHS_SCHEDULER_TICK_SECONDS=%r; using default %.0fs",
            raw,
            DEFAULT_TICK_SECONDS,
        )
        return DEFAULT_TICK_SECONDS
    if value <= 0:
        return 0.0
    return max(MIN_TICK_SECONDS, min(MAX_TICK_SECONDS, value))


def get_runtime_service() -> SchedulerService:
    """Return the shared scheduler service with production handlers registered."""
    global _runtime_service
    if _runtime_service is None:
        service = SchedulerService()
        from backend.services.periodic_review import register_periodic_review_handler

        register_periodic_review_handler(service)
        from backend.services.capture_service import register_capture_digest_handler

        register_capture_digest_handler(service)
        from backend.services.scheduled_publish import register_scheduled_publish_handler

        register_scheduled_publish_handler(service)
        from backend.services.metrics_sync import register_metrics_sync_handler

        register_metrics_sync_handler(service)
        _runtime_service = service
    return _runtime_service


def reset_runtime_service() -> None:
    """Reset the process-wide service (test isolation only)."""
    global _runtime_service
    _runtime_service = None


def _review_specs(current: datetime) -> tuple[tuple[str, int, str], ...]:
    iso_year, iso_week, _ = current.isocalendar()
    return (
        (f"{iso_year}-W{iso_week:02d}", 7, "weekly"),
        (f"{current.year}-{current.month:02d}", 30, "monthly"),
    )


async def enqueue_due_periodic_reviews(
    now: datetime | None = None,
    *,
    limit: int = 500,
) -> list[ScheduledJob]:
    """Idempotently enqueue this ISO week's / calendar month's review jobs."""
    current = (now or datetime.now(UTC)).astimezone(UTC)
    service = get_runtime_service()
    created: list[ScheduledJob] = []
    identities = await list_personal_identities(limit=limit)
    for identity in identities:
        for period_key, period_days, cadence in _review_specs(current):
            idempotency_key = f"auto_review:{cadence}:{period_key}"
            existing = await get_job_by_idempotency_key(identity.owner_user_id, idempotency_key)
            if existing is not None:
                continue
            job = await service.enqueue(
                person_id=identity.person_id,
                owner_user_id=identity.owner_user_id,
                kind=JobKind.PERIODIC_REVIEW,
                idempotency_key=idempotency_key,
                run_at=current.isoformat(),
                channel_id="",
                estimated_cost_usd=0.0,
                outreach_units=0,
                payload={"period_days": period_days, "cadence": cadence},
            )
            created.append(job)
    return created


async def run_once(
    now: datetime | None = None,
    *,
    worker_id: str = "personal-growth-runtime",
) -> dict[str, Any]:
    """Run one deterministic scheduler pass: enqueue due reviews, then tick."""
    current = (now or datetime.now(UTC)).astimezone(UTC)
    service = get_runtime_service()
    enqueued = await enqueue_due_periodic_reviews(current)
    digests = await enqueue_due_capture_digests(current)
    metrics = await enqueue_due_metrics_sync(current)
    enqueued_all = [*enqueued, *digests, *metrics]
    owners = await list_queued_owner_ids()
    processed: list[ScheduledJob] = []
    for owner in owners:
        processed.extend(await service.tick(owner, worker_id=worker_id, now=current))
    return {
        "owners": len(owners),
        "enqueued": len(enqueued_all),
        "processed": len(processed),
        "jobs": [job.model_dump(mode="json") for job in processed],
    }


async def enqueue_due_capture_digests(
    now: datetime | None = None,
    *,
    limit: int = 500,
) -> list[ScheduledJob]:
    """Idempotently enqueue one capture-digest job per owner per UTC day."""
    current = (now or datetime.now(UTC)).astimezone(UTC)
    service = get_runtime_service()
    from backend.db.captures import CaptureStatus, list_capture_items

    idempotency_key = f"auto_capture_digest:{current.date().isoformat()}"
    created: list[ScheduledJob] = []
    identities = await list_personal_identities(limit=limit)
    for identity in identities:
        existing = await get_job_by_idempotency_key(identity.owner_user_id, idempotency_key)
        if existing is not None:
            continue
        inbox = await list_capture_items(
            identity.owner_user_id,
            status=CaptureStatus.INBOX,
            limit=1,
        )
        if not inbox:
            continue
        job = await service.enqueue(
            person_id=identity.person_id,
            owner_user_id=identity.owner_user_id,
            kind=JobKind.CAPTURE_DIGEST,
            idempotency_key=idempotency_key,
            run_at=current.isoformat(),
            channel_id="",
            estimated_cost_usd=0.0,
            outreach_units=0,
            payload={"limit": 50},
        )
        created.append(job)
    return created


async def enqueue_due_metrics_sync(
    now: datetime | None = None,
    *,
    limit: int = 500,
) -> list[ScheduledJob]:
    """Idempotently enqueue one daily metrics/reconcile job per owner with channels."""
    current = (now or datetime.now(UTC)).astimezone(UTC)
    service = get_runtime_service()
    from backend.db.personal_identity import list_channel_bindings

    idempotency_key = f"auto_metrics_sync:{current.date().isoformat()}"
    created: list[ScheduledJob] = []
    identities = await list_personal_identities(limit=limit)
    for identity in identities:
        existing = await get_job_by_idempotency_key(identity.owner_user_id, idempotency_key)
        if existing is not None:
            continue
        bindings = await list_channel_bindings(
            identity.person_id,
            owner_user_id=identity.owner_user_id,
        )
        if not bindings:
            continue
        job = await service.enqueue(
            person_id=identity.person_id,
            owner_user_id=identity.owner_user_id,
            kind=JobKind.METRICS_SYNC,
            idempotency_key=idempotency_key,
            run_at=current.isoformat(),
            channel_id="",
            estimated_cost_usd=0.0,
            outreach_units=0,
            payload={"limit": 50},
        )
        created.append(job)
    return created


async def runtime_loop(interval_seconds: float) -> None:
    """Tick forever at ``interval_seconds``; failures are logged, never fatal."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            summary = await run_once()
            if summary["processed"]:
                logger.info(
                    "personal growth scheduler tick: processed=%s enqueued=%s owners=%s",
                    summary["processed"],
                    summary["enqueued"],
                    summary["owners"],
                )
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - one bad tick must not kill the loop
            logger.exception("personal growth scheduler tick failed")


def start_scheduler_runtime(app: Any) -> asyncio.Task[None] | None:
    """Start the lifespan-managed runtime loop when enabled by config."""
    from backend.services.effect_ledger_runtime import set_shared_effect_store

    graph = getattr(getattr(app, "state", None), "graph", None)
    set_shared_effect_store(getattr(graph, "store", None) if graph is not None else None)
    interval = scheduler_tick_seconds()
    app.state.personal_growth_scheduler_status = {
        "enabled": interval > 0,
        "interval_seconds": interval,
    }
    if interval <= 0:
        app.state.personal_growth_scheduler = None
        return None
    task = asyncio.create_task(
        runtime_loop(interval),
        name="personal-growth-scheduler",
    )
    app.state.personal_growth_scheduler = task
    return task


async def stop_scheduler_runtime(task: asyncio.Task[None] | None) -> None:
    """Cancel and await the runtime loop (idempotent)."""
    from backend.services.effect_ledger_runtime import set_shared_effect_store

    set_shared_effect_store(None)
    if task is None:
        return
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


def runtime_snapshot() -> Mapping[str, Any]:
    """Small health-friendly view of the process-wide scheduler service."""
    return {
        "service_initialized": _runtime_service is not None,
        "handlers_registered": sorted(
            kind.value for kind in getattr(_runtime_service, "_handlers", {})
        ),
    }
