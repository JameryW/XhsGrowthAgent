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

__all__ = [
    "MCP_SERVER_TOOLS",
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
]
