"""Bounded workspace snapshot for long-running threads (ledger #83).

``resilience_contracts.WorkspaceState`` describes the compact working state an
agent should carry forward: the active draft, hard constraints, open TODOs,
competitor context, and the last few turns, capped by a character budget.  The
contract existed but nothing in the repo assembled one — every agent rebuilt its
own view of the workflow state inline, and long threads had no bounded summary
at all.

This module is the projection: it reads the workflow's own values (the same
``resolve_state`` output the status endpoint sees) and fills the contract.  The
read-only route is the production seam; nothing in the pipeline changes.

What each field means here, and why:

- ``active_draft_id`` — the draft the thread is currently editing, so a resumed
  session does not start from "which one was I on".
- ``constraints`` — the evaluator's actionable ``revision_hints``.  These are
  the things the next revision must not lose; they are the only hard constraints
  the pipeline states explicitly.
- ``todos`` — open post-publish obligations written by the obligation ledger
  (phase 53).  They are already deadline-bearing, which makes them real TODOs
  rather than a paraphrase of the plan.
- ``competitor_summary`` — competitor note titles from the trend phase, capped
  at three, so context stays small and attributable.
- ``recent_turns`` — the last ``max_turns`` messages, truncated per turn; the
  contract's ``build_bounded_context`` enforces the total character budget.

Every field is optional: an empty thread yields an empty snapshot rather than an
exception, because this view is read by ops on threads that may have failed
halfway through.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.services.resilience_contracts import (
    WorkspaceState,
    build_bounded_context,
    render_workspace_state,
)

__all__ = [
    "MAX_CHARS",
    "MAX_TURNS",
    "TURN_TRUNCATE",
    "snapshot_from_values",
]

MAX_TURNS = 6
MAX_CHARS = 4000
TURN_TRUNCATE = 200
_COMPETITOR_LIMIT = 3
_CONSTRAINT_LIMIT = 5
_TODO_LIMIT = 5

_ROLE_ALIASES = {"human": "user", "ai": "assistant"}


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _active_draft_id(values: Mapping[str, Any]) -> str:
    plan = _mapping(values.get("content_plan"))
    copy = _mapping(values.get("copy_content"))
    return (
        _text(values.get("draft_id"))
        or _text(plan.get("version_id"))
        or _text(copy.get("content_hash"))
    )


def _constraints(values: Mapping[str, Any]) -> tuple[str, ...]:
    evaluation = _mapping(values.get("evaluation_result"))
    hints = [_text(hint) for hint in (evaluation.get("revision_hints") or ()) if _text(hint)]
    return tuple(dict.fromkeys(hints))[:_CONSTRAINT_LIMIT]


def _todos(values: Mapping[str, Any]) -> tuple[str, ...]:
    ledger = _mapping(values.get("pending_obligations"))
    items = ledger.get("items") or ()
    todos: list[str] = []
    for item in items:
        row = _mapping(item)
        label = _text(row.get("label"))
        if not label:
            continue
        due = _text(row.get("due_at"))
        todos.append(f"{label}（截止 {due}）" if due else label)
    return tuple(dict.fromkeys(todos))[:_TODO_LIMIT]


def _competitor_summary(values: Mapping[str, Any]) -> str:
    trend = _mapping(values.get("trend_data"))
    titles: list[str] = []
    for note in trend.get("competitors") or ():
        row = _mapping(note)
        title = _text(row.get("title")) or _text(row.get("note_title"))
        if title:
            titles.append(title)
    unique_titles = list(dict.fromkeys(titles))[:_COMPETITOR_LIMIT]
    if unique_titles:
        return "；".join(unique_titles)[:300]
    return _text(trend.get("competitor_analysis"))[:300]


def _role(message: Mapping[str, Any] | Any) -> str:
    if isinstance(message, Mapping):
        raw = _text(message.get("role")) or _text(message.get("type"))
    else:
        raw = _text(getattr(message, "type", ""))
    return _ROLE_ALIASES.get(raw, raw)


def _content(message: Mapping[str, Any] | Any) -> str:
    if isinstance(message, Mapping):
        raw = message.get("content")
    else:
        raw = getattr(message, "content", "")
    text = raw if isinstance(raw, str) else ""
    return text.strip()[:TURN_TRUNCATE]


def _recent_turns(values: Mapping[str, Any], max_turns: int) -> list[dict[str, str]]:
    if max_turns <= 0:
        return []
    messages = values.get("messages") or ()
    turns: list[dict[str, str]] = []
    for message in list(messages)[-max_turns:]:
        content = _content(message)
        if not content:
            continue
        turns.append({"role": _role(message), "content": content})
    return turns


def snapshot_from_values(
    values: Mapping[str, Any],
    *,
    max_turns: int = MAX_TURNS,
    max_chars: int = MAX_CHARS,
) -> dict[str, Any]:
    """Project one workflow's values into a bounded, renderable workspace view."""
    state = WorkspaceState(
        active_draft_id=_active_draft_id(values),
        constraints=_constraints(values),
        todos=_todos(values),
        competitor_summary=_competitor_summary(values),
    )
    turns = _recent_turns(values, max_turns)
    bounded = build_bounded_context(state, turns, max_turns=max_turns, max_chars=max_chars)
    return {
        "state": render_workspace_state(state),
        "messages": bounded["messages"],
        "counts": {
            "constraints": len(state.constraints),
            "todos": len(state.todos),
            "messages": len(bounded["messages"]),
            "candidates": len(turns),
            "truncated": len(bounded["messages"]) < len(turns),
        },
    }
