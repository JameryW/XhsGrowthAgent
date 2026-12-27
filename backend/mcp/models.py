"""Typed models for the Bidirectional MCP Gateway (M3-2)."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

__all__ = [
    "McpExternalServerConfig",
    "McpJsonRpcRequest",
    "McpJsonRpcResponse",
    "McpServerAuditReport",
    "McpToolAccess",
    "McpToolDescriptor",
]


class McpToolAccess(StrEnum):
    """Allowed access classes for tools exposed by PersonalGrowthMcpServer."""

    READ_ONLY = "read_only"
    INTENT_ONLY = "intent_only"


class McpToolDescriptor(BaseModel):
    """Descriptor for one MCP tool exposed over JSON-RPC 2.0."""

    name: str
    description: str
    access: McpToolAccess
    input_schema: dict[str, Any] = Field(default_factory=dict)
    mutates_external_state: bool = False


class McpJsonRpcRequest(BaseModel):
    """JSON-RPC 2.0 request envelope."""

    jsonrpc: Literal["2.0"] = "2.0"
    id: str | int | None = None
    method: str = Field(min_length=1, max_length=128)
    params: dict[str, Any] = Field(default_factory=dict)


class McpJsonRpcResponse(BaseModel):
    """JSON-RPC 2.0 response envelope."""

    jsonrpc: Literal["2.0"] = "2.0"
    id: str | int | None = None
    result: Any = None
    error: dict[str, Any] | None = None


class McpServerAuditReport(BaseModel):
    """Static surface audit confirming zero direct external-write tools."""

    tool_count: int
    allowed_tools: list[str]
    direct_write_tools: list[str]
    passed: bool


class McpExternalServerConfig(BaseModel):
    """Allowlisted configuration for an external MCP server consumed by the client bridge."""

    server_id: str = Field(min_length=1, max_length=80)
    display_name: str = Field(min_length=1, max_length=160)
    allowed_tools: list[str] = Field(default_factory=list, max_length=100)
    timeout_seconds: float = Field(default=5.0, ge=0.1, le=30.0)
    max_response_bytes: int = Field(default=32_768, ge=256, le=262_144)
    transport: Literal["http"] = "http"
    url: str = Field(default="", max_length=2048)
    headers: dict[str, str] = Field(default_factory=dict)
