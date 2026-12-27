"""Authenticated HTTP routes for the Bidirectional MCP Gateway (M3-2)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from backend.api.account_scope import require_owned_account
from backend.api.deps import get_current_user
from backend.api.responses import ApiResponse, success
from backend.creator_agent import CreatorAdvisor
from backend.db.creator_agent import get_repository
from backend.mcp.client import McpClientBridge, audit_mcp_client_surface
from backend.mcp.models import McpJsonRpcRequest
from backend.mcp.server import (
    MCP_SERVER_TOOLS,
    PersonalGrowthMcpServer,
    audit_mcp_server_surface,
)

router = APIRouter()

_default_client_bridge = McpClientBridge()


def _get_server() -> PersonalGrowthMcpServer:
    return PersonalGrowthMcpServer(
        advisor_factory=lambda: CreatorAdvisor(get_repository()),
        account_owner_checker=require_owned_account,
    )


def get_default_mcp_client_bridge() -> McpClientBridge:
    """Return the process-level allowlisted outbound MCP client bridge."""
    return _default_client_bridge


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
