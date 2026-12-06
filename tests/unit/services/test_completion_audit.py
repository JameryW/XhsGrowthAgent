"""Typed-completion audit (#62): carousel references and advisory effects."""

from __future__ import annotations

import pytest

from backend.services import completion_audit
from backend.services.completion_audit import (
    BLOCKING_REASONS,
    completion_audit_enabled,
    evaluate_completion,
)


def _state(
    *,
    title: str = "川西自驾",
    body: str = "路线和装备都整理好了。",
    images: list[str] | None = None,
    copy_extra: dict | None = None,
    visual_extra: dict | None = None,
) -> dict:
    copy = {"selected_title": title, "body_text": body, "hashtags": []}
    copy.update(copy_extra or {})
    visual = {"image_prompts": images if images is not None else ["封面图", "路线图"]}
    visual.update(visual_extra or {})
    return {"copy_content": copy, "visual_plan": visual}


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(completion_audit.COMPLETION_AUDIT_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(completion_audit.COMPLETION_AUDIT_ENV, "1")


class TestSwitch:
    def test_defaults_off(self) -> None:
        assert completion_audit_enabled() is False
        report = evaluate_completion(_state(body="见图 3"))
        assert report.checked is False
        assert report.blocked is False

    def test_checked_when_on(self, switch_on: None) -> None:
        assert evaluate_completion(_state()).checked is True


class TestBlocking:
    def test_missing_referenced_image_is_blocking(self, switch_on: None) -> None:
        report = evaluate_completion(_state(body="具体路线见图 3。", images=["封面", "路线"]))

        assert report.blocked is True
        assert {issue.reason for issue in report.blocking_issues} == {"referenced_card_missing"}

    def test_existing_referenced_image_is_clean(self, switch_on: None) -> None:
        report = evaluate_completion(_state(body="具体路线见图 2。", images=["封面", "路线"]))

        assert report.blocked is False
        assert report.issues == ()

    def test_left_swipe_without_carousel_is_blocking(self, switch_on: None) -> None:
        report = evaluate_completion(_state(body="左滑看全部路线。", images=["封面"]))

        assert report.blocked is True
        assert "left_swipe_without_carousel" in {issue.reason for issue in report.blocking_issues}

    def test_left_swipe_with_carousel_is_clean(self, switch_on: None) -> None:
        report = evaluate_completion(_state(body="左滑看全部路线。", images=["封面", "路线"]))

        assert report.blocked is False

    def test_blocking_reason_set_is_exactly_the_coupling_defects(self) -> None:
        assert {"referenced_card_missing", "left_swipe_without_carousel"} == BLOCKING_REASONS


class TestAdvisory:
    def test_pinned_comment_without_effect_is_reported_not_blocking(self, switch_on: None) -> None:
        report = evaluate_completion(_state(body="详细档期看我置顶评论。"))

        reasons = {issue.reason for issue in report.issues}
        assert "pinned_comment_not_scheduled" in reasons
        assert report.blocked is False

    def test_pinned_comment_effect_satisfies_the_edge(self, switch_on: None) -> None:
        report = evaluate_completion(
            _state(body="详细档期看我置顶评论。", copy_extra={"pinned_comment": "已置顶"})
        )

        assert "pinned_comment_not_scheduled" not in {issue.reason for issue in report.issues}

    def test_commercial_note_without_disclosure_is_reported(self, switch_on: None) -> None:
        report = evaluate_completion(_state(body="这次和品牌合作，给大家争取了福利。"))

        assert "commercial_note_without_disclosure_effect" in {
            issue.reason for issue in report.issues
        }
        assert report.blocked is False

    def test_disclosure_confirmation_satisfies_the_edge(self, switch_on: None) -> None:
        state = _state(body="这次和品牌合作，给大家争取了福利。")
        state["publish_options"] = {"disclosure_confirmed": True}
        report = evaluate_completion(state)

        assert "commercial_note_without_disclosure_effect" not in {
            issue.reason for issue in report.issues
        }


class TestPayload:
    def test_payload_shape(self, switch_on: None) -> None:
        payload = evaluate_completion(_state(body="见图 3")).as_dict()

        assert payload["checked"] is True
        assert payload["blocked"] is True
        assert payload["issues"]
        assert payload["blocking_issues"]

    def test_empty_copy_is_clean(self, switch_on: None) -> None:
        report = evaluate_completion(
            {"copy_content": {"selected_title": "", "body_text": ""}, "visual_plan": {}}
        )

        assert report.checked is True
        assert report.blocked is False
