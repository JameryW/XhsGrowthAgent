"""Ledger #55: the DM hand-off path runs the JevAct gate before the browser."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.services import jev_gate
from backend.services.dm_qualification import QualificationFSM
from backend.tools.runtime.models import DomainOutcome
from backend.tools.xhs.engagement import dm_handler

MODULE = "backend.tools.xhs.engagement"

FULL_SLOTS = {
    "date": "10 月 1 日",
    "duration": "3 天",
    "item_tier": "SUV",
    "budget": "500 元/天",
    "pickup_region": "双流机场",
}
CLEAN_REPLY = "您好，已收到您的用车信息，稍后为您整理方案。"
LEAKY_REPLY = "方案发您了，加微信 xhs_teacher 细聊。"

SENT_VERDICT = {
    "success": True,
    "status": "sent",
    "error_code": "",
    "error": "",
    "receipt_id": "",
    "receipt_source": "none",
    "correlation_id": "dm-jev",
    "verified": False,
    "retryable": False,
}


def _engagement() -> MagicMock:
    engagement = MagicMock()
    engagement.close = AsyncMock()
    engagement.send_dm = AsyncMock(return_value=dict(SENT_VERDICT))
    return engagement


def _patches(engagement: MagicMock):
    return (
        patch(f"{MODULE}._get_engagement", return_value=engagement),
        patch(f"{MODULE}._resolve_engagement_cdp_endpoint", AsyncMock(return_value="http://x")),
    )


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(jev_gate.JEV_GATE_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(jev_gate.JEV_GATE_ENV, "1")


async def _invoke(**args: object) -> dict[str, object]:
    payload = {
        "message_id": "m-1",
        "sender_id": "u-1",
        "reply_content": CLEAN_REPLY,
        **args,
    }
    return await dm_handler.ainvoke(payload)


class TestSwitchOff:
    async def test_leaky_reply_is_not_gated_by_jev_and_adds_no_key(self) -> None:
        engagement = _engagement()
        get_engagement, resolve = _patches(engagement)
        with get_engagement, resolve:
            result = await _invoke(reply_content=LEAKY_REPLY)

        engagement.send_dm.assert_awaited_once()
        assert "jev_gate" not in result


class TestSwitchOn:
    async def test_incomplete_handoff_blocks_before_the_browser(self, switch_on: None) -> None:
        engagement = _engagement()
        get_engagement, resolve = _patches(engagement)
        with get_engagement, resolve, pytest.raises(DomainOutcome) as exc:
            await _invoke(qualification_state=QualificationFSM({"date": "10 月 1 日"}).to_dict())

        engagement.send_dm.assert_not_awaited()
        assert exc.value.payload["error_code"] == "jev_gate"
        assert "handoff_unsettled:item_tier" in exc.value.payload["jev_gate"]["reasons"]

    async def test_complete_handoff_passes_and_reports_the_gate(self, switch_on: None) -> None:
        engagement = _engagement()
        get_engagement, resolve = _patches(engagement)
        with get_engagement, resolve:
            result = await _invoke(qualification_state={"slots": dict(FULL_SLOTS)})

        engagement.send_dm.assert_awaited_once()
        assert result["jev_gate"]["checked"] is True
        assert result["jev_gate"]["blocked"] is False

    async def test_contact_leak_blocks_even_with_complete_slots(self, switch_on: None) -> None:
        engagement = _engagement()
        get_engagement, resolve = _patches(engagement)
        with get_engagement, resolve, pytest.raises(DomainOutcome) as exc:
            await _invoke(
                reply_content=LEAKY_REPLY,
                qualification_state={"slots": dict(FULL_SLOTS)},
            )

        engagement.send_dm.assert_not_awaited()
        assert "policy_violation:external_contact" in exc.value.payload["jev_gate"]["reasons"]

    async def test_ordinary_reply_without_qualification_is_not_slot_gated(
        self, switch_on: None
    ) -> None:
        engagement = _engagement()
        get_engagement, resolve = _patches(engagement)
        with get_engagement, resolve:
            result = await _invoke()

        engagement.send_dm.assert_awaited_once()
        assert result["jev_gate"]["blocked"] is False
