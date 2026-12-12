"""Measured gates for the maturity scorecard: human-wait minutes (#102)."""

from __future__ import annotations

import pytest

from backend.db.workflow_events import _reset_memory_store, append_events
from backend.services.maturity_metrics import GATE_METRICS, human_wait_minutes, load_gate_metrics


@pytest.fixture(autouse=True)
def _memory_events(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("backend.db.workflow_events.is_pool_ready", lambda: False)
    _reset_memory_store()
    yield
    _reset_memory_store()


class TestHumanWaitMinutes:
    def test_median_of_seconds_becomes_minutes(self) -> None:
        events = [
            {"wait_seconds": 60.0},
            {"wait_seconds": 300.0},
            {"wait_seconds": 120.0},
        ]

        assert human_wait_minutes(events) == 2.0

    def test_accepts_stored_event_shape(self) -> None:
        events = [{"payload": {"wait_seconds": 600.0}, "ts": "2026-12-12T00:00:00Z"}]

        assert human_wait_minutes(events) == 10.0

    def test_zero_and_negative_waits_are_dropped(self) -> None:
        """``record_human_wait`` writes 0.0 when it cannot find ``entered_at``."""
        events = [{"wait_seconds": 0.0}, {"wait_seconds": -5.0}, {"wait_seconds": 120.0}]

        assert human_wait_minutes(events) == 2.0

    @pytest.mark.parametrize("bad", ["", "abc", None, True])
    def test_non_numeric_payloads_are_ignored(self, bad: object) -> None:
        events = [{"wait_seconds": bad}, {"wait_seconds": 60.0}]

        assert human_wait_minutes(events) == 1.0

    def test_no_samples_returns_none(self) -> None:
        assert human_wait_minutes([]) is None
        assert human_wait_minutes([{"wait_seconds": 0.0}]) is None
        assert human_wait_minutes(["not-an-event"]) is None


class TestLoadGateMetrics:
    async def test_reads_human_wait_events(self) -> None:
        await append_events(
            "thread-mm-1",
            [
                {"kind": "human_wait", "wait_seconds": 120.0, "gate": "review_gate"},
                {"kind": "human_wait", "wait_seconds": 360.0, "gate": "review_gate"},
                {"kind": "node", "wait_seconds": 9999.0},
            ],
        )

        metrics = await load_gate_metrics()

        assert metrics == {"layer5": {"human_minutes": 4.0}}

    async def test_no_events_means_no_metric(self) -> None:
        assert await load_gate_metrics() == {}

    async def test_read_failure_degrades_to_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        async def _boom(*_args, **_kwargs):
            raise RuntimeError("db down")

        monkeypatch.setattr("backend.db.workflow_events.recent_events", _boom)

        assert await load_gate_metrics() == {}

    def test_metric_is_registered_for_layer5(self) -> None:
        assert GATE_METRICS["human_minutes"] == ("layer5", "human_wait")
