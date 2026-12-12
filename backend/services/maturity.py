"""Ledger maturity scorecard — read-only production seam (ledger #102).

``supervision_contracts.evaluate_maturity`` scores the five-layer rollout from
a ``landed`` map.  This module supplies the honest landed map: only scheme IDs
whose production seam exists in this repo are listed, each with the module that
owns it.  A scheme that is still contract-only is deliberately absent — the
scorecard is a roadmap, not a marketing number.

Runtime quality gates (db reduction, cache hit ratio, …) are not measured yet;
the report says so instead of pretending they passed.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from backend.services.supervision_contracts import LAYER_GATES, LAYER_SCHEMES, evaluate_maturity

__all__ = [
    "LANDED_SEAMS",
    "SchemeSeam",
    "build_maturity_report",
    "landed_by_layer",
]


@dataclass(frozen=True)
class SchemeSeam:
    """One scheme ID that has a production seam, and where it lives."""

    layer: str
    scheme: str
    module: str

    def as_dict(self) -> dict[str, str]:
        return {"layer": self.layer, "scheme": self.scheme, "module": self.module}


#: Only IDs present in ``LAYER_SCHEMES`` and backed by a real production module.
#: Keep this list literal: adding a row is a claim that the seam exists.
#:
#: The claim is checkable, so check it: each row below was re-verified against a
#: production import (not a docstring promise).  Rows that only *looked* wired —
#: a contract function that exists but no node/tool/route calls it — stay absent.
LANDED_SEAMS: tuple[SchemeSeam, ...] = (
    SchemeSeam("layer1", "#41", "backend.services.state_compaction"),
    SchemeSeam("layer1", "#53", "backend.services.memory_erasure"),
    # #19 draft CAS revision + DraftAnalyticsSnapshot: routes/free.py appends one
    # per publish (`build_analytics_snapshot`); db/draft_analytics.py persists it.
    SchemeSeam("layer1", "#19", "backend.api.routes.free"),
    # #83 bounded workspace snapshot: services/workspace_snapshot.py projects the
    # thread into the contract form; GET /api/workflow/workspace/{thread_id} serves it.
    SchemeSeam("layer1", "#83", "backend.services.workspace_snapshot"),
    # #10 stable context prefix: copywriter renders through
    # `CompiledPrompt.render_with_cache_breakpoint` when XHS_CONTEXT_CACHE_BREAKPOINT=1.
    SchemeSeam("layer2", "#10", "backend.agents.copywriter"),
    SchemeSeam("layer2", "#49", "backend.services.memory_chain"),
    SchemeSeam("layer2", "#99", "backend.services.memory_chain"),
    SchemeSeam("layer3", "#46", "backend.services.tool_budget"),
    SchemeSeam("layer3", "#81", "backend.services.stress_policy"),
    # #30 frozen prefix + bounded tail anchor: copywriter calls `build_swa_sandwich`.
    SchemeSeam("layer3", "#30", "backend.agents.copywriter"),
    # #82 tool-failure replanning: services/tool_recovery.py calls `plan_tool_recovery`
    # from the Tool Gateway (XHS_TOOL_RECOVERY).
    SchemeSeam("layer3", "#82", "backend.services.tool_recovery"),
    # #32 SAIM scenario weights: evaluator imports `score_scenario` and reports
    # `scenario_scores` (enforcement still behind XHS_SAIM_ENFORCEMENT).
    SchemeSeam("layer4", "#32", "backend.agents.evaluator"),
    SchemeSeam("layer5", "#39", "backend.services.visibility_contracts"),
    SchemeSeam("layer5", "#43", "backend.api.local_guard"),
    SchemeSeam("layer5", "#55", "backend.services.jev_gate"),
    SchemeSeam("layer5", "#56", "backend.services.polish_gate"),
    SchemeSeam("layer5", "#62", "backend.services.completion_audit"),
    SchemeSeam("layer5", "#97", "backend.services.rehearsal"),
    SchemeSeam("layer5", "#98", "backend.services.amortized_questions"),
)


def landed_by_layer() -> dict[str, tuple[str, ...]]:
    """Group the landed scheme IDs by layer, in declaration order."""
    grouped: dict[str, list[str]] = {}
    for seam in LANDED_SEAMS:
        grouped.setdefault(seam.layer, []).append(seam.scheme)
    return {layer: tuple(schemes) for layer, schemes in grouped.items()}


def _missing_modules() -> tuple[str, ...]:
    missing: list[str] = []
    for seam in LANDED_SEAMS:
        if importlib.util.find_spec(seam.module) is None:
            missing.append(seam.module)
    return tuple(sorted(set(missing)))


def build_maturity_report(
    *, metrics: Mapping[str, Mapping[str, float]] | None = None
) -> dict[str, Any]:
    """Score the ledger rollout without pretending unmeasured gates passed.

    ``metrics`` carries whatever the caller could actually measure (see
    ``maturity_metrics.load_gate_metrics``).  Missing gates keep ``measured=False``
    instead of masquerading as ``value=0.0, passed=False``.
    """
    landed: Mapping[str, tuple[str, ...]] = landed_by_layer()
    scorecard = evaluate_maturity(landed, metrics=metrics)
    planned = sum(len(schemes) for schemes in LAYER_SCHEMES.values())
    landed_count = sum(len(schemes) for schemes in landed.values())
    scheme_gaps = [gap for gap in scorecard.gaps if ":metric:" not in gap]
    measured = [
        {"layer": layer.layer, "metric": gate.metric, "value": gate.value, "passed": gate.passed}
        for layer in scorecard.layers
        for gate in layer.gates
        if gate.measured
    ]
    gate_total = sum(len(gates) for gates in LAYER_GATES.values())
    return {
        "landed": [seam.as_dict() for seam in LANDED_SEAMS],
        "landed_count": landed_count,
        "planned_count": planned,
        "scheme_gaps": scheme_gaps,
        "scorecard": scorecard.as_dict(),
        "gates_measured": len(measured) == gate_total,
        "gates_total": gate_total,
        "measured_gates": measured,
        "note": (
            "只统计已有生产接缝的 scheme；未列出的仍为纯契约。"
            "质量门禁目前只测得 human_minutes（来自评审 gate 的 human_wait 事件），"
            "其余 gate 为未测量，不代表通过。"
        ),
        "missing_modules": list(_missing_modules()),
    }
