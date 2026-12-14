"""Conflicting-evidence preservation across the scout handoff (ledger #105)."""

from __future__ import annotations

import pytest

from backend.services.conflicting_claims import (
    CONFLICT_CLAIMS_ENV,
    conflict_claims_enabled,
    detect_conflicting_claims,
    format_conflicts,
)


def _data(
    *,
    hot: str = "",
    web: str = "",
    competitor: str = "",
) -> dict:
    data: dict = {}
    if hot:
        data["hot_topics"] = [{"topic": hot}]
    if web:
        data["web_search"] = {"results": [{"title": web, "url": "https://a.example"}]}
    if competitor:
        data["competitor_analysis"] = {"summary": competitor}
    return data


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(CONFLICT_CLAIMS_ENV, raising=False)

    assert conflict_claims_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(CONFLICT_CLAIMS_ENV, value)

    assert conflict_claims_enabled() is True


def test_same_keyword_with_different_values_is_a_conflict() -> None:
    data = _data(
        web="川西包车押金 300 元",
        competitor="川西包车押金 500 元",
    )

    conflicts = detect_conflicting_claims(data)

    assert len(conflicts) == 1
    assert conflicts[0]["keyword"] == "押金"
    assert {claim["value"] for claim in conflicts[0]["claims"]} == {"300", "500"}


def test_same_value_is_not_a_conflict() -> None:
    data = _data(web="门票 120 元", competitor="门票 120 元")

    assert detect_conflicting_claims(data) == []


def test_single_source_is_not_a_conflict() -> None:
    data = _data(web="押金 300 元，价格 500 元")

    assert detect_conflicting_claims(data) == []


def test_free_vs_paid_deposit_is_a_conflict() -> None:
    data = _data(web="这家免押金", competitor="押金 300 元")

    conflicts = detect_conflicting_claims(data)

    assert len(conflicts) == 1
    assert {claim["value"] for claim in conflicts[0]["claims"]} == {"免", "300"}


def test_capped_at_the_limit() -> None:
    data = {
        "web_search": {
            "results": [
                {"title": "押金 100 元", "url": "https://a"},
                {"title": "押金 200 元", "url": "https://b"},
                {"title": "门票 10 元", "url": "https://c"},
                {"title": "门票 20 元", "url": "https://d"},
            ]
        }
    }

    assert len(detect_conflicting_claims(data, limit=1)) == 1


def test_format_lists_each_source() -> None:
    conflicts = detect_conflicting_claims(_data(web="押金 300 元", competitor="押金 500 元"))

    text = format_conflicts(conflicts)

    assert "冲突证据" in text
    assert "300" in text
    assert "500" in text
    assert "不得静默取一" in text
