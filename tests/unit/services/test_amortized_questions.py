"""Unit tests for the amortized clarification filter (ledger #98)."""

from __future__ import annotations

import pytest

from backend.services.amortized_questions import (
    AMORTIZED_QUESTIONS_ENV,
    amortized_questions_enabled,
    prioritize_questions,
)


def _q(field: str, **extra: object) -> dict[str, object]:
    return {"field": field, "question": f"请补充 {field}", **extra}


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(AMORTIZED_QUESTIONS_ENV, raising=False)

    assert amortized_questions_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(AMORTIZED_QUESTIONS_ENV, value)

    assert amortized_questions_enabled() is True


def test_switch_off_keeps_every_question(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(AMORTIZED_QUESTIONS_ENV, raising=False)
    questions = [_q("target_audience"), _q("shoot_date"), _q("style_requirements")]

    selected, deferred = prioritize_questions(questions)

    assert selected == questions
    assert deferred == []


def test_at_or_below_cap_keeps_everything(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AMORTIZED_QUESTIONS_ENV, "1")

    selected, deferred = prioritize_questions([_q("target_audience"), _q("shoot_date")])

    assert len(selected) == 2
    assert deferred == []


def test_reusable_fields_beat_one_off_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AMORTIZED_QUESTIONS_ENV, "1")
    questions = [
        _q("target_audience"),
        _q("shoot_date"),
        _q("style_requirements"),
    ]

    selected, deferred = prioritize_questions(questions)

    assert [item["field"] for item in selected] == ["target_audience", "style_requirements"]
    assert [item["field"] for item in deferred] == ["shoot_date"]
    assert all("amortized_voi" in item for item in selected)


def test_all_one_off_still_keeps_one_question(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AMORTIZED_QUESTIONS_ENV, "1")
    questions = [_q("shoot_date"), _q("product_name"), _q("deadline")]

    selected, deferred = prioritize_questions(questions)

    assert len(selected) == 1
    assert len(deferred) == 2


def test_chinese_field_alias_is_treated_as_reusable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AMORTIZED_QUESTIONS_ENV, "1")
    questions = [_q("目标受众"), _q("shoot_date"), _q("预算")]

    selected, _ = prioritize_questions(questions)

    assert [item["field"] for item in selected] == ["目标受众", "预算"]


def test_empty_question_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AMORTIZED_QUESTIONS_ENV, "1")

    assert prioritize_questions([]) == ([], [])
