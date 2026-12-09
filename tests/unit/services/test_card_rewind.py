"""Per-card rewind audit (#65): carousel prompts -> suspicious cards."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from backend.services import card_rewind
from backend.services.card_rewind import annotate_card_rewind, card_rewind_enabled


def _plan(*prompts: str) -> dict:
    return {"carousel_prompts": list(prompts)}


def _scan(hits: int):
    return lambda text, niche="": SimpleNamespace(hits=[object()] * hits if text else [])


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(card_rewind.CARD_REWIND_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(card_rewind.CARD_REWIND_ENV, "1")


class TestSwitch:
    def test_defaults_off(self) -> None:
        assert card_rewind_enabled() is False
        report = annotate_card_rewind(_plan("卡 1", "卡 2"))
        assert report.checked is False
        assert report.plan is None

    def test_checked_when_on(self, switch_on: None) -> None:
        assert annotate_card_rewind(_plan("卡 1")).checked is True


class TestAudit:
    def test_clean_cards_are_accepted(self, switch_on: None) -> None:
        with patch("backend.services.card_rewind.scan_text", _scan(0)):
            report = annotate_card_rewind(_plan("封面图", "路线图"))

        assert report.checked is True
        assert report.cards == 2
        assert report.plan is not None
        assert report.plan.action == "accept"
        assert report.plan.suspicious_cards == ()

    def test_banned_hit_triggers_rewind_on_that_card(self, switch_on: None) -> None:
        def scanner(text: str, niche: str = ""):
            return SimpleNamespace(hits=[object()] if "处方药" in text else [])

        with patch("backend.services.card_rewind.scan_text", scanner):
            report = annotate_card_rewind(_plan("封面图", "处方药特写"))

        assert report.plan is not None
        assert report.plan.action != "accept"
        assert report.plan.suspicious_cards == (2,)
        # The contract rewinds to the card before the first suspicious one.
        assert report.plan.rewind_to == 1

    def test_empty_card_is_incomplete(self, switch_on: None) -> None:
        with patch("backend.services.card_rewind.scan_text", _scan(0)):
            report = annotate_card_rewind(_plan("封面图", "   "))

        assert report.plan is not None
        assert report.plan.suspicious_cards == (2,)

    def test_no_prompts_is_a_checked_accept(self, switch_on: None) -> None:
        report = annotate_card_rewind({})

        assert report.checked is True
        assert report.cards == 0
        assert report.plan is not None
        assert report.plan.action == "accept"
        assert report.plan.reason == "no_cards"

    def test_payload_shape(self, switch_on: None) -> None:
        with patch("backend.services.card_rewind.scan_text", _scan(0)):
            payload = annotate_card_rewind(_plan("封面图")).as_dict()

        assert payload["checked"] is True
        assert payload["cards"] == 1
        assert payload["action"] == "accept"
