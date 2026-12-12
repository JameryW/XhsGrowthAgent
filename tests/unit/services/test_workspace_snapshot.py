"""Bounded workspace snapshot projection (ledger #83)."""

from __future__ import annotations

from types import SimpleNamespace

from backend.services.workspace_snapshot import snapshot_from_values


def _values(**overrides):
    base = {
        "draft_id": "draft-1",
        "evaluation_result": {"revision_hints": ["补一条价格依据", "标题再短一点"]},
        "pending_obligations": {
            "items": [
                {"label": "发布并置顶互动引导评论", "due_at": "2026-12-12T01:00:00Z"},
                {"label": "归档蒲公英回执", "due_at": ""},
            ]
        },
        "trend_data": {"competitors": [{"title": "A 家探店"}, {"title": "B 家探店"}]},
        "messages": [
            {"role": "user", "content": "帮我写一篇杭州咖啡馆的探店"},
            {"role": "assistant", "content": "好的，先看趋势候选"},
        ],
    }
    base.update(overrides)
    return base


class TestProjection:
    def test_empty_values_yield_an_empty_snapshot(self) -> None:
        snapshot = snapshot_from_values({})

        assert snapshot["state"].startswith("# Workspace state")
        assert snapshot["messages"] == []
        assert snapshot["counts"] == {
            "constraints": 0,
            "todos": 0,
            "messages": 0,
            "candidates": 0,
            "truncated": False,
        }

    def test_fields_come_from_the_stated_sources(self) -> None:
        snapshot = snapshot_from_values(_values())

        assert "active_draft_id: draft-1" in snapshot["state"]
        assert "补一条价格依据" in snapshot["state"]
        assert "发布并置顶互动引导评论（截止 2026-12-12T01:00:00Z）" in snapshot["state"]
        assert "A 家探店；B 家探店" in snapshot["state"]
        assert [turn["role"] for turn in snapshot["messages"]] == ["user", "assistant"]

    def test_constraints_dedupe_and_cap(self) -> None:
        hints = [f"提示 {index}" for index in range(8)] + ["提示 0"]

        snapshot = snapshot_from_values(_values(evaluation_result={"revision_hints": hints}))

        assert snapshot["counts"]["constraints"] == 5
        assert snapshot["state"].count("提示 ") == 5

    def test_missing_draft_falls_back_to_plan_version(self) -> None:
        snapshot = snapshot_from_values({"content_plan": {"version_id": "v-7"}, "messages": []})

        assert "active_draft_id: v-7" in snapshot["state"]

    def test_competitor_fallback_uses_analysis_text(self) -> None:
        snapshot = snapshot_from_values(
            {"trend_data": {"competitor_analysis": "同质化严重，前三都是探店合集"}, "messages": []}
        )

        assert "同质化严重" in snapshot["state"]

    def test_only_last_max_turns_are_kept(self) -> None:
        messages = [{"role": "user", "content": f"第 {index} 轮"} for index in range(10)]

        snapshot = snapshot_from_values(_values(messages=messages), max_turns=3)

        assert [turn["content"] for turn in snapshot["messages"]] == [
            "第 7 轮",
            "第 8 轮",
            "第 9 轮",
        ]
        assert snapshot["counts"]["candidates"] == 3

    def test_message_objects_are_normalized(self) -> None:
        messages = [
            SimpleNamespace(type="human", content="我要发一篇"),
            SimpleNamespace(type="ai", content="收到"),
        ]

        snapshot = snapshot_from_values(_values(messages=messages))

        assert [turn["role"] for turn in snapshot["messages"]] == ["user", "assistant"]

    def test_character_budget_drops_turns(self) -> None:
        messages = [
            {"role": "user", "content": "长内容" * 100},
            {"role": "assistant", "content": "回复" * 100},
        ]

        snapshot = snapshot_from_values(_values(messages=messages), max_chars=200)

        assert snapshot["counts"]["truncated"] is True
        assert snapshot["counts"]["messages"] < snapshot["counts"]["candidates"]

    def test_empty_content_turns_are_skipped(self) -> None:
        messages = [{"role": "user", "content": "   "}, {"role": "user", "content": "有效"}]

        snapshot = snapshot_from_values(_values(messages=messages))

        assert [turn["content"] for turn in snapshot["messages"]] == ["有效"]
