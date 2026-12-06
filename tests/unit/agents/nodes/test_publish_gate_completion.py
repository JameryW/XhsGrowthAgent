"""Ledger #62: publish gate refuses incomplete carousel references."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from langgraph.store.memory import InMemoryStore

from backend.agents.nodes.publish_gate import (
    PUBLISH_CANCELLED,
    REFUSAL_COMPLETION,
    SOURCE_COMPLETION,
    publish_gate_node,
)
from backend.services import claim_audit, collision_guard, completion_audit, jev_gate
from backend.services.publish_preflight import PREFLIGHT_ENV
from backend.state.enums import WorkflowPhase

INTERRUPT = "backend.agents.nodes.publish_gate.interrupt"
EMIT = "backend.state.events.emit_events"


def _state(body: str = "具体路线见图 3。", **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "session_id": "thread-completion",
        "account_id": "acct-main",
        "phase": WorkflowPhase.REVIEWING,
        "copy_content": {"selected_title": "川西自驾", "body_text": body, "hashtags": []},
        "visual_plan": {"image_prompts": ["封面", "路线"], "style": "minimal"},
    }
    base.update(overrides)
    return base


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for env in (
        completion_audit.COMPLETION_AUDIT_ENV,
        collision_guard.COLLISION_ENV,
        claim_audit.CLAIM_AUDIT_ENV,
        jev_gate.JEV_GATE_ENV,
        PREFLIGHT_ENV,
    ):
        monkeypatch.delenv(env, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(completion_audit.COMPLETION_AUDIT_ENV, "1")


class TestSwitchOff:
    @pytest.mark.asyncio
    async def test_no_key_and_no_refusal(self) -> None:
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(_state(auto_publish=True), store=InMemoryStore())

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert "completion_audit" not in result


class TestSwitchOn:
    @pytest.mark.asyncio
    async def test_missing_carousel_reference_is_refused(self, switch_on: None) -> None:
        with (
            patch(INTERRUPT) as mock_int,
            patch(EMIT, new_callable=AsyncMock) as emit,
        ):
            result = await publish_gate_node(_state(auto_publish=True), store=InMemoryStore())

        mock_int.assert_not_called()
        confirmation = result["publish_confirmation"]
        assert result["phase"] == WorkflowPhase.CANCELLED
        assert confirmation["decision"] == PUBLISH_CANCELLED
        assert confirmation["source"] == SOURCE_COMPLETION
        assert confirmation["error_code"] == REFUSAL_COMPLETION
        assert (
            "referenced_card_missing" in result["completion_audit"]["blocking_issues"][0]["reason"]
        )
        _thread_id, entries = emit.await_args[0]
        assert entries[0]["reason"] == REFUSAL_COMPLETION

    @pytest.mark.asyncio
    async def test_human_path_is_refused_before_the_interrupt(self, switch_on: None) -> None:
        with (
            patch(INTERRUPT) as mock_int,
            patch(EMIT, new_callable=AsyncMock),
        ):
            result = await publish_gate_node(_state(), store=InMemoryStore())

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.CANCELLED
        assert result["publish_confirmation"]["error_code"] == REFUSAL_COMPLETION

    @pytest.mark.asyncio
    async def test_dry_run_reports_but_does_not_refuse(self, switch_on: None) -> None:
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(
                _state(publish_options={"dry_run": True}), store=InMemoryStore()
            )

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert result["completion_audit"]["blocked"] is True

    @pytest.mark.asyncio
    async def test_clean_copy_publishes_with_the_report(self, switch_on: None) -> None:
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(
                _state(body="具体路线见图 2。", auto_publish=True), store=InMemoryStore()
            )

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert result["completion_audit"]["checked"] is True
        assert result["completion_audit"]["blocked"] is False
