"""Cross-account matrix collision guard — production seam (ledger #38).

``visibility_contracts.detect_cross_account_collisions`` is the deterministic
contract: two accounts publishing near-identical notes (or reusing the same
visual template) inside a 72h window look coordinated to the platform.  This
module is its production caller.

The ledger is the memory store the publisher already writes: every account's
``content_history`` namespace holds the note title, a short body excerpt and the
visual template.  No new table, no new file, no second source of truth.

Policy: a **content** collision (topic similarity or visual-template reuse)
refuses the publish before it happens.  A **schedule-only** finding ("another
account posted <4h ago") is reported but not blocking — the note itself is not a
duplicate, and blocking it would stop the matrix from publishing at all.

Opt-in: ``XHS_MATRIX_COLLISION`` unset means the guard returns an unchecked
report; the publish gate adds no key and no refusal, so the default path stays
byte-identical.  A store that cannot be read is reported as unchecked rather
than as a silent pass.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from backend.services.geo_matrix import geo_matrix_enabled
from backend.services.visibility_contracts import (
    CollisionFinding,
    NoteFingerprint,
    detect_cross_account_collisions,
)

logger = logging.getLogger("xhs_growth.services.collision_guard")

__all__ = [
    "COLLISION_ENV",
    "CollisionReport",
    "build_candidate",
    "collision_guard_enabled",
    "evaluate_matrix_collisions",
    "load_matrix_ledger",
]

#: Opt-in switch.  Unset/empty = the guard is not run at all.
COLLISION_ENV = "XHS_MATRIX_COLLISION"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_WINDOW_HOURS = 72.0
_SIMILARITY_THRESHOLD = 0.55
_MIN_SCHEDULE_GAP_HOURS = 4.0
_MAX_LEDGER = 200
_PER_NAMESPACE_LIMIT = 50
#: A body excerpt is enough for token overlap and keeps recall prompts small.
_BODY_EXCERPT_CHARS = 300
_BLOCKING_REASONS = frozenset(
    {
        "topic_similarity",
        "visual_template_reuse",
        "title_similarity",
        "hashtag_overlap",
    }
)


@dataclass(frozen=True)
class CollisionReport:
    """One matrix check, with the contract findings retained for audit."""

    checked: bool
    blocked: bool
    candidate: NoteFingerprint | None = None
    findings: tuple[CollisionFinding, ...] = ()
    ledger_size: int = 0

    @property
    def blocking_findings(self) -> tuple[CollisionFinding, ...]:
        return tuple(
            finding for finding in self.findings if _BLOCKING_REASONS & set(finding.reasons)
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "blocked": self.blocked,
            "ledger_size": self.ledger_size,
            "candidate": self.candidate.as_dict() if self.candidate is not None else None,
            "findings": [finding.as_dict() for finding in self.findings],
        }


def collision_guard_enabled() -> bool:
    """Is the cross-account matrix guard switched on?"""
    return os.environ.get(COLLISION_ENV, "").strip().lower() in _TRUTHY


def _account_id(state: Mapping[str, Any]) -> str:
    options = state.get("publish_options") or {}
    if isinstance(options, Mapping) and options.get("account_id"):
        return str(options["account_id"])
    return str(state.get("account_id") or "")


def build_candidate(
    state: Mapping[str, Any] | None,
    *,
    now: datetime | None = None,
) -> NoteFingerprint | None:
    """Project the final copy into the fingerprint the contract compares."""
    data: Mapping[str, Any] = state if isinstance(state, Mapping) else {}
    copy = data.get("copy_content") or {}
    if not isinstance(copy, Mapping):
        copy = {}
    visual = data.get("visual_plan") or {}
    if not isinstance(visual, Mapping):
        visual = {}
    title = str(copy.get("selected_title") or copy.get("title") or "").strip()
    body = str(copy.get("body_text") or copy.get("body") or "").strip()
    if not title and not body:
        return None
    template = str(
        visual.get("visual_template")
        or visual.get("style_id")
        or visual.get("style")
        or visual.get("layout_style")
        or ""
    ).strip()
    clock = now if now is not None else datetime.now(UTC)
    thread_id = str(data.get("thread_id") or data.get("session_id") or "")
    raw_tags = copy.get("hashtags") or ()
    hashtags = (
        tuple(str(tag).strip() for tag in raw_tags if isinstance(tag, str) and str(tag).strip())
        if isinstance(raw_tags, (list, tuple))
        else ()
    )
    return NoteFingerprint(
        note_id=f"current:{thread_id or 'run'}",
        account_id=_account_id(data),
        title=title,
        body=body[:_BODY_EXCERPT_CHARS],
        visual_template=template,
        published_at=clock.isoformat(),
        hashtags=hashtags,
    )


def _note_from_item(
    namespace: Iterable[str], key: str, value: Any, updated_at: Any
) -> NoteFingerprint | None:
    parts = tuple(str(part) for part in namespace)
    if len(parts) < 3 or parts[2] != "content_history" or not isinstance(value, Mapping):
        return None
    title = str(value.get("title") or "").strip()
    body = str(value.get("body_excerpt") or value.get("body") or "").strip()
    if not title and not body:
        return None
    raw_tags = value.get("hashtags") or ()
    hashtags = (
        tuple(str(tag).strip() for tag in raw_tags if isinstance(tag, str) and str(tag).strip())
        if isinstance(raw_tags, (list, tuple))
        else ()
    )
    return NoteFingerprint(
        note_id=f"{parts[1]}:{key}",
        account_id=parts[1],
        title=title,
        body=body[:_BODY_EXCERPT_CHARS],
        visual_template=str(value.get("visual_template") or value.get("style_id") or "").strip(),
        published_at=str(value.get("published_at") or updated_at or ""),
        hashtags=hashtags,
    )


async def load_matrix_ledger(
    store: Any,
    *,
    exclude_account: str = "",
    limit: int = _MAX_LEDGER,
) -> list[NoteFingerprint]:
    """Read every account's content history into one collision ledger.

    Raises when the store cannot be enumerated: the caller decides whether that
    is an unchecked report (the publish gate does) or a hard failure (tests).
    """
    if store is None or limit <= 0:
        return []
    namespaces = await store.alist_namespaces(prefix=("accounts",), max_depth=3)
    if not isinstance(namespaces, list):
        return []
    notes: list[NoteFingerprint] = []
    for namespace in namespaces:
        parts = tuple(str(part) for part in namespace)
        if len(parts) != 3 or parts[2] != "content_history":
            continue
        if exclude_account and parts[1] == exclude_account:
            continue
        items = await store.asearch(parts, limit=min(_PER_NAMESPACE_LIMIT, limit - len(notes)))
        if not isinstance(items, list):
            continue
        for item in items:
            note = _note_from_item(
                parts,
                str(getattr(item, "key", "")),
                getattr(item, "value", None),
                getattr(item, "updated_at", ""),
            )
            if note is not None:
                notes.append(note)
            if len(notes) >= limit:
                return notes
    return notes


async def evaluate_matrix_collisions(
    state: Mapping[str, Any] | None,
    store: Any,
    *,
    now: datetime | None = None,
    ledger: Iterable[NoteFingerprint] | None = None,
) -> CollisionReport:
    """Compare the publish candidate against every other account's history."""
    if not collision_guard_enabled():
        return CollisionReport(checked=False, blocked=False)
    candidate = build_candidate(state, now=now)
    if candidate is None:
        return CollisionReport(checked=True, blocked=False, ledger_size=0)
    try:
        notes = (
            list(ledger)
            if ledger is not None
            else await load_matrix_ledger(store, exclude_account=candidate.account_id)
        )
    except Exception as exc:  # pragma: no cover - store boundary
        logger.warning("matrix collision ledger unavailable: %s", exc)
        return CollisionReport(checked=False, blocked=False)
    findings = tuple(
        detect_cross_account_collisions(
            candidate,
            notes,
            window_hours=_WINDOW_HOURS,
            similarity_threshold=_SIMILARITY_THRESHOLD,
            min_schedule_gap_hours=_MIN_SCHEDULE_GAP_HOURS,
            extra_dimensions=geo_matrix_enabled(),
        )
    )
    blocking = tuple(finding for finding in findings if _BLOCKING_REASONS & set(finding.reasons))
    if blocking:
        logger.warning(
            "matrix collision: %d blocking finding(s) against %s",
            len(blocking),
            ", ".join(finding.other_account_id for finding in blocking),
        )
    return CollisionReport(
        checked=True,
        blocked=bool(blocking),
        candidate=candidate,
        findings=findings,
        ledger_size=len(notes),
    )
