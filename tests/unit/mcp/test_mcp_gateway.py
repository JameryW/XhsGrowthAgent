"""Unit tests for the Bidirectional MCP Gateway (M3-2)."""

from __future__ import annotations

import asyncio

import pytest

from backend.context.models import PromptLayer, TrustClass
from backend.creator_agent import (
    CreatorAdvisor,
    CreatorModelDefinition,
    CreatorModelStore,
    DecisionCandidate,
    DecisionRequest,
    Evidence,
    EvidenceSource,
)
from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import personal_identity as pi_db
from backend.db.creator_agent import DurableCreatorAgentRepository, _reset_memory_store
from backend.mcp import (
    MCP_SERVER_TOOLS,
    McpClientBridge,
    McpExternalServerConfig,
    McpJsonRpcRequest,
    McpToolNotAllowedError,
    PersonalGrowthMcpServer,
    audit_mcp_client_surface,
    audit_mcp_server_surface,
)
from backend.services.canonical_asset_service import create_canonical_asset


async def test_mcp_server_six_tools_audit_and_boundaries() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()
    _reset_memory_store()

    repo = DurableCreatorAgentRepository()
    store = CreatorModelStore(repo)
    advisor = CreatorAdvisor(repo)
    await store.save(
        account_id="acc_mcp",
        definition=CreatorModelDefinition(
            identity_summary="Test personal model",
            evidence=[
                Evidence(
                    evidence_id="ev_1",
                    source_kind=EvidenceSource.CREATOR_STATEMENT,
                    source_ref="note://1",
                    claim="Always cite verified evidence in recommendations.",
                )
            ],
        ),
        expected_revision=0,
    )
    decision = await advisor.decide(
        DecisionRequest(
            account_id="acc_mcp",
            audience_id="aud_mcp",
            goal="Pick option",
            candidates=[
                DecisionCandidate(
                    candidate_id="c1",
                    label="Option 1",
                    evidence=[
                        Evidence(
                            evidence_id="ev_c1",
                            source_kind=EvidenceSource.CREATOR_STATEMENT,
                            source_ref="note://c1",
                            claim="Option 1 has direct proof.",
                        )
                    ],
                ),
                DecisionCandidate(
                    candidate_id="c2",
                    label="Option 2",
                    evidence=[
                        Evidence(
                            evidence_id="ev_c2",
                            source_kind=EvidenceSource.EXTERNAL_FACT,
                            source_ref="note://c2",
                            claim="Option 2 is unverified.",
                        )
                    ],
                ),
            ],
        )
    )
    await create_canonical_asset(owner_user_id="alice", thesis="Canonical MCP thesis")

    server = PersonalGrowthMcpServer(advisor_factory=lambda: advisor)
    audit = audit_mcp_server_surface(server)
    assert audit.passed is True
    assert audit.tool_count == 9
    assert audit.direct_write_tools == []
    assert len(MCP_SERVER_TOOLS) == 9

    init = await server.handle_rpc(
        McpJsonRpcRequest(id=1, method="initialize"), owner_user_id="alice"
    )
    assert init.error is None
    assert init.result["serverInfo"]["name"] == "personal-growth-engine-mcp"

    listed = await server.handle_rpc(
        McpJsonRpcRequest(id=2, method="tools/list"), owner_user_id="alice"
    )
    assert len(listed.result["tools"]) == 9

    model_res = await server.handle_rpc(
        McpJsonRpcRequest(
            id=3,
            method="tools/call",
            params={"name": "get_personal_model", "arguments": {"account_id": "acc_mcp"}},
        ),
        owner_user_id="alice",
    )
    assert model_res.result["data"]["account_id"] == "acc_mcp"

    ev_res = await server.handle_rpc(
        McpJsonRpcRequest(
            id=4,
            method="tools/call",
            params={
                "name": "search_evidence",
                "arguments": {"account_id": "acc_mcp", "query": "direct proof"},
            },
        ),
        owner_user_id="alice",
    )
    assert len(ev_res.result["data"]) == 1

    asset_res = await server.handle_rpc(
        McpJsonRpcRequest(
            id=5,
            method="tools/call",
            params={"name": "list_canonical_assets", "arguments": {}},
        ),
        owner_user_id="alice",
    )
    assert len(asset_res.result["data"]) == 1

    twin_res = await server.handle_rpc(
        McpJsonRpcRequest(
            id=6,
            method="tools/call",
            params={
                "name": "ask_digital_twin",
                "arguments": {"account_id": "acc_mcp", "question": "verified evidence"},
            },
        ),
        owner_user_id="alice",
    )
    assert twin_res.result["data"]["status"] == "grounded"

    cap_res = await server.handle_rpc(
        McpJsonRpcRequest(
            id=7,
            method="tools/call",
            params={
                "name": "submit_capture",
                "arguments": {"content": "External conversation insight"},
            },
        ),
        owner_user_id="alice",
    )
    assert cap_res.result["data"]["trust_class"] == "external_document"
    assert cap_res.result["data"]["verified"] is False

    intent_res = await server.handle_rpc(
        McpJsonRpcRequest(
            id=8,
            method="tools/call",
            params={
                "name": "propose_action_intent",
                "arguments": {
                    "account_id": "acc_mcp",
                    "decision_id": decision.decision_id,
                    "action_kind": "request_more_evidence",
                    "candidate_ids": [],
                },
            },
        ),
        owner_user_id="alice",
    )
    assert intent_res.result["data"]["status"] == "pending_confirmation"

    denied = await server.handle_rpc(
        McpJsonRpcRequest(
            id=9,
            method="tools/call",
            params={
                "name": "propose_action_intent",
                "arguments": {
                    "account_id": "acc_mcp",
                    "decision_id": decision.decision_id,
                    "action_kind": "publish",
                },
            },
        ),
        owner_user_id="alice",
    )
    assert denied.error is not None


async def test_mcp_client_bridge_allowlist_timeout_and_sandboxing() -> None:
    async def fake_invoker(server_id: str, tool_name: str, args: dict[str, object]) -> object:
        if tool_name == "slow":
            await asyncio.sleep(0.5)
            return "too slow"
        return {"server": server_id, "echo": args}

    bridge = McpClientBridge(
        [
            McpExternalServerConfig(
                server_id="notes",
                display_name="Notes MCP",
                allowed_tools=["read_note", "slow"],
                timeout_seconds=0.1,
            )
        ],
        invoker=fake_invoker,
    )

    client_audit = audit_mcp_client_surface(bridge)
    assert client_audit["forced_trust_class"] == TrustClass.EXTERNAL_DOCUMENT.value
    assert client_audit["forced_verified"] is False
    assert client_audit["forced_layer"] == PromptLayer.L5_OBSERVATION.value

    ctx = await bridge.invoke_as_context_item(
        server_id="notes", tool_name="read_note", arguments={"id": "n1"}
    )
    assert ctx.trust_class is TrustClass.EXTERNAL_DOCUMENT
    assert ctx.scope == PromptLayer.L5_OBSERVATION.value
    assert ctx.verified is False
    assert "<untrusted_mcp_observation" in ctx.body

    with pytest.raises(McpToolNotAllowedError):
        await bridge.invoke_as_context_item(server_id="unknown", tool_name="read_note")

    with pytest.raises(McpToolNotAllowedError):
        await bridge.invoke_as_context_item(server_id="notes", tool_name="delete_note")

    with pytest.raises(TimeoutError):
        await bridge.invoke_as_context_item(server_id="notes", tool_name="slow")
