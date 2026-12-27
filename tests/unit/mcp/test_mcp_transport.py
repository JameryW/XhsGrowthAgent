"""Tests for standard MCP transports and outbound HTTP client (M6-2)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import mcp as mcp_routes
from backend.context.models import PromptLayer, TrustClass
from backend.db import captures as cap_db
from backend.mcp import (
    HttpMcpInvoker,
    McpClientBridge,
    McpExternalServerConfig,
    McpToolNotAllowedError,
    load_mcp_servers_from_env,
)
from backend.mcp.sse_broker import McpSseBroker, get_default_sse_broker


@pytest.fixture(autouse=True)
def _clean_mcp_state(monkeypatch: pytest.MonkeyPatch) -> None:
    cap_db._reset_memory_store()
    get_default_sse_broker().reset()
    monkeypatch.delenv("XHS_MCP_SERVERS_JSON", raising=False)
    mcp_routes.reset_mcp_client_bridge_cache()


def _client(user_id: str = "alice") -> TestClient:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(mcp_routes.router, prefix="/api/mcp")
    app.dependency_overrides[get_current_user] = lambda: {"id": user_id, "username": user_id}
    return TestClient(app)


def test_streamable_http_raw_jsonrpc_lifecycle() -> None:
    client = _client()

    init = client.post(
        "/api/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    )
    assert init.status_code == 200
    body = init.json()
    assert "success" not in body  # raw JSON-RPC, not the REST envelope
    assert body["jsonrpc"] == "2.0" and body["id"] == 1
    assert body["result"]["serverInfo"]["name"] == "personal-growth-engine-mcp"
    assert body["result"]["capabilities"] == {"tools": {"listChanged": False}}

    ping = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": "p1", "method": "ping"})
    assert ping.status_code == 200 and ping.json()["result"] == {}

    listed = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert listed.status_code == 200
    names = {tool["name"] for tool in listed.json()["result"]["tools"]}
    assert names == {
        "get_personal_model",
        "search_evidence",
        "list_canonical_assets",
        "ask_digital_twin",
        "list_captures",
        "get_growth_scorecard",
        "list_periodic_reviews",
        "submit_capture",
        "propose_action_intent",
    }

    # Notifications carry no id and must receive 202 with an empty body.
    notif = client.post("/api/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert notif.status_code == 202
    assert notif.content == b""

    batch = client.post(
        "/api/mcp",
        json=[
            {"jsonrpc": "2.0", "id": 10, "method": "ping"},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 11, "method": "unknown/method"},
        ],
    )
    assert batch.status_code == 200
    batched = batch.json()
    assert isinstance(batched, list) and [r["id"] for r in batched] == [10, 11]
    assert batched[0]["result"] == {}
    assert batched[1]["error"]["code"] == -32601

    empty_batch = client.post("/api/mcp", json=[])
    assert empty_batch.status_code == 400
    assert empty_batch.json()["error"]["code"] == -32600

    only_notifications = client.post(
        "/api/mcp", json=[{"jsonrpc": "2.0", "method": "notifications/initialized"}]
    )
    assert only_notifications.status_code == 202


def test_streamable_http_parse_and_invalid_request_errors() -> None:
    client = _client()
    bad_json = client.post(
        "/api/mcp", content=b"{bad", headers={"Content-Type": "application/json"}
    )
    assert bad_json.status_code == 400
    assert bad_json.json()["error"]["code"] == -32700

    bad_request = client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 9})
    assert bad_request.status_code == 200
    payload = bad_request.json()
    assert payload["id"] == 9
    assert payload["error"]["code"] == -32600


def test_streamable_http_tools_call_keeps_capture_untrusted() -> None:
    client = _client()
    resp = client.post(
        "/api/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "submit_capture", "arguments": {"content": "External MCP note"}},
        },
    )
    assert resp.status_code == 200
    data = resp.json()["result"]["data"]
    assert data["trust_class"] == "external_document"
    assert data["verified"] is False


def test_sse_broker_owner_scope_bounds_and_eviction() -> None:
    broker = McpSseBroker(max_sessions=2)
    first = broker.create("alice")
    second = broker.create("bob")

    assert broker.publish(first.session_id, owner_user_id="bob", message={"id": 1}) is False
    assert broker.publish(first.session_id, owner_user_id="alice", message={"id": 1}) is True
    queued = first.queue.get_nowait()
    assert queued == {"id": 1}

    broker.close(first.session_id, owner_user_id="bob")
    assert broker.get(first.session_id, owner_user_id="alice") is first

    third = broker.create("carol")
    assert broker.count() == 2
    assert broker.get(first.session_id, owner_user_id="alice") is None
    assert broker.get(second.session_id, owner_user_id="bob") is second
    assert broker.get(third.session_id, owner_user_id="carol") is third

    broker.reset()
    assert broker.count() == 0


def test_legacy_sse_messages_route_publishes_rpc_response() -> None:
    broker = get_default_sse_broker()
    session = broker.create("alice")
    client = _client("alice")

    resp = client.post(
        f"/api/mcp/messages?session_id={session.session_id}",
        json={"jsonrpc": "2.0", "id": 21, "method": "tools/list"},
    )
    assert resp.status_code == 202
    message = session.queue.get_nowait()
    assert message["id"] == 21
    assert len(message["result"]["tools"]) == 9

    # A different authenticated owner cannot post into alice's session.
    bob = _client("bob")
    denied = bob.post(
        f"/api/mcp/messages?session_id={session.session_id}",
        json={"jsonrpc": "2.0", "id": 22, "method": "ping"},
    )
    assert denied.status_code == 404

    missing = client.post(
        "/api/mcp/messages?session_id=mcp_missing",
        json={"jsonrpc": "2.0", "id": 23, "method": "ping"},
    )
    assert missing.status_code == 404


async def test_http_mcp_invoker_posts_json_rpc_and_bridge_wraps_untrusted() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": "server-ignores-id",
                "result": {"content": [{"type": "text", "text": "external answer"}]},
            },
        )

    transport = httpx.MockTransport(handler)
    config = McpExternalServerConfig(
        server_id="ext_srv",
        display_name="External",
        allowed_tools=["search"],
        url="http://mcp.example/rpc",
        headers={"X-API-Key": "secret-token"},
    )
    invoker = HttpMcpInvoker(
        [config],
        client_factory=lambda: httpx.AsyncClient(transport=transport),
    )
    bridge = McpClientBridge([config], invoker=invoker)

    item = await bridge.invoke_as_context_item(
        server_id="ext_srv", tool_name="search", arguments={"q": "xhs"}
    )
    assert len(captured) == 1
    request = captured[0]
    assert request.method == "POST"
    assert str(request.url) == "http://mcp.example/rpc"
    assert request.headers["x-api-key"] == "secret-token"
    sent = json.loads(request.content.decode("utf-8"))
    assert sent["jsonrpc"] == "2.0"
    assert sent["method"] == "tools/call"
    assert sent["params"] == {"name": "search", "arguments": {"q": "xhs"}}

    assert item.trust_class is TrustClass.EXTERNAL_DOCUMENT
    assert item.verified is False
    assert item.scope == PromptLayer.L5_OBSERVATION.value
    assert "external answer" in item.body
    assert "<untrusted_mcp_observation" in item.body

    with pytest.raises(McpToolNotAllowedError):
        await bridge.invoke_raw(server_id="ext_srv", tool_name="delete_all", arguments={})

    with pytest.raises(McpToolNotAllowedError):
        await McpClientBridge([config], invoker=invoker).invoke_raw(
            server_id="ext_srv", tool_name="not_allowed", arguments={}
        )


async def test_http_mcp_invoker_surfaces_rpc_and_http_errors() -> None:
    def rpc_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"error": {"message": "boom"}})

    config = McpExternalServerConfig(
        server_id="srv", display_name="Srv", allowed_tools=["x"], url="https://mcp.example/rpc"
    )
    invoker = HttpMcpInvoker(
        [config],
        client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(rpc_error)),
    )
    with pytest.raises(RuntimeError, match="boom"):
        await invoker("srv", "x", {})

    def http_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="server down")

    failing = HttpMcpInvoker(
        [config],
        client_factory=lambda: httpx.AsyncClient(transport=httpx.MockTransport(http_error)),
    )
    with pytest.raises(httpx.HTTPStatusError):
        await failing("srv", "x", {})

    with pytest.raises(RuntimeError, match="no transport configuration"):
        await invoker("unknown", "x", {})


def test_load_mcp_servers_from_env_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    assert load_mcp_servers_from_env() == []

    valid = [
        {
            "server_id": "rss",
            "display_name": "RSS Reader",
            "allowed_tools": ["fetch_feed"],
            "url": "https://mcp.example/rss",
            "headers": {"X-Token": "t"},
        }
    ]
    monkeypatch.setenv("XHS_MCP_SERVERS_JSON", json.dumps(valid))
    configs = load_mcp_servers_from_env()
    assert len(configs) == 1
    assert configs[0].server_id == "rss"
    assert configs[0].url == "https://mcp.example/rss"
    assert configs[0].headers == {"X-Token": "t"}

    for bad, match in [
        ("{bad", "not valid JSON"),
        (json.dumps({"server_id": "not-a-list"}), "JSON array"),
        (json.dumps([{"server_id": "a", "display_name": "A"}]), "http\\(s\\) url"),
        (
            json.dumps(
                [
                    {
                        "server_id": "a",
                        "display_name": "A",
                        "url": "ftp://mcp.example",
                    }
                ]
            ),
            "http\\(s\\) url",
        ),
        (
            json.dumps(
                [
                    {
                        "server_id": "a",
                        "display_name": "A",
                        "url": "https://mcp.example/1",
                    },
                    {
                        "server_id": "a",
                        "display_name": "A2",
                        "url": "https://mcp.example/2",
                    },
                ]
            ),
            "duplicate",
        ),
    ]:
        monkeypatch.setenv("XHS_MCP_SERVERS_JSON", bad)
        with pytest.raises(ValueError, match=match):
            load_mcp_servers_from_env()


def test_client_routes_and_env_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client()
    settings = [
        {
            "server_id": "notes",
            "display_name": "Notes",
            "allowed_tools": ["search_notes"],
            "url": "https://mcp.example/notes",
            "headers": {"Authorization": "Bearer super-secret"},
        }
    ]
    monkeypatch.setenv("XHS_MCP_SERVERS_JSON", json.dumps(settings))
    listed = client.get("/api/mcp/client/servers")
    assert listed.status_code == 200
    servers = listed.json()["data"]
    assert servers == [
        {
            "server_id": "notes",
            "display_name": "Notes",
            "allowed_tools": ["search_notes"],
            "timeout_seconds": 5.0,
            "max_response_bytes": 32768,
        }
    ]
    assert "Authorization" not in json.dumps(servers)
    assert "super-secret" not in json.dumps(servers)

    bridge = mcp_routes.get_default_mcp_client_bridge()
    assert mcp_routes.get_default_mcp_client_bridge() is bridge
    # Changing env rebuilds the bridge rather than keeping stale allowlists.
    monkeypatch.setenv("XHS_MCP_SERVERS_JSON", "")
    rebuilt = mcp_routes.get_default_mcp_client_bridge()
    assert rebuilt is not bridge


def test_client_invoke_route_returns_untrusted_observation(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str, dict[str, Any]]] = []

    async def invoker(server_id: str, tool_name: str, arguments: dict[str, Any]) -> Any:
        calls.append((server_id, tool_name, arguments))
        return {"content": [{"type": "text", "text": "note result"}]}

    config = McpExternalServerConfig(
        server_id="notes", display_name="Notes", allowed_tools=["search_notes"]
    )
    bridge = McpClientBridge([config], invoker=invoker)
    monkeypatch.setattr(mcp_routes, "get_default_mcp_client_bridge", lambda: bridge)
    client = _client()

    ok = client.post(
        "/api/mcp/client/invoke",
        json={"server_id": "notes", "tool_name": "search_notes", "arguments": {"q": "ai"}},
    )
    assert ok.status_code == 200
    data = ok.json()["data"]
    assert data["trust_class"] == "external_document"
    assert data["verified"] is False
    assert data["observation"]["scope"] == PromptLayer.L5_OBSERVATION.value
    assert "note result" in data["observation"]["body"]
    assert calls == [("notes", "search_notes", {"q": "ai"})]

    denied = client.post(
        "/api/mcp/client/invoke",
        json={"server_id": "notes", "tool_name": "erase_notes", "arguments": {}},
    )
    assert denied.status_code == 403

    monkeypatch.setattr(
        mcp_routes,
        "get_default_mcp_client_bridge",
        lambda: McpClientBridge([config]),
    )
    no_transport = client.post(
        "/api/mcp/client/invoke",
        json={"server_id": "notes", "tool_name": "search_notes", "arguments": {}},
    )
    assert no_transport.status_code == 400
