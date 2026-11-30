"""Evergreen note revival — production seam (ledger #47, Lindy effect).

``interaction_contracts.scan_evergreen_notes`` and ``build_revival_plan`` are
the deterministic contracts: a mature high-collect note inside the 120–180 day
window (or losing search traffic) is worth a 20%-cost sister-note refresh.  The
creator-stats read path already has every input, so this module is the missing
caller — it projects stored note rows into the contract's shape.

Opt-in: ``XHS_EVERGREEN_REVIVAL`` unset means the API response keeps its exact
key set (no ``evergreen`` key), no candidate is computed, and nothing is
persisted.  This is a read-only advisory report; it never publishes or edits.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from backend.services.interaction_contracts import (
    EvergreenCandidate,
    RevivalPlan,
    build_revival_plan,
    scan_evergreen_notes,
)

logger = logging.getLogger("xhs_growth.services.evergreen")

__all__ = [
    "EVERGREEN_ENV",
    "EvergreenReport",
    "build_evergreen_rows",
    "evaluate_evergreen",
    "evergreen_enabled",
]

#: Opt-in switch.  Unset/empty = no report, no API key.
EVERGREEN_ENV = "XHS_EVERGREEN_REVIVAL"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_MIN_AGE_DAYS = 120.0
_MAX_AGE_DAYS = 180.0
_TRAFFIC_DROP = 0.25
_TOP_QUANTILE = 0.25


@dataclass(frozen=True)
class EvergreenReport:
    """One read-only revival scan over the account's stored notes."""

    checked: bool
    scanned: int = 0
    candidates: tuple[EvergreenCandidate, ...] = ()
    plans: tuple[RevivalPlan, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "scanned": self.scanned,
            "candidates": [candidate.as_dict() for candidate in self.candidates],
            "plans": [plan.as_dict() for plan in self.plans],
        }


def evergreen_enabled() -> bool:
    """Is the evergreen revival report switched on?"""
    return os.environ.get(EVERGREEN_ENV, "").strip().lower() in _TRUTHY


def _value(notes_item: Any, key: str, default: Any = None) -> Any:
    if isinstance(notes_item, Mapping):
        return notes_item.get(key, default)
    return getattr(notes_item, key, default)


def _timestamp(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def build_evergreen_rows(
    notes: Iterable[Any],
    *,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Project stored note rows into the contract's ``age_days/collect_rate`` shape."""
    clock = now if now is not None else datetime.now(UTC)
    rows: list[dict[str, Any]] = []
    for note in notes:
        note_id = str(_value(note, "note_id") or _value(note, "id") or "").strip()
        if not note_id:
            continue
        published = _timestamp(_value(note, "published_at"))
        if published is None:
            continue
        age_days = max(0.0, (clock - published).total_seconds() / 86400.0)
        views = float(_value(note, "views", 0) or 0)
        collects = float(_value(note, "collects", 0) or 0)
        collect_rate = (
            collects / views if views > 0 else float(_value(note, "collect_rate", 0) or 0)
        )
        rows.append(
            {
                "note_id": note_id,
                "title": str(_value(note, "title") or ""),
                "age_days": age_days,
                "collect_rate": max(0.0, collect_rate),
                # Creator Center does not expose per-note search traffic; zero
                # keeps the window rule authoritative and avoids inventing a drop.
                "search_traffic_delta": float(_value(note, "search_traffic_delta", 0) or 0),
            }
        )
    return rows


def evaluate_evergreen(
    notes: Iterable[Any],
    *,
    now: datetime | None = None,
) -> EvergreenReport:
    """Scan stored notes and plan a revival for each candidate."""
    if not evergreen_enabled():
        return EvergreenReport(checked=False)
    rows = build_evergreen_rows(notes, now=now)
    candidates = tuple(
        scan_evergreen_notes(
            rows,
            min_age_days=_MIN_AGE_DAYS,
            max_age_days=_MAX_AGE_DAYS,
            traffic_drop=_TRAFFIC_DROP,
            top_quantile=_TOP_QUANTILE,
        )
    )
    plans = tuple(build_revival_plan(candidate, now=now) for candidate in candidates)
    if candidates:
        logger.info(
            "evergreen revival: %d candidate(s) from %d note(s)", len(candidates), len(rows)
        )
    return EvergreenReport(
        checked=True,
        scanned=len(rows),
        candidates=candidates,
        plans=plans,
    )
