"""Bounded local instruction digest (ledger #96, deterministic subset)."""

from __future__ import annotations

import pytest

from backend.services.instruction_memory import (
    EPIC_MEMORY_ENV,
    MAX_BYTES,
    build_instruction_digest,
    epic_memory_enabled,
)
from backend.services.memory_chain import FactRecord


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(EPIC_MEMORY_ENV, raising=False)

    assert epic_memory_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(EPIC_MEMORY_ENV, value)

    assert epic_memory_enabled() is True


def test_empty_chain_has_no_digest() -> None:
    assert build_instruction_digest([]) == ""


def test_digest_orders_by_evidence_and_time_and_skips_superseded() -> None:
    records = [
        FactRecord("a", "甲" * 20, created_at="2026-01-01", evidence_count=1),
        FactRecord("b", "乙" * 20, created_at="2026-01-02", evidence_count=5),
        FactRecord("c", "丙" * 20, created_at="2026-02-01", evidence_count=5),
        FactRecord("old", "旧规则\n不该出现", evidence_count=3),
        FactRecord("new", "新规则\n保留", supersedes="old", evidence_count=2),
    ]

    digest = build_instruction_digest(records, max_chars=200)

    assert digest.startswith("## 长期指令")
    assert "丙" * 20 in digest
    assert "乙" * 20 in digest
    assert "旧规则" not in digest
    assert "新规则 保留" in digest
    assert digest.index("丙" * 20) < digest.index("乙" * 20)


def test_digest_respects_character_limit_and_reports_unexpanded() -> None:
    records = [
        FactRecord(f"f{index}", f"事实{index}" * 10, evidence_count=index) for index in range(20)
    ]

    digest = build_instruction_digest(records, max_chars=120)

    assert len(digest) <= 120
    assert "另有" in digest
    assert "条未展开" in digest


def test_digest_hard_caps_bytes() -> None:
    records = [FactRecord(f"f{index}", "事" * 200) for index in range(6000)]

    digest = build_instruction_digest(records, max_chars=10_000_000)

    assert len(digest.encode("utf-8")) <= MAX_BYTES


def test_tiny_limit_returns_no_digest() -> None:
    records = [FactRecord("f", "事实")]

    assert build_instruction_digest(records, max_chars=5) == ""
