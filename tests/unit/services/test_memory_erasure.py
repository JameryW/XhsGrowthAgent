"""MemCut production erasure (#53) — closure semantics against a real store."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from langgraph.store.memory import InMemoryStore

from backend.db.workflow_events import append_events, list_events
from backend.memory.store import MemoryManager, memory_record_key
from backend.services.memory_erasure import (
    erase_account,
    erase_workflow_turn,
    list_account_memory_records,
    memory_store_of,
)

ACCOUNT = "acc-1"


def _put(store: InMemoryStore, ns: str, key: str, **value: object) -> None:
    store.put(("accounts", ACCOUNT, ns), key, value)


def _put_fact_chain(store: InMemoryStore, key: str, rows: list[dict[str, object]]) -> None:
    store.put(("accounts", ACCOUNT, "fact_chain"), key, {"records": rows})


def _lineage(store: InMemoryStore, ns: str, key: str) -> list[str]:
    item = store.get(("accounts", ACCOUNT, ns), key)
    assert item is not None
    return list(item.value.get("source_turn_ids") or [])


class TestTurnClosure:
    async def test_deletes_only_the_closed_set_and_its_artifacts(self) -> None:
        store = InMemoryStore()
        _put(store, "performance_insights", "a", insight="turn one", source_turn_ids=["t1"])
        _put(store, "performance_insights", "b", insight="turn two", source_turn_ids=["t2"])
        _put(store, "performance_insights", "legacy", insight="no lineage")
        store.put(("artifacts", "t1", "copy_content"), "latest", {"body": "secret"})
        store.put(("artifacts", "t2", "copy_content"), "latest", {"body": "other"})

        report = await erase_workflow_turn(
            account_id=ACCOUNT,
            thread_id="t1",
            store=store,
        )

        assert report.deleted_memory_records == ("performance_insights/a",)
        assert report.retained_memory_records == (
            "performance_insights/b",
            "performance_insights/legacy",
        )
        assert report.deleted_artifacts == 1
        assert report.residual_recovery_rate == 0.0
        assert store.get(("accounts", ACCOUNT, "performance_insights"), "a") is None
        assert store.get(("accounts", ACCOUNT, "performance_insights"), "b") is not None
        assert store.get(("accounts", ACCOUNT, "performance_insights"), "legacy") is not None
        assert store.get(("artifacts", "t1", "copy_content"), "latest") is None
        assert store.get(("artifacts", "t2", "copy_content"), "latest") is not None

    async def test_expands_to_records_of_turns_referenced_by_a_deleted_record(self) -> None:
        store = InMemoryStore()
        _put(store, "performance_insights", "a", insight="a", source_turn_ids=["t1", "t9"])
        _put(store, "performance_insights", "b", insight="b", source_turn_ids=["t9"])
        _put(store, "performance_insights", "c", insight="c", source_turn_ids=["t2"])

        report = await erase_workflow_turn(account_id=ACCOUNT, thread_id="t1", store=store)

        assert report.deleted_memory_records == (
            "performance_insights/a",
            "performance_insights/b",
        )
        assert report.expanded_turns == ("t9",)
        assert store.get(("accounts", ACCOUNT, "performance_insights"), "c") is not None

    async def test_legacy_record_without_lineage_survives_a_turn_delete(self) -> None:
        """No evidence links it to this turn; deleting it would over-delete."""
        store = InMemoryStore()
        _put(store, "strategy_notes", "legacy", note="old rule")

        report = await erase_workflow_turn(account_id=ACCOUNT, thread_id="t1", store=store)

        assert report.deleted_memory_records == ()
        assert report.retained_memory_records == ("strategy_notes/legacy",)
        assert store.get(("accounts", ACCOUNT, "strategy_notes"), "legacy") is not None

    async def test_fact_chain_rewrites_only_contaminated_nested_rows(self) -> None:
        store = InMemoryStore()
        _put_fact_chain(
            store,
            "records",
            [
                {"fact_id": "fact:t1", "text": "from t1", "source_turn_ids": ["t1"]},
                {"fact_id": "fact:t2", "text": "from t2", "source_turn_ids": ["t2"]},
                {"fact_id": "fact:legacy", "text": "no lineage"},
            ],
        )

        report = await erase_workflow_turn(account_id=ACCOUNT, thread_id="t1", store=store)

        assert report.deleted_memory_records == ("fact_chain/fact:t1",)
        item = store.get(("accounts", ACCOUNT, "fact_chain"), "records")
        assert item is not None
        rows = item.value["records"]
        assert [row["fact_id"] for row in rows] == ["fact:t2", "fact:legacy"]

    async def test_fact_chain_item_is_deleted_when_every_row_is_contaminated(self) -> None:
        store = InMemoryStore()
        _put_fact_chain(
            store,
            "records",
            [{"fact_id": "fact:t1", "text": "from t1", "source_turn_ids": ["t1"]}],
        )

        await erase_workflow_turn(account_id=ACCOUNT, thread_id="t1", store=store)

        assert store.get(("accounts", ACCOUNT, "fact_chain"), "records") is None

    async def test_purges_events_and_history_file_for_the_turn(self, tmp_path: Path) -> None:
        store = InMemoryStore()
        await append_events("t1", [{"kind": "node", "node": "publisher"}])
        await append_events("t2", [{"kind": "node", "node": "publisher"}])
        history_dir = tmp_path / "history"
        history_dir.mkdir()
        (history_dir / "t1.json").write_text("{}", encoding="utf-8")

        report = await erase_workflow_turn(
            account_id=ACCOUNT, thread_id="t1", store=store, history_dir=history_dir
        )

        assert report.deleted_events == 1
        assert report.history_files_removed == 1
        assert await list_events("t1") == []
        assert len(await list_events("t2")) == 1
        assert not (history_dir / "t1.json").exists()

    async def test_warns_when_the_store_is_unavailable(self) -> None:
        report = await erase_workflow_turn(account_id=ACCOUNT, thread_id="t1", store=None)

        assert report.complete is False
        assert "memory_store_unavailable" in report.warnings


class TestAccountSweep:
    async def test_removes_legacy_rows_and_all_thread_artifacts(self, monkeypatch) -> None:
        store = InMemoryStore()
        _put(store, "performance_insights", "a", insight="a", source_turn_ids=["t1"])
        _put(store, "performance_insights", "legacy", insight="no lineage")
        _put(store, "free_drafts", "draft-1", title="draft")
        store.put(("accounts", "other", "performance_insights"), "x", {"insight": "keep"})
        store.put(("artifacts", "t1", "copy_content"), "latest", {"body": "secret"})
        # A thread whose workflow row was already deleted before this contract:
        # the artifact namespace is the only remaining owner link.
        store.put(("artifacts", "xhs_acc-1_deadbeef", "copy_content"), "latest", {"body": "old"})

        monkeypatch.setattr(
            "backend.db.erasure.list_thread_ids_for_account",
            AsyncMock(return_value=["t1"]),
        )

        report = await erase_account(account_id=ACCOUNT, store=store)

        assert report.mode == "account_sweep"
        assert report.turn_ids == ("t1", "xhs_acc-1_deadbeef")
        assert report.deleted_artifacts == 2
        assert set(report.deleted_memory_records) == {
            "free_drafts/draft-1",
            "performance_insights/a",
            "performance_insights/legacy",
        }
        # Nothing under this account survives; another account is untouched.
        assert await list_account_memory_records(store, ACCOUNT) == []
        assert store.get(("accounts", "other", "performance_insights"), "x") is not None
        assert store.get(("artifacts", "t1", "copy_content"), "latest") is None

    async def test_reports_store_unavailable_without_failing(self) -> None:
        report = await erase_account(account_id=ACCOUNT, store=None)

        assert report.complete is False
        assert "memory_store_unavailable" in report.warnings

    async def test_purges_the_optional_hy_memory_bank(self, monkeypatch) -> None:
        class FakeBridge:
            enabled = True

            def __init__(self) -> None:
                self.rows = [{"memory_id": "m1"}, {"memory_id": "m2"}]

            async def list_memories(self, *, account_id: str, limit: int = 50):
                assert account_id == ACCOUNT
                return list(self.rows[:limit])

            async def forget(self, memory_id: str) -> bool:
                self.rows = [row for row in self.rows if row["memory_id"] != memory_id]
                return True

        import backend.memory.hy.bridge as bridge_module

        monkeypatch.setattr(bridge_module, "_bridge", FakeBridge())

        report = await erase_account(account_id=ACCOUNT, store=None)

        assert report.deleted_external_memories == 2
        assert report.warnings == ("memory_store_unavailable",)

    async def test_hy_memory_that_cannot_be_deleted_marks_the_erasure_incomplete(
        self, monkeypatch
    ) -> None:
        class StubbornBridge:
            enabled = True

            async def list_memories(self, *, account_id: str, limit: int = 50):
                return [{"memory_id": "m1"}]

            async def forget(self, memory_id: str) -> bool:
                return False

        import backend.memory.hy.bridge as bridge_module

        monkeypatch.setattr(bridge_module, "_bridge", StubbornBridge())

        report = await erase_account(account_id=ACCOUNT, store=None)

        assert report.deleted_external_memories == 0
        assert "hy_memory_delete_failed" in report.warnings
        assert report.complete is False


class TestStoreProjection:
    async def test_projects_lineage_and_text_for_every_namespace(self) -> None:
        store = InMemoryStore()
        _put(store, "performance_insights", "a", insight="hello", source_turn_ids=["t2", "t1"])
        _put(store, "audience_preferences", "b", preference="prefers video")

        records = {
            item.record.record_id: item.record
            for item in await list_account_memory_records(store, ACCOUNT)
        }

        assert records["performance_insights/a"].source_turn_ids == ("t1", "t2")
        assert records["performance_insights/a"].text == "hello"
        assert records["audience_preferences/b"].source_turn_ids == ()


class TestStoreBoundary:
    def test_rejects_test_doubles(self) -> None:
        assert memory_store_of(MagicMock()) is None
        assert memory_store_of(None) is None

    def test_accepts_a_real_store(self) -> None:
        store = InMemoryStore()
        graph = MagicMock()
        graph.store = store
        assert memory_store_of(graph) is store


class TestLineageWritePath:
    async def test_store_insight_stamps_and_unions_lineage(self) -> None:
        store = InMemoryStore()
        manager = MemoryManager(ACCOUNT)
        key = memory_record_key("insight", "same text")

        await manager.store_insight(store, "same text", {"post_id": "p"}, source_turn_ids=["t1"])
        assert _lineage(store, "performance_insights", key) == ["t1"]

        await manager.store_insight(store, "same text", {"post_id": "p"}, source_turn_ids=["t2"])
        assert _lineage(store, "performance_insights", key) == ["t1", "t2"]

    async def test_store_insight_without_lineage_keeps_the_exact_legacy_value(self) -> None:
        store = InMemoryStore()
        manager = MemoryManager(ACCOUNT)
        key = memory_record_key("insight", "plain")

        await manager.store_insight(store, "plain", {"post_id": "p"})

        item = store.get(manager.insights_ns, key)
        assert item is not None
        assert item.value == {"insight": "plain", "post_id": "p"}

    async def test_content_record_carries_lineage(self) -> None:
        store = InMemoryStore()
        manager = MemoryManager(ACCOUNT)

        await manager.store_content_record(store, "post-1", {"title": "x"}, source_turn_ids=["t1"])

        item = store.get(manager.content_history_ns, "post-1")
        assert item is not None
        assert item.value["source_turn_ids"] == ["t1"]


@pytest.mark.parametrize("container", ["records", "hypotheses"])
def test_container_names_are_stable(container: str) -> None:
    """The memory-chain container contract is pinned by the erasure rewrite."""
    from backend.services.memory_erasure import _CONTAINER_KEYS

    assert container in _CONTAINER_KEYS.values()
