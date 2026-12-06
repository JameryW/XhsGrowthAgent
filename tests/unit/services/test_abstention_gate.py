"""Cost-aware abstention gate (#70): score -> human-review decision."""

from __future__ import annotations

import pytest

from backend.services import abstention_gate
from backend.services.abstention_gate import (
    AbstentionReport,
    abstention_enabled,
    evaluate_abstention,
)


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(abstention_gate.ABSTENTION_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(abstention_gate.ABSTENTION_ENV, "1")


class TestSwitch:
    def test_defaults_off(self) -> None:
        assert abstention_enabled() is False
        report = evaluate_abstention({"overall_score": 75})
        assert report.checked is False
        assert report.action == "auto_pass"

    def test_checked_when_on(self, switch_on: None) -> None:
        assert evaluate_abstention({"overall_score": 75}).checked is True


class TestDecision:
    def test_low_score_abstains(self, switch_on: None) -> None:
        report = evaluate_abstention({"overall_score": 75.0})

        assert report.action == "abstain"
        assert report.p_error == pytest.approx(0.25)
        assert report.threshold == pytest.approx(1 / 6)
        assert report.expected_cost_auto == pytest.approx(1.25)
        assert report.expected_cost_abstain == pytest.approx(1.0)

    def test_high_score_auto_passes(self, switch_on: None) -> None:
        report = evaluate_abstention({"overall_score": 90.0})

        assert report.action == "auto_pass"
        assert report.p_error == pytest.approx(0.1)

    def test_boundary_score_auto_passes(self, switch_on: None) -> None:
        # 83.3 -> p_error just under 1/6; contract uses >= threshold to abstain.
        report = evaluate_abstention({"overall_score": 83.4})

        assert report.action == "auto_pass"

    def test_just_below_the_boundary_abstains(self, switch_on: None) -> None:
        # 83.33 -> p_error slightly above 1/6.
        report = evaluate_abstention({"overall_score": 83.33})

        assert report.action == "abstain"

    def test_score_is_clamped(self, switch_on: None) -> None:
        assert evaluate_abstention({"overall_score": 150}).p_error == 0.0
        assert evaluate_abstention({"overall_score": -10}).p_error == 1.0

    def test_missing_score_is_visible_but_not_blocking(self, switch_on: None) -> None:
        report = evaluate_abstention({"overall_score": None})

        assert report == AbstentionReport(
            checked=True, action="auto_pass", reason="score_unavailable"
        )

    def test_invalid_score_is_not_blocking(self, switch_on: None) -> None:
        assert evaluate_abstention({"overall_score": "unknown"}).action == "auto_pass"


class TestPayload:
    def test_payload_shape(self, switch_on: None) -> None:
        payload = evaluate_abstention({"overall_score": 75.0}).as_dict()

        assert payload["checked"] is True
        assert payload["action"] == "abstain"
        assert payload["score"] == 75.0
        assert set(payload) == {
            "checked",
            "action",
            "threshold",
            "p_error",
            "expected_cost_auto",
            "expected_cost_abstain",
            "reason",
            "score",
        }
