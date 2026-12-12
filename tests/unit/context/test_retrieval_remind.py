"""Recall pipeline wiring for the compound-cue second hop (ledger #93)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from backend.context.retrieval import RecallRequest, _recall_one
from backend.services.re_mind import REMIND_ENV


def _item(key: str, text: str) -> SimpleNamespace:
    return SimpleNamespace(key=key, value={"insight": text})


def _store(calls: list[str], *, fail_second: bool = False) -> AsyncMock:
    store = AsyncMock()

    async def _asearch(namespace: tuple[str, ...], *, query: str, limit: int) -> list[Any]:
        calls.append(query)
        if len(calls) == 1:
            return [_item("k1", "川西高反")]
        if fail_second:
            raise RuntimeError("second hop down")
        return [_item("k2", "氧气瓶清单")]

    store.asearch.side_effect = _asearch
    return store


def _request(limit: int = 5) -> RecallRequest:
    return RecallRequest(namespace="performance_insights", query="川西自驾", limit=limit)


@pytest.mark.asyncio
async def test_switch_off_stays_single_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(REMIND_ENV, raising=False)
    calls: list[str] = []

    result = await _recall_one(_store(calls), "acct", _request())

    assert len(result.items) == 1
    assert calls == ["川西自驾"]


@pytest.mark.asyncio
async def test_second_hop_merges_the_compound_cue(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(REMIND_ENV, "1")
    calls: list[str] = []

    result = await _recall_one(_store(calls), "acct", _request())

    assert len(result.items) == 2
    assert len(calls) == 2
    assert calls[0] == "川西自驾"
    assert calls[1] != "川西自驾"
    assert "高反" in calls[1]


@pytest.mark.asyncio
async def test_full_first_page_does_not_ask_again(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(REMIND_ENV, "1")
    calls: list[str] = []

    result = await _recall_one(_store(calls), "acct", _request(limit=1))

    assert len(result.items) == 1
    assert calls == ["川西自驾"]


@pytest.mark.asyncio
async def test_second_hop_failure_keeps_the_first_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(REMIND_ENV, "1")
    calls: list[str] = []

    result = await _recall_one(_store(calls, fail_second=True), "acct", _request())

    assert len(result.items) == 1
    assert result.mode.value == "hit"
    assert result.error == ""
