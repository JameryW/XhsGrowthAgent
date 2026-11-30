"""Stress-window retry governor — production seam (ledger #81).

``resilience_contracts.evaluate_stress_window`` is the deterministic contract:
when the recent tool window is dominated by rate-limit/timeout failures, the
harness must stop retrying (linear ReAct) instead of amplifying pressure with
more attempts.  This module owns the process-local window and the production
switch.

The Gateway records one ``ToolEvent`` per finished invocation and asks
:func:`cap_retry_budget` before its retry loop.  Under pressure the cap becomes
``1``; otherwise the capability's declared policy is untouched.

Opt-in: ``XHS_STRESS_GOVERNOR`` unset means :func:`stress_decision` returns
``None``, no event is recorded, the cap is the declared one, and the trace event
keeps its exact key set — the default path stays byte-identical.
"""

from __future__ import annotations

import logging
import os
import time
from collections import deque
from collections.abc import Iterable

from backend.services.resilience_contracts import StressDecision, ToolEvent, evaluate_stress_window

logger = logging.getLogger("xhs_growth.services.stress_policy")

__all__ = [
    "STRESS_ENV",
    "cap_retry_budget",
    "looks_rate_limited",
    "record_tool_outcome",
    "reset_stress_window",
    "stress_decision",
    "stress_governor_enabled",
]

#: Opt-in switch.  Unset/empty = no window, no cap, no event keys.
STRESS_ENV = "XHS_STRESS_GOVERNOR"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_WINDOW_SECONDS = 300.0
_THRESHOLD = 0.15
_MAX_EVENTS = 200
_RATE_LIMIT_MARKERS = (
    "429",
    "rate limit",
    "rate_limit",
    "too many requests",
    "频繁",
    "限流",
    "请求过快",
)

_events: deque[ToolEvent] = deque(maxlen=_MAX_EVENTS)


def stress_governor_enabled() -> bool:
    """Is the stress-window governor switched on?"""
    return os.environ.get(STRESS_ENV, "").strip().lower() in _TRUTHY


def reset_stress_window() -> None:
    """Test/ops helper: forget every recorded tool outcome."""
    _events.clear()


def looks_rate_limited(error: str) -> bool:
    """Best-effort classification of a platform rate-limit message.

    The gateway carries failures as strings; this is only used to decide
    whether an outcome contributes to the pressure window.  A false negative
    merely keeps the window smaller (fewer caps); a false positive can only
    make the governor more conservative for five minutes.
    """
    text = (error or "").lower()
    return bool(text) and any(marker in text for marker in _RATE_LIMIT_MARKERS)


def record_tool_outcome(
    *,
    ok: bool,
    error: str = "",
    timed_out: bool = False,
    now: float | None = None,
) -> None:
    """Append one finished invocation to the window (no-op when disabled)."""
    if not stress_governor_enabled():
        return
    _events.append(
        ToolEvent(
            at=now if now is not None else time.monotonic(),
            ok=bool(ok),
            rate_limited=looks_rate_limited(error),
            timed_out=bool(timed_out),
        )
    )


def stress_decision(
    *,
    now: float | None = None,
    events: Iterable[ToolEvent] | None = None,
) -> StressDecision | None:
    """Return the contract decision, or ``None`` when the switch is off."""
    if not stress_governor_enabled():
        return None
    rows = list(events) if events is not None else list(_events)
    return evaluate_stress_window(
        rows,
        now=now if now is not None else time.monotonic(),
        window_seconds=_WINDOW_SECONDS,
        threshold=_THRESHOLD,
    )


def cap_retry_budget(max_attempts: int, *, decision: StressDecision | None = None) -> int:
    """Cap retries at one under pressure; otherwise keep the declared policy."""
    attempts = max(1, int(max_attempts))
    if decision is None:
        decision = stress_decision()
    if decision is not None and decision.degraded:
        return 1
    return attempts
