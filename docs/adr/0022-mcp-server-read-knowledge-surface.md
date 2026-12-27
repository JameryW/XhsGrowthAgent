# ADR-0022: MCP Server Read-Only Knowledge and Growth Read Surface

- Status: Accepted (amends ADR-0012 tool count)
- Date: 2026-12-27

## Context

ADR-0012 fixed the MCP Server at six tools (four read-only + two intent-only). The roadmap's Plane 3 promises external AI assistants access to "read-only cognition retrieval, knowledge-card / canonical-asset queries, decision suggestions" and controlled captures/intents. Captures and distilled knowledge cards, the 4D Personal Growth Scorecard, and saved periodic review briefs were not reachable over MCP, so external assistants could not see the creator's actual evidence base or growth state.

## Decision

1. **Three new read-only tools** are added to `MCP_SERVER_TOOLS` (total 9: 7 `read_only` + 2 `intent_only`):
   - `list_captures`: owner-scoped listing/search of Capture Inbox items and distilled knowledge cards, with optional `status` (`inbox|distilled|archived`), `source_kind`, `tag`, `query`, and `limit` (1–100).
   - `get_growth_scorecard`: computes the 4D scorecard for an optional `period_days` (1–365) with honest empty states and no fabricated values.
   - `list_periodic_reviews`: lists saved periodic growth review briefs, optional `limit` (1–50).
2. **No new write surface**: all three descriptors set `mutates_external_state=False` and `access=read_only`; `audit_mcp_server_surface` still proves zero direct external-write tools. The existing two intent-only tools (`submit_capture`, `propose_action_intent`) and their pending-review/refusal semantics are unchanged.
3. **Same transport and security behavior**: the tools are dispatched through `PersonalGrowthMcpServer._dispatch_tool` with the authenticated owner id, reuse existing DB/service reads (capture owner filter, scorecard durable-record computation, review owner filter), and invalid enum/number inputs map to JSON-RPC `-32602` like other argument errors. REST `/api/mcp/tools`, raw JSON-RPC `POST /api/mcp`, and legacy SSE all expose the expanded list automatically.

## Consequences

- External assistants (IDE, omp TUI, mobile/voice helpers) can inspect distilled knowledge cards, check the honest growth scorecard and periodic review briefs in addition to PersonalModel/evidence/canonical assets/digital twin.
- No mutation, publish, delete, or execution capability is added; all write-like paths remain intent-only and human-confirmed.
