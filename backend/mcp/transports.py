"""Outbound HTTP transport for external MCP servers (M6-2).

External servers are configured through ``XHS_MCP_SERVERS_JSON`` (a JSON array
of :class:`McpExternalServerConfig` objects with an http(s) ``url``).  The
transport only speaks JSON-RPC ``tools/call`` to an explicitly allowlisted
server/tool pair; the bridge still enforces the allowlist and wraps every
response as an untrusted L5 ``external_document`` observation.
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Callable, Sequence
from typing import Any

import httpx

from backend.mcp.client import McpClientBridge
from backend.mcp.models import McpExternalServerConfig

__all__ = [
    "MCP_SERVERS_VAR",
    "HttpMcpInvoker",
    "build_mcp_client_bridge_from_env",
    "load_mcp_servers_from_env",
]

MCP_SERVERS_VAR = "XHS_MCP_SERVERS_JSON"


def load_mcp_servers_from_env() -> list[McpExternalServerConfig]:
    """Parse and validate outbound MCP server configurations from the env.

    Invalid configuration fails loudly instead of silently disabling the
    integration or falling back to a less constrained transport.
    """
    raw = os.environ.get(MCP_SERVERS_VAR, "").strip()
    if not raw:
        return []
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise ValueError(f"{MCP_SERVERS_VAR} is not valid JSON: {exc}") from exc
    if not isinstance(payload, list):
        raise ValueError(f"{MCP_SERVERS_VAR} must be a JSON array of server objects")
    configs: list[McpExternalServerConfig] = []
    seen: set[str] = set()
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("each MCP server entry must be a JSON object")
        config = McpExternalServerConfig.model_validate(item)
        if config.server_id in seen:
            raise ValueError(f"duplicate MCP server_id: {config.server_id!r}")
        if not config.url.startswith(("http://", "https://")):
            raise ValueError(f"MCP server {config.server_id!r} must configure an http(s) url")
        seen.add(config.server_id)
        configs.append(config)
    return configs


class HttpMcpInvoker:
    """JSON-RPC over HTTP transport for allowlisted external MCP tools."""

    def __init__(
        self,
        servers: Sequence[McpExternalServerConfig],
        *,
        client_factory: Callable[[], httpx.AsyncClient] | None = None,
    ) -> None:
        self._servers = {config.server_id: config for config in servers}
        self._client_factory = client_factory

    async def __call__(
        self,
        server_id: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> Any:
        config = self._servers.get(server_id)
        if config is None:
            raise RuntimeError(f"MCP server {server_id!r} has no transport configuration")
        if not config.url:
            raise RuntimeError(f"MCP server {server_id!r} has no url configured")
        request = {
            "jsonrpc": "2.0",
            "id": f"xhs-{uuid.uuid4().hex[:12]}",
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": dict(arguments or {})},
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            **config.headers,
        }
        client = (
            self._client_factory()
            if self._client_factory is not None
            else httpx.AsyncClient(timeout=config.timeout_seconds)
        )
        async with client:
            response = await client.post(
                config.url,
                json=request,
                headers=headers,
                timeout=config.timeout_seconds,
            )
            response.raise_for_status()
            try:
                data = response.json()
            except ValueError as exc:
                raise RuntimeError("MCP server returned non-JSON response") from exc
        if not isinstance(data, dict):
            raise RuntimeError("MCP server returned an unexpected response shape")
        error = data.get("error")
        if error:
            message = error.get("message") if isinstance(error, dict) else str(error)
            raise RuntimeError(f"MCP server error: {message}")
        if "result" not in data:
            raise RuntimeError("MCP server response is missing result")
        return data["result"]


def build_mcp_client_bridge_from_env() -> McpClientBridge:
    """Build the process MCP client bridge from ``XHS_MCP_SERVERS_JSON``."""
    configs = load_mcp_servers_from_env()
    if not configs:
        return McpClientBridge()
    return McpClientBridge(configs, invoker=HttpMcpInvoker(configs))
