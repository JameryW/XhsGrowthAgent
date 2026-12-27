"""Controlled Adaptive Harness variant for Personal Growth phases (M16).

``GrowthBudgetPolicy`` is a bounded variant of :class:`DefaultHarnessPolicy`:
it changes only per-phase context budgets for selected workflow phases (all
inside ``MIN_PHASE_BUDGET..MAX_PHASE_BUDGET``) and inherits model routing, tool
limits and escalation targets unchanged.

It is never activated automatically.  Operators load it explicitly through the
existing E2/E3 path::

    XHS_HARNESS_POLICY=backend.harness.adaptive:make_growth_budget_policy
    python scripts/eval/run_gate.py --variant backend.harness.adaptive:make_growth_budget_policy

``resolve_controlled_adaptive_policy`` additionally requires the M5 Adaptive
Harness gate (offline 4-gate eval passed AND ``XHS_ADAPTIVE_HARNESS=1``) and
never mutates the process policy itself.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.harness.policy import DefaultHarnessPolicy

__all__ = [
    "GROWTH_PHASE_BUDGETS",
    "MAX_PHASE_BUDGET",
    "MIN_PHASE_BUDGET",
    "POLICY_SPEC",
    "GrowthBudgetPolicy",
    "make_growth_budget_policy",
    "resolve_controlled_adaptive_policy",
    "variant_manifest",
]

MIN_PHASE_BUDGET = 1500
MAX_PHASE_BUDGET = 6000

GROWTH_PHASE_BUDGETS: dict[str, int] = {
    "briefing": 3000,
    "scouting": 3500,
    "planning": 4500,
    "creating": 3500,
    "reviewing": 3000,
    "publishing": 3500,
    "analyzing": 3000,
    "engaging": 2500,
}

POLICY_SPEC = "backend.harness.adaptive:make_growth_budget_policy"


class GrowthBudgetPolicy(DefaultHarnessPolicy):
    """Default policy with bounded per-phase context budgets for growth phases."""

    def context_budget(self, *, phase: str = "") -> int | None:
        return GROWTH_PHASE_BUDGETS.get(phase)


def make_growth_budget_policy() -> GrowthBudgetPolicy:
    """Factory accepted by ``XHS_HARNESS_POLICY`` and ``run_gate --variant``."""
    return GrowthBudgetPolicy()


def variant_manifest() -> dict[str, Any]:
    """JSON-safe description of the variant's bounded decision scope."""
    return {
        "policy_spec": POLICY_SPEC,
        "budgets": dict(GROWTH_PHASE_BUDGETS),
        "min_budget": MIN_PHASE_BUDGET,
        "max_budget": MAX_PHASE_BUDGET,
        "scope": ["context_budgets"],
        "default_policy_unchanged": True,
    }


async def resolve_controlled_adaptive_policy(
    report: Mapping[str, Any] | None = None,
    *,
    opted_in: bool | None = None,
) -> dict[str, Any]:
    """Return the variant only when the Adaptive Harness gate explicitly allows it.

    Does not call ``configure_policy`` or touch env vars; callers that run an
    A/B experiment must still pass the policy explicitly (or set
    ``XHS_HARNESS_POLICY``).  The returned ``policy`` object is ``None`` unless
    ``allowed`` is true.
    """
    from backend.services.adaptive_harness_gate import evaluate_adaptive_harness_gate

    gate = await evaluate_adaptive_harness_gate(report, opted_in=opted_in)
    allowed = bool(gate.get("allowed"))
    return {
        "allowed": allowed,
        "policy_spec": POLICY_SPEC,
        "budgets": dict(GROWTH_PHASE_BUDGETS),
        "gate": gate,
        "policy": GrowthBudgetPolicy() if allowed else None,
        "default_policy_unchanged": True,
    }
