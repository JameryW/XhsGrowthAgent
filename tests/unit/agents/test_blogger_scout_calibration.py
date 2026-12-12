"""Blogger-scout wiring for the synthetic-audience calibration (ledger #118)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from backend.agents.blogger_scout import BloggerScoutAgent
from backend.services.audience_calibration import AUDIENCE_CALIBRATION_ENV
from backend.state.enums import WorkflowMode, WorkflowPhase


def _state() -> dict[str, Any]:
    return {
        "account_id": "acct-1",
        "niche": "母婴",
        "workflow_mode": WorkflowMode.TREND,
        "phase": WorkflowPhase.CREATING,
        "trend_data": {"trending_keywords": ["辅食"]},
        "blogger_candidate_limit": 2,
    }


def _note(rate: float) -> SimpleNamespace:
    return SimpleNamespace(views=100, likes=int(rate * 100), collects=0, comments=0)


@pytest.mark.asyncio
async def test_switch_off_keeps_the_result_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(AUDIENCE_CALIBRATION_ENV, raising=False)
    agent = BloggerScoutAgent()
    result = {"blogger_candidates": [{"user_id": "mock_1"}]}

    with patch.object(agent, "_load_real_notes", new_callable=AsyncMock) as load:
        out = await agent._with_calibration(_state(), result)

    assert out is result
    assert "blogger_calibration" not in out
    load.assert_not_awaited()


@pytest.mark.asyncio
async def test_enough_history_marks_candidates_calibrated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(AUDIENCE_CALIBRATION_ENV, "1")
    agent = BloggerScoutAgent()
    result = {"blogger_candidates": [{"user_id": "mock_1", "nickname": "A"}]}

    with patch.object(
        agent, "_load_real_notes", new_callable=AsyncMock, return_value=[_note(0.1)] * 14
    ):
        out = await agent._with_calibration(_state(), result)

    assert out["blogger_calibration"]["calibrated"] is True
    assert out["blogger_candidates"][0]["synthetic"] is True
    assert out["blogger_candidates"][0]["calibration"] == "mock_calibrated"
    assert "synthetic" not in result["blogger_candidates"][0]


@pytest.mark.asyncio
async def test_insufficient_history_marks_uncalibrated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AUDIENCE_CALIBRATION_ENV, "1")
    agent = BloggerScoutAgent()

    with patch.object(
        agent, "_load_real_notes", new_callable=AsyncMock, return_value=[_note(0.1)] * 3
    ):
        out = await agent._with_calibration(
            _state(), {"blogger_candidates": [{"user_id": "mock_1"}]}
        )

    assert out["blogger_calibration"]["calibrated"] is False
    assert out["blogger_calibration"]["reason"] == "insufficient_history"
    assert out["blogger_candidates"][0]["calibration"] == "mock_uncalibrated"


@pytest.mark.asyncio
async def test_execute_routes_through_calibration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AUDIENCE_CALIBRATION_ENV, "1")
    agent = BloggerScoutAgent()
    generated = {"blogger_candidates": [{"user_id": "mock_1"}], "phase": WorkflowPhase.CREATING}

    with (
        patch.object(
            agent, "_generate_mock_candidates", new_callable=AsyncMock, return_value=generated
        ),
        patch.object(
            agent, "_load_real_notes", new_callable=AsyncMock, return_value=[_note(0.1)] * 14
        ),
    ):
        out = await agent.execute(_state(), store=AsyncMock())

    assert out["blogger_calibration"]["calibrated"] is True
    assert out["blogger_candidates"][0]["synthetic"] is True
    assert out["phase"] == WorkflowPhase.CREATING


@pytest.mark.asyncio
async def test_database_failure_is_uncalibrated_not_a_crash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(AUDIENCE_CALIBRATION_ENV, "1")
    agent = BloggerScoutAgent()

    async def _boom(*args: Any, **kwargs: Any) -> list[Any]:
        raise RuntimeError("db down")

    with patch("backend.db.creator_stats.list_note_stats", _boom):
        notes = await agent._load_real_notes("acct-1")

    assert notes == []
