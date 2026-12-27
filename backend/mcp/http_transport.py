"""Standard MCP JSON-RPC HTTP dispatch helpers (M6-2).

Kept free of FastAPI so both the Streamable-HTTP POST endpoint and the legacy
SSE ``/messages`` endpoint share identical validation and error semantics.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from backend.mcp.models import McpJsonRpcRequest
from backend.mcp.server import PersonalGrowthMcpServer

__all__ = ["dispatch_mcp_payload"]


def _rpc_error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


async def _dispatch_one(
    payload: Any,
    *,
    owner_user_id: str,
    server: PersonalGrowthMcpServer,
) -> tuple[int, dict[str, Any] | None]:
    if not isinstance(payload, dict):
        return 200, _rpc_error(None, -32600, "Invalid Request: expected a JSON object")
    request_id = payload.get("id")
    # JSON-RPC notifications (no id) must never get a response body.
    if "id" not in payload:
        return 202, None
    try:
        request = McpJsonRpcRequest.model_validate(payload)
    except ValidationError as exc:
        detail = exc.errors()[0].get("msg", "validation failed")
        return 200, _rpc_error(request_id, -32600, f"Invalid Request: {detail}")
    response = await server.handle_rpc(request, owner_user_id=owner_user_id)
    return 200, response.model_dump(mode="json")


async def dispatch_mcp_payload(
    payload: Any,
    *,
    owner_user_id: str,
    server: PersonalGrowthMcpServer,
) -> tuple[int, dict[str, Any] | list[dict[str, Any]] | None]:
    """Dispatch one JSON-RPC message or batch; returns (status_code, body)."""
    if isinstance(payload, list):
        if not payload:
            return 400, _rpc_error(None, -32600, "Invalid Request: empty batch")
        responses: list[dict[str, Any]] = []
        for item in payload:
            _, response = await _dispatch_one(
                item,
                owner_user_id=owner_user_id,
                server=server,
            )
            if response is not None:
                responses.append(response)
        if not responses:
            return 202, None
        return 200, responses
    return await _dispatch_one(payload, owner_user_id=owner_user_id, server=server)
