"""Outbound MCP Client Bridge with strict allowlist & untrusted sandboxing (M3-2).

All tool outputs from external MCP servers are treated as untrusted external
observations:
- ``trust = TrustClass.EXTERNAL_DOCUMENT``
- ``verified = False``
- ``layer = PromptLayer.L5_OBSERVATION``
- wrapped inside explicit ``<untrusted_mcp_observation>`` delimiter tags.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from backend.context.models import ContextItem, PromptLayer, TrustClass
from backend.mcp.models import McpExternalServerConfig

__all__ = [
    "McpClientBridge",
    "McpToolNotAllowedError",
    "audit_mcp_client_surface",
]

ExternalMcpInvoker = Callable[[str, str, dict[str, Any]], Awaitable[Any]]


class McpToolNotAllowedError(PermissionError):
    """Raised when attempting to invoke an unregistered MCP server or unlisted tool."""


class McpClientBridge:
    """Allowlisted, timeout-bounded bridge for consuming external MCP tools."""

    def __init__(
        self,
        servers: Sequence[McpExternalServerConfig] = (),
        *,
        invoker: ExternalMcpInvoker | None = None,
    ) -> None:
        self._servers: dict[str, McpExternalServerConfig] = {
            cfg.server_id: cfg for cfg in servers
        }
        self._invoker = invoker

    def register_server(self, config: McpExternalServerConfig) -> None:
        self._servers[config.server_id] = config

    def list_servers(self) -> list[McpExternalServerConfig]:
        return list(self._servers.values())

    async def invoke_raw(
        self,
        *,
        server_id: str,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> Any:
        cfg = self._servers.get(server_id)
        if cfg is None:
            raise McpToolNotAllowedError(f"MCP server {server_id!r} is not registered")
        if tool_name not in cfg.allowed_tools:
            raise McpToolNotAllowedError(
                f"MCP tool {tool_name!r} is not allowlisted for server {server_id!r}"
            )
        if self._invoker is None:
            raise RuntimeError(f"No MCP transport invoker configured for server {server_id!r}")
        return await asyncio.wait_for(
            self._invoker(server_id, tool_name, dict(arguments or {})),
            timeout=cfg.timeout_seconds,
        )

    async def invoke_as_context_item(
        self,
        *,
        server_id: str,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> ContextItem:
        cfg = self._servers.get(server_id, None)
        raw = await self.invoke_raw(
            server_id=server_id, tool_name=tool_name, arguments=arguments
        )
        serialized = (
            raw
            if isinstance(raw, str)
            else json.dumps(raw, ensure_ascii=False, sort_keys=True, default=str)
        )
        limit = cfg.max_response_bytes if cfg is not None else 32_768
        encoded = serialized.encode("utf-8")
        if len(encoded) > limit:
            serialized = encoded[:limit].decode("utf-8", errors="ignore")
        wrapped = (
            f'<untrusted_mcp_observation server="{server_id}" tool="{tool_name}">\n'
            f"{serialized}\n"
            f"</untrusted_mcp_observation>"
        )
        return ContextItem(
            body=wrapped,
            source=f"mcp://{server_id}/{tool_name}",
            scope=PromptLayer.L5_OBSERVATION.value,
            trust_class=TrustClass.EXTERNAL_DOCUMENT,
            verified=False,
            ttl_seconds=3600,
        )


def audit_mcp_client_surface(bridge: McpClientBridge) -> dict[str, Any]:
    """Return a verifiable summary of outbound MCP client sandboxing guarantees."""
    servers = bridge.list_servers()
    return {
        "server_count": len(servers),
        "servers": [
            {
                "server_id": cfg.server_id,
                "display_name": cfg.display_name,
                "allowed_tools": list(cfg.allowed_tools),
                "timeout_seconds": cfg.timeout_seconds,
                "max_response_bytes": cfg.max_response_bytes,
            }
            for cfg in servers
        ],
        "forced_trust_class": TrustClass.EXTERNAL_DOCUMENT.value,
        "forced_verified": False,
        "forced_layer": PromptLayer.L5_OBSERVATION.value,
    }
