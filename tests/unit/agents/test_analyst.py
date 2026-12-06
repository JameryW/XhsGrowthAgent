"""Unit tests for AnalystAgent."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

import pytest

from backend.agents.analyst import AnalystAgent
from backend.state.schema import WorkflowPhase
from backend.tools.runtime import ErrorKind, ToolResult


class TestAnalystAgent:
    """Tests for AnalystAgent analytics generation."""

    @pytest.fixture
    def agent(self):
        """Create analyst instance."""
        return AnalystAgent()

    @pytest.fixture
    def mock_store(self):
        """Mock LangGraph store."""
        store = AsyncMock()
        store.asearch = AsyncMock(return_value=[])
        store.aput = AsyncMock()
        return store

    @pytest.fixture
    def mock_state(self):
        """Mock state with publish result."""
        return {
            "account_id": "test_account",
            "niche": "母婴",
            "phase": WorkflowPhase.PUBLISHING,
            "publish_result": {
                "post_id": "123",
                "views": 1000,
                "likes": 50,
                "engagement_rate": 0.05,
            },
        }

    @pytest.mark.asyncio
    async def test_execute_returns_analytics(self, agent, mock_state, mock_store):
        """Execute returns analytics in result."""
        mock_response = MagicMock()
        mock_response.content = """```json
{
  "insights": ["美食内容互动率高", "周末发布效果好"],
  "recommendations": ["增加美食内容比例"],
  "metrics": {"engagement_rate": 0.05}
}
```"""

        with patch.object(type(agent), "model", new_callable=PropertyMock) as mock_model_prop:
            mock_model = MagicMock()
            mock_model.ainvoke = AsyncMock(return_value=mock_response)
            mock_model_prop.return_value = mock_model

            result = await agent.execute(mock_state, store=mock_store)

        assert "analytics" in result
        assert result["phase"] == WorkflowPhase.ANALYZING
        assert "insights" in result["analytics"]

    @pytest.mark.asyncio
    async def test_execute_recalls_content_history(self, agent, mock_state, mock_store):
        """Execute recalls content history."""
        mock_item = MagicMock()
        mock_item.value = {"title": "Past Post", "engagement": 80}
        mock_store.asearch = AsyncMock(return_value=[mock_item])

        mock_response = MagicMock()
        mock_response.content = '{"insights": []}'

        with patch.object(type(agent), "model", new_callable=PropertyMock) as mock_model_prop:
            mock_model = MagicMock()
            mock_model.ainvoke = AsyncMock(return_value=mock_response)
            mock_model_prop.return_value = mock_model

            await agent.execute(mock_state, store=mock_store)

        # Memory recall was called
        mock_store.asearch.assert_called()

    @pytest.mark.asyncio
    async def test_execute_stores_insights(self, agent, mock_state, mock_store):
        """Execute stores insights to memory."""
        mock_response = MagicMock()
        mock_response.content = '{"insights": ["美食效果好"], "recommendations": []}'

        with patch.object(type(agent), "model", new_callable=PropertyMock) as mock_model_prop:
            mock_model = MagicMock()
            mock_model.ainvoke = AsyncMock(return_value=mock_response)
            mock_model_prop.return_value = mock_model

            await agent.execute(mock_state, store=mock_store)

        # Insights stored
        assert mock_store.aput.called

    @pytest.mark.asyncio
    async def test_execute_gathers_memory_and_ripple_concurrently(
        self, agent, mock_state, mock_store
    ):
        """_recall_history + _ripple_report run concurrently via asyncio.gather.

        Discriminator: analyst module now has TWO gather calls — the top-level
        memory+ripple gather and the post-publish store-write gather. Both patch
        backend.agents.analyst.asyncio.gather; we filter captured calls for the
        one whose awaitables are the pipeline recall (_recall_history, P1b-S4-5)
        + _ripple_report coroutines (qualname check). Serial implementation
        never calls gather with that pair.
        """
        captured: list[tuple] = []

        async def _fake_gather(*awaitables, **kwargs):
            captured.append(awaitables)
            results = []
            for aw in awaitables:
                results.append(await aw)
            return tuple(results)

        mock_response = MagicMock()
        mock_response.content = '{"insights": [], "recommendations": []}'

        with (
            patch.object(type(agent), "model", new_callable=PropertyMock) as mock_model_prop,
            patch("backend.agents.analyst.asyncio.gather", side_effect=_fake_gather),
        ):
            mock_model = MagicMock()
            mock_model.ainvoke = AsyncMock(return_value=mock_response)
            mock_model_prop.return_value = mock_model

            await agent.execute(mock_state, store=mock_store)

        # Find the memory+ripple gather call (exactly 2 awaitables whose
        # coroutines are _recall_history + _ripple_report).
        memory_ripple_calls = []
        for awaitables in captured:
            if len(awaitables) != 2:
                continue
            qualnames = sorted(getattr(aw, "__qualname__", "") for aw in awaitables)
            if qualnames == ["AnalystAgent._ripple_report", "_recall_history"]:
                memory_ripple_calls.append(awaitables)
        assert len(memory_ripple_calls) == 1, (
            f"expected 1 memory+ripple gather, got {len(memory_ripple_calls)}"
        )
        awaitables = memory_ripple_calls[0]
        assert len(awaitables) == 2, f"expected 2 awaitables, got {len(awaitables)}"

    @pytest.mark.asyncio
    async def test_ripple_report_returns_report(self, agent, mock_state, mock_store):
        """_ripple_report returns report when job_id exists."""
        state_with_ripple = {
            **mock_state,
            "content_plan": {"ripple_prediction": {"ripple_job_id": "job_123"}},
        }

        with patch("backend.tools.ripple.integration.get_report") as mock_get_report:
            mock_get_report.return_value = {
                "rounds": [{"content": "Report text"}],
            }

            report = await agent._ripple_report(state_with_ripple)

        assert report == "Report text"

    @pytest.mark.asyncio
    async def test_ripple_report_none_when_no_job_id(self, agent):
        """_ripple_report returns None when no job_id."""
        state = {"niche": "母婴", "content_plan": {}}
        result = await agent._ripple_report(state)
        assert result is None

    @pytest.mark.asyncio
    async def test_ripple_report_handles_error(self, agent):
        """_ripple_report handles errors gracefully.

        A tool *exception* is not a reason to cancel the simulation — only a
        timeout is (the simulation is still running). The two are told apart
        by ``error_kind``, not by reading the message.
        """
        state = {
            "niche": "母婴",
            "content_plan": {"ripple_prediction": {"ripple_job_id": "job_123"}},
        }

        with (
            patch("backend.tools.ripple.integration.get_report") as mock_get_report,
            patch.object(agent, "_ripple_cancel", new_callable=AsyncMock) as mock_cancel,
        ):
            mock_get_report.side_effect = Exception("Ripple error")

            result = await agent._ripple_report(state)

        assert result is None
        mock_cancel.assert_not_awaited()

    def test_compare_prediction_vs_actual(self, agent):
        """_compare_prediction_vs_actual returns comparison dict."""
        prediction = {"estimated_reach": 5000, "viral_probability": 0.3}
        actual = {"engagement_rate": 0.05}

        result = agent._compare_prediction_vs_actual(prediction, actual)

        assert result["predicted_reach"] == 5000
        assert result["predicted_viral_prob"] == 0.3
        assert result["actual_engagement_rate"] == 0.05

    def test_compare_prediction_vs_actual_none_prediction(self, agent):
        """_compare_prediction_vs_actual handles None prediction."""
        result = agent._compare_prediction_vs_actual(None, {"rate": 0.05})
        assert result == {}

    def test_compare_adds_log_space_surprise_and_co_evolution(self, agent):
        """Ledger #71/#72: surprise is scale-free and drives a co-evolution bucket."""
        prediction = {"estimated_reach": 1000, "estimated_engagement": 100}
        actual = {"views": 1000, "likes": 50, "collects": 50}

        result = agent._compare_prediction_vs_actual(prediction, actual)

        assert result["reach_surprise"] == 0.0
        assert result["engagement_surprise"] == 0.0
        assert set(result["co_evolution"]["reinforce"]) == {"reach", "engagement"}
        assert result["co_evolution"]["blind_spots"] == []

    def test_compare_flags_large_misses_as_blind_spots(self, agent):
        prediction = {"estimated_reach": 100, "estimated_engagement": 10}
        actual = {"views": 10000, "likes": 0, "collects": 0}

        result = agent._compare_prediction_vs_actual(prediction, actual)

        assert result["reach_surprise"] > 3.0
        assert "reach" in result["co_evolution"]["blind_spots"]
        assert "engagement" in result["co_evolution"]["blind_spots"]

    @pytest.mark.asyncio
    async def test_execute_with_ripple_report(self, agent, mock_state, mock_store):
        """Execute includes ripple comparison when report exists."""
        state_with_ripple = {
            **mock_state,
            "content_plan": {
                "ripple_prediction": {"ripple_job_id": "job_123", "estimated_reach": 5000}
            },
        }

        mock_response = MagicMock()
        mock_response.content = '{"insights": [], "recommendations": []}'

        with patch.object(type(agent), "model", new_callable=PropertyMock) as mock_model_prop:
            mock_model = MagicMock()
            mock_model.ainvoke = AsyncMock(return_value=mock_response)
            mock_model_prop.return_value = mock_model

            with patch.object(agent, "_ripple_report", AsyncMock(return_value="Report")):
                result = await agent.execute(state_with_ripple, store=mock_store)

        assert "ripple_comparison" in result["analytics"]

    def test_agent_attributes(self, agent):
        """Verify agent class attributes."""
        assert agent.agent_name == "analyst"
        assert agent.prompt_file == "analyst.yaml"

    @pytest.mark.asyncio
    async def test_ripple_report_timeout_returns_none_and_cancels(self, agent):
        """超时 → 返回 None **且**尝试取消任务。

        P1c-S3c 之后超时是 Gateway 的事（``ripple.get_report`` 声明
        ``timeout_s=120``），所以这里伪造一个超时*结果*，而不是去拦
        ``asyncio.wait_for`` —— 调用点已经没有那一层了。
        """
        state = {
            "niche": "母婴",
            "content_plan": {"ripple_prediction": {"ripple_job_id": "job-timeout"}},
        }
        gate_result = ToolResult(
            capability="ripple.get_report",
            ok=False,
            error="timeout after 120s",
            error_kind=ErrorKind.TIMEOUT,
        )

        class _TimingOutGateway:
            async def invoke(self, capability, payload=None, **kwargs):
                return gate_result

        with (
            patch.object(type(agent), "tools", new_callable=PropertyMock) as mock_tools,
            patch.object(agent, "_ripple_cancel", new_callable=AsyncMock) as mock_cancel,
        ):
            mock_tools.return_value = _TimingOutGateway()
            result = await agent._ripple_report(state)

        assert result is None
        mock_cancel.assert_awaited_once_with("job-timeout")

    @pytest.mark.asyncio
    async def test_ripple_cancel_calls_service(self, agent):
        """_ripple_cancel 调用 RippleService.cancel_simulation"""
        mock_service = MagicMock()
        mock_service.cancel_simulation = AsyncMock(
            return_value={"cancelled": True, "job_id": "job-cancel", "status": "cancelled"}
        )

        with patch("backend.services.ripple_service.RippleService") as mock_cls:
            mock_cls.get_instance.return_value = mock_service
            await agent._ripple_cancel("job-cancel")

        mock_service.cancel_simulation.assert_called_once_with("job-cancel")

    @pytest.mark.asyncio
    async def test_ripple_cancel_handles_empty_job_id(self, agent):
        """_ripple_cancel 对空 job_id 不调用服务"""
        with patch("backend.services.ripple_service.RippleService") as mock_cls:
            await agent._ripple_cancel("")

        mock_cls.get_instance.assert_not_called()

    @pytest.mark.asyncio
    async def test_ripple_cancel_handles_exception(self, agent):
        """_ripple_cancel 对异常做优雅降级（不抛出）"""
        mock_service = MagicMock()
        mock_service.cancel_simulation = AsyncMock(side_effect=Exception("Connection refused"))

        with patch("backend.services.ripple_service.RippleService") as mock_cls:
            mock_cls.get_instance.return_value = mock_service
            # 不应抛出异常
            await agent._ripple_cancel("job-err")


@pytest.mark.asyncio
async def test_safe_evolve_swallows_errors():
    """_safe_evolve (fire-and-forget wrapper) never raises — errors just log."""
    from backend.agents.analyst import _safe_evolve

    with patch(
        "backend.db.evaluator_config.maybe_evolve",
        AsyncMock(side_effect=RuntimeError("boom")),
    ):
        # must not raise
        await _safe_evolve("acct1")


@pytest.mark.asyncio
async def test_safe_evolve_passes_account_id():
    """_safe_evolve forwards a string account_id; non-str degrades to None."""
    from backend.agents.analyst import _safe_evolve

    with patch(
        "backend.db.evaluator_config.maybe_evolve", AsyncMock(return_value={"action": "skip"})
    ) as me:
        await _safe_evolve("acct1")
        me.assert_awaited_once_with("acct1")
    with patch(
        "backend.db.evaluator_config.maybe_evolve", AsyncMock(return_value={"action": "skip"})
    ) as me:
        await _safe_evolve(None)
        me.assert_awaited_once_with(None)


class TestAnalystWriteGather:
    """Post-publish store-write gather: store_insight + store_strategy_note runs
    concurrently via asyncio.gather with per-row _safe_* isolation (write-gather
    variant #512).

    Uses the call-overlap discriminator (#519/#520 pattern): each mocked write
    records a start/finish timestamp and yields control via asyncio.sleep(0).
    Under a real asyncio.gather the writes overlap; under serial ``await`` loops
    the intervals are disjoint. This avoids patching asyncio.gather globally
    (the shared-asyncio-module leak trap from #515).
    """

    @pytest.fixture
    def agent(self):
        return AnalystAgent()

    @pytest.fixture
    def mock_store(self):
        store = AsyncMock()
        store.asearch = AsyncMock(return_value=[])
        store.aput = AsyncMock()
        store.aget = AsyncMock(return_value=None)
        return store

    @staticmethod
    def _overlapping(a: tuple[float, float], b: tuple[float, float]) -> bool:
        """True if the two [start, finish] windows overlap in time."""
        return a[0] <= b[1] and b[0] <= a[1]

    @pytest.mark.asyncio
    async def test_stores_insights_and_notes_concurrently(self, agent, mock_store):
        """store_insight + store_strategy_note writes overlap under gather.

        Discriminator: each mocked MemoryManager write records a start/finish
        window and yields via asyncio.sleep(0). Under gather the insight write
        and the note write overlap; under serial loops they don't. Reverts to
        serial → overlap absent → assertion fails.
        """
        windows: dict[str, list[float]] = {}

        async def _tracked_store_insight(self_mm, store, insight, metadata, **kwargs):
            start = asyncio.get_event_loop().time()
            windows.setdefault("insight", [start, start])
            await asyncio.sleep(0)  # yield so the sibling gather task can start
            windows["insight"][1] = asyncio.get_event_loop().time()

        async def _tracked_store_strategy_note(self_mm, store, note, data, **kwargs):
            start = asyncio.get_event_loop().time()
            windows.setdefault("note", [start, start])
            await asyncio.sleep(0)  # yield so the sibling gather task can start
            windows["note"][1] = asyncio.get_event_loop().time()

        mock_response = MagicMock()
        mock_response.content = '{"insights": ["i1", "i2", "i3"], "recommendations": ["r1", "r2"]}'
        mock_state = {
            "niche": "母婴",
            "account_id": "test_account",
            "phase": WorkflowPhase.PUBLISHING,
            "publish_result": {"post_id": "p1"},
        }

        with (
            patch.object(type(agent), "model", new_callable=PropertyMock) as mock_model_prop,
            patch(
                "backend.memory.store.MemoryManager.store_insight",
                new=_tracked_store_insight,
            ),
            patch(
                "backend.memory.store.MemoryManager.store_strategy_note",
                new=_tracked_store_strategy_note,
            ),
        ):
            mock_model = MagicMock()
            mock_model.ainvoke = AsyncMock(return_value=mock_response)
            mock_model_prop.return_value = mock_model
            await agent.execute(mock_state, store=mock_store)

        assert "insight" in windows and "note" in windows
        assert self._overlapping(
            (windows["insight"][0], windows["insight"][1]),
            (windows["note"][0], windows["note"][1]),
        ), "store_insight + store_strategy_note must overlap (concurrent), not run serially"

    @pytest.mark.asyncio
    async def test_partial_write_failure_does_not_abort_others(self, agent, mock_store):
        """A failing store_insight write does not abort the remaining writes.

        Wrapper isolation: _safe_store_insight/_safe_store_strategy_note swallow
        per-row exceptions. With 3 insights + 2 recs, make the 2nd store_insight
        call raise; the other 2 insights + both recs must still be stored.
        Reverts to bare gather (no wrapper) → 2nd failure aborts the rest → the
        later insight + recs are never stored → assertion fails. Reverts to
        serial → 2nd failure aborts the loop → recs never run → fails too.
        """
        stored_insights: list[str] = []
        stored_notes: list[str] = []
        insight_call_count = 0

        async def _flaky_store_insight(self_mm, store, insight, metadata, **kwargs):
            nonlocal insight_call_count
            insight_call_count += 1
            if insight_call_count == 2:
                raise RuntimeError("simulated 2nd-write failure")
            stored_insights.append(insight)

        async def _tracking_store_strategy_note(self_mm, store, note, data, **kwargs):
            stored_notes.append(note)

        mock_response = MagicMock()
        mock_response.content = '{"insights": ["i1", "i2", "i3"], "recommendations": ["r1", "r2"]}'
        mock_state = {
            "niche": "母婴",
            "account_id": "test_account",
            "phase": WorkflowPhase.PUBLISHING,
            "publish_result": {"post_id": "p1"},
        }

        with (
            patch.object(type(agent), "model", new_callable=PropertyMock) as mock_model_prop,
            patch(
                "backend.memory.store.MemoryManager.store_insight",
                new=_flaky_store_insight,
            ),
            patch(
                "backend.memory.store.MemoryManager.store_strategy_note",
                new=_tracking_store_strategy_note,
            ),
        ):
            mock_model = MagicMock()
            mock_model.ainvoke = AsyncMock(return_value=mock_response)
            mock_model_prop.return_value = mock_model
            await agent.execute(mock_state, store=mock_store)

        # 2nd insight failed; 1st + 3rd must still be stored (wrapper isolation).
        assert stored_insights == ["i1", "i3"], (
            f"expected i1 + i3 stored (2nd failed, isolated), got {stored_insights}"
        )
        # All recs stored regardless of the insight failure.
        assert stored_notes == ["r1", "r2"], f"expected both recs stored, got {stored_notes}"


class TestAnalystContextPipeline:
    """S4-5 迁移契约：content_history recall 走 S2 管线，raw_items 还原原始
    记录列表使 user_msg 内 ``历史数据：{history}`` 的 list repr 逐字节等价（D3'）。"""

    @pytest.fixture
    def agent(self):
        return AnalystAgent()

    @pytest.fixture
    def mock_store(self):
        store = AsyncMock()
        store.asearch = AsyncMock(return_value=[])
        store.aput = AsyncMock()
        return store

    @pytest.fixture
    def mock_state(self):
        return {
            "account_id": "test_account",
            "niche": "母婴",
            "phase": WorkflowPhase.PUBLISHING,
            "publish_result": {"post_id": "123", "views": 1000, "likes": 50},
        }

    def _mock_model(self, agent, captured):
        mock_response = MagicMock()
        mock_response.content = '{"insights": [], "recommendations": []}'

        async def _capture(messages, **kwargs):
            captured.setdefault("calls", []).append(messages)
            return mock_response

        mock_model = MagicMock()
        mock_model.ainvoke = _capture
        agent._model = mock_model

    @pytest.mark.asyncio
    async def test_recall_uses_context_pipeline_ns_and_query(self, agent, mock_store, mock_state):
        """S2 pipeline recall: same ns/query/limit as the old _recall_memory."""
        captured: dict = {}
        self._mock_model(agent, captured)
        await agent.execute(mock_state, store=mock_store)
        by_ns = {c.args[0][-1]: c for c in mock_store.asearch.call_args_list}
        assert "content_history" in by_ns
        hist = by_ns["content_history"]
        assert hist.args[0] == ("accounts", "test_account", "content_history")
        assert hist.kwargs.get("query") == "content performance"
        assert hist.kwargs.get("limit") == 10

    @pytest.mark.asyncio
    async def test_history_list_repr_verbatim_in_user_msg(self, agent, mock_store, mock_state):
        """user_msg 的 ``历史数据：{history}`` 与旧路径 list repr 逐字节等价。"""
        mock_item = MagicMock()
        mock_item.value = {"title": "Past Post", "engagement": 80}
        mock_store.asearch = AsyncMock(return_value=[mock_item])
        captured: dict = {}
        self._mock_model(agent, captured)
        await agent.execute(mock_state, store=mock_store)

        user = captured["calls"][0][1].content
        assert "历史数据：[{'title': 'Past Post', 'engagement': 80}]" in user
        assert "历史数据：[]" not in user

    @pytest.mark.asyncio
    async def test_degraded_recall_renders_empty_history(self, agent, mock_store, mock_state):
        """Store 故障 → 降级而非崩溃：user_msg 内历史数据渲染为 []，节点照常产出。"""

        async def _boom(ns, **kwargs):
            raise RuntimeError("store down")

        mock_store.asearch = _boom
        captured: dict = {}
        self._mock_model(agent, captured)
        result = await agent.execute(mock_state, store=mock_store)

        assert "analytics" in result
        user = captured["calls"][0][1].content
        assert "历史数据：[]" in user

    def test_yaml_no_memory_placeholder(self, agent):
        """analyst system 无 {memory_context} 占位符（历史数据走 user_msg），
        compile 走无标记整段 L0。"""
        system = agent.prompt_template["system"]
        assert "{memory_context}" not in system
        assert "<!-- ctx:" not in system


class _AnsweringModel:
    """Answers the same text every time and remembers what it was asked.

    A real object rather than a ``MagicMock``: the mock would invent
    ``with_structured_output``/``bind`` and answer from machinery that does not
    exist, which is how a chain gets certified against a level it never ran.
    """

    def __init__(self, content: str) -> None:
        self.content = content
        self.calls: list[list[Any]] = []

    @property
    def levels_asked(self) -> int:
        return len(self.calls)

    def bind(self, **kwargs: Any) -> _AnsweringModel:
        return self

    def with_structured_output(self, *args: Any, **kwargs: Any) -> _AnsweringModel:
        return self

    async def ainvoke(self, messages: Any, **kwargs: Any) -> Any:
        self.calls.append(list(messages))
        return SimpleNamespace(content=self.content)


class _DeadModel:
    """Every call raises the same exception instance — an endpoint that is down.

    No ``with_structured_output``, no ``bind``: each level is genuinely
    uncallable, so "the LLM is down" reaches the chain as itself instead of as
    a mock's answer.
    """

    def __init__(self, error: BaseException) -> None:
        self.error = error

    async def ainvoke(self, *args: Any, **kwargs: Any) -> Any:
        raise self.error


class TestAnalystStructuredAnalytics:
    """S2b: which failure the node tolerates is the load-bearing part.

    ``StructuredOutputError`` means "asked, and no level produced a usable
    payload" — an analysis that could not be produced, which is a business
    outcome and safe to record as empty. An unreachable LLM is *not* that:
    the same empty snapshot carries ``views=0`` and ``engagement_rate=0.0``
    into state and into the report, where it is indistinguishable from a post
    that really got nothing. Same family as P1c's "all zeroes are not data".
    """

    @pytest.fixture
    def agent(self):
        return AnalystAgent()

    @pytest.fixture
    def mock_store(self):
        store = AsyncMock()
        store.asearch = AsyncMock(return_value=[])
        store.aput = AsyncMock()
        return store

    @pytest.fixture
    def mock_state(self):
        return {
            "account_id": "test_account",
            "niche": "母婴",
            "phase": WorkflowPhase.PUBLISHING,
            "publish_result": {"post_id": "123", "views": 1000},
        }

    @pytest.mark.asyncio
    async def test_an_answered_but_unusable_report_becomes_the_declared_empty_one(
        self, agent, mock_state, mock_store
    ):
        """A bare array is not an ``AnalyticsSnapshot`` at any level, so the chain
        exhausts itself and the node records the empty shape — all keys present,
        which is what the old ``.get(...)``-shaped call site relied on."""
        agent._model = _AnsweringModel('[{"insights": ["互动率偏低"]}]')

        result = await agent.execute(mock_state, store=mock_store)

        assert result["phase"] == WorkflowPhase.ANALYZING
        assert result["analytics"]["insights"] == []
        assert result["analytics"]["views"] == 0

    @pytest.mark.asyncio
    async def test_the_second_attempt_carried_the_correction(self, agent, mock_state, mock_store):
        """Pins that the failure above was a *rejected answer*, not a level that
        could not be called: the model was asked twice and told why."""
        model = _AnsweringModel('[{"insights": ["互动率偏低"]}]')
        agent._model = model

        await agent.execute(mock_state, store=mock_store)

        assert model.levels_asked == 2
        assert any("【纠偏】" in str(message.content) for message in model.calls[1])

    @pytest.mark.asyncio
    async def test_an_unreachable_model_is_not_recorded_as_an_empty_report(
        self, agent, mock_state, mock_store
    ):
        boom = RuntimeError("LLM unavailable")
        agent._model = _DeadModel(boom)

        with pytest.raises(RuntimeError) as info:
            await agent.execute(mock_state, store=mock_store)

        assert info.value is boom

    @pytest.mark.asyncio
    async def test_the_ripple_comparison_is_still_added_after_normalisation(
        self, agent, mock_state, mock_store
    ):
        """``ripple_comparison`` is a comparison the model cannot make — the
        caller adds it onto whatever the chain returned, so the normalised
        result has to stay a plain mutable dict."""
        state = {
            **mock_state,
            "content_plan": {"ripple_prediction": {"estimated_reach": 5000}},
        }
        agent._model = _AnsweringModel('{"insights": [], "views": 1000}')

        with patch.object(agent, "_ripple_report", AsyncMock(return_value=None)):
            result = await agent.execute(state, store=mock_store)

        assert result["analytics"]["ripple_comparison"]["accuracy_rating"] in {
            "准确",
            "低估",
            "高估",
        }
