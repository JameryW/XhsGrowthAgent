"""Publisher carries the approval-time obligation ledger onto publish_result."""

from __future__ import annotations

from typing import Any

from backend.agents.publisher import _with_pending_obligations


def _ledger() -> dict[str, Any]:
    return {
        "checked": True,
        "thread_id": "t",
        "account_id": "a",
        "pending": 1,
        "overdue": 0,
        "items": [{"obligation_id": "post_pinned_seed_comment", "status": "pending"}],
    }


def test_published_result_carries_the_ledger() -> None:
    result = _with_pending_obligations(
        {"status": "published", "post_id": "n-1"},
        {"publish_confirmation": {"pending_obligations": _ledger()}},
    )

    assert result["pending_obligations"]["pending"] == 1
    assert result["post_id"] == "n-1"


def test_unknown_result_still_owes_obligations() -> None:
    result = _with_pending_obligations(
        {"status": "unknown"},
        {"publish_confirmation": {"pending_obligations": _ledger()}},
    )

    assert "pending_obligations" in result


def test_failed_or_missing_ledger_adds_nothing() -> None:
    assert "pending_obligations" not in _with_pending_obligations(
        {"status": "failed"},
        {"publish_confirmation": {"pending_obligations": _ledger()}},
    )
    assert "pending_obligations" not in _with_pending_obligations(
        {"status": "published"}, {"publish_confirmation": {}}
    )
    assert "pending_obligations" not in _with_pending_obligations(
        {"status": "mock_published"}, {"publish_confirmation": {"pending_obligations": _ledger()}}
    )
