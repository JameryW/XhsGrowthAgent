# ADR-0015: Scheduler Lease Recovery, Quota-Pause Retry, and Standard MCP Transports

- Status: Accepted
- Date: 2026-12-27

## Context

M2/M5 established the lightweight deterministic scheduler and bidirectional MCP gateway, but two runtime gaps remained. First, a job left `LEASED` by a crashed worker was never visited again, and a job paused by a daily quota (`PAUSED_QUOTA`) was terminal until a human re-enqueued it. Second, the MCP server was only reachable through envelope-wrapped REST routes, so standard MCP clients (including the omp extension's configured SSE transport) could not connect, and the outbound client bridge required an injected callable with no real transport or configuration path.

## Decision

1. **Lease expiry recovery**: before claiming work, `SchedulerService.tick` scans the owner's `LEASED` jobs. A job whose `lease_expires_at <= now` is returned to `QUEUED` with its lease cleared and is eligible in the same pass; an active lease is never stolen.
2. **Quota-pause auto retry**: `ScheduledJob` gains `next_attempt_at`. Quota denials store `now + retry_after_seconds`; the runtime keeps such owners in its scan set (`list_queued_owner_ids` includes `PAUSED_QUOTA`) and `tick` re-evaluates paused jobs only once due. Tick writes use the tick clock (`save_job(..., at=current)`) so day-based quota accounting stays deterministic under an injected `now`.
3. **Standard inbound MCP transports**: the authenticated router adds raw JSON-RPC 2.0 `POST /api/mcp` (single message and batch, `202` for notifications, standard parse/invalid-request errors, `ping` support) and legacy HTTP+SSE `GET /api/mcp/sse` + `POST /api/mcp/messages` backed by an owner-scoped, bounded, in-memory session broker. All transports call the same `PersonalGrowthMcpServer` tool dispatcher and preserve the six read-only/intent-only tools.
4. **Real outbound MCP HTTP client**: `HttpMcpInvoker` sends JSON-RPC `tools/call` to `McpExternalServerConfig.url` with optional headers and a bounded timeout. Servers are configured by `XHS_MCP_SERVERS_JSON` (validated loudly: list shape, unique ids, http(s) URLs); the client cache rebuilds when the env value changes. Outbound calls remain allowlist-checked and every result is wrapped as an untrusted L5 `EXTERNAL_DOCUMENT` observation (`verified=false`). New authenticated routes `GET /api/mcp/client/servers` and `POST /api/mcp/client/invoke` expose the allowlist and observation result without exposing configured headers.

## Consequences

- Crash-interrupted jobs and quota-paused periodic reviews resume automatically without duplicate side effects; job handlers remain responsible for effect-level idempotency.
- Standards-compatible MCP clients can now initialize, ping, list tools, and call tools over raw JSON-RPC or legacy SSE, under the same auth dependency and trust boundary as the existing REST routes.
- Operators can connect external MCP tools by explicit environment configuration; malformed config fails closed rather than silently dropping servers, and external responses never enter the context as trusted facts.
