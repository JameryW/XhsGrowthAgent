"""Tests for the controlled Personal Growth Adaptive Harness variant (M16)."""

from __future__ import annotations

import pytest

from backend.harness.adaptive import (
    GROWTH_PHASE_BUDGETS,
    MAX_PHASE_BUDGET,
    MIN_PHASE_BUDGET,
    POLICY_SPEC,
    GrowthBudgetPolicy,
    make_growth_budget_policy,
    resolve_controlled_adaptive_policy,
    variant_manifest,
)
from backend.harness.policy import (
    DefaultHarnessPolicy,
    HarnessPolicy,
    default_policy,
    describe,
)
from backend.harness.runtime import get_policy, is_default_policy, load_policy, reset_policy
from backend.services.personal_growth_eval import run_personal_growth_eval


@pytest.fixture(autouse=True)
def _reset_harness_policy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XHS_HARNESS_POLICY", raising=False)
    reset_policy()
    yield
    reset_policy()


def test_variant_is_bounded_and_only_changes_phase_context_budgets() -> None:
    policy = make_growth_budget_policy()
    assert isinstance(policy, HarnessPolicy)
    assert isinstance(policy, DefaultHarnessPolicy)
    assert not is_default_policy(policy)
    assert set(GROWTH_PHASE_BUDGETS) == {
        "briefing",
        "scouting",
        "planning",
        "creating",
        "reviewing",
        "publishing",
        "analyzing",
        "engaging",
    }
    for budget in GROWTH_PHASE_BUDGETS.values():
        assert MIN_PHASE_BUDGET <= budget <= MAX_PHASE_BUDGET

    base = describe(default_policy(), capabilities=())
    variant = describe(policy, capabilities=())
    changed = {key for key in base if base[key] != variant[key]}
    assert changed == {"context_budgets"}
    for phase, budget in GROWTH_PHASE_BUDGETS.items():
        assert base["context_budgets"][phase] is None
        assert variant["context_budgets"][phase] == budget
    # Phases outside the manifest retain the default (None) budget.
    assert variant["context_budgets"][""] is None
    assert variant["context_budgets"]["idle"] is None
    assert variant["context_budgets"]["completed"] is None

    manifest = variant_manifest()
    assert manifest["policy_spec"] == POLICY_SPEC
    assert manifest["scope"] == ["context_budgets"]
    assert manifest["default_policy_unchanged"] is True
    assert manifest["min_budget"] == MIN_PHASE_BUDGET
    assert manifest["max_budget"] == MAX_PHASE_BUDGET


def test_variant_loads_through_harness_policy_loader_without_changing_default() -> None:
    loaded = load_policy(POLICY_SPEC)
    assert type(loaded) is GrowthBudgetPolicy
    # Merely loading a policy for validation must not install it globally.
    assert type(get_policy()) is DefaultHarnessPolicy


async def test_gate_controls_variant_availability_without_global_mutation() -> None:
    report = await run_personal_growth_eval()
    assert report["adaptive_harness_eligible"] is True

    blocked = await resolve_controlled_adaptive_policy(report, opted_in=False)
    assert blocked["allowed"] is False
    assert blocked["policy"] is None
    assert blocked["gate"]["status"] == "awaiting_opt_in"
    assert blocked["default_policy_unchanged"] is True

    allowed = await resolve_controlled_adaptive_policy(report, opted_in=True)
    assert allowed["allowed"] is True
    assert isinstance(allowed["policy"], GrowthBudgetPolicy)
    assert allowed["gate"]["status"] == "enabled_for_ab"
    assert allowed["policy_spec"] == POLICY_SPEC
    # Gate resolution never mutates the process-wide policy.
    assert type(get_policy()) is DefaultHarnessPolicy

    failed = dict(report)
    failed["adaptive_harness_eligible"] = False
    failed["all_passed"] = False
    denied = await resolve_controlled_adaptive_policy(failed, opted_in=True)
    assert denied["allowed"] is False
    assert denied["policy"] is None
    assert denied["gate"]["status"] == "blocked_gate_failed"
