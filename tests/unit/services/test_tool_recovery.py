"""Tool-failure recovery plans (#81 companion): capability mapping + plans."""

from __future__ import annotations

import pytest

from backend.services import tool_recovery
from backend.services.tool_recovery import (
    capability_route_key,
    plan_capability_recovery,
    tool_recovery_enabled,
)


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(tool_recovery.TOOL_RECOVERY_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(tool_recovery.TOOL_RECOVERY_ENV, "1")


class TestSwitch:
    def test_defaults_off(self) -> None:
        assert tool_recovery_enabled() is False
        assert plan_capability_recovery("xhs.publish", "exception") is None

    def test_checked_when_on(self, switch_on: None) -> None:
        assert plan_capability_recovery("xhs.publish", "exception") is not None


class TestMapping:
    def test_publish_maps_to_publisher_route(self) -> None:
        assert capability_route_key("xhs.publish") == "xhs_publisher"

    def test_ripple_report_maps_to_predict_route(self) -> None:
        assert capability_route_key("ripple.get_report") == "ripple_predict"

    def test_unknown_capability_is_itself(self) -> None:
        assert capability_route_key("custom.tool") == "custom.tool"


class TestPlans:
    def test_known_failure_replans_to_fallbacks(self, switch_on: None) -> None:
        plan = plan_capability_recovery("xhs.publish", "exception")

        assert plan is not None
        assert plan["action"] == "replan"
        assert plan["fallbacks"] == ["offline_markdown_bundle", "human_review_copy"]

    def test_unknown_failure_goes_to_manual_review(self, switch_on: None) -> None:
        plan = plan_capability_recovery("custom.tool", "timeout")

        assert plan is not None
        assert plan["action"] == "manual_review"
        assert plan["fallbacks"] == []

    def test_retryable_failure_says_retry(self, switch_on: None) -> None:
        plan = plan_capability_recovery("xhs.publish", "timeout", retryable=True)

        assert plan is not None
        assert plan["action"] == "retry"
        assert plan["fallbacks"] == []
