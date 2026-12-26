"""Placeholder MCP skills pinning contract (ledger #113)."""

from __future__ import annotations

import pytest

from backend.services.mcp_skills_pinning import (
    content_sha256,
    parse_skill_pins,
    pin_line,
    verify_skill,
)


def test_parse_pins_ignores_comments_and_blank_lines() -> None:
    digest = content_sha256("skill body")
    pins = parse_skill_pins(f"# comment\n\ntriage={digest.upper()}\n")

    assert pins == {"triage": digest}


def test_parse_pins_rejects_malformed_lines() -> None:
    with pytest.raises(ValueError):
        parse_skill_pins("missing-equals")
    with pytest.raises(ValueError):
        parse_skill_pins("name=too-short")
    with pytest.raises(ValueError):
        parse_skill_pins("name=" + "a" * 64 + "\nname=" + "b" * 64)


def test_pin_line_round_trips_through_verification() -> None:
    content = "规则一\n规则二"
    line = pin_line("triage", content)
    pins = parse_skill_pins(line)

    decision = verify_skill("triage", content, pins)

    assert decision.allowed is True
    assert decision.reason == "ok"
    assert decision.digest == content_sha256(content)


def test_changed_or_unlisted_skill_is_refused() -> None:
    content = "规则一"
    pins = parse_skill_pins(pin_line("triage", content))

    changed = verify_skill("triage", "规则一（被改写）", pins)
    unlisted = verify_skill("other", content, pins)

    assert changed.allowed is False
    assert changed.reason == "digest_mismatch"
    assert unlisted.allowed is False
    assert unlisted.reason == "not_pinned"


def test_bytes_and_unicode_are_hashed_stably() -> None:
    text = "小红书规则"
    assert content_sha256(text) == content_sha256(text.encode("utf-8"))
