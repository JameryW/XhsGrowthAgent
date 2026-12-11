"""Evidence descriptors for tool results (ledger #111).

A list payload is a *page*, not a census.  When a tool returns the first N
rows without saying how many exist, the caller cannot tell "the platform has
exactly N" from "we delivered N of many" — and the model then states "only
these are trending" as fact.  This module makes the delivered slice explicit:

* ``delivered_count`` — rows the caller actually received;
* ``total_exact_or_lower_bound`` — the total when the tool knows it, otherwise
  the delivered rows as a lower bound;
* ``is_complete`` — true only when the tool can prove nothing was withheld;
* ``snapshot_ts_utc`` — when this observation was taken.

Opt-in ``XHS_EVIDENCE_DESCRIPTOR``: unset means ``describe_evidence`` returns
``None`` and no state/prompt key is added.  The descriptor is evidence, not a
gate: it never blocks a call.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

__all__ = [
    "EVIDENCE_DESCRIPTOR_ENV",
    "EvidenceDescriptor",
    "describe_evidence",
    "evidence_descriptor_enabled",
    "format_evidence_block",
]

EVIDENCE_DESCRIPTOR_ENV = "XHS_EVIDENCE_DESCRIPTOR"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_STATUSES = frozenset({"ok", "failed", "skipped"})


def evidence_descriptor_enabled() -> bool:
    """Is the evidence-descriptor seam switched on?"""
    return os.environ.get(EVIDENCE_DESCRIPTOR_ENV, "").strip().lower() in _TRUTHY


@dataclass(frozen=True)
class EvidenceDescriptor:
    """One observation's delivery accounting."""

    source: str
    status: str
    delivered_count: int
    total_exact_or_lower_bound: int
    is_complete: bool
    snapshot_ts_utc: str
    reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "status": self.status,
            "delivered_count": self.delivered_count,
            "total_exact_or_lower_bound": self.total_exact_or_lower_bound,
            "is_complete": self.is_complete,
            "snapshot_ts_utc": self.snapshot_ts_utc,
            "reason": self.reason,
        }


def _delivered_count(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, (list, tuple, set)):
        return len(value)
    if isinstance(value, Mapping):
        return 1
    return 1


def _snapshot(snapshot_ts: datetime | None) -> str:
    moment = snapshot_ts or datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def describe_evidence(
    source: str,
    value: Any,
    *,
    status: str = "ok",
    total: int | None = None,
    reason: str = "",
    snapshot_ts: datetime | None = None,
) -> EvidenceDescriptor | None:
    """Describe what one tool observation delivered.

    ``status`` is ``ok`` / ``failed`` / ``skipped``.  For a list, completeness
    is only claimed when the caller passes a ``total`` that the delivered rows
    cover; without a total the page is explicitly *incomplete*, because the
    tool cannot prove it saw the whole platform.  A mapping is one complete
    record.  Returns ``None`` when the opt-in switch is off.
    """
    if not evidence_descriptor_enabled():
        return None
    if status not in _STATUSES:
        status = "ok"
    delivered = _delivered_count(value)
    is_mapping = isinstance(value, Mapping)
    if total is not None:
        lower_bound = max(int(total), delivered)
    elif is_mapping:
        lower_bound = 1
    else:
        lower_bound = delivered
    if status != "ok":
        is_complete = False
    elif is_mapping:
        is_complete = True
    elif total is not None:
        is_complete = delivered >= int(total)
    else:
        is_complete = False
    return EvidenceDescriptor(
        source=source,
        status=status,
        delivered_count=delivered,
        total_exact_or_lower_bound=lower_bound,
        is_complete=is_complete,
        snapshot_ts_utc=_snapshot(snapshot_ts),
        reason=reason,
    )


def _as_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def format_evidence_block(evidence: Mapping[str, Any]) -> str:
    """Render descriptors as the deterministic prompt block for the planner.

    Only called with the opt-in output of :func:`describe_evidence`; an empty
    mapping renders nothing so the default prompt is byte-identical.
    """
    if not evidence:
        return ""
    lines = [
        "工具证据完备性（is_complete=false 时禁止“全网只有这些”“仅此 N 条”一类"
        "绝对化结论；请用“本次抓到的 N 条里”表述）："
    ]
    for source, raw in evidence.items():
        if not isinstance(raw, Mapping):
            continue
        status = str(raw.get("status") or "")
        complete = bool(raw.get("is_complete"))
        detail = (
            f"- {source}: delivered={_as_int(raw.get('delivered_count'))}, "
            f"total_lower_bound={_as_int(raw.get('total_exact_or_lower_bound'))}, "
            f"is_complete={'true' if complete else 'false'}, status={status or 'unknown'}"
        )
        reason = str(raw.get("reason") or "").strip()
        if reason:
            detail += f"（{reason}）"
        lines.append(detail)
    return "\n".join(lines) if len(lines) > 1 else ""
