"""Tool-failure recovery plans — production seam (ledger #81 companion).

``resilience_contracts.plan_tool_recovery`` turns a failed capability into one
of three deterministic actions: retry a transient failure, replan onto a named
fallback, or hand off to a human.  The Gateway already knows *that* a call
failed; this module gives it the "what next" answer and maps dotted capability
ids onto the contract's route table.

Opt-in ``XHS_TOOL_RECOVERY``: unset means no plan is computed, ``ToolResult``
keeps its previous shape, and the trace event keeps its exact key set.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from backend.services.resilience_contracts import plan_tool_recovery

logger = logging.getLogger("xhs_growth.services.tool_recovery")

__all__ = [
    "TOOL_RECOVERY_ENV",
    "capability_route_key",
    "plan_capability_recovery",
    "tool_recovery_enabled",
]

TOOL_RECOVERY_ENV = "XHS_TOOL_RECOVERY"

_TRUTHY = frozenset({"1", "true", "yes", "on"})

#: Dotted runtime capability → ``REPLAN_ROUTES`` tool name.
_ROUTE_ALIASES: dict[str, str] = {
    "xhs.trending": "xhs_trending",
    "xhs.competitor_analyzer": "competitor_analyzer",
    "xhs.publish": "xhs_publisher",
    "xhs.dm_send": "dm_handler",
    "ripple.predict_spread": "ripple_predict",
    "ripple.get_report": "ripple_predict",
}


def tool_recovery_enabled() -> bool:
    """Is deterministic tool-failure recovery switched on?"""
    return os.environ.get(TOOL_RECOVERY_ENV, "").strip().lower() in _TRUTHY


def capability_route_key(capability: str) -> str:
    """Map a runtime capability to the contract's route-table key."""
    key = str(capability or "").strip()
    return _ROUTE_ALIASES.get(key, key)


def plan_capability_recovery(
    capability: str,
    failure_kind: str,
    *,
    retryable: bool = False,
) -> dict[str, Any] | None:
    """Return the contract's recovery plan, or ``None`` when the switch is off."""
    if not tool_recovery_enabled():
        return None
    key = capability_route_key(capability)
    try:
        plan = plan_tool_recovery(key, failure_kind, retryable=retryable)
    except ValueError:
        return None
    return plan.as_dict()
