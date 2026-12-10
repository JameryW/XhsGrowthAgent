"""Ledger long-article plan: publish summary/state exposure."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from langgraph.store.memory import InMemoryStore

from backend.agents.nodes.publish_gate import publish_gate_node
from backend.services import claim_audit, collision_guard, completion_audit, jev_gate
from backend.services.publish_preflight import PREFLIGHT_ENV
from backend.state.enums import WorkflowPhase

INTERRUPT = "backend.agents.nodes.publish_gate.interrupt"


def _state(body: str) -> dict[str, Any]:
    return {
        "session_id": "thread-long",
        "account_id": "acct-main",
        "phase": WorkflowPhase.REVIEWING,
        "copy_content": {"selected_title": "标题", "body_text": body, "hashtags": []},
        "visual_plan": {"image_prompts": ["封面"]},
    }


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for env in (
        "XHS_LONG_ARTICLE",
        completion_audit.COMPLETION_AUDIT_ENV,
        collision_guard.COLLISION_ENV,
        claim_audit.CLAIM_AUDIT_ENV,
        jev_gate.JEV_GATE_ENV,
        PREFLIGHT_ENV,
    ):
        monkeypatch.delenv(env, raising=False)


class TestLongArticle:
    @pytest.mark.asyncio
    async def test_switch_off_adds_no_key(self) -> None:
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(
                _state("x" * 900) | {"auto_publish": True}, store=InMemoryStore()
            )

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert "long_article_plan" not in result

    @pytest.mark.asyncio
    async def test_switch_on_reports_long_article(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("XHS_LONG_ARTICLE", "1")
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(
                _state("x" * 900) | {"auto_publish": True}, store=InMemoryStore()
            )

        mock_int.assert_not_called()
        assert result["long_article_plan"]["mode"] == "long_article"
        assert result["long_article_plan"]["render_pages"] == 3
