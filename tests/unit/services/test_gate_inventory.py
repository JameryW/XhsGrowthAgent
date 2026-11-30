"""Safety-gate inventory: one public status row per opt-in switch."""

from __future__ import annotations

import pytest

from backend.services import gate_inventory
from backend.services.gate_inventory import (
    GATE_SPECS,
    collect_gate_statuses,
    enabled_gate_count,
)


class TestRegistry:
    def test_keys_and_envs_are_unique(self) -> None:
        keys = [spec.key for spec in GATE_SPECS]
        envs = [spec.env for spec in GATE_SPECS]

        assert len(keys) == len(set(keys))
        assert len(envs) == len(set(envs))

    def test_every_row_has_owner_and_effect(self) -> None:
        for spec in GATE_SPECS:
            assert spec.key
            assert spec.env
            assert spec.category
            assert spec.description

    def test_status_exposes_no_values(self) -> None:
        status = collect_gate_statuses()[0]

        assert set(status) == {"key", "env", "category", "description", "enabled"}


class TestStatus:
    def test_defaults_to_off(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for spec in GATE_SPECS:
            monkeypatch.delenv(spec.env, raising=False)

        statuses = collect_gate_statuses()

        assert all(row["enabled"] is False for row in statuses)
        assert enabled_gate_count(statuses) == 0

    @pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
    def test_truthy_values_enable(self, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
        monkeypatch.setenv("XHS_JEV_GATE", value)

        status = next(row for row in collect_gate_statuses() if row["key"] == "jev_gate")

        assert status["enabled"] is True

    @pytest.mark.parametrize("value", ["", "0", "false", "off", "  "])
    def test_other_values_stay_off(self, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
        monkeypatch.setenv("XHS_JEV_GATE", value)

        status = next(row for row in collect_gate_statuses() if row["key"] == "jev_gate")

        assert status["enabled"] is False

    def test_enabled_count(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for spec in GATE_SPECS:
            monkeypatch.delenv(spec.env, raising=False)
        monkeypatch.setenv("XHS_JEV_GATE", "1")
        monkeypatch.setenv("XHS_CLAIM_AUDIT", "true")

        statuses = collect_gate_statuses()

        assert enabled_gate_count() == 2
        assert enabled_gate_count(statuses) == 2

    def test_registry_covers_the_wired_publish_gates(self) -> None:
        envs = {spec.env for spec in gate_inventory.GATE_SPECS}

        assert {
            "XHS_INTERLOCK_PREFLIGHT",
            "XHS_JEV_GATE",
            "XHS_CLAIM_AUDIT",
            "XHS_MATRIX_COLLISION",
            "XHS_STRESS_GOVERNOR",
            "XHS_EVERGREEN_REVIVAL",
            "XHS_REPLY_GUARD",
            "XHS_MEMORY_CHAIN",
        } <= envs
