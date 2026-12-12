"""Deterministic search-intent branch (ledger #103)."""

from __future__ import annotations

import pytest

from backend.services.intent_flow import (
    INTENT_FLOW_ENV,
    IntentBranch,
    classify_intent,
    intent_directive,
    intent_directive_for_branch,
    intent_flow_enabled,
)


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(INTENT_FLOW_ENV, raising=False)

    assert intent_flow_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(INTENT_FLOW_ENV, value)

    assert intent_flow_enabled() is True


@pytest.mark.parametrize(
    ("text", "branch"),
    [
        ("川西自驾怎么选车型，三款车对比", IntentBranch.DECISION_COMPARE),
        ("川西 7 天路线清单和行程步骤", IntentBranch.ROUTE_CHECKLIST),
        ("租车避坑：押金踩雷翻车教训", IntentBranch.PITFALL_AVOID),
        ("川西包车多少钱，预算和押金明细", IntentBranch.COST_TRANSPARENT),
        ("第一次去川西的真实体验记录", IntentBranch.EXPERIENCE_STORY),
    ],
)
def test_branch_classification(text: str, branch: IntentBranch) -> None:
    result = classify_intent(text)

    assert result.branch is branch
    assert result.confidence > 0
    assert result.signals


def test_unknown_text_falls_back_to_general() -> None:
    result = classify_intent("随手发一张照片")

    assert result.branch is IntentBranch.GENERAL
    assert result.confidence == 0.0
    assert result.signals == ()


def test_empty_text_is_general() -> None:
    assert classify_intent("").branch is IntentBranch.GENERAL


def test_directive_is_branch_specific() -> None:
    compare = classify_intent("三款车对比怎么选")

    text = intent_directive(compare)

    assert "对比" in text
    assert "结论" in text


def test_directive_lookup_by_stored_branch() -> None:
    assert "清单" in intent_directive_for_branch("route_checklist")
    assert intent_directive_for_branch("not-a-branch") == ""
    assert intent_directive_for_branch("") == ""
