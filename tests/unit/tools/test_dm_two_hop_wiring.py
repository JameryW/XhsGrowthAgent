"""Wiring of the two-hop DM funnel into ``dm_handler``."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.services import dm_two_hop
from backend.tools.xhs.engagement import dm_handler

MODULE = "backend.tools.xhs.engagement"

SENT_VERDICT = {
    "success": True,
    "status": "sent",
    "error_code": "",
    "error": "",
    "receipt_id": "",
    "receipt_source": "none",
    "correlation_id": "dm-two-hop",
    "verified": False,
    "retryable": False,
}
CLEAN_REPLY = "您好，已收到您的用车信息，稍后为您整理方案。"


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
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for env in ("XHS_DM_TWO_HOP", "XHS_JEV_GATE", "XHS_DM_UPLIFT", "XHS_REPLY_GUARD"):
        monkeypatch.delenv(env, raising=False)


async def _invoke(**args: object) -> dict[str, object]:
    return await dm_handler.ainvoke(
        {
            "message_id": "m-1",
            "sender_id": "u-1",
            "reply_content": CLEAN_REPLY,
            **args,
        }
    )


class TestSwitchOff:
    async def test_reply_is_untouched_and_no_key_is_added(self) -> None:
        engagement = _engagement()
        get_engagement, resolve = _patches(engagement)
        with get_engagement, resolve:
            result = await _invoke()

        sent = engagement.send_dm.await_args.kwargs["message"]
        assert sent == CLEAN_REPLY
        assert "two_hop" not in result
        assert result["reply"] == CLEAN_REPLY


class TestSwitchOn:
    async def test_reply_gets_two_hop_guidance(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(dm_two_hop.DM_TWO_HOP_ENV, "1")
        engagement = _engagement()
        get_engagement, resolve = _patches(engagement)
        with get_engagement, resolve:
            result = await _invoke()

        sent = engagement.send_dm.await_args.kwargs["message"]
        assert "置顶第2张图" in sent
        assert "【档期】" in sent
        assert result["two_hop"]["applied"] is True
        assert result["reply"] == sent

    async def test_external_contact_is_stripped_before_send(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(dm_two_hop.DM_TWO_HOP_ENV, "1")
        engagement = _engagement()
        get_engagement, resolve = _patches(engagement)
        with get_engagement, resolve:
            result = await _invoke(reply_content="加微信 xhs_teacher 细聊")

        sent = engagement.send_dm.await_args.kwargs["message"]
        assert "xhs_teacher" not in sent
        assert result["two_hop"]["had_external_contact"] is True

    async def test_custom_keyword_reaches_the_guidance(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(dm_two_hop.DM_TWO_HOP_ENV, "1")
        engagement = _engagement()
        get_engagement, resolve = _patches(engagement)
        with get_engagement, resolve:
            result = await _invoke(two_hop_keyword="报价")

        sent = engagement.send_dm.await_args.kwargs["message"]
        assert "【报价】" in sent
        assert result["two_hop"]["keyword"] == "报价"
