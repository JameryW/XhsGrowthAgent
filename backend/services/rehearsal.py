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

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from backend.services.supervision_contracts import RehearsalResult, rehearsal_gate

__all__ = [
    "MIN_SAMPLES",
    "THRESHOLD",
    "build_rehearsal_report",
    "decision_is_approval",
]

MIN_SAMPLES = 20
THRESHOLD = 0.95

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
