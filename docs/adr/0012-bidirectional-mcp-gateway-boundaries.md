# ADR-0012: Bidirectional MCP Gateway Boundaries

- Status: Accepted
- Date: 2026-12-27

## Context

The Personal Growth Engine needs to interoperate with external AI clients and tools over the Model Context Protocol (MCP) without weakening the repository's trust boundaries, human-in-the-loop confirmation rules, or tool catalogue invariants.

## Decision

1. **Isolation from existing agent tool catalogue**: All MCP server and client code lives under a dedicated package separate from the Xiaohongshu tool runtime catalogue, preserving the existing reachable tool allowlist.
2. **Inbound MCP Server (read-only and intent-only)**: The JSON-RPC 2.0 server exposes exactly six tools:
   - Read-only: `get_personal_model`, `search_evidence`, `list_canonical_assets`, `ask_digital_twin`.
   - Intent-only: `submit_capture` (forces external-document trust with unverified status) and `propose_action_intent` (creates a pending confirmation intent only and rejects publish intents).
   - Zero direct publish, execute, delete, or erase tools are exposed. Every tool call enforces owner scoping, and a static surface audit helper verifies the boundary continuously.
3. **Outbound MCP Client Bridge (untrusted observation sandbox)**: External MCP servers must be explicitly allowlisted with timeout and response-byte caps. Every tool response is wrapped in explicit untrusted observation delimiters and emitted strictly as an L5 observation with `TrustClass.EXTERNAL_DOCUMENT` and `verified=False`.
4. **Digital Twin discipline**: The Digital Twin answers exclusively from verified evidence inside the active Personal Model (plus optional relationship memory). When no supporting evidence matches, it returns `insufficient_evidence` rather than speculating.

## Consequences

- External assistants can safely query the creator's grounded knowledge and propose captures or non-publish intents.
- Prompt-injection content from external MCP servers cannot elevate trust or mutate the Personal Model without explicit human review.
- Auditability is enforced both structurally and by automated unit tests.
