"""Phase-conditioned memory budget (ledger #63, deterministic Mosaic subset)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from backend.context.compiler import ContextCompiler
from backend.context.models import (
    ContextItem,
    PromptLayer,
    RetrievalMode,
    RetrievalResult,
    RunContext,
)
from backend.services.mosaic_budget import (
    DEFAULT_PHASE_BUDGET,
    MOSAIC_BUDGET_ENV,
    mosaic_budget_enabled,
    phase_memory_budget,
)


def _context(phase: str = "reviewing") -> RunContext:
    return RunContext(thread_id="t", account_id="acc", niche="母婴", phase=phase)


def _l4(*bodies: str) -> RetrievalResult:
    return RetrievalResult(
        namespace="memory:performance",
        layer=PromptLayer.L4_MEMORY,
        items=tuple(ContextItem(body=body, source="memory:performance") for body in bodies),
        mode=RetrievalMode.HIT,
    )


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(MOSAIC_BUDGET_ENV, raising=False)

    assert mosaic_budget_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(MOSAIC_BUDGET_ENV, value)

    assert mosaic_budget_enabled() is True


def test_phase_budgets_and_default() -> None:
    assert phase_memory_budget("planning") == 900
    assert phase_memory_budget("reviewing") == 400
    assert phase_memory_budget(" Reviewing ") == 400
    assert phase_memory_budget("unknown-phase") == DEFAULT_PHASE_BUDGET


def test_switch_off_keeps_every_recalled_item(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(MOSAIC_BUDGET_ENV, raising=False)
    prompt = ContextCompiler().compile_prompt(
        _context(),
        "系统提示",
        retrievals=(_l4("甲" * 300, "乙" * 300),),
    )

    layer = prompt.layers[PromptLayer.L4_MEMORY]
    assert "甲" * 300 in layer
    assert "乙" * 300 in layer


def test_switch_on_caps_recalled_items_for_the_phase(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(MOSAIC_BUDGET_ENV, "1")
    prompt = ContextCompiler().compile_prompt(
        _context("reviewing"),
        "系统提示",
        retrievals=(_l4("甲" * 300, "乙" * 300),),
    )

    layer = prompt.layers[PromptLayer.L4_MEMORY]
    assert "甲" * 300 in layer
    assert "乙" * 300 not in layer
    assert prompt.layers[PromptLayer.L0_SYSTEM] == "系统提示"


def test_explicit_budget_still_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(MOSAIC_BUDGET_ENV, "1")
    prompt = ContextCompiler().compile_prompt(
        _context("reviewing"),
        "系统提示",
        budget=2000,
        retrievals=(_l4("甲" * 300, "乙" * 300),),
    )

    layer = prompt.layers[PromptLayer.L4_MEMORY]
    assert "甲" * 300 in layer
    assert "乙" * 300 in layer


def test_policy_budget_still_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(MOSAIC_BUDGET_ENV, "1")
    monkeypatch.setattr(
        "backend.context.compiler.get_policy",
        lambda: SimpleNamespace(context_budget=lambda phase: 5),
    )
    prompt = ContextCompiler().compile_prompt(
        _context("reviewing"),
        "系统提示",
        retrievals=(_l4("甲" * 300),),
    )

    assert PromptLayer.L4_MEMORY not in prompt.layers
