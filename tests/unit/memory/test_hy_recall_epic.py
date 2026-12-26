"""hy-memory recall decoration with the #96 bounded instruction digest."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from backend.context.models import ContextItem, RetrievalMode, RetrievalResult
from backend.memory.hy.recall import decorate_hy_recall
from backend.services.instruction_memory import EPIC_MEMORY_ENV
from backend.services.memory_chain import EVO_MEMORY_ENV, FactRecord


def _result(*bodies: str) -> RetrievalResult:
    return RetrievalResult(
        namespace="chat",
        mode=RetrievalMode.HIT,
        items=tuple(ContextItem(body=body, source="memory:hy") for body in bodies),
    )


@pytest.mark.asyncio
async def test_switch_off_keeps_the_body(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(EPIC_MEMORY_ENV, raising=False)
    monkeypatch.delenv(EVO_MEMORY_ENV, raising=False)
    result = _result("画像事实")

    out = await decorate_hy_recall(result, account_id="a", store=object())

    assert out is result


@pytest.mark.asyncio
async def test_switch_on_appends_a_bounded_digest(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(EPIC_MEMORY_ENV, "1")
    monkeypatch.delenv(EVO_MEMORY_ENV, raising=False)
    result = _result("画像事实", "第二条")

    with patch(
        "backend.services.memory_chain.load_fact_records",
        new_callable=AsyncMock,
        return_value=[
            FactRecord("old", "旧规则"),
            FactRecord("new", "新规则", supersedes="old", evidence_count=4),
        ],
    ):
        out = await decorate_hy_recall(result, account_id="a", store=object())

    assert "## 长期指令" in out.items[0].body
    assert "新规则" in out.items[0].body
    assert "旧规则" not in out.items[0].body
    assert out.items[1].body == "第二条"


@pytest.mark.asyncio
async def test_both_blocks_can_coexist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(EPIC_MEMORY_ENV, "1")
    monkeypatch.setenv(EVO_MEMORY_ENV, "1")
    result = _result("画像事实")

    with patch(
        "backend.services.memory_chain.load_fact_records",
        new_callable=AsyncMock,
        return_value=[FactRecord("rule:1", "不要夸大价格")],
    ):
        out = await decorate_hy_recall(result, account_id="a", store=object())

    assert "事实链推理态" in out.items[0].body
    assert "## 长期指令" in out.items[0].body
    assert "不要夸大价格" in out.items[0].body
