"""Pre-commit memory conflict scan (ledger #92, deterministic Pulse subset)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from backend.services.memory_chain import FactRecord
from backend.services.streaming_memory import (
    PULSE_MEMORY_ENV,
    forbidden_terms,
    pulse_memory_enabled,
    scan_draft_for_conflicts,
    scan_pulse_memory,
)


def _state(body: str) -> dict:
    return {
        "account_id": "acct",
        "copy_content": {"selected_title": "标题", "body_text": body},
    }


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(PULSE_MEMORY_ENV, raising=False)

    assert pulse_memory_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(PULSE_MEMORY_ENV, value)

    assert pulse_memory_enabled() is True


def test_forbidden_terms_extracts_the_noun_phrase() -> None:
    assert forbidden_terms("禁止使用荧光绿封面") == ("荧光绿封面",)
    assert forbidden_terms("不要提竞品名；避免夸张标题") == ("竞品名", "夸张标题")


def test_scan_flags_a_matching_prohibition() -> None:
    facts = [{"fact_id": "rule:1", "text": "禁止使用荧光绿封面"}]

    found = scan_draft_for_conflicts("这次用了荧光绿封面，很亮", facts)

    assert len(found) == 1
    assert found[0]["fact_id"] == "rule:1"
    assert found[0]["matched"] == "荧光绿封面"
    assert found[0]["severity"] == "high"


def test_scan_ignores_unrelated_copy_and_facts() -> None:
    facts = [{"fact_id": "rule:1", "text": "禁止使用荧光绿封面"}]

    assert scan_draft_for_conflicts("这次用米白封面", facts) == []


@pytest.mark.asyncio
async def test_scan_reads_the_live_fact_chain(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(PULSE_MEMORY_ENV, "1")
    records = [
        FactRecord("rule:1", "禁止使用荧光绿封面"),
        FactRecord("rule:2", "不要提竞品名"),
    ]

    with patch(
        "backend.services.memory_chain.load_fact_records",
        new_callable=AsyncMock,
        return_value=records,
    ):
        result = await scan_pulse_memory(_state("这次用了荧光绿封面"), object())

    assert result["checked"] is True
    assert result["fact_count"] == 2
    assert [item["matched"] for item in result["interventions"]] == ["荧光绿封面"]


@pytest.mark.asyncio
async def test_switch_off_does_not_read_the_store(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(PULSE_MEMORY_ENV, raising=False)

    with patch("backend.services.memory_chain.load_fact_records", new_callable=AsyncMock) as load:
        result = await scan_pulse_memory(_state("任何内容"), object())

    assert result == {"checked": False, "interventions": []}
    load.assert_not_awaited()


@pytest.mark.asyncio
async def test_store_failure_is_reported_not_raised(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(PULSE_MEMORY_ENV, "1")

    with patch(
        "backend.services.memory_chain.load_fact_records",
        new_callable=AsyncMock,
        side_effect=RuntimeError("db down"),
    ):
        result = await scan_pulse_memory(_state("任何内容"), object())

    assert result["checked"] is True
    assert result["interventions"] == []
    assert "db down" in result["error"]
