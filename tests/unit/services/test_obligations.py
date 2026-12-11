"""Unit tests for the post-publish obligation ledger (ledger #116)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from backend.services.obligations import (
    OBLIGATION_LEDGER_ENV,
    build_publish_ledger,
    evaluate_ledger,
    obligation_ledger_enabled,
    obligation_preview,
    settle_obligation,
)


def _enable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(OBLIGATION_LEDGER_ENV, "1")


def test_switch_off_returns_no_ledger(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(OBLIGATION_LEDGER_ENV, raising=False)

    assert obligation_ledger_enabled() is False
    assert obligation_preview(commercial=True) == []
    assert build_publish_ledger(thread_id="t", account_id="a", commercial=True) == {
        "checked": False,
        "items": [],
    }


def test_non_commercial_ledger_has_two_obligations(monkeypatch: pytest.MonkeyPatch) -> None:
    _enable(monkeypatch)

    ledger = build_publish_ledger(
        thread_id="thread-1",
        account_id="acct-1",
        commercial=False,
        created_at="2026-12-12T00:00:00Z",
    )

    assert ledger["checked"] is True
    assert ledger["thread_id"] == "thread-1"
    assert ledger["pending"] == 2
    assert ledger["overdue"] == 0
    assert [item["kind"] for item in ledger["items"]] == [
        "post_pinned_seed_comment",
        "schedule_10_analytics_snapshots",
    ]
    assert ledger["items"][0]["due_at"] == "2026-12-12T01:00:00Z"
    assert ledger["items"][1]["due_at"] == "2026-12-26T00:00:00Z"
    assert all(item["status"] == "pending" for item in ledger["items"])


def test_commercial_ledger_adds_disclosure_receipt(monkeypatch: pytest.MonkeyPatch) -> None:
    _enable(monkeypatch)

    ledger = build_publish_ledger(
        thread_id="t", account_id="a", commercial=True, created_at="2026-12-12T00:00:00Z"
    )

    assert [item["kind"] for item in ledger["items"]] == [
        "post_pinned_seed_comment",
        "schedule_10_analytics_snapshots",
        "file_pugongying_disclosure_receipt",
    ]
    assert ledger["items"][-1]["due_at"] == "2026-12-13T00:00:00Z"


def test_preview_lists_deadlines_without_writing(monkeypatch: pytest.MonkeyPatch) -> None:
    _enable(monkeypatch)

    preview = obligation_preview(commercial=False)

    assert [item["kind"] for item in preview] == [
        "post_pinned_seed_comment",
        "schedule_10_analytics_snapshots",
    ]
    assert preview[0]["due_in_seconds"] == 3600
    assert "status" not in preview[0]


def test_evaluate_marks_passed_deadlines_overdue(monkeypatch: pytest.MonkeyPatch) -> None:
    _enable(monkeypatch)
    ledger = build_publish_ledger(
        thread_id="t", account_id="a", commercial=False, created_at="2026-12-12T00:00:00Z"
    )

    evaluated = evaluate_ledger(ledger, now=datetime(2026, 12, 12, 1, 30, tzinfo=UTC))

    by_kind = {item["kind"]: item for item in evaluated["items"]}
    assert by_kind["post_pinned_seed_comment"]["status"] == "overdue"
    assert by_kind["schedule_10_analytics_snapshots"]["status"] == "pending"
    assert evaluated["overdue"] == 1
    assert evaluated["pending"] == 1


def test_settle_records_receipt_and_updates_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    _enable(monkeypatch)
    ledger = build_publish_ledger(
        thread_id="t", account_id="a", commercial=False, created_at="2026-12-12T00:00:00Z"
    )

    settled = settle_obligation(
        ledger,
        "post_pinned_seed_comment",
        receipt={"comment_id": "c-1"},
        settled_at=datetime(2026, 12, 12, 0, 30, tzinfo=UTC),
    )

    item = settled["items"][0]
    assert item["status"] == "fulfilled"
    assert item["settled_at"] == "2026-12-12T00:30:00Z"
    assert item["receipt"] == {"comment_id": "c-1"}
    assert settled["pending"] == 1


def test_settle_can_waive_and_rejects_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    _enable(monkeypatch)
    ledger = build_publish_ledger(thread_id="t", account_id="a", commercial=False)

    waived = settle_obligation(ledger, "schedule_10_analytics_snapshots", status="waived")
    assert waived["items"][1]["status"] == "waived"

    with pytest.raises(ValueError):
        settle_obligation(ledger, "no-such-obligation")
    with pytest.raises(ValueError):
        settle_obligation(ledger, "post_pinned_seed_comment", status="done")
