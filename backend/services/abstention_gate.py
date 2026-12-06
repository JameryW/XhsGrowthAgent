"""Cost-aware abstention gate — production seam (ledger #70).

``optimization_contracts.route_with_abstention`` compares the expected cost of
auto-passing a candidate with the cost of a human review.  The evaluator gate
already fails closed on explicit reject/degraded evidence; this seam covers the
remaining band: an ``approved`` result whose deterministic quality score is
low enough that paying for one more human look is cheaper than a bad publish.

Decision policy (fixed, documented, no hidden env knobs):

- ``p_error = (100 - overall_score) / 100`` — the score is the evaluator's
  deterministic 0-100 quality estimate; treating its complement as the error
  probability is deliberately conservative.
- ``abstain_cost = 1`` (one human review), ``compliance_error_cost = 5`` (a
  bad auto-publish costs about five reviews).  The resulting threshold is
  ``1 / (1 + 5) = 16.7%``, i.e. scores below 83.3 abstain.

Opt-in ``XHS_ABSTENTION_GATE``: unset means no report, no extra pause, and the
evaluator/router behaviour is byte-identical.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any

from backend.services.optimization_contracts import CostMatrix, route_with_abstention

logger = logging.getLogger("xhs_growth.services.abstention_gate")

__all__ = [
    "ABSTENTION_ENV",
    "AbstentionReport",
    "abstention_enabled",
    "evaluate_abstention",
]

ABSTENTION_ENV = "XHS_ABSTENTION_GATE"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_ABSTAIN_COST = 1.0
_COMPLIANCE_ERROR_COST = 5.0


@dataclass(frozen=True)
class AbstentionReport:
    """One cost-aware routing decision, flattened for state/API payloads."""

    checked: bool
    action: str = "auto_pass"
    threshold: float = 0.0
    p_error: float = 0.0
    expected_cost_auto: float = 0.0
    expected_cost_abstain: float = 0.0
    reason: str = ""
    score: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "action": self.action,
            "threshold": round(self.threshold, 4),
            "p_error": round(self.p_error, 4),
            "expected_cost_auto": round(self.expected_cost_auto, 4),
            "expected_cost_abstain": round(self.expected_cost_abstain, 4),
            "reason": self.reason,
            "score": self.score,
        }


def abstention_enabled() -> bool:
    """Is the cost-aware abstention gate switched on?"""
    return os.environ.get(ABSTENTION_ENV, "").strip().lower() in _TRUTHY


def _score(evaluation: Any) -> float | None:
    if not isinstance(evaluation, dict):
        return None
    raw = evaluation.get("overall_score")
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return max(0.0, min(100.0, float(raw)))
    except (TypeError, ValueError):
        return None


def evaluate_abstention(evaluation: Any) -> AbstentionReport:
    """Route one evaluator result to ``auto_pass`` or ``abstain``."""
    if not abstention_enabled():
        return AbstentionReport(checked=False)
    score = _score(evaluation)
    if score is None:
        return AbstentionReport(checked=True, action="auto_pass", reason="score_unavailable")
    p_error = max(0.0, min(1.0, (100.0 - score) / 100.0))
    decision = route_with_abstention(
        p_error,
        costs=CostMatrix(abstain_cost=_ABSTAIN_COST, compliance_error_cost=_COMPLIANCE_ERROR_COST),
        error_kind="compliance",
    )
    if decision.action == "abstain":
        logger.info(
            "abstention gate: score=%s p_error=%s threshold=%s -> human review",
            score,
            p_error,
            decision.threshold,
        )
    return AbstentionReport(
        checked=True,
        action=decision.action,
        threshold=decision.threshold,
        p_error=p_error,
        expected_cost_auto=decision.expected_cost_auto,
        expected_cost_abstain=decision.expected_cost_abstain,
        reason=decision.reason,
        score=score,
    )
