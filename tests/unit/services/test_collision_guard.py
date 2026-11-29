"""Cross-account matrix collision guard (#38): ledger projection and findings."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from langgraph.store.memory import InMemoryStore

from backend.services import collision_guard
from backend.services.collision_guard import (
    build_candidate,
    collision_guard_enabled,
    evaluate_matrix_collisions,
    load_matrix_ledger,
)
from backend.services.visibility_contracts import NoteFingerprint

CLEAN_COPY = {
    "selected_title": "川西自驾 7 天",
    "body_text": "折多山、鱼子西和新都桥的路线与住宿都整理好了。",
}
SAME_COPY = {
    "selected_title": "川西自驾 7 天",
    "body_text": "折多山、鱼子西和新都桥的路线与住宿都整理好了。",
}
OTHER_COPY = {
    "selected_title": "城市咖啡馆探店",
    "body_text": "这家手冲的果酸很干净，下午三点后光线最好。",
}


def _state(copy: dict[str, Any] | None = None, **overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "account_id": "acct-main",
        "thread_id": "xhs_acct-main_aaaaaaaa",
        "copy_content": dict(copy or CLEAN_COPY),
        "visual_plan": {"style": "minimal"},
    }
    base.update(overrides)
    return base


def _history(store: InMemoryStore, account: str, key: str, **value: Any) -> None:
    store.put(("accounts", account, "content_history"), key, value)


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(collision_guard.COLLISION_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(collision_guard.COLLISION_ENV, "1")


class TestSwitch:
    async def test_defaults_off(self) -> None:
        assert collision_guard_enabled() is False
        report = await evaluate_matrix_collisions(_state(), InMemoryStore())
        assert report.checked is False
        assert report.blocked is False


class TestCandidate:
    def test_projects_final_copy_and_template(self) -> None:
        candidate = build_candidate(_state(), now=datetime(2026, 11, 29, tzinfo=UTC))

        assert candidate is not None
        assert candidate.account_id == "acct-main"
        assert candidate.title == CLEAN_COPY["selected_title"]
        assert candidate.body == CLEAN_COPY["body_text"]
        assert candidate.visual_template == "minimal"
        assert candidate.published_at.startswith("2026-11-29")

    def test_blank_copy_has_no_candidate(self) -> None:
        assert build_candidate(_state({"selected_title": "", "body_text": ""})) is None


class TestLedger:
    async def test_reads_other_accounts_and_skips_the_candidate(self) -> None:
        store = InMemoryStore()
        _history(
            store,
            "acct-other",
            "post-1",
            title="川西自驾 7 天",
            body_excerpt="折多山路线",
            style_id="minimal",
            published_at="2026-11-29T10:00:00+00:00",
        )
        _history(store, "acct-main", "post-2", title="自己的笔记")

        notes = await load_matrix_ledger(store, exclude_account="acct-main")

        assert [note.note_id for note in notes] == ["acct-other:post-1"]
        assert notes[0].visual_template == "minimal"

    async def test_missing_body_still_yields_a_title_fingerprint(self) -> None:
        store = InMemoryStore()
        _history(store, "acct-other", "post-1", title="只有标题")

        notes = await load_matrix_ledger(store)

        assert len(notes) == 1
        assert notes[0].body == ""


class TestEvaluation:
    async def test_same_note_on_another_account_is_blocking(self, switch_on: None) -> None:
        store = InMemoryStore()
        _history(
            store,
            "acct-other",
            "post-1",
            title=SAME_COPY["selected_title"],
            body_excerpt=SAME_COPY["body_text"],
            style_id="minimal",
            published_at=datetime.now(UTC).isoformat(),
        )

        report = await evaluate_matrix_collisions(_state(), store)

        assert report.checked is True
        assert report.blocked is True
        assert report.blocking_findings
        assert "topic_similarity" in report.blocking_findings[0].reasons

    async def test_different_note_is_not_blocked(self, switch_on: None) -> None:
        store = InMemoryStore()
        _history(
            store,
            "acct-other",
            "post-1",
            title=OTHER_COPY["selected_title"],
            body_excerpt=OTHER_COPY["body_text"],
            style_id="editorial",
            published_at=(datetime.now(UTC) - timedelta(hours=20)).isoformat(),
        )

        report = await evaluate_matrix_collisions(_state(), store)

        assert report.blocked is False
        assert report.ledger_size == 1

    async def test_schedule_only_finding_is_reported_but_not_blocking(
        self, switch_on: None
    ) -> None:
        store = InMemoryStore()
        _history(
            store,
            "acct-other",
            "post-1",
            title=OTHER_COPY["selected_title"],
            body_excerpt=OTHER_COPY["body_text"],
            style_id="editorial",
            published_at=(datetime.now(UTC) - timedelta(hours=1)).isoformat(),
        )

        report = await evaluate_matrix_collisions(_state(), store)

        assert report.blocked is False
        assert any("schedule_too_close" in finding.reasons for finding in report.findings)

    async def test_same_account_is_ignored(self, switch_on: None) -> None:
        store = InMemoryStore()
        _history(
            store,
            "acct-main",
            "post-1",
            title=SAME_COPY["selected_title"],
            body_excerpt=SAME_COPY["body_text"],
            style_id="minimal",
            published_at=datetime.now(UTC).isoformat(),
        )

        report = await evaluate_matrix_collisions(_state(), store)

        assert report.blocked is False
        assert report.ledger_size == 0

    async def test_injected_ledger_bypasses_the_store(self, switch_on: None) -> None:
        ledger = [
            NoteFingerprint(
                note_id="other:post-1",
                account_id="acct-other",
                title=SAME_COPY["selected_title"],
                body=SAME_COPY["body_text"],
                visual_template="minimal",
                published_at=datetime.now(UTC).isoformat(),
            )
        ]

        report = await evaluate_matrix_collisions(_state(), InMemoryStore(), ledger=ledger)

        assert report.blocked is True
        assert report.ledger_size == 1

    async def test_blank_copy_is_checked_but_not_blocked(self, switch_on: None) -> None:
        report = await evaluate_matrix_collisions(
            _state({"selected_title": "", "body_text": ""}), InMemoryStore()
        )

        assert report.checked is True
        assert report.blocked is False
