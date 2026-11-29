"""VeriHarness consensus-claim challenge (#61): evidence-backed adjudication."""

from __future__ import annotations

from typing import Any

import pytest

from backend.services import claim_audit
from backend.services.claim_audit import (
    claim_audit_enabled,
    collect_claim_evidence,
    evaluate_variant_claims,
)

PRICE_COPY = "每天 500 元，含基础保险。"
POLICY_COPY = "旺季需提前 14 天订车。"


def _state(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"account_id": "acc-1"}
    base.update(overrides)
    return base


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(claim_audit.CLAIM_AUDIT_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(claim_audit.CLAIM_AUDIT_ENV, "1")


class TestSwitch:
    def test_defaults_off(self) -> None:
        assert claim_audit_enabled() is False
        report = evaluate_variant_claims(_state(content_versions=[{"body": PRICE_COPY}]))
        assert report.checked is False
        assert report.blocked is False
        assert report.as_dict()["checked"] is False


class TestConsensusChallenge:
    def test_unanimous_claim_without_evidence_is_blocked(self, switch_on: None) -> None:
        state = _state(
            content_versions=[
                {"title": "川西自驾", "body": PRICE_COPY},
                {"title": "川西自驾 7 天", "body": PRICE_COPY},
                {"title": "川西自驾攻略", "body": PRICE_COPY},
            ]
        )

        report = evaluate_variant_claims(state)

        assert report.checked is True
        assert report.blocked is True
        assert report.variant_count == 3
        assert report.consensus_unsupported == ("每天",)
        assert "每天" in report.unverified_claims

    def test_brief_text_can_support_the_claim(self, switch_on: None) -> None:
        state = _state(
            content_versions=[{"body": PRICE_COPY}, {"body": PRICE_COPY}],
            brief_content={"raw_text": "客户报价：每天 500 元，含基础保险。"},
        )

        report = evaluate_variant_claims(state)

        assert report.blocked is False
        assert report.evidence_count >= 1
        assert report.consensus_unsupported == ()

    def test_blogger_notes_count_as_evidence(self, switch_on: None) -> None:
        state = _state(
            content_versions=[{"body": POLICY_COPY}, {"body": POLICY_COPY}],
            blogger_notes=[{"title": "旺季订车", "body": "旺季需提前 14 天订车，否则没车。"}],
        )

        report = evaluate_variant_claims(state)

        assert report.blocked is False

    def test_disagreement_without_evidence_stays_unresolved(self, switch_on: None) -> None:
        state = _state(
            content_versions=[
                {"body": "每天 500 元"},
                {"body": "每天 600 元"},
            ]
        )

        report = evaluate_variant_claims(state)

        assert report.blocked is True
        assert report.disputed
        dispute = report.disputed[0]
        assert dispute.values == ("500", "600")
        assert dispute.resolved is False

    def test_disagreement_with_partial_evidence_is_resolved(self, switch_on: None) -> None:
        state = _state(
            content_versions=[
                {"body": "每天 500 元"},
                {"body": "每天 600 元"},
            ],
            brief_content={"raw_text": "确认报价每天 600 元"},
        )

        report = evaluate_variant_claims(state)

        assert report.blocked is False
        assert report.disputed[0].resolved is True
        assert report.disputed[0].resolution == "600"

    def test_copy_without_numeric_claims_is_clean(self, switch_on: None) -> None:
        state = _state(
            content_versions=[
                {"title": "川西自驾", "body": "路线和装备都整理好了。"},
                {"title": "川西自驾 7 天", "body": "路线和装备都整理好了。"},
            ]
        )

        report = evaluate_variant_claims(state)

        assert report.checked is True
        assert report.blocked is False
        assert report.unverified_claims == ()

    def test_incidental_numbers_outside_price_policy_scope_are_not_claims(
        self, switch_on: None
    ) -> None:
        """A repeated "7 天行程" is not the price/policy claim #61 targets."""
        state = _state(
            content_versions=[
                {"title": "川西自驾 7 天", "body": "7 天行程，路线和装备都整理好了。"},
                {"title": "川西自驾 7 天", "body": "7 天行程，路线和装备都整理好了。"},
            ]
        )

        report = evaluate_variant_claims(state)

        assert report.blocked is False
        assert report.consensus_unsupported == ()


class TestVariantSources:
    def test_selected_copy_is_audited_when_no_variants_are_stored(self, switch_on: None) -> None:
        state = _state(
            copy_content={"selected_title": "川西自驾", "body_text": PRICE_COPY},
        )

        report = evaluate_variant_claims(state)

        assert report.checked is True
        assert report.variant_count == 1
        assert report.blocked is True
        assert report.consensus_unsupported == ("每天",)

    def test_explicit_variants_override_state(self, switch_on: None) -> None:
        report = evaluate_variant_claims(
            _state(content_versions=[{"body": "每天 500 元"}] * 2),
            variants=[{"body": "每天 500 元"}],
            evidence=["每天 500 元"],
        )

        assert report.blocked is False
        assert report.variant_count == 1

    def test_explicit_empty_variants_are_not_backfilled_from_copy(self, switch_on: None) -> None:
        state = _state(
            copy_content={"selected_title": "川西自驾", "body_text": PRICE_COPY},
        )

        report = evaluate_variant_claims(state, variants=[])

        assert report.checked is True
        assert report.variant_count == 0
        assert report.blocked is False


class TestEvidenceCollection:
    def test_collects_brief_notes_trend_and_plan(self) -> None:
        state = _state(
            brief_content={
                "raw_text": "brief raw",
                "selling_points": ["卖点一"],
                "product_specs": ["规格一"],
            },
            blogger_notes=[{"title": "笔记标题", "body": "笔记正文", "hashtags": ["#话题"]}],
            trend_data={
                "hot_topics": [{"topic": "热门话题", "related_keywords": ["关键词"]}],
                "competitor_posts": [{"title": "竞品标题"}],
            },
            content_plan={"selected_topic": "选题", "key_points": ["要点"]},
        )

        evidence = collect_claim_evidence(state)

        for expected in (
            "brief raw",
            "卖点一",
            "规格一",
            "笔记标题",
            "笔记正文",
            "热门话题",
            "关键词",
            "竞品标题",
        ):
            assert expected in evidence
        # The plan is model output, not source material: accepting it would let
        # generated text support a generated claim.
        assert "选题" not in evidence
        assert "要点" not in evidence

    def test_empty_state_has_no_evidence(self) -> None:
        assert collect_claim_evidence(None) == ()

    def test_evidence_is_deduplicated(self) -> None:
        state = _state(
            blogger_notes=[{"title": "重复", "body": "重复"}],
            content_plan={"selected_topic": "重复"},
        )

        evidence = collect_claim_evidence(state)

        assert evidence.count("重复") == 1
