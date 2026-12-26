"""Correlation identity for the human-review interrupt (ledger #108, subset).

An interrupt resumed from an external async callback needs two ids: the task
(thread) id and the interrupt-context id.  The review flow already carries
optimistic-lock tokens; this module makes the pair explicit and stable across
the interrupt, the pending-review read and submit validation:

* ``task_id`` — the workflow thread id;
* ``context_id`` — a hash of thread + phase + publishable content hash.

Opt-in at the submit boundary: old clients that omit the ids keep their
pre-existing behaviour; clients that echo them get a 409 before a stale
decision can resume the wrong context.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

__all__ = ["review_interrupt_context"]

_VERSION = "review-interrupt-v1"


def review_interrupt_context(
    *,
    thread_id: str,
    state: Mapping[str, Any],
) -> dict[str, str]:
    """Return the stable ``{task_id, context_id}`` pair for this review state."""
    from backend.services.publish_intent import publish_content_body
    from backend.state.artifacts import content_hash

    task_id = str(thread_id or state.get("thread_id") or state.get("session_id") or "")
    phase = str(state.get("phase") or "")
    try:
        content_digest = content_hash(publish_content_body(state))
    except Exception:  # pragma: no cover - defensive on malformed state
        content_digest = ""
    raw = f"{_VERSION}|{task_id}|{phase}|{content_digest}"
    context_id = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return {"task_id": task_id, "context_id": context_id}
