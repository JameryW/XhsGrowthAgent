"""Brief analyzer wiring for the amortized clarification filter (ledger #98)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.agents.brief_analyzer import BriefAnalyzerAgent
from backend.services.amortized_questions import AMORTIZED_QUESTIONS_ENV

_QUESTIONS = [
    {"field": "target_audience", "question": "受众是谁？"},
    {"field": "shoot_date", "question": "哪天拍摄？"},
    {"field": "style_requirements", "question": "偏什么风格？"},
]


async def _clarify(agent: BriefAnalyzerAgent, questions: list[dict[str, object]]):
    with (
        patch.object(agent, "_compile_system_prompt", return_value=""),
        patch.object(agent, "_llm_structured", new_callable=AsyncMock, return_value=MagicMock()),
        patch(
            "backend.agents.brief_analyzer.normalize_brief_clarification",
            return_value=questions,
        ),
    ):
        return await agent._generate_clarification({}, "原始 brief", {"niche": "母婴"})


@pytest.mark.asyncio
async def test_switch_off_keeps_all_questions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(AMORTIZED_QUESTIONS_ENV, raising=False)

    out = await _clarify(BriefAnalyzerAgent(), _QUESTIONS)

    assert out["questions"] == _QUESTIONS
    assert out["resolved"] is False
    assert "deferred_question_count" not in out


@pytest.mark.asyncio
async def test_switch_on_filters_and_reports_deferred(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AMORTIZED_QUESTIONS_ENV, "1")

    out = await _clarify(BriefAnalyzerAgent(), _QUESTIONS)

    assert [item["field"] for item in out["questions"]] == [
        "target_audience",
        "style_requirements",
    ]
    assert out["deferred_question_count"] == 1
    assert all("amortized_voi" in item for item in out["questions"])
