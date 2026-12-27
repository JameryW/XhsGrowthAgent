"""Tests for publish EffectLedger subject attribution helper (M12)."""

from __future__ import annotations

from langgraph.store.memory import InMemoryStore

from backend.agents.publisher import PUBLISH_IDEMPOTENCY_NS, publish_effect_attribution
from backend.state.effects import EffectLedger


def test_attribution_is_absent_for_legacy_state() -> None:
    assert publish_effect_attribution({}) == {}
    assert publish_effect_attribution({"person_id": "  ", "channel_ids": []}) == {}
    assert publish_effect_attribution({"person_id": None, "channel_ids": "not-a-list"}) == {}


def test_attribution_uses_first_non_empty_channel() -> None:
    state = {"person_id": " person_1 ", "channel_ids": [" ", "ch_xhs", "ch_site"]}
    assert publish_effect_attribution(state) == {
        "person_id": "person_1",
        "channel_id": "ch_xhs",
    }
    assert publish_effect_attribution({"person_id": "p", "channel_ids": ("ch_1",)}) == {
        "person_id": "p",
        "channel_id": "ch_1",
    }


async def test_effect_ledger_begin_records_subject_attribution() -> None:
    store = InMemoryStore()
    state = {"person_id": "person_1", "channel_ids": ["ch_xhs"]}
    ledger = EffectLedger(store, PUBLISH_IDEMPOTENCY_NS)
    await ledger.begin(
        "publish_id_1",
        tool_name="publish",
        **publish_effect_attribution(state),
    )
    record = await ledger.get("publish_id_1")
    assert record is not None
    assert record.person_id == "person_1"
    assert record.channel_id == "ch_xhs"
    stored = record.to_store_dict()
    assert stored["person_id"] == "person_1"
    assert stored["channel_id"] == "ch_xhs"
