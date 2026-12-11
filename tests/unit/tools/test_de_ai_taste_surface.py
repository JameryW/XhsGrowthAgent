"""Opt-in surface scrubber wiring inside ``polish_copy`` (ledger #109/#115)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.tools.content.de_ai_taste import polish_copy


@pytest.mark.asyncio
async def test_surface_gate_off_keeps_output_shape(monkeypatch) -> None:
    monkeypatch.delenv("XHS_SURFACE_PRINT", raising=False)

    out = await polish_copy(
        selected_title="**标题**",
        body_text="**重点**——这是关键",
        use_llm=False,
    )

    assert "**重点**" in out["body_text"]
    assert "——" in out["body_text"]
    assert "surface_before" not in out
    assert "surface_after" not in out
    assert "surface_changes" not in out


@pytest.mark.asyncio
async def test_surface_gate_on_scrubs_algorithmic_result(monkeypatch) -> None:
    monkeypatch.setenv("XHS_SURFACE_PRINT", "1")

    out = await polish_copy(
        selected_title="**标题**",
        body_text="**重点**——这是关键...",
        use_llm=False,
    )

    assert out["selected_title"] == "标题"
    assert "**" not in out["body_text"]
    assert "——" not in out["body_text"]
    assert "这是关键" in out["body_text"]
    assert out["surface_before"]["checked"] is True
    assert out["surface_after"]["checked"] is True
    assert out["surface_before"]["markdown"]["bold"] == 2
    assert out["surface_after"]["markdown"]["bold"] == 0
    assert out["surface_fingerprint_delta"] >= 0
    assert out["surface_changes"]
    assert out["polished"] is True


@pytest.mark.asyncio
async def test_surface_gate_on_scrubs_llm_result_and_adds_constraints(monkeypatch) -> None:
    monkeypatch.setenv("XHS_SURFACE_PRINT", "1")
    llm_result = {
        "selected_title": "**川西自驾**",
        "body_text": "**重点**——折多山已经下雪",
        "cta": "",
        "tone": "口语",
        "changes": ["去掉套话"],
        "ai_signals_found": [],
        "polished": True,
    }
    mock_service = MagicMock()
    mock_service.enrich_with_llm = AsyncMock(return_value=llm_result)

    with (
        patch("backend.tools.content.de_ai_taste._load_prompt", return_value={"system": "x"}),
        patch("backend.tools.content.de_ai_taste.get_llm_service", return_value=mock_service),
    ):
        out = await polish_copy(
            selected_title="**原标题**",
            body_text="**原正文**",
            use_llm=True,
        )

    assert out["method"] == "llm"
    assert out["selected_title"] == "川西自驾"
    assert "**" not in out["body_text"]
    assert "——" not in out["body_text"]
    assert out["surface_after"]["fingerprint"] < out["surface_before"]["fingerprint"]

    hints = mock_service.enrich_with_llm.await_args.kwargs["input_data"]["revision_hints"]
    assert "排版指纹约束" in hints
