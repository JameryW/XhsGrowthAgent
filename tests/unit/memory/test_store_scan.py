"""MemoryManager scan path: small namespaces bypass the vector index."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from backend.memory.store import MemoryManager
from backend.services.memory_scan import MEMORY_SCAN_ENV


def _item(text: str) -> SimpleNamespace:
    return SimpleNamespace(value={"insight": text})


def _store(scan: list[Any], vector: list[Any], calls: list[dict[str, Any]]) -> AsyncMock:
    store = AsyncMock()

    async def _asearch(
        namespace: tuple[str, ...],
        *,
        query: str | None = None,
        filter: dict[str, Any] | None = None,
        limit: int = 10,
    ) -> list[Any]:
        calls.append({"namespace": namespace, "query": query, "filter": filter, "limit": limit})
        return vector if query is not None else scan

    store.asearch.side_effect = _asearch
    return store


@pytest.mark.asyncio
async def test_switch_off_keeps_vector_search(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(MEMORY_SCAN_ENV, raising=False)
    calls: list[dict[str, Any]] = []
    store = _store([], [_item("vector result")], calls)

    out = await MemoryManager("acct").recall_insights(store, "护肤", limit=3)

    assert out == [{"insight": "vector result"}]
    assert calls[0]["query"] == "护肤"
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_small_namespace_is_scanned_and_ranked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(MEMORY_SCAN_ENV, "1")
    calls: list[dict[str, Any]] = []
    store = _store(
        [_item("露营装备清单"), _item("护肤步骤")],
        [_item("vector result")],
        calls,
    )

    out = await MemoryManager("acct").recall_insights(store, "护肤", limit=3)

    assert out == [{"insight": "护肤步骤"}]
    assert len(calls) == 1, "a lexical hit must not also ask the vector index"
    assert calls[0]["query"] is None
    assert calls[0]["limit"] > 0


@pytest.mark.asyncio
async def test_no_lexical_overlap_falls_back_to_vector(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(MEMORY_SCAN_ENV, "1")
    calls: list[dict[str, Any]] = []
    store = _store([_item("露营装备清单")], [_item("vector result")], calls)

    out = await MemoryManager("acct").recall_insights(store, "护肤", limit=3)

    assert out == [{"insight": "vector result"}]
    assert [call["query"] for call in calls] == [None, "护肤"]


@pytest.mark.asyncio
async def test_too_many_rows_falls_back_to_vector(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(MEMORY_SCAN_ENV, "1")
    monkeypatch.setattr("backend.memory.store.MAX_SCAN_ITEMS", 2)
    calls: list[dict[str, Any]] = []
    store = _store(
        [_item("护肤 A"), _item("护肤 B"), _item("护肤 C")],
        [_item("vector result")],
        calls,
    )

    out = await MemoryManager("acct").recall_insights(store, "护肤", limit=3)

    assert out == [{"insight": "vector result"}]
    assert [call["query"] for call in calls] == [None, "护肤"]


@pytest.mark.asyncio
async def test_empty_namespace_short_circuits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(MEMORY_SCAN_ENV, "1")
    calls: list[dict[str, Any]] = []
    store = _store([], [_item("vector result")], calls)

    out = await MemoryManager("acct").recall_insights(store, "护肤", limit=3)

    assert out == []
    assert len(calls) == 1
    assert calls[0]["query"] is None


@pytest.mark.asyncio
async def test_keyword_filter_still_applies_to_scan_results(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(MEMORY_SCAN_ENV, "1")
    calls: list[dict[str, Any]] = []
    store = _store(
        [_item("护肤指南"), _item("护肤步骤")],
        [_item("vector result")],
        calls,
    )

    out = await MemoryManager("acct").recall_insights(store, "护肤", limit=3, keywords=["指南"])

    assert out == [{"insight": "护肤指南"}]


@pytest.mark.asyncio
async def test_filter_is_passed_to_the_scan(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(MEMORY_SCAN_ENV, "1")
    calls: list[dict[str, Any]] = []
    store = _store([_item("护肤指南")], [_item("vector result")], calls)

    await MemoryManager("acct").recall_audience_preferences(
        store, "护肤", limit=3, filter={"tone": "治愈"}
    )

    assert calls[0]["filter"] == {"tone": "治愈"}
    assert calls[0]["namespace"] == ("accounts", "acct", "audience_preferences")
