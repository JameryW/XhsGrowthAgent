"""Fact-chain reasoning state (ledger #100)."""

from __future__ import annotations

from backend.services.memory_chain import (
    FactRecord,
    reasoning_state_for_records,
)


def test_superseded_fact_is_masked_and_replacement_activated() -> None:
    old = FactRecord("price:old", "川西包车 300/天")
    new = FactRecord("price:new", "川西包车 400/天", supersedes="price:old")

    state = reasoning_state_for_records([old, new])

    assert state.activated == ("price:new",)
    assert state.masked == ("price:old",)
    rendered = state.render()
    assert "400" in rendered
    assert "屏蔽" in rendered


def test_chain_with_mixed_live_and_replaced_facts() -> None:
    first = FactRecord("rule:a", "免押金")
    second = FactRecord("rule:b", "免押金+保险", supersedes="rule:a")
    live = FactRecord("rule:c", "其它规则")

    state = reasoning_state_for_records([first, live, second])

    assert "rule:b" in state.activated
    assert "rule:a" in state.masked
    assert "rule:c" in state.activated


def test_empty_chain_has_empty_state() -> None:
    state = reasoning_state_for_records([])

    assert state.activated == ()
    assert state.masked == ()
    assert "激活：无" in state.render()
