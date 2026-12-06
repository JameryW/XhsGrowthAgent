"""Read-only state-compaction planning (#41): workflow age -> tier plan."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from backend.db.workflows import WorkflowRow
from backend.services.state_compaction import build_compaction_report, workflow_age_hours

NOW = datetime(2026, 12, 6, tzinfo=UTC)


def _row(
    thread_id: str,
    *,
    age_hours: float,
    status: str = "completed",
    created_at: str | None = None,
) -> WorkflowRow:
    return WorkflowRow(
        thread_id=thread_id,
        account_id="acc-1",
        status=status,
        created_at=created_at
        if created_at is not None
        else (NOW - timedelta(hours=age_hours)).isoformat(),
        updated_at=(NOW - timedelta(hours=1)).isoformat(),
    )


class TestAge:
    def test_uses_created_at(self) -> None:
        assert workflow_age_hours(_row("t1", age_hours=72), now=NOW) == 72.0

    def test_falls_back_to_updated_at(self) -> None:
        row = {"created_at": "", "updated_at": (NOW - timedelta(hours=5)).isoformat()}
        assert workflow_age_hours(row, now=NOW) == 5.0

    def test_missing_timestamps_are_zero(self) -> None:
        assert workflow_age_hours({"created_at": ""}, now=NOW) == 0.0

    def test_future_timestamp_is_clamped(self) -> None:
        row = {"created_at": (NOW + timedelta(hours=1)).isoformat()}
        assert workflow_age_hours(row, now=NOW) == 0.0


class TestPlan:
    def test_tiers_by_age_and_status(self) -> None:
        rows = [
            _row("fresh", age_hours=1),
            _row("active", age_hours=500, status="running"),
            _row("warm", age_hours=100),
            _row("cold", age_hours=100 * 24),
        ]

        report = build_compaction_report(rows, now=NOW)

        assert report["workflow_count"] == 4
        assert report["tier_counts"] == {"hot": 2, "warm": 1, "cold": 1}
        assert report["estimated_row_reduction"] > 0
        assert [plan["thread_id"] for plan in report["plans"]] == [
            "fresh",
            "active",
            "warm",
            "cold",
        ]

    def test_empty_registry(self) -> None:
        report = build_compaction_report([], now=NOW)

        assert report["workflow_count"] == 0
        assert report["tier_counts"] == {"hot": 0, "warm": 0, "cold": 0}
        assert report["estimated_row_reduction"] == 0.0
        assert report["plans"] == []

    def test_mapping_rows_are_supported(self) -> None:
        report = build_compaction_report(
            [
                {
                    "thread_id": "dict-thread",
                    "account_id": "acc-2",
                    "status": "completed",
                    "created_at": (NOW - timedelta(hours=1)).isoformat(),
                }
            ],
            now=NOW,
        )

        assert report["plans"][0]["thread_id"] == "dict-thread"
        assert report["tier_counts"]["hot"] == 1
