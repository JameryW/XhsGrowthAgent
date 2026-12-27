# ADR-0021: Workflow Subject Attribution via Goal and EffectLedger

- Status: Accepted
- Date: 2026-12-27

## Context

M0 introduced `PersonalIdentity` / `ChannelBinding` and extended `Goal` with optional `person_id` and `channel_ids`, but `POST /api/workflow/start` never populated those fields and the workflow state schema did not declare them. Legacy publish EffectLedger records similarly carried only publish identity (`publish_id`, account, thread) without the subject/channel dimensions that M0 generalized on the ledger contract. The default XHS workflow therefore still started and published without durable attribution to the human subject or channel binding.

## Decision

1. **Best-effort subject resolution at start**: `start_workflow` calls `_resolve_goal_subject(owner_user_id, account_id)` before constructing `Goal`. It ensures the caller's `PersonalIdentity`, finds the `ChannelBinding` with `platform="xhs"` and `account_ref == account_id`, and creates that binding idempotently if absent. Failures in the personal-growth store are logged and fall back to empty attribution so legacy starts are never blocked and the 28-key default Goal compile contract is unchanged.
2. **Goal → initial state**: the resolved `person_id` and one-element `channel_ids` tuple are passed to `Goal(...)`. `compile_initial_state()` emits these optional keys only when populated; `XHSGrowthState` now declares optional `person_id: str` and `channel_ids: list[str]` next to metadata. Legacy checkpoints and default Goal compiles do not gain the keys.
3. **Publish ledger attribution**: `publish_effect_attribution(state)` extracts the subject id and first non-empty channel id only when present, and the publisher passes them into `EffectLedger.begin(...)` on the publish namespace. Threads without attribution write byte-identical ledger records as before; attributed runs persist `person_id`/`channel_id` on the publish effect record.

## Consequences

- Every new XHS workflow run launched by an authenticated owner carries the durable subject root and matching XHS channel binding into its checkpoint state; starting a run also backfills the idempotent xhs binding for legacy accounts.
- Publish effects can be attributed to `(person_id, channel_id)` on the unified ledger without breaking existing publish idempotency keys or legacy thread records.
- Telemetry/dashboards can read attribution from checkpoint state or publish ledger rows without re-resolving account ownership.
