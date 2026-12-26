"""Retry-context isolation for structured-output attempts (ledger #95, subset).

ForkDecisionIsolator argues that a failed branch must not condition the next
decision: the model should see the *latest* correction, not a transcript of its
own rejected attempts.  ``_llm_structured`` already never feeds rejected output
back, but it accumulates every ``【纠偏】`` message across retries and levels.
This opt-in keeps only the newest correction when rebuilding the retry context.

Opt-in ``XHS_FORK_ISOLATION``: unset means corrections accumulate exactly as
before (the legacy path).
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Any

__all__ = [
    "CORRECTION_MARKER",
    "FORK_ISOLATION_ENV",
    "fork_isolation_enabled",
    "isolate_retry_corrections",
]

FORK_ISOLATION_ENV = "XHS_FORK_ISOLATION"
CORRECTION_MARKER = "【纠偏】"

_TRUTHY = frozenset({"1", "true", "yes", "on"})


def fork_isolation_enabled() -> bool:
    """Is retry-context isolation switched on?"""
    return os.environ.get(FORK_ISOLATION_ENV, "").strip().lower() in _TRUTHY


def isolate_retry_corrections(
    conversation: Sequence[Any],
    correction: str,
) -> list[Any]:
    """Return ``conversation`` without prior correction messages, plus the latest."""
    from langchain_core.messages import HumanMessage

    kept = [
        message
        for message in conversation
        if not (
            isinstance(message, HumanMessage) and str(message.content).startswith(CORRECTION_MARKER)
        )
    ]
    return [*kept, HumanMessage(content=f"{CORRECTION_MARKER}{correction or ''}")]
