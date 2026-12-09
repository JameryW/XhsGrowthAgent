"""Rehearsal evidence (#97): pair human review events with evaluator decisions."""

from __future__ import annotations

from backend.services.rehearsal import build_rehearsal_report, decision_is_approval


def _event(thread_id: str, decision: str) -> dict:
    return {"thread_id": thread_id, "decision": decision}


class TestDecisionMapping:
    def test_approved_variants(self) -> None:
        assert decision_is_approval("approved") is True
        assert decision_is_approval("human_approved") is True

    def test_revision_variants(self) -> None:
        assert decision_is_approval("needs_revision") is False
        assert decision_is_approval("rejected") is False

    def test_unknown_is_none(self) -> None:
        assert decision_is_approval("") is None
        assert decision_is_approval("maybe") is None


class TestPairing:
    def test_pairs_by_thread_and_reports_agreement(self) -> None:
        events = [_event("t1", "approved"), _event("t2", "needs_revision")]
        evaluator = {"t1": "approved", "t2": "needs_revision", "t3": "approved"}

        report = build_rehearsal_report(events, evaluator)

        assert report.paired == 2
        assert report.review_events == 2
        assert report.evaluator_samples == 3
        assert report.result.agreement_rate == 1.0
        assert report.result.reasons == ("insufficient_samples",)

    def test_missing_evaluator_decision_is_skipped(self) -> None:
        events = [_event("t1", "approved"), _event("t2", "approved")]
        report = build_rehearsal_report(events, {"t1": "approved"})
        assert report.paired == 1

    def test_unknown_decision_is_skipped(self) -> None:
        events = [_event("t1", "maybe")]
        report = build_rehearsal_report(events, {"t1": "approved"})
        assert report.paired == 0
        assert report.result.reasons == ("insufficient_samples",)

    def test_promotes_with_enough_agreement(self) -> None:
        events = [_event(f"t{i}", "approved") for i in range(20)]
        evaluator = {f"t{i}": "approved" for i in range(20)}

        report = build_rehearsal_report(events, evaluator)

        assert report.paired == 20
        assert report.result.samples == 20
        assert report.result.promote is True
        assert report.result.reasons == ("promote_auto_approve",)

    def test_disagreement_blocks_promotion(self) -> None:
        events = [_event(f"t{i}", "approved") for i in range(20)]
        evaluator = {f"t{i}": "approved" for i in range(18)}
        evaluator["t18"] = "needs_revision"
        evaluator["t19"] = "needs_revision"

        report = build_rehearsal_report(events, evaluator)

        assert report.result.promote is False
        assert "agreement_below_threshold" in report.result.reasons

    def test_payload_shape(self) -> None:
        report = build_rehearsal_report([_event("t1", "approved")], {"t1": "approved"})
        payload = report.as_dict()

        assert set(payload) == {"paired", "review_events", "evaluator_samples", "rehearsal"}
        assert payload["rehearsal"]["samples"] == 1
