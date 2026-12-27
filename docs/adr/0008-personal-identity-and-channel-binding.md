# PersonalIdentity and ChannelBinding decoupling boundary

## Status

Accepted (M0).

## Context

`CONTEXT.md` already defines `creator_id` as the durable creator subject, while legacy operational tables (`backend/db/accounts.py`) and API routes still scope data primarily by a Xiaohongshu `account_id`. Upgrading the repository into a Personal Growth OS requires a subject root that survives platform changes and supports multiple channels per person without breaking existing Xiaohongshu workflows or APIs.

## Decision

1. **`PersonalIdentity` (`person_id`) is the sovereign data-ownership root.** Implemented in `backend/db/personal_identity.py` with one row per authenticated console `owner_user_id`. All new personal assets, captures, schedules, and scorecards attach to `person_id`.
2. **`ChannelBinding` (`channel_id`, `platform`, `account_ref`) mounts 1:N channels under a `PersonalIdentity`.** Each binding enforces uniqueness on `(person_id, platform, account_ref)` and strict `owner_user_id` isolation (cross-owner lookups return 404).
3. **Zero-regression legacy `account_id` compatibility.** Existing `XhsAccount` rows (`AccountRow` in `backend/db/accounts.py`) are idempotently synced into `platform="xhs"` bindings via `sync_xhs_account_bindings`. `/api/accounts` and existing `account_id`-scoped endpoints remain unchanged.
4. **Kernel normalization without claim drift.**
   - `EffectRecord` in `backend/state/effects.py` carries optional `person_id`, `channel_id`, and `effect_kind` fields (omitted when empty so legacy rows need no rewrite), plus `compute_channel_effect_key` for cross-channel idempotency.
   - `Goal` in `backend/state/goal.py` accepts optional `person_id` and `channel_ids` fields (emitted into initial state only when populated, preserving the 28-key default contract pinned in `docs/planning.md`).
5. **Audit of `_run_graph_and_persist` call sites.** Across `backend/api/routes/`, only `start_workflow` in `backend/api/routes/_wf_application.py` creates a brand-new run, and it compiles initial state through `Goal.compile_initial_state`. The remaining 11 call sites in `blogger.py`, `optimization.py`, `review.py`, `_wf_application.py`, and `_wf_runtime.py` are checkpointed continuations, retries, or resume steps on already-started threads where re-compiling a fresh `Goal` would overwrite checkpointed state. They are explicitly exempted from initial-state compilation.

## Consequences

- Multi-channel growth features in M1–M4 can bind own-site, newsletter, WeChat MP, Jike/X, and knowledge-base channels under one `person_id`.
- Single-account Xiaohongshu deployments continue operating with zero manual migration.
- Cross-channel isolation is enforced consistently at both persistence and API layers.
