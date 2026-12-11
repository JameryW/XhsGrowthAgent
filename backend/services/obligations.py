"""Post-publish obligation ledger (ledger #116).

Approving a publish is not the end of the work: the note still owes a pinned
seed comment, ten interaction snapshots, and — for a commercial note — a filed
Pugongying disclosure receipt.  An agent reminding itself to do those is the
failure mode this module removes: the obligations are written down by
deterministic code at the moment of approval, with a due time, and are only
closed by an explicit receipt.

Opt-in ``XHS_OBLIGATION_LEDGER``: unset means the publish summary and
confirmation keep their exact shape.  The ledger is a record, not a scheduler;
nothing here sends or publishes anything.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

__all__ = [
    "OBLIGATION_LEDGER_ENV",
    "build_publish_ledger",
    "evaluate_ledger",
    "obligation_ledger_enabled",
    "obligation_preview",
    "settle_obligation",
]

OBLIGATION_LEDGER_ENV = "XHS_OBLIGATION_LEDGER"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_SETTLE_STATUSES = frozenset({"fulfilled", "waived"})


def obligation_ledger_enabled() -> bool:
    """Is the post-publish obligation ledger switched on?"""
    return os.environ.get(OBLIGATION_LEDGER_ENV, "").strip().lower() in _TRUTHY


@dataclass(frozen=True)
class ObligationSpec:
    """One obligation every publish owes, with its deadline."""

    kind: str
    label: str
    due_seconds: int


_ALWAYS: tuple[ObligationSpec, ...] = (
    ObligationSpec(
        "post_pinned_seed_comment",
        "发布后 60 分钟内发布并置顶互动引导评论",
        60 * 60,
    ),
    ObligationSpec(
        "schedule_10_analytics_snapshots",
        "发布后 14 天内完成 10 次互动快照采集",
        14 * 24 * 60 * 60,
    ),
)

_COMMERCIAL = ObligationSpec(
    "file_pugongying_disclosure_receipt",
    "商单发布后 24 小时内归档蒲公英报备回执",
    24 * 60 * 60,
)


def _specs(*, commercial: bool) -> tuple[ObligationSpec, ...]:
    return (*_ALWAYS, _COMMERCIAL) if commercial else _ALWAYS


def _moment(value: Any) -> datetime:
    if isinstance(value, datetime):
        moment = value
    elif value:
        try:
            moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            moment = datetime.now(UTC)
    else:
        moment = datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def _iso(value: datetime) -> str:
    return value.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def obligation_preview(*, commercial: bool) -> list[dict[str, Any]]:
    """What this publish will owe, shown before the human confirms it."""
    if not obligation_ledger_enabled():
        return []
    return [
        {"kind": spec.kind, "label": spec.label, "due_in_seconds": spec.due_seconds}
        for spec in _specs(commercial=commercial)
    ]


def build_publish_ledger(
    *,
    thread_id: str,
    account_id: str,
    commercial: bool,
    created_at: Any = None,
) -> dict[str, Any]:
    """Create the deterministic obligation ledger for one approved publish."""
    if not obligation_ledger_enabled():
        return {"checked": False, "items": []}
    created = _moment(created_at)
    items: list[dict[str, Any]] = []
    for spec in _specs(commercial=commercial):
        items.append(
            {
                "obligation_id": spec.kind,
                "kind": spec.kind,
                "label": spec.label,
                "status": "pending",
                "created_at": _iso(created),
                "due_at": _iso(created + timedelta(seconds=spec.due_seconds)),
                "receipt": {},
            }
        )
    return {
        "checked": True,
        "thread_id": thread_id,
        "account_id": account_id,
        "created_at": _iso(created),
        "pending": len(items),
        "overdue": 0,
        "items": items,
    }


def _counts(items: list[dict[str, Any]]) -> tuple[int, int]:
    pending = sum(1 for item in items if item.get("status") == "pending")
    overdue = sum(1 for item in items if item.get("status") == "overdue")
    return pending, overdue


def evaluate_ledger(ledger: Mapping[str, Any] | None, *, now: Any = None) -> dict[str, Any]:
    """Mark still-pending items whose deadline has passed as ``overdue``."""
    if not isinstance(ledger, Mapping) or not ledger.get("checked"):
        return {"checked": False, "items": []}
    moment = _moment(now)
    items: list[dict[str, Any]] = []
    for raw in ledger.get("items") or []:
        if not isinstance(raw, Mapping):
            continue
        item = dict(raw)
        if item.get("status") == "pending" and _moment(item.get("due_at")) < moment:
            item["status"] = "overdue"
        items.append(item)
    pending, overdue = _counts(items)
    return {**dict(ledger), "items": items, "pending": pending, "overdue": overdue}


def settle_obligation(
    ledger: Mapping[str, Any] | None,
    obligation_id: str,
    *,
    status: str = "fulfilled",
    receipt: Mapping[str, Any] | None = None,
    settled_at: Any = None,
) -> dict[str, Any]:
    """Close one obligation with an explicit receipt (or waive it)."""
    if status not in _SETTLE_STATUSES:
        raise ValueError(f"unknown obligation status: {status!r}")
    if not isinstance(ledger, Mapping) or not ledger.get("checked"):
        return {"checked": False, "items": []}
    moment = _iso(_moment(settled_at))
    items: list[dict[str, Any]] = []
    found = False
    for raw in ledger.get("items") or []:
        if not isinstance(raw, Mapping):
            continue
        item = dict(raw)
        if item.get("obligation_id") == obligation_id:
            found = True
            item["status"] = status
            item["settled_at"] = moment
            item["receipt"] = dict(receipt or {})
        items.append(item)
    if not found:
        raise ValueError(f"unknown obligation: {obligation_id!r}")
    pending, overdue = _counts(items)
    return {**dict(ledger), "items": items, "pending": pending, "overdue": overdue}
