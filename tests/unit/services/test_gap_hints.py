"""Review-time knowledge-gap hints (#101): projection, evidence and switch."""

from __future__ import annotations

import pytest

from backend.services import gap_hints
from backend.services.gap_hints import evaluate_gap_hints, gap_hints_enabled


def _state(
    *,
    title: str = "川西自驾",
    body: str = "折多山路线和装备都整理好了。",
    required_keywords: list[str] | None = None,
    brief: str = "",
) -> dict:
    brief_content = {}
    if required_keywords is not None:
        brief_content["required_keywords"] = required_keywords
    if brief:
        brief_content["raw_text"] = brief
    return {
        "copy_content": {"selected_title": title, "body_text": body},
        "brief_content": brief_content,
    }


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(gap_hints.GAP_HINTS_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(gap_hints.GAP_HINTS_ENV, "1")


class TestSwitch:
    def test_defaults_off(self) -> None:
        assert gap_hints_enabled() is False
        report = evaluate_gap_hints(_state(required_keywords=["轻量"]))
        assert report.checked is False
        assert report.gaps == ()

    def test_checked_when_on(self, switch_on: None) -> None:
        report = evaluate_gap_hints(_state(required_keywords=["轻量"]))
        assert report.checked is True


class TestGaps:
    def test_missing_required_keyword_is_high_severity(self, switch_on: None) -> None:
        report = evaluate_gap_hints(_state(required_keywords=["轻量", "防水"]))

        reasons = {(gap.span, gap.reason, gap.severity) for gap in report.gaps}
        assert ("轻量", "missing_required_topic", "high") in reasons
        assert ("防水", "missing_required_topic", "high") in reasons

    def test_present_required_keyword_is_not_a_gap(self, switch_on: None) -> None:
        report = evaluate_gap_hints(
            _state(body="这款轻量帐篷很适合徒步。", required_keywords=["轻量"])
        )

        assert all(gap.reason != "missing_required_topic" for gap in report.gaps)

    def test_unsupported_metric_is_medium_severity(self, switch_on: None) -> None:
        report = evaluate_gap_hints(_state(body="这套装备只要 500 元。"))

        assert [(gap.span, gap.severity) for gap in report.gaps] == [("500 元", "medium")]

    def test_metric_supported_by_brief_is_clean(self, switch_on: None) -> None:
        report = evaluate_gap_hints(
            _state(body="这套装备只要 500 元。", brief="品牌报价：500 元。")
        )

        assert report.gaps == ()

    def test_no_brief_only_scans_metrics(self, switch_on: None) -> None:
        report = evaluate_gap_hints(_state(body="徒步 3 小时，风景很好。"))

        assert [gap.span for gap in report.gaps] == ["3 小时"]

    def test_blank_copy_is_a_checked_empty_report(self, switch_on: None) -> None:
        report = evaluate_gap_hints(
            {"copy_content": {"selected_title": "", "body_text": ""}, "brief_content": {}}
        )

        assert report.checked is True
        assert report.gaps == ()


class TestHighlights:
    def test_brief_snippet_is_attached_to_matching_gap(self, switch_on: None) -> None:
        report = evaluate_gap_hints(
            _state(
                body="路线和装备都整理好了。",
                required_keywords=["防水"],
                brief="防水面料适合川西的雨天。",
            )
        )

        assert report.gaps
        assert report.highlights
        gap = next(item for item in report.highlights if item.gap.span == "防水")
        assert gap.cards
        assert "防水" in gap.cards[0].snippet

    def test_payload_shape(self, switch_on: None) -> None:
        report = evaluate_gap_hints(
            _state(body="只要 500 元。", required_keywords=["轻量"], brief="防水面料")
        )

        payload = report.as_dict()
        assert payload["checked"] is True
        assert {item["span"] for item in payload["gaps"]} == {"轻量", "500 元"}
        assert "highlights" in payload
        assert payload["required_topics"] == ["轻量"]
        assert "500 元" not in payload["supported_metrics"]
