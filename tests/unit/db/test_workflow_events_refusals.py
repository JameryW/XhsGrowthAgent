"""Recent publish-refusal counts over the event log (ops view)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from backend.db.workflow_events import (
    _reset_memory_store,
    append_events,
    count_recent_publish_refusals,
)


@pytest.fixture(autouse=True)
def _memory_store(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("backend.db.workflow_events.is_pool_ready", lambda: False)
    _reset_memory_store()
    yield
    _reset_memory_store()


def _ts(hours_ago: float) -> str:
    return (datetime.now(UTC) - timedelta(hours=hours_ago)).isoformat()


@pytest.mark.asyncio
async def test_counts_reasons_inside_the_window() -> None:
    await append_events(
        "t1",
        [
            {"kind": "publish_refused", "reason": "jev_gate_blocked", "timestamp": _ts(1)},
            {"kind": "publish_refused", "reason": "jev_gate_blocked", "timestamp": _ts(2)},
            {"kind": "publish_refused", "reason": "matrix_collision", "timestamp": _ts(3)},
            {
                "kind": "publish_refused",
                "reason": "claim_challenge_unresolved",
                "timestamp": _ts(48),
            },
        ],
    )

    counts = await count_recent_publish_refusals(window_hours=24)

    assert counts == {"jev_gate_blocked": 2, "matrix_collision": 1}


@pytest.mark.asyncio
async def test_ignores_other_event_kinds() -> None:
    await append_events(
        "t1",
        [
            {"kind": "publish_blocked", "reason": "should_not_count", "timestamp": _ts(1)},
            {"kind": "node", "reason": "should_not_count", "timestamp": _ts(1)},
        ],
    )

    assert await count_recent_publish_refusals(window_hours=24) == {}


@pytest.mark.asyncio
async def test_missing_reason_counts_as_unknown() -> None:
    await append_events("t1", [{"kind": "publish_refused", "timestamp": _ts(1)}])

    assert await count_recent_publish_refusals(window_hours=24) == {"unknown": 1}


@pytest.mark.asyncio
async def test_empty_store_is_empty_mapping() -> None:
    assert await count_recent_publish_refusals(window_hours=24) == {}
