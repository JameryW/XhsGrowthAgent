"""Controlled Adaptive Harness activation gate (M5-3).

M4 computes offline 4-gate eligibility (``run_personal_growth_eval``).  This
module turns that eligibility into an explicit, auditable gate decision:

- ``blocked_gate_failed`` – at least one of the 4 offline gates failed;
- ``awaiting_opt_in`` – eligible, but the operator has not armed the gate;
- ``enabled_for_ab`` – eligible AND ``XHS_ADAPTIVE_HARNESS=1`` explicitly set.

The gate is intentionally **advisory**: enabling it only authorises A/B
experiments through the existing ``scripts/eval/run_gate.py --variant ...``
path.  It never mutates the default ``DefaultHarnessPolicy``, model routing,
publish gates, or tool limits.  Missing/false opt-in always keeps production
on the default policy.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

__all__ = [
    "ADAPTIVE_HARNESS_ENV",
    "adaptive_harness_opted_in",
    "evaluate_adaptive_harness_gate",
]

ADAPTIVE_HARNESS_ENV = "XHS_ADAPTIVE_HARNESS"
_TRUTHY = {"1", "true", "yes", "on"}


def adaptive_harness_opted_in() -> bool:
    """Whether the operator explicitly opted into A/B adaptive-harness runs."""
    raw = os.environ.get(ADAPTIVE_HARNESS_ENV, "").strip().lower()
    return raw in _TRUTHY


def _summarize_gates(report: Mapping[str, Any]) -> dict[str, bool]:
    gates = report.get("gates")
    if not isinstance(gates, Mapping):
        return {}
    return {
        str(name): bool(gate.get("passed")) if isinstance(gate, Mapping) else False
        for name, gate in gates.items()
    }


async def evaluate_adaptive_harness_gate(
    report: Mapping[str, Any] | None = None,
    *,
    opted_in: bool | None = None,
) -> dict[str, Any]:
    """Return a deterministic gate decision from the offline personal eval."""
    if report is None:
        from backend.services.personal_growth_eval import run_personal_growth_eval

        report = await run_personal_growth_eval()

    eligible = bool(report.get("adaptive_harness_eligible"))
    opt_in = adaptive_harness_opted_in() if opted_in is None else bool(opted_in)
    gates_passed = _summarize_gates(report)
    all_passed = bool(report.get("all_passed"))

    if not eligible or not all_passed:
        status = "blocked_gate_failed"
        allowed = False
        reason = "offline personal growth gates failed; adaptive harness stays locked"
    elif not opt_in:
        status = "awaiting_opt_in"
        allowed = False
        reason = (
            "offline gates passed; set "
            f"{ADAPTIVE_HARNESS_ENV}=1 to authorise A/B variant experiments"
        )
    else:
        status = "enabled_for_ab"
        allowed = True
        reason = (
            "offline gates passed and operator opted in; run variants only through "
            "scripts/eval/run_gate.py --variant <module:factory>"
        )

    return {
        "version": 1,
        "status": status,
        "allowed": allowed,
        "eligible": eligible,
        "opted_in": opt_in,
        "reason": reason,
        "gates_passed": gates_passed,
        "failed_gates": sorted(name for name, passed in gates_passed.items() if not passed),
        "default_policy_unchanged": True,
        "env_flag": ADAPTIVE_HARNESS_ENV,
    }
