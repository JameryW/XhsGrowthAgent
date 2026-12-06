"""Read-only state-compaction planning — production seam (ledger #41).

``visibility_contracts.build_state_compaction_plan`` chooses hot/warm/cold
retention per workflow and estimates the row reduction.  The workflow registry
already carries the inputs (age + status), so this module is the missing
read-only caller.

This is a **plan**, not an execution path: no row is deleted, folded or moved.
Operators see what retention would look like before any maintenance action.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any

from backend.services.visibility_contracts import build_state_compaction_plan

logger = logging.getLogger("xhs_growth.services.state_compaction")

__all__ = [
    "build_compaction_report",
    "workflow_age_hours",
]


def _value(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, Mapping):
        return item.get(key, default)
    return getattr(item, key, default)


def _timestamp(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def workflow_age_hours(item: Any, *, now: datetime | None = None) -> float:
    """Age from ``created_at`` (fallback ``updated_at``), clamped at zero."""
    clock = now if now is not None else datetime.now(UTC)
    created = _timestamp(_value(item, "created_at")) or _timestamp(_value(item, "updated_at"))
    if created is None:
        return 0.0
    return max(0.0, (clock - created).total_seconds() / 3600.0)


def build_compaction_report(
    workflows: Iterable[Any],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Project workflow rows into the retention contract's plan payload."""
    rows = list(workflows)
    items: list[dict[str, Any]] = []
    for row in rows:
        items.append(
            {
                "thread_id": str(_value(row, "thread_id") or ""),
                "account_id": str(_value(row, "account_id") or ""),
                "status": str(_value(row, "status") or "completed"),
                "age_hours": workflow_age_hours(row, now=now),
                # The registry does not track Ripple snapshot counts; zero is
                # the honest input and means "no folding evidence yet".
                "snapshots_collected": 0,
                "snapshot_target": 10,
            }
        )
    plan = build_state_compaction_plan(items)
    return {
        "available": True,
        "workflow_count": plan["workflow_count"],
        "tier_counts": plan["tier_counts"],
        "estimated_row_reduction": plan["estimated_row_reduction"],
        "plans": [
            {
                **entry,
                "thread_id": items[index]["thread_id"],
                "account_id": items[index]["account_id"],
            }
            for index, entry in enumerate(plan["plans"])
        ],
    }
