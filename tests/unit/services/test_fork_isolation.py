"""Retry-context isolation (ledger #95, deterministic subset)."""

from __future__ import annotations

import pytest
from langchain_core.messages import HumanMessage, SystemMessage

from backend.services.fork_isolation import (
    FORK_ISOLATION_ENV,
    fork_isolation_enabled,
    isolate_retry_corrections,
)


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FORK_ISOLATION_ENV, raising=False)

    assert fork_isolation_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(FORK_ISOLATION_ENV, value)

    assert fork_isolation_enabled() is True


def test_only_the_latest_correction_survives() -> None:
    conversation = [
        SystemMessage(content="系统"),
        HumanMessage(content="用户"),
        HumanMessage(content="【纠偏】第一次"),
        HumanMessage(content="【纠偏】第二次"),
    ]

    isolated = isolate_retry_corrections(conversation, "最新纠正")

    assert [m.content for m in isolated] == ["系统", "用户", "【纠偏】最新纠正"]
    assert len(conversation) == 4, "the caller's list is not mutated"


def test_non_correction_messages_are_preserved() -> None:
    conversation = [
        SystemMessage(content="系统"),
        HumanMessage(content="用户"),
        HumanMessage(content="补充资料"),
    ]

    isolated = isolate_retry_corrections(conversation, "最新纠正")

    assert [m.content for m in isolated] == ["系统", "用户", "补充资料", "【纠偏】最新纠正"]
