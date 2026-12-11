"""Unit tests for the small-account scan path (ledger #110)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from backend.services.memory_scan import (
    MEMORY_SCAN_ENV,
    item_text,
    memory_scan_enabled,
    query_tokens,
    rank_scan_items,
)


def _item(text: str) -> SimpleNamespace:
    return SimpleNamespace(value={"insight": text})


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(MEMORY_SCAN_ENV, raising=False)

    assert memory_scan_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(MEMORY_SCAN_ENV, value)

    assert memory_scan_enabled() is True


def test_cjk_tokens_are_character_bigrams() -> None:
    assert query_tokens("护肤指南") == ["护肤", "肤指", "指南"]


def test_short_cjk_run_is_a_unigram_and_ascii_is_lowered() -> None:
    assert query_tokens("茶 Camping") == ["camping", "茶"]


def test_item_text_flattens_nested_values() -> None:
    value = {"title": "护肤指南", "tags": ["保湿", 3], "meta": {"tone": "治愈"}}

    assert item_text(value) == "护肤指南 保湿 3 治愈"


def test_rank_returns_only_lexically_matching_items() -> None:
    items = [_item("露营装备清单"), _item("护肤步骤")]

    ranked = rank_scan_items("护肤", items, 5)

    assert ranked is not None
    assert [item.value["insight"] for item in ranked] == ["护肤步骤"]


def test_rank_respects_limit_and_scan_order_on_ties() -> None:
    items = [_item("护肤 A"), _item("护肤 B"), _item("护肤 C")]

    ranked = rank_scan_items("护肤", items, 2)

    assert ranked is not None
    assert [item.value["insight"] for item in ranked] == ["护肤 A", "护肤 B"]


def test_no_lexical_overlap_returns_none_for_vector_fallback() -> None:
    assert rank_scan_items("护肤", [_item("露营装备")], 5) is None


def test_empty_namespace_is_a_real_empty_answer() -> None:
    assert rank_scan_items("护肤", [], 5) == []


def test_empty_query_returns_none() -> None:
    assert rank_scan_items("", [_item("护肤")], 5) is None
