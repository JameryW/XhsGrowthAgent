"""Ledger #38: the publish gate refuses a matrix content collision."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from langgraph.store.memory import InMemoryStore

from backend.agents.nodes.publish_gate import (
    PUBLISH_CANCELLED,
    REFUSAL_MATRIX,
    SOURCE_MATRIX_COLLISION,
    publish_gate_node,
)
from backend.services import claim_audit, collision_guard, jev_gate
from backend.services.publish_preflight import PREFLIGHT_ENV
from backend.state.enums import WorkflowPhase

INTERRUPT = "backend.agents.nodes.publish_gate.interrupt"
EMIT = "backend.state.events.emit_events"

SAME_COPY = {
    "selected_title": "川西自驾 7 天",
    "body_text": "折多山、鱼子西和新都桥的路线与住宿都整理好了。",
}
OTHER_COPY = {
    "selected_title": "城市咖啡馆探店",
    "body_text": "这家手冲的果酸很干净，下午三点后光线最好。",
}


def _state(copy: dict[str, Any] | None = None, **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "session_id": "thread-matrix",
        "account_id": "acct-main",
        "phase": WorkflowPhase.REVIEWING,
        "copy_content": dict(copy or SAME_COPY),
        "visual_plan": {"style": "minimal", "image_prompts": ["封面"]},
    }
    base.update(overrides)
    return base


def _store_with_other_note(
    copy: dict[str, Any], *, hours_ago: float, template: str = "minimal"
) -> InMemoryStore:
    store = InMemoryStore()
    store.put(
        ("accounts", "acct-other", "content_history"),
        "post-1",
        {
            "title": copy["selected_title"],
            "body_excerpt": copy["body_text"],
            "style_id": template,
            "published_at": (datetime.now(UTC) - timedelta(hours=hours_ago)).isoformat(),
        },
    )
    return store


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(collision_guard.COLLISION_ENV, raising=False)
    monkeypatch.delenv(claim_audit.CLAIM_AUDIT_ENV, raising=False)
    monkeypatch.delenv(jev_gate.JEV_GATE_ENV, raising=False)
    monkeypatch.delenv(PREFLIGHT_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(collision_guard.COLLISION_ENV, "1")


class TestSwitchOff:
    @pytest.mark.asyncio
    async def test_collision_is_not_checked_and_adds_no_key(self) -> None:
        store = _store_with_other_note(SAME_COPY, hours_ago=0)
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(_state(auto_publish=True), store=store)

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert "matrix_collision" not in result


class TestSwitchOn:
    @pytest.mark.asyncio
    async def test_identical_note_on_another_account_is_refused(self, switch_on: None) -> None:
        store = _store_with_other_note(SAME_COPY, hours_ago=0)
        with (
            patch(INTERRUPT) as mock_int,
            patch(EMIT, new_callable=AsyncMock) as emit,
        ):
            result = await publish_gate_node(
                _state(auto_publish=True, publish_options={"account_id": "acct-main"}),
                store=store,
            )

        mock_int.assert_not_called()
        confirmation = result["publish_confirmation"]
        assert result["phase"] == WorkflowPhase.CANCELLED
        assert confirmation["decision"] == PUBLISH_CANCELLED
        assert confirmation["source"] == SOURCE_MATRIX_COLLISION
        assert confirmation["error_code"] == REFUSAL_MATRIX
        assert "acct-other" in confirmation["comments"]
        assert result["is_blocking"] is True
        assert result["matrix_collision"]["blocked"] is True
        assert result["matrix_collision"]["ledger_size"] == 1

        _thread_id, entries = emit.await_args[0]
        (entry,) = entries
        assert entry["reason"] == REFUSAL_MATRIX
        assert entry["account_id"] == "acct-main"

    @pytest.mark.asyncio
    async def test_human_path_is_refused_before_the_interrupt(self, switch_on: None) -> None:
        store = _store_with_other_note(SAME_COPY, hours_ago=0)
        with (
            patch(INTERRUPT) as mock_int,
            patch(EMIT, new_callable=AsyncMock),
        ):
            result = await publish_gate_node(_state(), store=store)

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.CANCELLED
        assert result["publish_confirmation"]["error_code"] == REFUSAL_MATRIX

    @pytest.mark.asyncio
    async def test_different_note_publishes_with_the_report(self, switch_on: None) -> None:
        store = _store_with_other_note(OTHER_COPY, hours_ago=20, template="editorial")
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(_state(auto_publish=True), store=store)

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert result["matrix_collision"]["checked"] is True
        assert result["matrix_collision"]["blocked"] is False

    @pytest.mark.asyncio
    async def test_schedule_only_finding_does_not_block(self, switch_on: None) -> None:
        store = _store_with_other_note(OTHER_COPY, hours_ago=1, template="editorial")
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(_state(auto_publish=True), store=store)

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert result["matrix_collision"]["blocked"] is False
        assert result["matrix_collision"]["findings"]

    @pytest.mark.asyncio
    async def test_unreadable_store_is_unchecked_not_a_refusal(self, switch_on: None) -> None:
        class BrokenStore:
            async def alist_namespaces(self, **kwargs: Any):
                raise RuntimeError("store down")

        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(_state(auto_publish=True), store=BrokenStore())

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert "matrix_collision" not in result
