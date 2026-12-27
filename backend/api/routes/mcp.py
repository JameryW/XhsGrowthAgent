"""Authenticated HTTP routes for the Bidirectional MCP Gateway (M3-2 + M6-2).

Besides the earlier envelope-wrapped endpoints, this module now exposes:

- ``POST /api/mcp`` — raw JSON-RPC 2.0 (MCP Streamable HTTP request/response);
- ``GET /api/mcp/sse`` + ``POST /api/mcp/messages`` — legacy MCP HTTP+SSE transport;
- ``GET /api/mcp/client/servers`` + ``POST /api/mcp/client/invoke`` — allowlisted
  outbound MCP calls returning untrusted L5 observations.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from backend.api.account_scope import require_owned_account
from backend.api.deps import get_current_user
from backend.api.responses import ApiResponse, success
from backend.creator_agent import CreatorAdvisor
from backend.db.creator_agent import get_repository
from backend.mcp.client import McpClientBridge, McpToolNotAllowedError, audit_mcp_client_surface
from backend.mcp.http_transport import dispatch_mcp_payload
from backend.mcp.models import McpJsonRpcRequest
from backend.mcp.server import (
    MCP_SERVER_TOOLS,
    PersonalGrowthMcpServer,
    audit_mcp_server_surface,
)
from backend.mcp.sse_broker import get_default_sse_broker
from backend.mcp.transports import MCP_SERVERS_VAR, build_mcp_client_bridge_from_env

router = APIRouter()

_default_client_bridge: McpClientBridge | None = None
_default_client_bridge_env: str | None = None


def _get_server() -> PersonalGrowthMcpServer:
    return PersonalGrowthMcpServer(
        advisor_factory=lambda: CreatorAdvisor(get_repository()),
        account_owner_checker=require_owned_account,
    )


def get_default_mcp_client_bridge() -> McpClientBridge:
    """Return the process-level allowlisted outbound MCP client bridge.

    Rebuilt whenever ``XHS_MCP_SERVERS_JSON`` changes so configuration stays
    explicit and testable; invalid configuration raises loudly.
    """
    global _default_client_bridge, _default_client_bridge_env
    raw = os.environ.get(MCP_SERVERS_VAR, "").strip()
    if _default_client_bridge is None or _default_client_bridge_env != raw:
        _default_client_bridge = build_mcp_client_bridge_from_env()
        _default_client_bridge_env = raw
    return _default_client_bridge


def reset_mcp_client_bridge_cache() -> None:
    """Drop the cached outbound bridge (test isolation only)."""
    global _default_client_bridge, _default_client_bridge_env
    _default_client_bridge = None
    _default_client_bridge_env = None


@router.get("/tools")
async def list_mcp_tools(
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    """List the 6 read_only/intent_only tools exposed by PersonalGrowthMcpServer."""
    _ = user
    return success(data=[tool.model_dump(mode="json") for tool in MCP_SERVER_TOOLS])


@router.post("/rpc")
async def handle_mcp_rpc(
    request: McpJsonRpcRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Dispatch one JSON-RPC 2.0 request scoped strictly to the authenticated caller."""
    response = await _get_server().handle_rpc(request, owner_user_id=str(user["id"]).strip())
    return success(data=response.model_dump(mode="json"))


@router.get("/audit")
async def get_mcp_audit(
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Return server/client MCP surface audit confirming zero direct external writes."""
    _ = user
    server_report = audit_mcp_server_surface(_get_server())
    client_report = audit_mcp_client_surface(get_default_mcp_client_bridge())
    return success(
        data={
            "server": server_report.model_dump(mode="json"),
            "client": client_report,
        }
    )


@router.post("")
async def mcp_streamable_http(
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """MCP Streamable HTTP endpoint — raw JSON-RPC 2.0 request/response (no envelope)."""
    raw = await request.body()
    try:
        payload = json.loads(raw.decode("utf-8")) if raw else None
    except (UnicodeDecodeError, ValueError):
        return JSONResponse(
            status_code=400,
            content={
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            },
        )
    status_code, body = await dispatch_mcp_payload(
        payload,
        owner_user_id=str(user["id"]).strip(),
        server=_get_server(),
    )
    if body is None:
        return Response(status_code=status_code)
    return JSONResponse(status_code=status_code, content=body)


@router.get("/sse")
async def open_mcp_sse_stream(
    user: dict[str, Any] = Depends(get_current_user),
) -> StreamingResponse:
    """Legacy MCP HTTP+SSE transport: stream an ``endpoint`` event then messages."""
    owner = str(user["id"]).strip()
    broker = get_default_sse_broker()
    session = broker.create(owner)

    async def _event_stream() -> Any:
        try:
            yield (f"event: endpoint\ndata: /api/mcp/messages?session_id={session.session_id}\n\n")
            while True:
                try:
                    message = await asyncio.wait_for(session.queue.get(), timeout=15.0)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield (
                    "event: message\ndata: "
                    f"{json.dumps(message, ensure_ascii=False, separators=(',', ':'))}\n\n"
                )
        finally:
            broker.close(session.session_id, owner_user_id=owner)

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/messages")
async def post_mcp_sse_message(
    request: Request,
    session_id: str = Query(..., min_length=1),
    user: dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Accept one JSON-RPC message for an open legacy SSE session."""
    owner = str(user["id"]).strip()
    broker = get_default_sse_broker()
    if broker.get(session_id, owner_user_id=owner) is None:
        raise HTTPException(status_code=404, detail="MCP SSE session not found")
    try:
        payload = await request.json()
    except ValueError:
        return JSONResponse(
            status_code=400,
            content={
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            },
        )
    status_code, body = await dispatch_mcp_payload(
        payload,
        owner_user_id=owner,
        server=_get_server(),
    )
    if body is not None and not broker.publish(session_id, owner_user_id=owner, message=body):
        raise HTTPException(status_code=404, detail="MCP SSE session not found")
    # Legacy SSE transport acknowledges every accepted message with 202; the
    # JSON-RPC response itself is delivered over the open SSE stream.
    _ = status_code
    return Response(status_code=202)


class McpClientInvokeRequest(BaseModel):
    server_id: str = Field(min_length=1, max_length=80)
    tool_name: str = Field(min_length=1, max_length=160)
    arguments: dict[str, Any] = Field(default_factory=dict)


@router.get("/client/servers")
async def list_mcp_client_servers(
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[list[dict[str, Any]]]:
    """List allowlisted outbound MCP servers (never exposes headers/secrets)."""
    _ = user
    audit = audit_mcp_client_surface(get_default_mcp_client_bridge())
    return success(data=list(audit["servers"]))


@router.post("/client/invoke")
async def invoke_mcp_client_tool(
    request: McpClientInvokeRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> ApiResponse[dict[str, Any]]:
    """Call an allowlisted external MCP tool and return an untrusted L5 observation."""
    _ = user
    bridge = get_default_mcp_client_bridge()
    try:
        item = await bridge.invoke_as_context_item(
            server_id=request.server_id,
            tool_name=request.tool_name,
            arguments=request.arguments,
        )
    except McpToolNotAllowedError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - upstream transport failures map to 502
        raise HTTPException(status_code=502, detail=f"MCP upstream call failed: {exc}") from exc
    return success(
        data={
            "observation": item.model_dump(mode="json"),
            "trust_class": item.trust_class.value,
            "verified": item.verified,
        }
    )
