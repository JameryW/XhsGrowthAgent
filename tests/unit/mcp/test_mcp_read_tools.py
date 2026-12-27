"""Tests for the MCP server's read-only knowledge/scorecard tool surface (M13)."""

from __future__ import annotations

import pytest

from backend.creator_agent import CreatorAdvisor
from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import channel_metrics as cm_db
from backend.db import creator_agent as ca_repo_db
from backend.db import growth_scorecard as gs_db
from backend.db import personal_identity as pi_db
from backend.mcp.models import McpJsonRpcRequest
from backend.mcp.server import MCP_SERVER_TOOLS, PersonalGrowthMcpServer, audit_mcp_server_surface
from backend.scheduler import store as sched_store
from backend.services.capture_service import create_capture, distill_capture


@pytest.fixture(autouse=True)
def _clean_stores() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()
    ca_repo_db._reset_memory_store()
    gs_db._reset_memory_store()
    sched_store._reset_memory_store()
    cm_db._reset_memory_store()


def _server() -> PersonalGrowthMcpServer:
    return PersonalGrowthMcpServer(
        advisor_factory=lambda: CreatorAdvisor(ca_repo_db.DurableCreatorAgentRepository())
    )


async def test_mcp_exposes_nine_tools_with_zero_direct_write_surface() -> None:
    names = [tool.name for tool in MCP_SERVER_TOOLS]
    assert len(names) == 9
    assert {"list_captures", "get_growth_scorecard", "list_periodic_reviews"} <= set(names)
    audit = audit_mcp_server_surface(_server())
    assert audit.passed is True
    assert audit.direct_write_tools == []
    read_only = [tool.name for tool in MCP_SERVER_TOOLS if tool.access.value == "read_only"]
    assert len(read_only) == 7
    for tool in MCP_SERVER_TOOLS:
        if tool.name == "list_captures":
            props = tool.input_schema["properties"]
            assert set(props) == {"status", "source_kind", "tag", "query", "limit"}
            assert "vault" in props["source_kind"]["enum"]


async def test_list_captures_is_owner_scoped_and_supports_filters() -> None:
    server = _server()
    alice_cap = await create_capture(
        owner_user_id="alice",
        content="Long-term compounding beats chasing every trend.",
        title="Compounding",
        tags=["growth"],
    )
    await create_capture(
        owner_user_id="alice",
        content="Another raw inbox note about writing.",
        title="Draft note",
        tags=["writing"],
    )
    await distill_capture(alice_cap.capture_id, owner_user_id="alice")
    await create_capture(owner_user_id="bob", content="Bob private note.", title="Bob note")

    listed = await server.handle_rpc(
        McpJsonRpcRequest(
            id=1,
            method="tools/call",
            params={"name": "list_captures", "arguments": {"limit": 20}},
        ),
        owner_user_id="alice",
    )
    assert listed.error is None
    items = listed.result["data"]
    assert len(items) == 2
    assert all(item["owner_user_id"] == "alice" for item in items)

    filtered = await server.handle_rpc(
        McpJsonRpcRequest(
            id=2,
            method="tools/call",
            params={
                "name": "list_captures",
                "arguments": {"status": "distilled", "tag": "growth"},
            },
        ),
        owner_user_id="alice",
    )
    assert [item["capture_id"] for item in filtered.result["data"]] == [alice_cap.capture_id]
    assert filtered.result["data"][0]["distilled_card"] is not None

    queried = await server.handle_rpc(
        McpJsonRpcRequest(
            id=3,
            method="tools/call",
            params={"name": "list_captures", "arguments": {"query": "writing"}},
        ),
        owner_user_id="alice",
    )
    assert [item["title"] for item in queried.result["data"]] == ["Draft note"]

    invalid = await server.handle_rpc(
        McpJsonRpcRequest(
            id=4,
            method="tools/call",
            params={"name": "list_captures", "arguments": {"status": "not-a-status"}},
        ),
        owner_user_id="alice",
    )
    assert invalid.error is not None
    assert invalid.error["code"] == -32602


async def test_growth_scorecard_and_periodic_review_read_tools() -> None:
    server = _server()
    card = await server.handle_rpc(
        McpJsonRpcRequest(
            id=10,
            method="tools/call",
            params={"name": "get_growth_scorecard", "arguments": {"period_days": 30}},
        ),
        owner_user_id="alice",
    )
    assert card.error is None
    data = card.result["data"]
    assert data["period_days"] == 30
    assert data["has_any_data"] is False
    assert data["composite_score"] is None
    assert set(data["dimensions"]) == {
        "cognitive_compounding",
        "cross_channel_reach",
        "relationship_trust",
        "personal_leverage_roi",
    }
    assert all(dim["has_data"] is False for dim in data["dimensions"].values())

    await gs_db.insert_periodic_review(
        {
            "review_id": "rev_mcp_1",
            "snapshot_id": "snap_mcp_1",
            "person_id": "person_mcp",
            "owner_user_id": "alice",
            "period_days": 7,
            "created_at": "2026-12-28T00:00:00Z",
            "scorecard": {"composite_score": None},
            "next_cycle_topics": ["Compounding"],
            "model_suggestions": [],
            "markdown_brief": "# Growth Review (7d)",
        }
    )
    reviews = await server.handle_rpc(
        McpJsonRpcRequest(
            id=11,
            method="tools/call",
            params={"name": "list_periodic_reviews", "arguments": {"limit": 5}},
        ),
        owner_user_id="alice",
    )
    assert reviews.error is None
    assert [row["review_id"] for row in reviews.result["data"]] == ["rev_mcp_1"]
    assert reviews.result["data"][0]["markdown_brief"] == "# Growth Review (7d)"

    bob_reviews = await server.handle_rpc(
        McpJsonRpcRequest(
            id=12,
            method="tools/call",
            params={"name": "list_periodic_reviews", "arguments": {}},
        ),
        owner_user_id="bob",
    )
    assert bob_reviews.result["data"] == []
