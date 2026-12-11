"""oCPX boost advisor — production seam (ledger #72, read-only).

``optimization_contracts.recommend_boost`` recommends an oCPX target for a
naturally validated seed note, but the creator-stats import only sometimes
carries per-note CTR / DM metrics.  This seam is deliberately data-gated:

- only notes that actually have ``ctr`` and a DM rate (explicit ``dm_rate`` or
  ``dm_count / views``) are eligible;
- baselines are the account's own p80 CTR and p85 (collect + DM) rate;
- fewer than five eligible notes → ``available=false`` with a reason, never a
  fabricated recommendation.

Opt-in ``XHS_BOOST_ADVISOR``: unset means the creator-stats payload keeps its
exact shape.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from backend.services.optimization_contracts import recommend_boost

logger = logging.getLogger("xhs_growth.services.boost_advisor")

__all__ = [
    "BOOST_ADVISOR_ENV",
    "BoostAdvisorReport",
    "boost_advisor_enabled",
    "evaluate_boost_advisor",
]

BOOST_ADVISOR_ENV = "XHS_BOOST_ADVISOR"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_MIN_ELIGIBLE = 5


@dataclass(frozen=True)
class BoostAdvisorReport:
    """One account-level advisor pass, flattened for the analytics payload."""

    checked: bool
    available: bool
    eligible_notes: int = 0
    reason: str = ""
    recommendations: tuple[dict[str, Any], ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "available": self.available,
            "eligible_notes": self.eligible_notes,
            "reason": self.reason,
            "recommendations": list(self.recommendations),
        }


def boost_advisor_enabled() -> bool:
    """Is the boost advisor switched on?"""
    return os.environ.get(BOOST_ADVISOR_ENV, "").strip().lower() in _TRUTHY


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _quantile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round(q * (len(ordered) - 1)))))
    return ordered[index]


def _note_row(note: Any) -> dict[str, Any]:
    if isinstance(note, Mapping):
        return dict(note)
    if hasattr(note, "to_dict"):
        return dict(note.to_dict())
    return {}


def _eligible(row: Mapping[str, Any]) -> dict[str, float] | None:
    views = _number(row.get("views")) or 0.0
    if views <= 0:
        return None
    metrics = row.get("detail_metrics")
    detail = metrics if isinstance(metrics, Mapping) else {}
    ctr = _number(detail.get("ctr"))
    if ctr is None:
        return None
    dm_rate = _number(detail.get("dm_rate"))
    if dm_rate is None:
        dm_count = _number(detail.get("dm_count"))
        if dm_count is not None:
            dm_rate = dm_count / views
    if dm_rate is None:
        return None
    collects = _number(row.get("collects")) or 0.0
    return {
        "ctr": ctr,
        "dm_rate": dm_rate,
        "collect_rate": collects / views,
    }


def evaluate_boost_advisor(notes: Iterable[Any]) -> BoostAdvisorReport:
    """Recommend boosts only when the account's own metrics can support it."""
    if not boost_advisor_enabled():
        return BoostAdvisorReport(checked=False, available=False)
    rows = [_note_row(note) for note in notes]
    scored: list[tuple[str, dict[str, float]]] = []
    for row in rows:
        note_id = str(row.get("note_id") or row.get("id") or "").strip()
        metrics = _eligible(row)
        if note_id and metrics is not None:
            scored.append((note_id, metrics))
    if len(scored) < _MIN_ELIGIBLE:
        return BoostAdvisorReport(
            checked=True,
            available=False,
            eligible_notes=len(scored),
            reason="insufficient_metrics",
        )
    baseline_ctr = _quantile([metrics["ctr"] for _, metrics in scored], 0.8)
    baseline_quality = _quantile(
        [metrics["collect_rate"] + metrics["dm_rate"] for _, metrics in scored], 0.85
    )
    recommendations: list[dict[str, Any]] = []
    for note_id, metrics in scored:
        decision = recommend_boost(
            {
                "note_id": note_id,
                "ctr": metrics["ctr"],
                "collect_rate": metrics["collect_rate"],
                "dm_rate": metrics["dm_rate"],
                "baseline_ctr_p80": baseline_ctr,
                "baseline_collect_dm_p85": baseline_quality,
            }
        )
        recommendations.append(
            {
                "note_id": note_id,
                "ctr": round(metrics["ctr"], 4),
                "collect_rate": round(metrics["collect_rate"], 4),
                "dm_rate": round(metrics["dm_rate"], 4),
                **decision.as_dict(),
            }
        )
    recommendations.sort(key=lambda item: (not item["should_boost"], item["note_id"]))
    if recommendations:
        logger.info("boost advisor: %d eligible note(s)", len(recommendations))
    return BoostAdvisorReport(
        checked=True,
        available=True,
        eligible_notes=len(scored),
        reason="computed",
        recommendations=tuple(recommendations),
    )
