"""Trend scouting records tool evidence so a failed page is not read as truth."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest

from backend.agents.trend_scout import TrendScoutAgent, _attach_tool_evidence
from backend.tools.runtime.models import ErrorKind, ToolResult

_SHARED_GATEWAY = "backend.tools.runtime.bridge.shared_gateway"
_GRANTED_SCOPES = "backend.services.xhs_credentials.granted_scopes"
_GRANT = ("xhs:read", "xhs:write", "xhs:outreach")


class _Tools:
    def __init__(self, results: dict[str, ToolResult]) -> None:
        self.results = results
        self.seen: list[str] = []
        self.skips: list[str] = []

    async def invoke(
        self,
        capability: str,
        payload: Any = None,
        *,
        thread_id: str = "",
        granted_scopes: tuple[str, ...] | None = None,
    ) -> ToolResult:
        self.seen.append(capability)
        return self.results.get(capability, ToolResult(capability=capability, ok=True, value=[]))

    async def trace_skipped(
        self,
        capability: str,
        *,
        granted: tuple[str, ...],
        account_id: str = "",
        thread_id: str = "",
    ) -> None:
        self.skips.append(capability)


def _granting(scopes: tuple[str, ...] = _GRANT):
    async def _fake(account_id: str, **kwargs: Any) -> tuple[str, ...]:
        return scopes

    return _fake


def test_attach_copies_runtime_evidence_into_state_shape() -> None:
    trend = {"hot_topics": [{"topic": "露营"}]}

    _attach_tool_evidence(
        trend,
        {"tool_evidence": {"xhs.trending": {"is_complete": False, "delivered_count": 1}}},
    )

    assert trend["tool_evidence"]["xhs.trending"]["is_complete"] is False


def test_attach_ignores_missing_or_malformed_evidence() -> None:
    trend: dict[str, Any] = {"hot_topics": []}

    _attach_tool_evidence(trend, {})
    _attach_tool_evidence(trend, {"tool_evidence": "not-a-mapping"})
    _attach_tool_evidence(trend, None)

    assert "tool_evidence" not in trend


@pytest.mark.asyncio
async def test_successful_pages_carry_delivery_counts(monkeypatch) -> None:
    monkeypatch.setenv("XHS_EVIDENCE_DESCRIPTOR", "1")
    monkeypatch.setattr(_GRANTED_SCOPES, _granting())
    tools = _Tools(
        {
            "xhs.trending": ToolResult(
                capability="xhs.trending", ok=True, value=[{"topic": "露营"}, {"topic": "自驾"}]
            ),
            "xhs.competitor_analyzer": ToolResult(
                capability="xhs.competitor_analyzer", ok=True, value=[{"account": "竞品A"}]
            ),
            "xhs.keyword_monitor": ToolResult(
                capability="xhs.keyword_monitor", ok=True, value=[{"keyword": "母婴"}]
            ),
        }
    )

    with patch(_SHARED_GATEWAY, lambda: tools):
        data = await TrendScoutAgent()._fetch_real_data("母婴", account_id="acc", thread_id="t")

    evidence = data["tool_evidence"]
    assert evidence["xhs.trending"]["delivered_count"] == 2
    assert evidence["xhs.trending"]["is_complete"] is False
    assert evidence["xhs.competitor_analyzer"]["delivered_count"] == 1
    assert evidence["xhs.keyword_monitor"]["delivered_count"] == 1


@pytest.mark.asyncio
async def test_switch_off_keeps_trend_data_shape(monkeypatch) -> None:
    monkeypatch.delenv("XHS_EVIDENCE_DESCRIPTOR", raising=False)
    monkeypatch.setattr(_GRANTED_SCOPES, _granting())
    tools = _Tools(
        {"xhs.trending": ToolResult(capability="xhs.trending", ok=True, value=[{"topic": "露营"}])}
    )

    with patch(_SHARED_GATEWAY, lambda: tools):
        data = await TrendScoutAgent()._fetch_real_data("母婴", account_id="acc", thread_id="t")

    assert "tool_evidence" not in data


@pytest.mark.asyncio
async def test_failed_trending_becomes_a_failed_descriptor(monkeypatch) -> None:
    monkeypatch.setenv("XHS_EVIDENCE_DESCRIPTOR", "1")
    monkeypatch.setattr(_GRANTED_SCOPES, _granting())
    tools = _Tools(
        {
            "xhs.trending": ToolResult(
                capability="xhs.trending",
                ok=False,
                error="timeout after 30s",
                error_kind=ErrorKind.TIMEOUT,
            )
        }
    )

    with patch(_SHARED_GATEWAY, lambda: tools):
        data = await TrendScoutAgent()._fetch_real_data("母婴", account_id="acc", thread_id="t")

    assert "hot_topics" not in data
    descriptor = data["tool_evidence"]["xhs.trending"]
    assert descriptor["status"] == "failed"
    assert descriptor["delivered_count"] == 0
    assert descriptor["is_complete"] is False
    assert "timeout" in descriptor["reason"]


@pytest.mark.asyncio
async def test_scope_skip_becomes_a_skipped_descriptor(monkeypatch) -> None:
    monkeypatch.setenv("XHS_EVIDENCE_DESCRIPTOR", "1")
    monkeypatch.setattr(_GRANTED_SCOPES, _granting(()))
    tools = _Tools({})

    with patch(_SHARED_GATEWAY, lambda: tools):
        data = await TrendScoutAgent()._fetch_real_data("母婴", account_id="acc", thread_id="t")

    evidence = data["tool_evidence"]
    assert set(evidence) == {
        "xhs.trending",
        "xhs.competitor_analyzer",
        "xhs.keyword_monitor",
    }
    assert all(item["status"] == "skipped" for item in evidence.values())
    assert all(item["is_complete"] is False for item in evidence.values())
    assert tools.skips == [
        "xhs.trending",
        "xhs.competitor_analyzer",
        "xhs.keyword_monitor",
    ]
