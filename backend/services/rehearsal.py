"""Auto-approve rehearsal evidence — read-only seam for ledger #97.

``supervision_contracts.rehearsal_gate`` needs paired shadow decisions: what the
evaluator decided versus what the human decided on the same run.  This module
joins the two existing sources — ``review_submitted`` events (human) and
evaluator samples (shadow decision) — and reports whether raising the delegation
level would be justified.

It is advisory: no auto-approve switch is flipped, no review is rewritten.
``XHS_AUTO_APPROVE_REHEARSAL`` enforcement is deliberately not added until this
report has enough samples to be meaningful.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from backend.services.supervision_contracts import RehearsalResult, rehearsal_gate

logger = logging.getLogger("xhs_growth.services.rehearsal")

__all__ = [
    "MIN_SAMPLES",
    "REHEARSAL_ENFORCE_ENV",
    "THRESHOLD",
    "build_rehearsal_report",
    "decision_is_approval",
    "rehearsal_allows_auto_approve",
    "rehearsal_enforcement_enabled",
]

MIN_SAMPLES = 20
THRESHOLD = 0.95
#: Opt-in enforcement: gate auto-approve on the rehearsal evidence.
REHEARSAL_ENFORCE_ENV = "XHS_AUTO_APPROVE_REHEARSAL"

_TRUTHY = frozenset({"1", "true", "yes", "on"})

_APPROVED = frozenset({"approved", "approve", "human_approved"})
_NOT_APPROVED = frozenset(
    {"needs_revision", "revision", "rejected", "reject", "human_revision_requested"}
)


def decision_is_approval(value: Any) -> bool | None:
    """Map evaluator/human decision vocabulary to a yes/no; unknown → None."""
    text = str(value or "").strip().lower()
    if text in _APPROVED:
        return True
    if text in _NOT_APPROVED:
        return False
    return None


@dataclass(frozen=True)
class RehearsalReport:
    """Paired rehearsal evidence for one review-decision window."""

    paired: int
    review_events: int
    evaluator_samples: int
    result: RehearsalResult

    def as_dict(self) -> dict[str, Any]:
        return {
            "paired": self.paired,
            "review_events": self.review_events,
            "evaluator_samples": self.evaluator_samples,
            "rehearsal": self.result.as_dict(),
        }


def build_rehearsal_report(
    review_events: Iterable[Mapping[str, Any]],
    evaluator_decisions: Mapping[str, Any],
    *,
    min_samples: int = MIN_SAMPLES,
    threshold: float = THRESHOLD,
) -> RehearsalReport:
    """Pair human review events with evaluator decisions by thread id."""
    events = [event for event in review_events if isinstance(event, Mapping)]
    decisions: list[bool] = []
    expected: list[bool] = []
    for event in events:
        thread_id = str(event.get("thread_id") or "").strip()
        if not thread_id or thread_id not in evaluator_decisions:
            continue
        human = decision_is_approval(event.get("decision"))
        shadow = decision_is_approval(evaluator_decisions.get(thread_id))
        if human is None or shadow is None:
            continue
        decisions.append(shadow)
        expected.append(human)
    result = rehearsal_gate(
        decisions,
        expected,
        min_samples=max(1, int(min_samples)),
        threshold=threshold,
    )
    return RehearsalReport(
        paired=len(decisions),
        review_events=len(events),
        evaluator_samples=len(evaluator_decisions),
        result=result,
    )


def rehearsal_enforcement_enabled() -> bool:
    """Is auto-approve gated on rehearsal evidence?"""
    return os.environ.get(REHEARSAL_ENFORCE_ENV, "").strip().lower() in _TRUTHY


async def rehearsal_allows_auto_approve() -> tuple[bool, dict[str, Any] | None]:
    """Return ``(allowed, report)`` for the current auto-approve decision.

    Enforcement off → ``(True, None)``: today's behaviour, no DB read.
    Enforcement on → only a ``promote`` rehearsal permits auto-approve.  A
    missing/erroring store fails closed (``False``) because "we cannot prove it
    is safe" must not silently mean "auto-approve".
    """
    if not rehearsal_enforcement_enabled():
        return True, None
    from backend.db.evaluator_config import fetch_latest_evaluator_decisions
    from backend.db.pool import is_pool_ready
    from backend.db.workflow_events import recent_events

    if not is_pool_ready():
        return False, {"available": False, "reason": "db_unavailable", "enforced": True}
    try:
        events = await recent_events("review_submitted", limit=2000)
        thread_ids = [str(event.get("thread_id") or "") for event in events]
        decisions = await fetch_latest_evaluator_decisions(thread_ids)
        report = build_rehearsal_report(events, decisions)
    except Exception as exc:  # pragma: no cover - storage boundary
        logger.warning("rehearsal evidence unavailable: %s", exc)
        return False, {"available": False, "reason": "db_error", "enforced": True}
    payload = {"available": True, **report.as_dict(), "enforced": True}
    if not report.result.promote:
        logger.warning(
            "auto-approve blocked by rehearsal evidence: samples=%s reasons=%s",
            report.result.samples,
            ",".join(report.result.reasons),
        )
    return report.result.promote, payload
