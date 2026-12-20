"""FactRecord raw-artifact lineage (ledger #107)."""

from __future__ import annotations

import pytest
from langgraph.store.memory import InMemoryStore

from backend.services.memory_chain import (
    FactRecord,
    current_facts,
    load_fact_records,
    record_observation,
    save_fact_records,
)


def test_fact_record_carries_the_raw_artifact_ref() -> None:
    record = FactRecord(
        "fact:1",
        "周末发布收藏更高",
        raw_artifact_ref="artifact://copy_content/latest",
        raw_artifact_thread_id="thread-123",
    )

    assert record.as_dict()["raw_artifact_ref"] == "artifact://copy_content/latest"
    assert record.as_dict()["raw_artifact_thread_id"] == "thread-123"


@pytest.mark.asyncio
async def test_save_and_load_preserves_the_ref() -> None:
    store = InMemoryStore()
    record = FactRecord(
        "fact:1",
        "价格 300",
        raw_artifact_ref="artifact://copy_content/abc",
        raw_artifact_thread_id="thread-123",
    )

    await save_fact_records(store, "acct", [record])
    loaded = await load_fact_records(store, "acct")

    assert loaded[0].raw_artifact_ref == "artifact://copy_content/abc"
    assert loaded[0].raw_artifact_thread_id == "thread-123"


@pytest.mark.asyncio
async def test_record_observation_stores_the_ref_in_the_fact_chain() -> None:
    store = InMemoryStore()

    await record_observation(
        store,
        "acct",
        observation="周末发布收藏更高",
        raw_artifact_ref="artifact://copy_content/latest",
        raw_artifact_thread_id="thread-123",
    )
    loaded = await load_fact_records(store, "acct")

    assert loaded[-1].raw_artifact_ref == "artifact://copy_content/latest"
    assert loaded[-1].raw_artifact_thread_id == "thread-123"


@pytest.mark.asyncio
async def test_current_facts_exposes_the_ref() -> None:
    store = InMemoryStore()
    await save_fact_records(
        store,
        "acct",
        [
            FactRecord(
                "fact:1",
                "价格 300",
                raw_artifact_ref="artifact://copy_content/abc",
                raw_artifact_thread_id="thread-123",
            )
        ],
    )

    facts = current_facts(await load_fact_records(store, "acct"))

    assert facts[0]["raw_artifact_ref"] == "artifact://copy_content/abc"
    assert facts[0]["raw_artifact_thread_id"] == "thread-123"


def test_current_facts_keep_provenance_fields() -> None:
    facts = current_facts(
        [
            FactRecord(
                "fact:1",
                "周末发布收藏更高",
                kind="insight",
                source="analyst",
                evidence_count=3,
            )
        ]
    )

    assert facts[0]["kind"] == "insight"
    assert facts[0]["source"] == "analyst"
    assert facts[0]["evidence_count"] == 3
