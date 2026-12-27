"""Unit tests for Model Gateway v2 routing, budgets, and recovery audit trails (M4-2)."""

from __future__ import annotations

import pytest

from backend.config.models import TaskType
from backend.models.router import (
    BudgetExceededError,
    ModelRouter,
    RecoveryStoppedError,
    RiskLevel,
    RouteDecision,
    StageClass,
)


class _StatusError(Exception):
    def __init__(self, status_code: int, message: str = "err") -> None:
        super().__init__(message)
        self.status_code = status_code


def test_resolve_route_enforces_hard_budget() -> None:
    router = ModelRouter({"writing": "model-primary"})
    route = router.resolve_route(
        TaskType.WRITING,
        stage=StageClass.ADAPTATION,
        risk=RiskLevel.MEDIUM,
        remaining_budget_usd=1.0,
        estimated_cost_usd=0.2,
    )
    assert route.primary_model_id == "model-primary"

    with pytest.raises(BudgetExceededError):
        router.resolve_route(
            TaskType.WRITING,
            stage=StageClass.ADAPTATION,
            risk=RiskLevel.HIGH,
            remaining_budget_usd=0.1,
            estimated_cost_usd=0.5,
        )


async def test_execute_with_recovery_branches() -> None:
    router = ModelRouter()
    route = RouteDecision(
        task_type="writing",
        stage=StageClass.SYNTHESIS,
        risk=RiskLevel.HIGH,
        primary_model_id="m_primary",
        degrade_model_id="m_cheap",
        escalate_model_id="m_strong",
        candidate_chain=("m_primary", "m_cheap", "m_strong"),
    )

    # 1. Transient error -> RETRY_SAME succeeds on attempt 2.
    seen_retry: list[str] = []

    async def retry_invoker(model_id: str) -> str:
        seen_retry.append(model_id)
        if len(seen_retry) == 1:
            raise _StatusError(503, "temporary outage")
        return "ok-retry"

    res1 = await router.execute_with_recovery(route, retry_invoker, max_attempts=3)
    assert res1.value == "ok-retry"
    assert seen_retry == ["m_primary", "m_primary"]
    assert res1.audit_trail[0].action == "retry_same"

    # 2. Bad request / schema error -> DEGRADE_MODEL switches to m_cheap.
    seen_degrade: list[str] = []

    async def degrade_invoker(model_id: str) -> str:
        seen_degrade.append(model_id)
        if model_id == "m_primary":
            raise _StatusError(400, "malformed json")
        return "ok-degrade"

    res2 = await router.execute_with_recovery(route, degrade_invoker, max_attempts=3)
    assert res2.value == "ok-degrade"
    assert seen_degrade == ["m_primary", "m_cheap"]
    assert res2.audit_trail[0].action == "degrade_model"

    # 3. Repeated identical failure (stalled) -> ESCALATE_MODEL switches to m_strong.
    seen_esc: list[str] = []

    async def escalate_invoker(model_id: str) -> str:
        seen_esc.append(model_id)
        if model_id != "m_strong":
            raise RuntimeError("identical logic failure")
        return "ok-escalate"

    res3 = await router.execute_with_recovery(route, escalate_invoker, max_attempts=3)
    assert res3.value == "ok-escalate"
    assert seen_esc == ["m_primary", "m_primary", "m_strong"]
    assert res3.audit_trail[1].action == "escalate_model"

    # 4. 401/403 denial -> STOP_AND_REPORT immediately on attempt 1.
    seen_denied: list[str] = []

    async def denied_invoker(model_id: str) -> str:
        seen_denied.append(model_id)
        raise _StatusError(403, "forbidden")

    with pytest.raises(RecoveryStoppedError) as exc_info:
        await router.execute_with_recovery(route, denied_invoker, max_attempts=3)
    assert seen_denied == ["m_primary"]
    assert exc_info.value.action == "stop_and_report"
    assert len(exc_info.value.audit_trail) == 1
