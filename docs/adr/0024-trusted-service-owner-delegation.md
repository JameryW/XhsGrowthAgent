# ADR-0024: Trusted Service-Token Owner Delegation

- Status: Accepted
- Date: 2026-12-27

## Context

Trusted in-mesh callers (omp bridge, omp TUI extension, external MCP clients) authenticate with `XHS_SERVICE_TOKEN` and previously always resolved to the pseudo-owner `service:omp`. Captures submitted from omp therefore landed in a service-scoped Capture Inbox instead of the console user's inbox, and MCP knowledge tools could not see the same PersonalModel/captures/scorecard as the Web cockpit.

## Decision

1. **Explicit header only for service-token callers**: `get_current_user` / `get_optional_user` accept `X-XHS-Owner-User-Id`. The header is honored only after the shared service token has been verified; a valid console JWT always keeps its own identity and ignores the header. An absent header preserves the legacy `service:omp` identity exactly.
2. **Delegated identity semantics**: a valid owner value returns `{"id": owner, "username": owner, "service": True, "delegated_by": "service:omp"}`. Because its `id` is the real owner, `is_service_identity()` is false and normal account/owner ownership checks apply to delegated calls — no owner bypass is inherited. Values that are empty-after-strip (legacy), over 128 chars, contain whitespace/control characters, or start with `service:` are rejected with 401 `TokenInvalidError`.
3. **Configuration propagation**: `XHS_OWNER_USER_ID` (documented in `.env.example`, passed through `scripts/deploy.sh`) lets the backend omp bridge add the header on auto-executed host tools and lets the omp extension's `api_client` add it when both it and `XHS_SERVICE_TOKEN` are configured. The subprocess inherits the environment. External service-token MCP/REST clients may send the same header explicitly.

## Consequences

- Setting `XHS_OWNER_USER_ID` (or sending the header) makes omp TUI captures and host-tool calls land in that console user's real Capture Inbox, PersonalModel and MCP scope while default deployments without it remain byte-identical (`service:omp`).
- The delegation header is never an authorization mechanism on its own: it cannot be used with a console JWT or without the correct service token, and delegated identities are subject to ordinary ownership isolation.
