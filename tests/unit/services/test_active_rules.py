"""Active-rule extraction / reanchor block (ledger #85 subset)."""

from __future__ import annotations

import pytest

from backend.services.active_rules import (
    RULE_REANCHOR_ENV,
    extract_active_rules,
    format_rule_reanchor,
    rule_reanchor_enabled,
)


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(RULE_REANCHOR_ENV, raising=False)

    assert rule_reanchor_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(RULE_REANCHOR_ENV, value)

    assert rule_reanchor_enabled() is True


def test_extracts_only_explicit_rules() -> None:
    text = "你是运营助手。\n- 禁止夸大价格\n2. 必须标注来源\n普通说明\n- 不要暴露用户隐私\n"

    rules = extract_active_rules(text)

    assert rules == ("禁止夸大价格", "必须标注来源", "不要暴露用户隐私")


def test_respects_rule_limit_and_char_budget() -> None:
    text = "\n".join(f"- 禁止规则{i}" for i in range(10))

    assert len(extract_active_rules(text, limit=3)) == 3
    rules = extract_active_rules(text, max_chars=20)
    assert len(rules) <= 3
    assert sum(len(rule) for rule in rules) <= 20


def test_format_wraps_rules_in_tags() -> None:
    block = format_rule_reanchor(("禁止夸大价格", "必须标注来源"))

    assert block.startswith("<active_rules_reanchor>")
    assert block.endswith("</active_rules_reanchor>")
    assert "- 禁止夸大价格" in block
    assert format_rule_reanchor(()) == ""
