"""Tests for the controlled Adaptive Harness activation gate (M5-3)."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import growth as growth_routes
from backend.services import adaptive_harness_gate as gate_mod
from backend.services.personal_growth_eval import run_personal_growth_eval


def _report(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "version": 1,
        "gates": {
            "voice_fidelity": {"passed": True},
            "grounding_rate": {"passed": True},
            "native_fit": {"passed": True},
            "compliance_zero_leak": {"passed": True},
        },
        "all_passed": True,
        "adaptive_harness_eligible": True,
    }
    base.update(overrides)
    return base


async def test_real_offline_eval_passes_but_gate_waits_for_explicit_opt_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("XHS_ADAPTIVE_HARNESS", raising=False)
    report = await run_personal_growth_eval()
    assert report["adaptive_harness_eligible"] is True

    decision = await gate_mod.evaluate_adaptive_harness_gate(report)
    assert decision["eligible"] is True
    assert decision["allowed"] is False
    assert decision["status"] == "awaiting_opt_in"
    assert decision["default_policy_unchanged"] is True
    assert decision["failed_gates"] == []


async def test_gate_opens_only_with_opt_in_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XHS_ADAPTIVE_HARNESS", "1")
    decision = await gate_mod.evaluate_adaptive_harness_gate(_report())
    assert decision["allowed"] is True
    assert decision["status"] == "enabled_for_ab"
    assert decision["opted_in"] is True

    monkeypatch.setenv("XHS_ADAPTIVE_HARNESS", "off")
    closed = await gate_mod.evaluate_adaptive_harness_gate(_report())
    assert closed["status"] == "awaiting_opt_in"


async def test_failed_gate_blocks_even_when_opted_in() -> None:
    failed = _report(
        adaptive_harness_eligible=False,
        all_passed=False,
        gates={
            "voice_fidelity": {"passed": False},
            "grounding_rate": {"passed": True},
            "native_fit": {"passed": True},
            "compliance_zero_leak": {"passed": True},
        },
    )
    decision = await gate_mod.evaluate_adaptive_harness_gate(failed, opted_in=True)
    assert decision["allowed"] is False
    assert decision["status"] == "blocked_gate_failed"
    assert decision["failed_gates"] == ["voice_fidelity"]


def test_adaptive_harness_route_returns_decision(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XHS_ADAPTIVE_HARNESS", raising=False)
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(growth_routes.router, prefix="/api/growth")
    app.dependency_overrides[get_current_user] = lambda: {"id": "alice", "username": "alice"}
    client = TestClient(app)

    resp = client.get("/api/growth/adaptive-harness")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["status"] == "awaiting_opt_in"
    assert data["allowed"] is False
    assert data["default_policy_unchanged"] is True
    assert data["gates_passed"] == {
        "voice_fidelity": True,
        "grounding_rate": True,
        "native_fit": True,
        "compliance_zero_leak": True,
    }


def test_adaptive_harness_variant_route_reports_gate_without_applying(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.harness.adaptive import POLICY_SPEC

    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(growth_routes.router, prefix="/api/growth")
    app.dependency_overrides[get_current_user] = lambda: {"id": "alice", "username": "alice"}
    client = TestClient(app)

    monkeypatch.delenv("XHS_ADAPTIVE_HARNESS", raising=False)
    closed = client.get("/api/growth/adaptive-harness/variant")
    assert closed.status_code == 200
    closed_data = closed.json()["data"]
    assert closed_data["policy_spec"] == POLICY_SPEC
    assert closed_data["allowed"] is False
    assert closed_data["policy_available"] is False
    assert closed_data["gate"]["status"] == "awaiting_opt_in"
    assert closed_data["default_policy_unchanged"] is True
    assert "planning" in closed_data["budgets"]

    monkeypatch.setenv("XHS_ADAPTIVE_HARNESS", "1")
    opened = client.get("/api/growth/adaptive-harness/variant")
    assert opened.status_code == 200
    opened_data = opened.json()["data"]
    assert opened_data["allowed"] is True
    assert opened_data["policy_available"] is True
    assert opened_data["gate"]["status"] == "enabled_for_ab"
