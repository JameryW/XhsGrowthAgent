"""Two-hop DM funnel (#43-48): contact stripping and keyword guidance."""

from __future__ import annotations

import pytest

from backend.services import dm_two_hop
from backend.services.dm_two_hop import apply_dm_two_hop, dm_two_hop_enabled


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(dm_two_hop.DM_TWO_HOP_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(dm_two_hop.DM_TWO_HOP_ENV, "1")


class TestSwitch:
    def test_defaults_off(self) -> None:
        assert dm_two_hop_enabled() is False
        report = apply_dm_two_hop("方案发您了")
        assert report.checked is False
        assert report.applied is False
        assert report.reply == "方案发您了"

    def test_checked_when_on(self, switch_on: None) -> None:
        assert apply_dm_two_hop("方案发您了").checked is True


class TestRewrite:
    def test_appends_two_hop_guidance(self, switch_on: None) -> None:
        report = apply_dm_two_hop("方案发您了")

        assert report.applied is True
        assert "置顶第2张图" in report.reply
        assert "【档期】" in report.reply
        assert report.had_external_contact is False

    def test_custom_keyword(self, switch_on: None) -> None:
        report = apply_dm_two_hop("方案发您了", keyword="报价")

        assert "【报价】" in report.reply
        assert report.keyword == "报价"

    @pytest.mark.parametrize(
        "reply",
        [
            "加微信 xhs_teacher 细聊",
            "电话 13800138000",
            "看这个 https://example.com/abc",
            "邮箱 hello@example.com",
        ],
    )
    def test_strips_external_contacts(self, switch_on: None, reply: str) -> None:
        report = apply_dm_two_hop(reply)

        assert report.had_external_contact is True
        assert "xhs_teacher" not in report.reply
        assert "13800138000" not in report.reply
        assert "example.com" not in report.reply

    def test_empty_reply_is_not_replaced_with_guidance_only(self, switch_on: None) -> None:
        report = apply_dm_two_hop("   ")

        assert report.checked is True
        assert report.applied is False
        assert report.reply == ""

    def test_payload_shape(self, switch_on: None) -> None:
        payload = apply_dm_two_hop("方案发您了").as_dict()

        assert set(payload) == {"checked", "applied", "keyword", "had_external_contact"}
        assert payload["checked"] is True
        assert payload["applied"] is True
