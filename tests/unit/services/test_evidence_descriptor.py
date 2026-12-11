"""Unit tests for the opt-in tool evidence descriptor (ledger #111)."""

from __future__ import annotations

from datetime import UTC, datetime

from backend.services.evidence_descriptor import (
    describe_evidence,
    evidence_descriptor_enabled,
    format_evidence_block,
)


def _report(**kwargs):
    base = {
        "status": "ok",
        "delivered_count": 0,
        "total_exact_or_lower_bound": 0,
        "is_complete": False,
        "reason": "",
    }
    base.update(kwargs)
    return base


def test_switch_off_returns_none(monkeypatch) -> None:
    monkeypatch.delenv("XHS_EVIDENCE_DESCRIPTOR", raising=False)

    assert evidence_descriptor_enabled() is False
    assert describe_evidence("xhs.trending", [{"topic": "露营"}]) is None


def test_list_without_total_is_explicitly_incomplete(monkeypatch) -> None:
    monkeypatch.setenv("XHS_EVIDENCE_DESCRIPTOR", "1")

    descriptor = describe_evidence("xhs.trending", [{"topic": "露营"}, {"topic": "自驾"}])

    assert descriptor is not None
    assert descriptor.status == "ok"
    assert descriptor.delivered_count == 2
    assert descriptor.total_exact_or_lower_bound == 2
    assert descriptor.is_complete is False
    assert descriptor.snapshot_ts_utc.endswith("Z")


def test_total_decides_completeness(monkeypatch) -> None:
    monkeypatch.setenv("XHS_EVIDENCE_DESCRIPTOR", "1")

    partial = describe_evidence("xhs.trending", [1, 2, 3], total=10)
    complete = describe_evidence("xhs.trending", [1, 2, 3], total=3)

    assert partial is not None and partial.is_complete is False
    assert partial.total_exact_or_lower_bound == 10
    assert complete is not None and complete.is_complete is True


def test_failure_and_skip_are_never_complete(monkeypatch) -> None:
    monkeypatch.setenv("XHS_EVIDENCE_DESCRIPTOR", "1")

    failed = describe_evidence("xhs.trending", [], status="failed", reason="timeout")
    skipped = describe_evidence(
        "xhs.keyword_monitor", [], status="skipped", reason="missing_scope:xhs:read"
    )

    assert failed is not None
    assert failed.status == "failed"
    assert failed.delivered_count == 0
    assert failed.is_complete is False
    assert failed.reason == "timeout"
    assert skipped is not None and skipped.status == "skipped"
    assert skipped.reason == "missing_scope:xhs:read"


def test_mapping_is_one_complete_record(monkeypatch) -> None:
    monkeypatch.setenv("XHS_EVIDENCE_DESCRIPTOR", "1")

    descriptor = describe_evidence("xhs.analytics_reader", {"views": 100})

    assert descriptor is not None
    assert descriptor.delivered_count == 1
    assert descriptor.total_exact_or_lower_bound == 1
    assert descriptor.is_complete is True


def test_snapshot_timestamp_is_pinned_when_supplied(monkeypatch) -> None:
    monkeypatch.setenv("XHS_EVIDENCE_DESCRIPTOR", "1")
    moment = datetime(2026, 12, 11, 8, 30, tzinfo=UTC)

    descriptor = describe_evidence("xhs.trending", [1], snapshot_ts=moment)

    assert descriptor is not None
    assert descriptor.snapshot_ts_utc == "2026-12-11T08:30:00Z"


def test_prompt_block_names_incomplete_pages() -> None:
    block = format_evidence_block(
        {
            "xhs.trending": _report(status="failed", delivered_count=0, reason="timeout"),
            "xhs.competitor_analyzer": _report(
                status="ok", delivered_count=1, total_exact_or_lower_bound=1
            ),
            "ignored": "not-a-mapping",
        }
    )

    assert "工具证据完备性" in block
    assert "xhs.trending: delivered=0" in block
    assert "is_complete=false" in block
    assert "timeout" in block
    assert "xhs.competitor_analyzer: delivered=1" in block
    assert "ignored" not in block


def test_prompt_block_is_empty_without_descriptors() -> None:
    assert format_evidence_block({}) == ""
    assert format_evidence_block({"only": "junk"}) == ""
