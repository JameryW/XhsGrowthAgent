"""Bidirectional MCP Gateway (M3-2) kept separate from backend/tools/**."""

from backend.mcp.client import McpClientBridge, McpToolNotAllowedError, audit_mcp_client_surface
from backend.mcp.models import (
    McpExternalServerConfig,
    McpJsonRpcRequest,
    McpJsonRpcResponse,
    McpServerAuditReport,
    McpToolAccess,
    McpToolDescriptor,
)
from backend.mcp.server import (
    MCP_SERVER_TOOLS,
    PersonalGrowthMcpServer,
    audit_mcp_server_surface,
)
from backend.mcp.transports import (
    HttpMcpInvoker,
    build_mcp_client_bridge_from_env,
    load_mcp_servers_from_env,
)

__all__ = [
    "MCP_SERVER_TOOLS",
    "HttpMcpInvoker",
    "McpClientBridge",
    "McpExternalServerConfig",
    "McpJsonRpcRequest",
    "McpJsonRpcResponse",
    "McpServerAuditReport",
    "McpToolAccess",
    "McpToolDescriptor",
    "McpToolNotAllowedError",
    "PersonalGrowthMcpServer",
    "audit_mcp_client_surface",
    "audit_mcp_server_surface",
    "build_mcp_client_bridge_from_env",
    "load_mcp_servers_from_env",
]
