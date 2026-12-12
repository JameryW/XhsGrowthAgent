"""Synthetic-audience calibration for mock blogger candidates (ledger #118).

MarketingSynth (arXiv:2612.05544) shows synthetic audience scores need a real
distribution to be calibrated against before they can justify eliminating
creative.  The repo's ``blogger_scout`` is explicitly a mock generator
(``TaskType.MOCK_GEN``); this module keeps it honest:

* fewer than ``MIN_SAMPLES`` real notes → ``calibrated=false`` with an explicit
  ``insufficient_history`` reason, and every candidate is tagged
  ``mock_uncalibrated``;
* enough history → the account's real engagement-rate p25/p50/p75 is reported
  as the baseline, and candidates are tagged ``mock_calibrated`` — still marked
  ``synthetic``, never presented as real creators.

Opt-in ``XHS_AUDIENCE_CALIBRATION``: unset means the blogger result keeps its
exact shape and no database read happens.  This module never ranks or deletes a
candidate; it only labels the evidence behind it.
"""

from __future__ import annotations

import os
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "AUDIENCE_CALIBRATION_ENV",
    "MIN_SAMPLES",
    "CalibrationReport",
    "apply_calibration",
    "audience_calibration_enabled",
    "evaluate_calibration",
]

AUDIENCE_CALIBRATION_ENV = "XHS_AUDIENCE_CALIBRATION"

#: The ledger's threshold: 14 real notes are enough to calibrate against.
MIN_SAMPLES = 14

_TRUTHY = frozenset({"1", "true", "yes", "on"})


def audience_calibration_enabled() -> bool:
    """Is the synthetic-audience calibration switched on?"""
    return os.environ.get(AUDIENCE_CALIBRATION_ENV, "").strip().lower() in _TRUTHY


@dataclass(frozen=True)
class CalibrationReport:
    """What the mock candidates could be calibrated against."""

    checked: bool = False
    calibrated: bool = False
    reason: str = "switch_off"
    sample_count: int = 0
    engagement_rate_p25: float = 0.0
    engagement_rate_p50: float = 0.0
    engagement_rate_p75: float = 0.0
    candidates: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "calibrated": self.calibrated,
            "reason": self.reason,
            "sample_count": self.sample_count,
            "engagement_rate_p25": round(self.engagement_rate_p25, 4),
            "engagement_rate_p50": round(self.engagement_rate_p50, 4),
            "engagement_rate_p75": round(self.engagement_rate_p75, 4),
            "candidates": list(self.candidates),
        }


def _as_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _as_rate(value: Any) -> float:
    try:
        rate = float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, rate))


def _engagement_rate(note: Any) -> float:
    """Read one real note's engagement rate, dict or ``NoteStats`` object."""
    if isinstance(note, Mapping):
        views = _as_int(note.get("views"))
        interactions = (
            _as_int(note.get("likes"))
            + _as_int(note.get("collects"))
            + _as_int(note.get("comments"))
        )
        return (
            _as_rate(interactions / views) if views > 0 else _as_rate(note.get("engagement_rate"))
        )
    views = _as_int(getattr(note, "views", 0))
    interactions = (
        _as_int(getattr(note, "likes", 0))
        + _as_int(getattr(note, "collects", 0))
        + _as_int(getattr(note, "comments", 0))
    )
    if views > 0:
        return _as_rate(interactions / views)
    return _as_rate(getattr(note, "engagement_rate", 0.0))


def evaluate_calibration(
    notes: Sequence[Any],
    *,
    min_samples: int = MIN_SAMPLES,
) -> CalibrationReport:
    """Summarise the real-note baseline; never invents a rate without samples."""
    if not audience_calibration_enabled():
        return CalibrationReport(checked=False)
    rates = sorted(rate for note in notes if (rate := _engagement_rate(note)) > 0)
    if len(rates) < max(1, int(min_samples)):
        return CalibrationReport(
            checked=True,
            calibrated=False,
            reason="insufficient_history",
            sample_count=len(rates),
        )
    p25, p50, p75 = statistics.quantiles(rates, n=4, method="inclusive")
    return CalibrationReport(
        checked=True,
        calibrated=True,
        reason="calibrated",
        sample_count=len(rates),
        engagement_rate_p25=p25,
        engagement_rate_p50=p50,
        engagement_rate_p75=p75,
    )


def apply_calibration(candidates: Sequence[Any], report: CalibrationReport) -> list[dict[str, Any]]:
    """Tag candidates as synthetic and calibrated/uncalibrated (copy, no mutation)."""
    tagged: list[dict[str, Any]] = []
    status = "mock_calibrated" if report.calibrated else "mock_uncalibrated"
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        row = dict(candidate)
        row["synthetic"] = True
        row["calibration"] = status
        tagged.append(row)
    return tagged
