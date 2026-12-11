"""Ledger #116: publish gate writes post-publish obligations on approval."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from langgraph.store.memory import InMemoryStore

from backend.agents.nodes.publish_gate import publish_gate_node
from backend.services import claim_audit, collision_guard, completion_audit, jev_gate
from backend.services.obligations import OBLIGATION_LEDGER_ENV
from backend.services.publish_preflight import PREFLIGHT_ENV
from backend.state.enums import WorkflowPhase

INTERRUPT = "backend.agents.nodes.publish_gate.interrupt"


def _state(body: str = "川西自驾装备清单。") -> dict[str, Any]:
    return {
        "session_id": "thread-obligations",
        "account_id": "acct-main",
        "phase": WorkflowPhase.REVIEWING,
        "copy_content": {"selected_title": "标题", "body_text": body, "hashtags": []},
        "visual_plan": {"image_prompts": ["封面"]},
    }


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for env in (
        OBLIGATION_LEDGER_ENV,
        completion_audit.COMPLETION_AUDIT_ENV,
        collision_guard.COLLISION_ENV,
        claim_audit.CLAIM_AUDIT_ENV,
        jev_gate.JEV_GATE_ENV,
        PREFLIGHT_ENV,
    ):
        monkeypatch.delenv(env, raising=False)


class TestPublishObligations:
    @pytest.mark.asyncio
    async def test_switch_off_adds_no_obligations(self) -> None:
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(
                _state() | {"auto_publish": True}, store=InMemoryStore()
            )

        mock_int.assert_not_called()
        assert "pending_obligations" not in result["publish_confirmation"]

    @pytest.mark.asyncio
    async def test_auto_publish_records_pending_obligations(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(OBLIGATION_LEDGER_ENV, "1")

        with patch(INTERRUPT):
            result = await publish_gate_node(
                _state() | {"auto_publish": True}, store=InMemoryStore()
            )

        ledger = result["publish_confirmation"]["pending_obligations"]
        assert ledger["checked"] is True
        assert ledger["thread_id"] == "thread-obligations"
        assert ledger["account_id"] == "acct-main"
        assert [item["kind"] for item in ledger["items"]] == [
            "post_pinned_seed_comment",
            "schedule_10_analytics_snapshots",
        ]
        assert ledger["pending"] == 2

    @pytest.mark.asyncio
    async def test_dry_run_owes_nothing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(OBLIGATION_LEDGER_ENV, "1")

        with patch(INTERRUPT):
            result = await publish_gate_node(_state() | {"dry_run": True}, store=InMemoryStore())

        assert "pending_obligations" not in result["publish_confirmation"]

    @pytest.mark.asyncio
    async def test_human_summary_previews_obligations(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(OBLIGATION_LEDGER_ENV, "1")
        decision = {"decision": "confirmed", "confirmed_by": "operator"}

        with patch(INTERRUPT, return_value=decision) as mock_int:
            result = await publish_gate_node(_state(), store=InMemoryStore())

        summary = mock_int.call_args.args[0]["publish_summary"]
        assert [item["kind"] for item in summary["obligations_preview"]] == [
            "post_pinned_seed_comment",
            "schedule_10_analytics_snapshots",
        ]
        ledger = result["publish_confirmation"]["pending_obligations"]
        assert ledger["pending"] == 2

    @pytest.mark.asyncio
    async def test_commercial_publish_adds_disclosure_receipt(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(OBLIGATION_LEDGER_ENV, "1")
        state = _state(body="这次是品牌合作，实测三天。") | {"is_commercial": True}
        decision = {"decision": "confirmed", "disclosure_confirmed": True}

        with patch(INTERRUPT, return_value=decision) as mock_int:
            result = await publish_gate_node(state, store=InMemoryStore())

        summary = mock_int.call_args.args[0]["publish_summary"]
        assert summary["requires_disclosure"] is True
        assert [item["kind"] for item in summary["obligations_preview"]] == [
            "post_pinned_seed_comment",
            "schedule_10_analytics_snapshots",
            "file_pugongying_disclosure_receipt",
        ]
        ledger = result["publish_confirmation"]["pending_obligations"]
        assert ledger["pending"] == 3

    @pytest.mark.asyncio
    async def test_cancelled_publish_owes_nothing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(OBLIGATION_LEDGER_ENV, "1")

        with patch(INTERRUPT, return_value={"decision": "cancelled"}):
            result = await publish_gate_node(_state(), store=InMemoryStore())

        assert "pending_obligations" not in result["publish_confirmation"]
