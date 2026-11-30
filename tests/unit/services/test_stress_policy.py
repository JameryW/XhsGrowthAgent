"""Stress-window retry governor (#81): deterministic pressure window."""

from __future__ import annotations

from backend.services import stress_policy
from backend.services.stress_policy import (
    cap_retry_budget,
    looks_rate_limited,
    record_tool_outcome,
    reset_stress_window,
    stress_decision,
    stress_governor_enabled,
)


def _seed(failures: int, successes: int = 0) -> None:
    for _ in range(failures):
        record_tool_outcome(ok=False, error="HTTP 429 too many requests")
    for _ in range(successes):
        record_tool_outcome(ok=True)


class TestSwitch:
    def test_defaults_off(self, monkeypatch) -> None:
        monkeypatch.delenv(stress_policy.STRESS_ENV, raising=False)
        reset_stress_window()

        assert stress_governor_enabled() is False
        assert stress_decision() is None
        assert cap_retry_budget(3) == 3

    def test_recording_is_a_noop_when_off(self, monkeypatch) -> None:
        monkeypatch.delenv(stress_policy.STRESS_ENV, raising=False)
        reset_stress_window()
        _seed(10)

        assert stress_decision() is None


class TestWindow:
    def test_empty_window_is_not_degraded(self, monkeypatch) -> None:
        monkeypatch.setenv(stress_policy.STRESS_ENV, "1")
        reset_stress_window()

        decision = stress_decision()

        assert decision is not None
        assert decision.degraded is False
        assert decision.mode == "reflexion"
        assert cap_retry_budget(3) == 3

    def test_pressure_above_threshold_degrades_and_caps_retries(self, monkeypatch) -> None:
        monkeypatch.setenv(stress_policy.STRESS_ENV, "1")
        reset_stress_window()
        _seed(failures=2, successes=8)  # 20% > 15%

        decision = stress_decision()

        assert decision is not None
        assert decision.degraded is True
        assert decision.mode == "linear_react"
        assert decision.disable_reflexion is True
        assert cap_retry_budget(3) == 1

    def test_successes_do_not_count_as_pressure(self, monkeypatch) -> None:
        monkeypatch.setenv(stress_policy.STRESS_ENV, "1")
        reset_stress_window()
        _seed(failures=0, successes=10)

        decision = stress_decision()

        assert decision is not None
        assert decision.degraded is False
        assert cap_retry_budget(3) == 3

    def test_old_events_fall_out_of_the_window(self, monkeypatch) -> None:
        monkeypatch.setenv(stress_policy.STRESS_ENV, "1")
        reset_stress_window()
        now = 10_000.0
        for _ in range(5):
            record_tool_outcome(ok=False, error="429", now=now - 600)
        record_tool_outcome(ok=True, now=now)

        decision = stress_decision(now=now)

        assert decision is not None
        assert decision.degraded is False

    def test_explicit_events_override_the_process_window(self, monkeypatch) -> None:
        monkeypatch.setenv(stress_policy.STRESS_ENV, "1")
        reset_stress_window()

        decision = stress_decision(now=100.0, events=[])

        assert decision is not None
        assert decision.degraded is False


class TestClassification:
    def test_rate_limit_markers(self) -> None:
        for message in (
            "HTTP 429",
            "Too Many Requests",
            "rate limit exceeded",
            "请求过快，请稍后重试",
            "触发限流",
        ):
            assert looks_rate_limited(message) is True

    def test_ordinary_failure_is_not_rate_limited(self) -> None:
        assert looks_rate_limited("") is False
        assert looks_rate_limited("TimeoutError: page crashed") is False
