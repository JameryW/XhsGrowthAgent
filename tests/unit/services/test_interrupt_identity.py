"""Stable interrupt correlation identity for human review (ledger #108 subset)."""

from __future__ import annotations

from backend.services.interrupt_identity import review_interrupt_context


def _state(body: str = "正文", phase: str = "reviewing") -> dict:
    return {
        "thread_id": "t1",
        "session_id": "s1",
        "phase": phase,
        "copy_content": {"selected_title": "标题", "body_text": body, "hashtags": []},
    }


def test_context_pair_is_deterministic() -> None:
    first = review_interrupt_context(thread_id="t1", state=_state())
    second = review_interrupt_context(thread_id="t1", state=_state())

    assert first == second
    assert first["task_id"] == "t1"
    assert first["context_id"]


def test_context_changes_when_copy_or_phase_changes() -> None:
    base = review_interrupt_context(thread_id="t1", state=_state())
    edited = review_interrupt_context(thread_id="t1", state=_state(body="改过的正文"))
    other_phase = review_interrupt_context(thread_id="t1", state=_state(phase="publishing"))

    assert edited["context_id"] != base["context_id"]
    assert other_phase["context_id"] != base["context_id"]
    assert edited["task_id"] == base["task_id"]


def test_task_id_falls_back_to_state_thread() -> None:
    state = _state()
    state.pop("session_id")

    context = review_interrupt_context(thread_id="", state=state)

    assert context["task_id"] == "t1"
