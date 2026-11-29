"""Ledger #55: the publish gate runs the JevAct question set before the human.

``backend/services/jev_gate.py`` decides the fixed publish questions; this file
pins the seam — the gate is consulted only when ``XHS_JEV_GATE`` is on, a
violating note is refused before anyone is asked, and the answered questions
ride state plus the human payload.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.agents.nodes.publish_gate import (
    PUBLISH_CANCELLED,
    PUBLISH_CONFIRMED,
    REFUSAL_JEV,
    SOURCE_AUTO_PUBLISH,
    SOURCE_JEV_GATE,
    publish_gate_node,
)
from backend.services import jev_gate
from backend.state.enums import WorkflowPhase

INTERRUPT = "backend.agents.nodes.publish_gate.interrupt"
EMIT = "backend.state.events.emit_events"

HEALTHY_COPY = {"selected_title": "川西自驾 7 天", "body_text": "路线和花费都写在下面。"}
LEAKY_COPY = {"selected_title": "川西自驾 7 天", "body_text": "加微信 xhs_teacher 领路线。"}


def _state(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "session_id": "thread-jev",
        "account_id": "acct-jev",
        "phase": WorkflowPhase.REVIEWING,
        "copy_content": dict(HEALTHY_COPY),
        "visual_plan": {"image_prompts": ["封面"]},
    }
    base.update(overrides)
    return base


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(jev_gate.JEV_GATE_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(jev_gate.JEV_GATE_ENV, "1")


class TestSwitchOff:
    @pytest.mark.asyncio
    async def test_result_carries_no_jev_key(self) -> None:
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(_state(auto_publish=True), store=MagicMock())

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert "publish_jev" not in result

    @pytest.mark.asyncio
    async def test_interrupt_payload_keeps_its_exact_keys(self) -> None:
        with patch(INTERRUPT, return_value={"decision": PUBLISH_CONFIRMED}) as mock_int:
            await publish_gate_node(_state(), store=MagicMock())

        summary = mock_int.call_args[0][0]["publish_summary"]
        assert "jev" not in summary


class TestSwitchOn:
    @pytest.mark.asyncio
    async def test_privacy_leak_is_refused_before_the_human(self, switch_on: None) -> None:
        state = _state(
            auto_publish=True,
            copy_content=dict(LEAKY_COPY),
            publish_options={"account_id": "acct-9"},
        )
        with (
            patch(INTERRUPT) as mock_int,
            patch(EMIT, new_callable=AsyncMock) as emit,
        ):
            result = await publish_gate_node(state, store=MagicMock())

        mock_int.assert_not_called()
        confirmation = result["publish_confirmation"]
        assert result["phase"] == WorkflowPhase.CANCELLED
        assert confirmation["decision"] == PUBLISH_CANCELLED
        assert confirmation["source"] == SOURCE_JEV_GATE
        assert confirmation["error_code"] == REFUSAL_JEV
        assert "policy_violation:pii_leak" in confirmation["comments"]
        assert result["is_blocking"] is True
        assert result["publish_jev"]["checked"] is True
        assert result["publish_jev"]["blocked"] is True

        _thread_id, entries = emit.await_args[0]
        (entry,) = entries
        assert entry["reason"] == REFUSAL_JEV
        assert entry["gate"] == "publish"
        assert entry["account_id"] == "acct-9"

    @pytest.mark.asyncio
    async def test_healthy_note_is_confirmed_with_the_report(self, switch_on: None) -> None:
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(_state(auto_publish=True), store=MagicMock())

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert result["publish_confirmation"]["source"] == SOURCE_AUTO_PUBLISH
        assert result["publish_jev"]["checked"] is True
        assert result["publish_jev"]["blocked"] is False

    @pytest.mark.asyncio
    async def test_human_payload_carries_the_answered_questions(self, switch_on: None) -> None:
        with patch(INTERRUPT, return_value={"decision": PUBLISH_CONFIRMED}) as mock_int:
            result = await publish_gate_node(_state(), store=MagicMock())

        summary = mock_int.call_args[0][0]["publish_summary"]
        assert summary["jev"]["checked"] is True
        assert summary["jev"]["blocked"] is False
        assert result["publish_jev"]["checked"] is True

    @pytest.mark.asyncio
    async def test_a_supplied_probe_can_override_the_local_scan(self, switch_on: None) -> None:
        state = _state(
            auto_publish=True,
            jev_logprobs=[
                {"question_id": "pii_leak", "yes_logprob": 3.0, "no_logprob": -3.0},
            ],
        )
        with (
            patch(INTERRUPT) as mock_int,
            patch(EMIT, new_callable=AsyncMock),
        ):
            result = await publish_gate_node(state, store=MagicMock())

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.CANCELLED
        assert "policy_violation:pii_leak" in result["publish_confirmation"]["comments"]
