"""Scene-scoped visual reference memory (ledger #64 subset)."""

from __future__ import annotations

import pytest
from langgraph.store.memory import InMemoryStore

from backend.services.visual_reference_memory import (
    MAX_REFERENCES,
    SCOPE_MEMORY_ENV,
    format_visual_references,
    recall_visual_references,
    record_visual_reference,
    scope_memory_enabled,
)


def _plan(*, cover: str, style: str = "minimalist", layout: str = "grid") -> dict:
    return {
        "cover_prompt": cover,
        "layout_type": layout,
        "style": style,
        "color_palette": ["#F5E6D3", "#2B2B2B"],
        "image_prompts": ["路线图", "实景拼图"],
    }


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(SCOPE_MEMORY_ENV, raising=False)

    assert scope_memory_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "YES", "on"])
def test_truthy_values_enable(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(SCOPE_MEMORY_ENV, value)

    assert scope_memory_enabled() is True


@pytest.mark.asyncio
async def test_switch_off_does_not_touch_the_store(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(SCOPE_MEMORY_ENV, raising=False)
    store = InMemoryStore()

    assert (
        await record_visual_reference(
            store, "acc", _plan(cover="封面"), scene="travel", topic="川西"
        )
        is None
    )
    assert await recall_visual_references(store, "acc", scene="travel", query="川西") == []


@pytest.mark.asyncio
async def test_recall_returns_the_matching_scene_reference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(SCOPE_MEMORY_ENV, "1")
    store = InMemoryStore()
    await record_visual_reference(
        store,
        "acc",
        _plan(cover="川西自驾封面，路线大字"),
        scene="travel",
        topic="川西 7 天自驾攻略",
    )
    await record_visual_reference(
        store,
        "acc",
        _plan(cover="美食特写封面"),
        scene="food",
        topic="成都美食攻略",
    )

    travel = await recall_visual_references(store, "acc", scene="travel", query="川西 7 天自驾攻略")
    food = await recall_visual_references(store, "acc", scene="food", query="成都美食")

    assert [item["cover_prompt"] for item in travel] == ["川西自驾封面，路线大字"]
    assert [item["cover_prompt"] for item in food] == ["美食特写封面"]
    assert "川西 7 天自驾攻略" in format_visual_references(travel)


@pytest.mark.asyncio
async def test_references_are_deduped_and_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(SCOPE_MEMORY_ENV, "1")
    store = InMemoryStore()
    plan = _plan(cover="同一封面")
    await record_visual_reference(store, "acc", plan, scene="travel", topic="同题")
    await record_visual_reference(store, "acc", plan, scene="travel", topic="同题")
    for index in range(MAX_REFERENCES + 5):
        await record_visual_reference(
            store,
            "acc",
            _plan(cover=f"封面{index}"),
            scene="travel",
            topic=f"题{index}",
        )

    item = await store.aget(("accounts", "acc", "visual_references"), "references")
    rows = item.value["references"]

    assert len(rows) == MAX_REFERENCES
    assert len({row["fingerprint"] for row in rows}) == MAX_REFERENCES


def test_empty_reference_list_formats_to_empty() -> None:
    assert format_visual_references([]) == ""
