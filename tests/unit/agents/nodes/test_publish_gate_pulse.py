"""Publish gate carries the pre-commit memory interventions (ledger #92)."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from langgraph.store.memory import InMemoryStore

from backend.agents.nodes.publish_gate import publish_gate_node
from backend.services import claim_audit, collision_guard, completion_audit, jev_gate
from backend.services.publish_preflight import PREFLIGHT_ENV
from backend.state.enums import WorkflowPhase

INTERRUPT = "backend.agents.nodes.publish_gate.interrupt"
PULSE = "backend.agents.nodes.publish_gate.scan_pulse_memory"


def _state() -> dict[str, Any]:
    return {
        "session_id": "thread-pulse",
        "account_id": "acct-main",
        "phase": WorkflowPhase.REVIEWING,
        "copy_content": {"selected_title": "标题", "body_text": "正文", "hashtags": []},
        "visual_plan": {"image_prompts": ["封面"]},
    }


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


def _pulse() -> dict[str, Any]:
    return {
        "checked": True,
        "fact_count": 1,
        "interventions": [{"fact_id": "rule:1", "matched": "荧光绿封面"}],
    }


@pytest.mark.asyncio
async def test_auto_publish_confirmation_carries_interventions() -> None:
    with (
        patch(PULSE, new_callable=AsyncMock, return_value=_pulse()),
        patch(INTERRUPT),
    ):
        result = await publish_gate_node(_state() | {"auto_publish": True}, store=InMemoryStore())

    assert result["publish_confirmation"]["memory_interventions"]["interventions"]


@pytest.mark.asyncio
async def test_human_summary_carries_interventions() -> None:
    with (
        patch(PULSE, new_callable=AsyncMock, return_value=_pulse()),
        patch(INTERRUPT, return_value={"decision": "cancelled"}) as mock_int,
    ):
        await publish_gate_node(_state(), store=InMemoryStore())

    summary = mock_int.call_args.args[0]["publish_summary"]
    assert summary["memory_interventions"]["interventions"]


@pytest.mark.asyncio
async def test_no_interventions_adds_no_key() -> None:
    with (
        patch(
            PULSE,
            new_callable=AsyncMock,
            return_value={"checked": True, "interventions": []},
        ),
        patch(INTERRUPT, return_value={"decision": "cancelled"}) as mock_int,
    ):
        result = await publish_gate_node(_state(), store=InMemoryStore())

    assert "memory_interventions" not in result["publish_confirmation"]
    assert "memory_interventions" not in mock_int.call_args.args[0]["publish_summary"]
