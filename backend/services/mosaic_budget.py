"""Phase-conditioned memory budgets (ledger #63, deterministic Mosaic subset).

Mosaic (arXiv:2608.00957) argues that the *horizon* of a memory determines how
much context it deserves: a draft being reviewed does not need the full
research backlog, while a planning step does.  The full method learns a
per-session utility from outcome data; this module implements the safe,
label-free subset: a phase allowance for recalled items (L4/L5).

The allowance is an item budget on top of the static L0-L3 prefix, applied only
when no explicit budget and no ``HarnessPolicy.context_budget`` is supplied.
Opt-in ``XHS_MOSAIC_BUDGET``: unset means the compiler behaves exactly as
before (no trimming without a budget).
"""

from __future__ import annotations

import os

__all__ = [
    "DEFAULT_PHASE_BUDGET",
    "MOSAIC_BUDGET_ENV",
    "PHASE_BUDGETS",
    "mosaic_budget_enabled",
    "phase_memory_budget",
]

MOSAIC_BUDGET_ENV = "XHS_MOSAIC_BUDGET"

_TRUTHY = frozenset({"1", "true", "yes", "on"})

#: Recalled-item token allowances (L4/L5) for the workflow phases.  These are
#: deliberately small, opt-in caps — static policy L0-L3 is never counted or
#: trimmed here.
PHASE_BUDGETS: dict[str, int] = {
    "scouting": 600,
    "planning": 900,
    "creating": 700,
    "reviewing": 400,
    "publishing": 300,
    "analyzing": 500,
    "engaging": 400,
    "briefing": 500,
}
DEFAULT_PHASE_BUDGET = 400


def mosaic_budget_enabled() -> bool:
    """Is the phase-conditioned recall budget switched on?"""
    return os.environ.get(MOSAIC_BUDGET_ENV, "").strip().lower() in _TRUTHY


def phase_memory_budget(phase: str) -> int:
    """Return the recalled-item allowance for one workflow phase."""
    return PHASE_BUDGETS.get(str(phase or "").strip().lower(), DEFAULT_PHASE_BUDGET)
