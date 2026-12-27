"""Unit tests for ordered DAG plan export and PlanVerifier (M2-4)."""

from __future__ import annotations

from backend.graph.plan import export_ordered_plan, export_plan, verify_plan
from backend.state.enums import WorkflowMode


def test_export_plan_stays_sorted_while_ordered_plan_has_stages() -> None:
    plain_names = [s.node for s in export_plan(WorkflowMode.TREND).steps]
    assert plain_names == sorted(plain_names)

    ordered = export_ordered_plan(WorkflowMode.TREND)
    assert ordered[0].node == "trend_scout"
    assert ordered[0].stage_order == 0
    assert all(step.hazard is not None for step in ordered)


def test_verify_plan_passes_and_preserves_human_publish_gate() -> None:
    for mode in WorkflowMode:
        report = verify_plan(mode)
        assert report.ok is True, f"{mode}: {report.issues}"
        assert report.preserves_human_publish_gate is True
        assert "publisher" in report.hazard_summary
        assert report.hazard_summary["publisher"] == "irreversible"
        assert report.hazard_summary["publish_gate"] == "needs_human"
