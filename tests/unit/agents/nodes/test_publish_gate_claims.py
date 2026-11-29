"""Ledger #61: an unattended publish cannot ride an unsupported consensus claim.

``backend/services/claim_audit.py`` decides the challenge; this file pins the
seam — the report is attached only when ``XHS_CLAIM_AUDIT`` is on, a human
confirmation still resolves the challenge, and an ``auto_publish`` run with no
human in the loop is refused.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.agents.nodes.publish_gate import (
    PUBLISH_CANCELLED,
    PUBLISH_CONFIRMED,
    REFUSAL_CLAIMS,
    SOURCE_CLAIM_AUDIT,
    publish_gate_node,
)
from backend.services import claim_audit, jev_gate
from backend.services.publish_preflight import PREFLIGHT_ENV
from backend.state.enums import WorkflowPhase

INTERRUPT = "backend.agents.nodes.publish_gate.interrupt"
EMIT = "backend.state.events.emit_events"

PRICE_COPY = {"selected_title": "川西自驾", "body_text": "每天 500 元，含基础保险。"}
CLEAN_COPY = {"selected_title": "川西自驾", "body_text": "路线和装备都整理好了。"}


def _state(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "session_id": "thread-claims",
        "account_id": "acct-claims",
        "phase": WorkflowPhase.REVIEWING,
        "copy_content": dict(PRICE_COPY),
        "content_versions": [
            {"version_id": "A", "title": "川西自驾", "body": PRICE_COPY["body_text"]},
            {"version_id": "B", "title": "川西自驾 7 天", "body": PRICE_COPY["body_text"]},
            {"version_id": "C", "title": "川西自驾攻略", "body": PRICE_COPY["body_text"]},
        ],
        "visual_plan": {"image_prompts": ["封面"]},
    }
    base.update(overrides)
    return base


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(claim_audit.CLAIM_AUDIT_ENV, raising=False)
    monkeypatch.delenv(jev_gate.JEV_GATE_ENV, raising=False)
    monkeypatch.delenv(PREFLIGHT_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(claim_audit.CLAIM_AUDIT_ENV, "1")


class TestSwitchOff:
    @pytest.mark.asyncio
    async def test_result_carries_no_claim_key(self) -> None:
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(_state(auto_publish=True), store=MagicMock())

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert "claim_audit" not in result

    @pytest.mark.asyncio
    async def test_interrupt_payload_keeps_its_exact_keys(self) -> None:
        with patch(INTERRUPT, return_value={"decision": PUBLISH_CONFIRMED}) as mock_int:
            await publish_gate_node(_state(), store=MagicMock())

        summary = mock_int.call_args[0][0]["publish_summary"]
        assert "claims" not in summary


class TestSwitchOn:
    @pytest.mark.asyncio
    async def test_unattended_publish_is_refused_without_evidence(self, switch_on: None) -> None:
        state = _state(auto_publish=True, publish_options={"account_id": "acct-9"})
        with (
            patch(INTERRUPT) as mock_int,
            patch(EMIT, new_callable=AsyncMock) as emit,
        ):
            result = await publish_gate_node(state, store=MagicMock())

        mock_int.assert_not_called()
        confirmation = result["publish_confirmation"]
        assert result["phase"] == WorkflowPhase.CANCELLED
        assert confirmation["decision"] == PUBLISH_CANCELLED
        assert confirmation["source"] == SOURCE_CLAIM_AUDIT
        assert confirmation["error_code"] == REFUSAL_CLAIMS
        assert "每天" in confirmation["comments"]
        assert result["is_blocking"] is True
        assert result["claim_audit"]["blocked"] is True
        assert result["claim_audit"]["consensus_unsupported"] == ["每天"]

        _thread_id, entries = emit.await_args[0]
        (entry,) = entries
        assert entry["reason"] == REFUSAL_CLAIMS
        assert entry["account_id"] == "acct-9"

    @pytest.mark.asyncio
    async def test_evidence_unblocks_the_same_claim(self, switch_on: None) -> None:
        state = _state(
            auto_publish=True,
            brief_content={"raw_text": "客户确认：每天 500 元，含基础保险。"},
        )
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(state, store=MagicMock())

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert result["claim_audit"]["blocked"] is False

    @pytest.mark.asyncio
    async def test_human_confirmation_is_the_challenge_resolver(self, switch_on: None) -> None:
        with patch(INTERRUPT, return_value={"decision": PUBLISH_CONFIRMED}) as mock_int:
            result = await publish_gate_node(
                _state(copy_content=dict(CLEAN_COPY)), store=MagicMock()
            )

        summary = mock_int.call_args[0][0]["publish_summary"]
        assert summary["claims"]["checked"] is True
        assert summary["claims"]["blocked"] is True
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert result["claim_audit"]["blocked"] is True

    @pytest.mark.asyncio
    async def test_dry_run_is_never_refused(self, switch_on: None) -> None:
        state = _state(auto_publish=True, dry_run=True)
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(state, store=MagicMock())

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert result["claim_audit"]["blocked"] is True

    @pytest.mark.asyncio
    async def test_clean_copy_publishes_with_the_report(self, switch_on: None) -> None:
        state = _state(
            auto_publish=True,
            copy_content=dict(CLEAN_COPY),
            content_versions=[{"title": "川西自驾", "body": CLEAN_COPY["body_text"]}],
        )
        with patch(INTERRUPT) as mock_int:
            result = await publish_gate_node(state, store=MagicMock())

        mock_int.assert_not_called()
        assert result["phase"] == WorkflowPhase.PUBLISHING
        assert result["claim_audit"]["checked"] is True
        assert result["claim_audit"]["blocked"] is False
