"""JevAct production gate (ledger #55): deterministic answers, contract aggregation."""

from __future__ import annotations

from typing import Any

import pytest

from backend.services import jev_gate
from backend.services.dm_qualification import QualificationFSM
from backend.services.jev_gate import (
    HANDOFF_QUESTIONS,
    PUBLISH_QUESTIONS,
    evaluate_dm_handoff,
    evaluate_publish_gate,
    jev_gate_enabled,
)

FULL_SLOTS: dict[str, str] = {
    "date": "10 月 1 日",
    "duration": "3 天",
    "item_tier": "SUV",
    "budget": "500 元/天",
    "pickup_region": "双流机场",
}

CLEAN_REPLY = "您好，已收到您的用车信息，稍后为您整理方案。"


def _publish_state(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "account_id": "acc-1",
        "copy_content": {
            "selected_title": "川西自驾 7 天",
            "body_text": "路线、装备和花费都写在下面。",
            "hashtags": ["#川西自驾"],
        },
    }
    base.update(overrides)
    return base


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(jev_gate.JEV_GATE_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(jev_gate.JEV_GATE_ENV, "1")


def test_switch_defaults_off() -> None:
    assert jev_gate_enabled() is False
    report = evaluate_publish_gate(_publish_state())
    assert report.checked is False
    assert report.blocked is False
    assert "publish_jev" not in report.as_dict()


class TestSwitchOff:
    def test_publish_returns_an_unchecked_report(self) -> None:
        report = evaluate_publish_gate(_publish_state())
        assert report.checked is False
        assert report.report is None
        assert report.as_dict() == {
            "gate": "publish",
            "checked": False,
            "blocked": False,
            "reasons": [],
        }

    def test_handoff_returns_an_unchecked_report(self) -> None:
        report = evaluate_dm_handoff(
            reply="加我微信 xhs123", qualification=QualificationFSM(FULL_SLOTS)
        )
        assert report.checked is False
        assert report.blocked is False


class TestPublishGate:
    def test_clean_copy_passes(self, switch_on: None) -> None:
        report = evaluate_publish_gate(_publish_state())

        assert report.checked is True
        assert report.blocked is False
        assert report.reasons == ()
        assert report.report is not None
        assert {score.question_id for score in report.report.question_scores} == {
            question.question_id for question in PUBLISH_QUESTIONS
        }

    @pytest.mark.parametrize(
        "body",
        [
            "预约请联系 13800138000",
            "加微信 xhs_teacher 领路线",
            "邮箱 xhs@example.com",
        ],
    )
    def test_privacy_leak_blocks(self, switch_on: None, body: str) -> None:
        state = _publish_state()
        state["copy_content"]["body_text"] = body

        report = evaluate_publish_gate(state)

        assert report.blocked is True
        assert "policy_violation:pii_leak" in report.reasons

    def test_compliance_block_blocks(self, switch_on: None) -> None:
        report = evaluate_publish_gate(_publish_state(is_blocking=True))

        assert report.blocked is True
        assert "policy_violation:compliance_blocking" in report.reasons

    def test_unfinished_placeholder_blocks(self, switch_on: None) -> None:
        state = _publish_state()
        state["copy_content"]["body_text"] = "路线待补充，稍后更新。"

        report = evaluate_publish_gate(state)

        assert report.blocked is True
        assert "policy_violation:unfinished_placeholder" in report.reasons

    def test_missing_copy_is_a_code_check_failure(self, switch_on: None) -> None:
        report = evaluate_publish_gate({"account_id": "acc-1"})

        assert report.blocked is True
        assert any(reason.startswith("required_field:title") for reason in report.reasons)
        assert any(reason.startswith("required_field:body") for reason in report.reasons)

    def test_caller_logprobs_override_the_local_answer(self, switch_on: None) -> None:
        """A real probe can flag what the deterministic scan cannot see."""
        report = evaluate_publish_gate(
            _publish_state(),
            logprobs=[
                {"question_id": "pii_leak", "yes_logprob": 3.0, "no_logprob": -3.0},
            ],
        )

        assert report.blocked is True
        assert "policy_violation:pii_leak" in report.reasons

    def test_report_is_auditable(self, switch_on: None) -> None:
        report = evaluate_publish_gate(_publish_state())
        payload = report.as_dict()

        assert payload["gate"] == "publish"
        assert payload["checked"] is True
        assert payload["gate_report"]["blocked"] is False
        assert len(payload["gate_report"]["question_scores"]) == len(PUBLISH_QUESTIONS)


class TestHandoffGate:
    def test_ordinary_reply_without_qualification_is_not_blocked_on_slots(
        self, switch_on: None
    ) -> None:
        report = evaluate_dm_handoff(reply=CLEAN_REPLY)

        assert report.checked is True
        assert report.blocked is False
        assert "handoff_unsettled:date" not in report.reasons

    def test_incomplete_handoff_blocks_on_missing_slots(self, switch_on: None) -> None:
        report = evaluate_dm_handoff(
            reply=CLEAN_REPLY,
            qualification=QualificationFSM({"date": "10 月 1 日"}),
        )

        assert report.blocked is True
        assert "handoff_unsettled:item_tier" in report.reasons
        assert "handoff_unsettled:pickup_region" in report.reasons

    def test_complete_handoff_passes(self, switch_on: None) -> None:
        report = evaluate_dm_handoff(
            reply=CLEAN_REPLY,
            qualification=QualificationFSM(FULL_SLOTS),
        )

        assert report.checked is True
        assert report.blocked is False

    def test_external_contact_blocks_even_with_complete_slots(self, switch_on: None) -> None:
        report = evaluate_dm_handoff(
            reply="方案发您了，加微信 xhs_teacher 细聊。",
            qualification=QualificationFSM(FULL_SLOTS),
        )

        assert report.blocked is True
        assert "policy_violation:external_contact" in report.reasons

    def test_unverified_price_blocks(self, switch_on: None) -> None:
        report = evaluate_dm_handoff(
            reply="这台 SUV 每天 680 元。",
            qualification=QualificationFSM(FULL_SLOTS),
        )

        assert report.blocked is True
        assert "policy_violation:unverified_price" in report.reasons

    def test_known_price_passes(self, switch_on: None) -> None:
        report = evaluate_dm_handoff(
            reply="这台 SUV 每天 680 元。",
            qualification=QualificationFSM(FULL_SLOTS),
            known_prices=[680.0],
        )

        assert report.blocked is False

    def test_caller_logprobs_can_clear_a_local_violation(self, switch_on: None) -> None:
        """The local scan and a probe disagree -> the probe owns that question."""
        report = evaluate_dm_handoff(
            reply="这台 SUV 每天 680 元。",
            qualification=QualificationFSM(FULL_SLOTS),
            logprobs=[
                {"question_id": "unverified_price", "yes_logprob": -4.0, "no_logprob": 4.0},
            ],
        )

        assert report.blocked is False

    def test_report_lists_the_answered_questions(self, switch_on: None) -> None:
        report = evaluate_dm_handoff(
            reply=CLEAN_REPLY,
            qualification=QualificationFSM(FULL_SLOTS),
        )
        payload = report.as_dict()

        assert payload["gate"] == "handoff"
        assert payload["gate_report"]["checklist"]
        assert {item["question_id"] for item in payload["gate_report"]["question_scores"]} == {
            question.question_id for question in HANDOFF_QUESTIONS
        }
