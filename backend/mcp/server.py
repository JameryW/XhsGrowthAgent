"""PersonalGrowthMcpServer — strictly read_only & intent_only JSON-RPC 2.0 server (M3-2).

Exposes exactly 9 tools:
1. ``get_personal_model`` (read_only)
2. ``search_evidence`` (read_only)
3. ``list_canonical_assets`` (read_only)
4. ``ask_digital_twin`` (read_only)
5. ``list_captures`` (read_only — Capture Inbox / distilled knowledge cards)
6. ``get_growth_scorecard`` (read_only — 4D scorecard with honest empty states)
7. ``list_periodic_reviews`` (read_only — periodic review briefs)
8. ``submit_capture`` (intent_only — forces EXTERNAL_DOCUMENT / verified=False)
9. ``propose_action_intent`` (intent_only — strictly pending_confirmation, rejects publish)

Zero external-write, publish, execute, or delete tools are exposed.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from backend.creator_agent.advisor import CreatorAdvisor
from backend.creator_agent.digital_twin import DigitalTwinRequest, ask_digital_twin
from backend.creator_agent.models import ActionCapability, ActionIntentRequest, ActionStatus
from backend.creator_agent.repository import ActionValidationError, CreatorModelMissingError
from backend.db.canonical_assets import list_canonical_assets
from backend.db.captures import CaptureSourceKind, CaptureStatus, list_capture_items
from backend.db.growth_scorecard import list_periodic_reviews
from backend.mcp.models import (
    McpJsonRpcRequest,
    McpJsonRpcResponse,
    McpServerAuditReport,
    McpToolAccess,
    McpToolDescriptor,
)
from backend.services.capture_service import create_capture
from backend.services.growth_scorecard import compute_growth_scorecard

__all__ = [
    "MCP_SERVER_TOOLS",
    "PersonalGrowthMcpServer",
    "audit_mcp_server_surface",
]

AccountOwnerChecker = Callable[[str, str], Awaitable[Any]]

_FORBIDDEN_WRITE_VERBS: tuple[str, ...] = (
    "publish",
    "delete",
    "erase",
    "execute",
    "send_dm",
    "post_",
    "remove_",
)

MCP_SERVER_TOOLS: tuple[McpToolDescriptor, ...] = (
    McpToolDescriptor(
        name="get_personal_model",
        description="Read the active versioned PersonalModel for an owned account.",
        access=McpToolAccess.READ_ONLY,
        input_schema={
            "type": "object",
            "properties": {"account_id": {"type": "string"}},
            "required": ["account_id"],
        },
        mutates_external_state=False,
    ),
    McpToolDescriptor(
        name="search_evidence",
        description="Search the read-only Evidence Graph for an owned account.",
        access=McpToolAccess.READ_ONLY,
        input_schema={
            "type": "object",
            "properties": {
                "account_id": {"type": "string"},
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "required": ["account_id"],
        },
        mutates_external_state=False,
    ),
    McpToolDescriptor(
        name="list_canonical_assets",
        description="List CanonicalAssets owned by the authenticated person.",
        access=McpToolAccess.READ_ONLY,
        input_schema={
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 100}},
        },
        mutates_external_state=False,
    ),
    McpToolDescriptor(
        name="ask_digital_twin",
        description="Query the grounded Digital Twin (read-only, zero action proposals).",
        access=McpToolAccess.READ_ONLY,
        input_schema={
            "type": "object",
            "properties": {
                "account_id": {"type": "string"},
                "question": {"type": "string"},
                "audience_id": {"type": "string"},
                "max_citations": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            "required": ["account_id", "question"],
        },
        mutates_external_state=False,
    ),
    McpToolDescriptor(
        name="list_captures",
        description=(
            "List or search the owner's Capture Inbox items and distilled knowledge cards "
            "(read-only, owner-scoped)."
        ),
        access=McpToolAccess.READ_ONLY,
        input_schema={
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["inbox", "distilled", "archived"],
                },
                "source_kind": {
                    "type": "string",
                    "enum": [kind.value for kind in CaptureSourceKind],
                },
                "tag": {"type": "string"},
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
        },
        mutates_external_state=False,
    ),
    McpToolDescriptor(
        name="get_growth_scorecard",
        description=(
            "Compute the owner's 4D Personal Growth Scorecard from durable records "
            "(read-only, honest empty states)."
        ),
        access=McpToolAccess.READ_ONLY,
        input_schema={
            "type": "object",
            "properties": {
                "period_days": {"type": "integer", "minimum": 1, "maximum": 365},
            },
        },
        mutates_external_state=False,
    ),
    McpToolDescriptor(
        name="list_periodic_reviews",
        description="List the owner's saved periodic growth review briefs (read-only).",
        access=McpToolAccess.READ_ONLY,
        input_schema={
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50}},
        },
        mutates_external_state=False,
    ),
    McpToolDescriptor(
        name="submit_capture",
        description=(
            "Submit an external conversation capture into Capture Inbox "
            "(forced EXTERNAL_DOCUMENT, verified=False; never mutates PersonalModel)."
        ),
        access=McpToolAccess.INTENT_ONLY,
        input_schema={
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "title": {"type": "string"},
                "source_ref": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
                "account_id": {"type": "string"},
            },
            "required": ["content"],
        },
        mutates_external_state=False,
    ),
    McpToolDescriptor(
        name="propose_action_intent",
        description=(
            "Create a pending_confirmation non-publish ActionIntent via CreatorAdvisor.plan_action "
            "(never resolves or executes external actions)."
        ),
        access=McpToolAccess.INTENT_ONLY,
        input_schema={
            "type": "object",
            "properties": {
                "account_id": {"type": "string"},
                "decision_id": {"type": "string"},
                "action_kind": {
                    "type": "string",
                    "enum": ["compare_options", "save_shortlist", "request_more_evidence"],
                },
                "candidate_ids": {"type": "array", "items": {"type": "string"}},
                "rationale": {"type": "string"},
            },
            "required": ["account_id", "decision_id", "action_kind"],
        },
        mutates_external_state=False,
    ),
)

_TOOL_MAP: dict[str, McpToolDescriptor] = {tool.name: tool for tool in MCP_SERVER_TOOLS}


class PersonalGrowthMcpServer:
    """In-process JSON-RPC 2.0 MCP server scoped strictly to one authenticated owner."""

    SERVER_NAME = "personal-growth-engine-mcp"
    PROTOCOL_VERSION = "2025-03-26"

    def __init__(
        self,
        *,
        advisor_factory: Callable[[], CreatorAdvisor],
        account_owner_checker: AccountOwnerChecker | None = None,
    ) -> None:
        self._advisor_factory = advisor_factory
        self._account_owner_checker = account_owner_checker

    def list_tools(self) -> list[McpToolDescriptor]:
        return list(MCP_SERVER_TOOLS)

    async def _check_account(self, owner_user_id: str, account_id: str) -> str:
        clean = (account_id or "").strip()
        if not clean:
            raise ValueError("account_id is required")
        if self._account_owner_checker is not None:
            await self._account_owner_checker(owner_user_id, clean)
        return clean

    async def handle_rpc(
        self,
        request: McpJsonRpcRequest,
        *,
        owner_user_id: str,
    ) -> McpJsonRpcResponse:
        owner = (owner_user_id or "").strip()
        if not owner:
            return McpJsonRpcResponse(
                id=request.id,
                error={"code": -32001, "message": "Authenticated owner_user_id required"},
            )

        if request.method == "ping":
            return McpJsonRpcResponse(id=request.id, result={})

        if request.method == "initialize":
            return McpJsonRpcResponse(
                id=request.id,
                result={
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "serverInfo": {"name": self.SERVER_NAME, "version": "1.0.0"},
                    "capabilities": {"tools": {"listChanged": False}},
                },
            )

        if request.method == "tools/list":
            return McpJsonRpcResponse(
                id=request.id,
                result={"tools": [t.model_dump(mode="json") for t in MCP_SERVER_TOOLS]},
            )

        if request.method != "tools/call":
            return McpJsonRpcResponse(
                id=request.id,
                error={"code": -32601, "message": f"Method not found: {request.method}"},
            )

        tool_name = str(request.params.get("name") or "").strip()
        arguments = request.params.get("arguments") or {}
        if tool_name not in _TOOL_MAP:
            return McpJsonRpcResponse(
                id=request.id,
                error={"code": -32602, "message": f"Unknown tool: {tool_name}"},
            )
        if not isinstance(arguments, dict):
            return McpJsonRpcResponse(
                id=request.id,
                error={"code": -32602, "message": "arguments must be an object"},
            )

        try:
            payload = await self._dispatch_tool(tool_name, arguments, owner_user_id=owner)
        except (ValueError, ActionValidationError) as exc:
            return McpJsonRpcResponse(
                id=request.id,
                error={"code": -32602, "message": str(exc)},
            )
        except CreatorModelMissingError as exc:
            return McpJsonRpcResponse(
                id=request.id,
                error={"code": -32004, "message": str(exc)},
            )
        except Exception as exc:
            return McpJsonRpcResponse(
                id=request.id,
                error={"code": -32000, "message": str(exc)},
            )

        return McpJsonRpcResponse(
            id=request.id,
            result={"tool": tool_name, "data": payload},
        )

    async def _dispatch_tool(
        self,
        name: str,
        args: dict[str, Any],
        *,
        owner_user_id: str,
    ) -> Any:
        if name == "get_personal_model":
            account_id = await self._check_account(owner_user_id, str(args.get("account_id") or ""))
            model = await self._advisor_factory()._repository.get_model(account_id)
            if model is None:
                raise CreatorModelMissingError(account_id)
            return model.model_dump(mode="json")

        if name == "search_evidence":
            account_id = await self._check_account(owner_user_id, str(args.get("account_id") or ""))
            query = str(args.get("query") or "").strip().lower()
            limit = max(1, min(50, int(args.get("limit") or 20)))
            entries = await self._advisor_factory().list_evidence(account_id)
            if query:
                entries = [
                    e
                    for e in entries
                    if query in e.evidence.claim.lower()
                    or query in e.evidence.source_ref.lower()
                    or query in e.evidence.evidence_id.lower()
                ]
            return [e.model_dump(mode="json") for e in entries[:limit]]

        if name == "list_canonical_assets":
            limit = max(1, min(100, int(args.get("limit") or 50)))
            assets = await list_canonical_assets(owner_user_id, limit=limit)
            return [a.model_dump(mode="json") for a in assets]

        if name == "ask_digital_twin":
            account_id = await self._check_account(owner_user_id, str(args.get("account_id") or ""))
            question = str(args.get("question") or "").strip()
            if not question:
                raise ValueError("question is required")
            resp = await ask_digital_twin(
                self._advisor_factory(),
                DigitalTwinRequest(
                    account_id=account_id,
                    question=question,
                    audience_id=(
                        str(args["audience_id"]).strip() if args.get("audience_id") else None
                    ),
                    max_citations=max(1, min(20, int(args.get("max_citations") or 5))),
                    propose_action_kind=None,
                ),
            )
            return resp.model_dump(mode="json")

        if name == "list_captures":
            limit = max(1, min(100, int(args.get("limit") or 20)))
            raw_status = args.get("status")
            status = CaptureStatus(str(raw_status).strip()) if raw_status else None
            raw_source = args.get("source_kind")
            source_kind = CaptureSourceKind(str(raw_source).strip().lower()) if raw_source else None
            tag = str(args.get("tag") or "").strip() or None
            query = str(args.get("query") or "").strip() or None
            items = await list_capture_items(
                owner_user_id=owner_user_id,
                status=status,
                source_kind=source_kind,
                tag=tag,
                query=query,
                limit=limit,
            )
            return [item.model_dump(mode="json") for item in items]

        if name == "get_growth_scorecard":
            days = max(1, min(365, int(args.get("period_days") or 7)))
            scorecard = await compute_growth_scorecard(
                owner_user_id=owner_user_id,
                period_days=days,
            )
            return scorecard.model_dump(mode="json")

        if name == "list_periodic_reviews":
            limit = max(1, min(50, int(args.get("limit") or 10)))
            return await list_periodic_reviews(owner_user_id, limit=limit)

        if name == "submit_capture":
            content = str(args.get("content") or "").strip()
            if not content:
                raise ValueError("content is required")
            account_id = str(args.get("account_id") or "").strip()
            if account_id:
                account_id = await self._check_account(owner_user_id, account_id)
            item = await create_capture(
                owner_user_id=owner_user_id,
                content=content,
                source_kind=CaptureSourceKind.CONVERSATION,
                title=str(args.get("title") or "").strip(),
                source_ref=str(args.get("source_ref") or "").strip(),
                tags=[str(t).strip() for t in (args.get("tags") or []) if str(t).strip()],
                account_id=account_id,
            )
            return item.model_dump(mode="json")

        if name == "propose_action_intent":
            account_id = await self._check_account(owner_user_id, str(args.get("account_id") or ""))
            decision_id = str(args.get("decision_id") or "").strip()
            raw_kind = str(args.get("action_kind") or "").strip()
            if not decision_id or not raw_kind:
                raise ValueError("decision_id and action_kind are required")
            action_kind = ActionCapability(raw_kind)
            if action_kind is ActionCapability.PUBLISH:
                raise ActionValidationError(
                    "MCP propose_action_intent refuses publish intents; use review workflow"
                )
            intent = await self._advisor_factory().plan_action(
                ActionIntentRequest(
                    account_id=account_id,
                    decision_id=decision_id,
                    action_kind=action_kind,
                    candidate_ids=[str(c) for c in (args.get("candidate_ids") or [])],
                    idempotency_key=(
                        str(args.get("idempotency_key") or "").strip()
                        or f"mcp:{owner_user_id}:{decision_id}:{action_kind.value}"
                    ),
                )
            )
            if intent.status is not ActionStatus.PENDING_CONFIRMATION:
                raise ActionValidationError(
                    f"expected pending_confirmation intent, got {intent.status.value}"
                )
            return intent.model_dump(mode="json")

        raise ValueError(f"Unsupported tool: {name}")


def audit_mcp_server_surface(
    server: PersonalGrowthMcpServer | None = None,
) -> McpServerAuditReport:
    """Assert zero direct external-write / execute / publish tools are exposed."""
    tools = server.list_tools() if server is not None else list(MCP_SERVER_TOOLS)
    direct_write_tools: list[str] = []
    for tool in tools:
        lowered = tool.name.lower()
        if (
            tool.mutates_external_state
            or tool.access not in {McpToolAccess.READ_ONLY, McpToolAccess.INTENT_ONLY}
            or any(verb in lowered for verb in _FORBIDDEN_WRITE_VERBS)
        ):
            direct_write_tools.append(tool.name)
    return McpServerAuditReport(
        tool_count=len(tools),
        allowed_tools=[t.name for t in tools],
        direct_write_tools=direct_write_tools,
        passed=not direct_write_tools,
    )
