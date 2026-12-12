"""Unit tests for the compound-cue recall hop (ledger #93)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from backend.services.re_mind import (
    REMIND_ENV,
    expand_query,
    merge_unique,
    remind_enabled,
)


def _item(key: str, text: str) -> SimpleNamespace:
    return SimpleNamespace(key=key, value={"insight": text})


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(REMIND_ENV, raising=False)

    assert remind_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(REMIND_ENV, value)

    assert remind_enabled() is True


def test_expand_query_adds_novel_tokens_from_the_first_page() -> None:
    items = [_item("k1", "川西高反氧气瓶")]

    expanded = expand_query("川西自驾", items)

    assert expanded.startswith("川西自驾")
    assert "高反" in expanded


def test_expand_query_keeps_the_query_when_page_is_empty() -> None:
    assert expand_query("川西自驾", []) == "川西自驾"


def test_merge_keeps_first_page_order_and_dedups() -> None:
    first = [_item("k1", "a"), _item("k2", "b")]
    second = [_item("k2", "b"), _item("k3", "c")]

    merged = merge_unique(first, second, limit=5)

    assert [item.key for item in merged] == ["k1", "k2", "k3"]


def test_merge_honours_the_limit() -> None:
    merged = merge_unique([_item("k1", "a")], [_item("k2", "b")], limit=1)

    assert [item.key for item in merged] == ["k1"]


def test_merge_dedups_values_without_keys() -> None:
    first = [SimpleNamespace(value={"insight": "same"})]
    second = [SimpleNamespace(value={"insight": "same"})]

    merged = merge_unique(first, second, limit=5)

    assert len(merged) == 1
