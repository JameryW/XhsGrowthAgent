"""Measured gates for the ledger maturity scorecard (ledger #102).

``evaluate_maturity`` can score a rollout only when it is handed real numbers.
Until now nothing produced any: the scorecard reported every gate as unmeasured
*by default*, which was honest but permanently stuck.  This module derives the
one gate the repo can already answer from telemetry it writes today.

``human_minutes`` — how long a human takes to answer a review gate — is already
recorded: ``record_human_wait`` writes a ``human_wait`` event with
``wait_seconds`` every time ``POST /api/review/submit`` resumes a gate.  The
median of the recent samples is a defensible, non-LLM measurement of exactly
the number ``LAYER_GATES["layer5"]`` asks for.

Everything else stays unmeasured on purpose.  ``db_size_reduction`` needs
storage snapshots the repo does not take; ``cache_hit_ratio`` needs provider
usage accounting; ``gui_token_saving`` needs GUI traffic; ``detection_delay``
and ``pass_power_k`` need labelled incident data.  Inventing an approximation
for any of them would turn "not measured" (honest) into "measured and passing"
(misleading).
"""

from __future__ import annotations

import logging
import statistics
from collections.abc import Iterable, Mapping
from typing import Any

logger = logging.getLogger("xhs_growth.services.maturity_metrics")

__all__ = [
    "GATE_METRICS",
    "human_wait_minutes",
    "load_gate_metrics",
]

#: Layer each metric belongs to, mirroring ``supervision_contracts.LAYER_GATES``.
GATE_METRICS: Mapping[str, tuple[str, str]] = {
    "human_minutes": ("layer5", "human_wait"),
}

_SAMPLE_KEY = "wait_seconds"


def _payload(event: Any) -> Mapping[str, Any]:
    """Accept a stored event (``{"payload": {...}}``) or a bare payload mapping."""
    if isinstance(event, Mapping):
        inner = event.get("payload")
        if isinstance(inner, Mapping):
            return inner
        return event
    return {}


def human_wait_minutes(events: Iterable[Any]) -> float | None:
    """Median human review wait, in minutes, or ``None`` when there is no sample.

    Zero-second waits are dropped: ``record_human_wait`` writes ``0.0`` when it
    cannot find the gate's ``entered_at`` (the lookup failed or the thread is
    older than the telemetry), and treating those as "instant human" would drag
    the median toward zero for reasons that have nothing to do with humans.
    """
    samples: list[float] = []
    for event in events:
        raw = _payload(event).get(_SAMPLE_KEY)
        if raw is None or isinstance(raw, bool):
            continue
        try:
            seconds = float(raw)
        except (TypeError, ValueError):
            continue
        if seconds <= 0:
            continue
        samples.append(seconds / 60.0)
    if not samples:
        return None
    return round(statistics.median(samples), 4)


async def load_gate_metrics(*, limit: int = 200) -> dict[str, dict[str, float]]:
    """Read the measurable gates from existing telemetry.

    Returns the ``metrics`` shape ``evaluate_maturity`` expects.  A read failure
    yields an empty mapping (gates stay unmeasured) instead of raising: this is
    a reporting view, and a telemetry hiccup must not 500 the settings page.
    """
    from backend.db.workflow_events import recent_events

    try:
        events = await recent_events("human_wait", limit=max(1, int(limit)))
    except Exception as exc:  # reporting must degrade, never fail the page
        logger.warning("human_wait metric read failed: %s: %s", type(exc).__name__, exc)
        return {}

    minutes = human_wait_minutes(events)
    if minutes is None:
        return {}
    metrics: dict[str, dict[str, float]] = {}
    for metric, (layer, _kind) in GATE_METRICS.items():
        if metric == "human_minutes":
            metrics.setdefault(layer, {})[metric] = minutes
    return metrics
