"""Deterministic comment-thread affect context (ledger #89, subset).

AffToM models the mental states of multiple participants in a comment thread.
This subset does not infer hidden beliefs; it builds the group structure the
model/operator would otherwise reconstruct by hand:

* find each comment's root by following ``reply_to`` links;
* list the thread's participants;
* attach keyword-based affect cues (question / gratitude / complaint / urgency /
  price sensitivity).

Opt-in ``XHS_AFFTOM``: unset means ``fetch_pending_comments`` returns its exact
legacy rows and no thread context is computed.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from typing import Any

__all__ = [
    "AFFTOM_ENV",
    "affective_thread_enabled",
    "build_thread_contexts",
    "detect_affect_cues",
]

AFFTOM_ENV = "XHS_AFFTOM"

_TRUTHY = frozenset({"1", "true", "yes", "on"})

_CUES: dict[str, tuple[str, ...]] = {
    "question": ("?", "？", "怎么", "如何", "多少", "哪里", "哪家", "可以", "吗"),
    "gratitude": ("谢谢", "感谢", "谢啦", "学到了", "有用"),
    "complaint": ("差", "坑", "骗", "垃圾", "失望", "投诉", "退款", "退货", "踩雷", "翻车"),
    "urgency": ("急", "马上", "尽快", "今天就", "赶时间"),
    "price": ("多少钱", "价格", "贵", "便宜", "优惠", "预算", "性价比", "元"),
}


def affective_thread_enabled() -> bool:
    """Is the comment-thread affect context switched on?"""
    return os.environ.get(AFFTOM_ENV, "").strip().lower() in _TRUTHY


def detect_affect_cues(text: str) -> tuple[str, ...]:
    """Return the deterministic affect labels present in one comment."""
    lowered = str(text or "").lower()
    return tuple(
        cue for cue, keywords in _CUES.items() if any(keyword in lowered for keyword in keywords)
    )


def _text(value: object) -> str:
    return str(value or "").strip()


def _root_of(comment_id: str, rows: Mapping[str, Mapping[str, Any]]) -> str:
    current = comment_id
    seen: list[str] = []
    while current and current not in seen:
        seen.append(current)
        parent = _text(rows.get(current, {}).get("reply_to"))
        if not parent or parent not in rows:
            return current
        current = parent
    return min(seen) if seen else current


def build_thread_contexts(
    rows: Sequence[Mapping[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Map each comment id to its thread root, participants and affect cues."""
    by_id = {_text(row.get("comment_id")): row for row in rows if _text(row.get("comment_id"))}
    roots = {comment_id: _root_of(comment_id, by_id) for comment_id in by_id}
    groups: dict[str, list[str]] = {}
    for comment_id, root in roots.items():
        groups.setdefault(root, []).append(comment_id)

    contexts: dict[str, dict[str, Any]] = {}
    for comment_id, root in roots.items():
        members = groups.get(root, [comment_id])
        participants = sorted(
            {
                _text(by_id[member].get("user_name"))
                for member in members
                if _text(by_id[member].get("user_name"))
            }
        )
        cues: set[str] = set()
        for member in members:
            cues.update(detect_affect_cues(_text(by_id[member].get("content"))))
        root_row = by_id.get(root, by_id[comment_id])
        contexts[comment_id] = {
            "root_comment_id": root,
            "root_author": _text(root_row.get("user_name")),
            "participants": participants,
            "affect_cues": sorted(cues),
            "reply_to": _text(by_id[comment_id].get("reply_to")),
        }
    return contexts
