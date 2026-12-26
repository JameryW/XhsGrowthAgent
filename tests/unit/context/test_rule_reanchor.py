"""Compiler post-trim rule reanchor (ledger #85 subset)."""

from __future__ import annotations

import pytest

from backend.context.compiler import ContextCompiler
from backend.context.models import (
    ContextItem,
    PromptLayer,
    RetrievalMode,
    RetrievalResult,
    RunContext,
)

_SYSTEM = "你是运营助手。\n- 禁止夸大价格\n- 必须标注来源"


def _context() -> RunContext:
    return RunContext(thread_id="t", account_id="acc", niche="母婴")


def _l4(body: str) -> RetrievalResult:
    return RetrievalResult(
        namespace="memory:test",
        layer=PromptLayer.L4_MEMORY,
        items=(ContextItem(body=body, source="memory:test"),),
        mode=RetrievalMode.HIT,
    )


def test_switch_off_never_adds_the_reanchor(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XHS_RULE_REANCHOR", raising=False)
    prompt = ContextCompiler().compile_prompt(
        _context(),
        _SYSTEM,
        budget=10,
        retrievals=(_l4("甲" * 100),),
    )

    assert "<active_rules_reanchor>" not in prompt.render()


def test_switch_on_reanchors_after_trimming(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XHS_RULE_REANCHOR", "1")
    prompt = ContextCompiler().compile_prompt(
        _context(),
        _SYSTEM,
        budget=10,
        retrievals=(_l4("甲" * 100),),
    )
    rendered = prompt.render()

    assert rendered.rstrip().endswith("</active_rules_reanchor>")
    assert "- 禁止夸大价格" in rendered
    assert "- 必须标注来源" in rendered
    assert "甲" * 100 not in rendered


def test_switch_on_without_trimming_adds_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XHS_RULE_REANCHOR", "1")
    prompt = ContextCompiler().compile_prompt(
        _context(),
        _SYSTEM,
        budget=10_000,
        retrievals=(_l4("甲" * 100),),
    )

    assert "<active_rules_reanchor>" not in prompt.render()
