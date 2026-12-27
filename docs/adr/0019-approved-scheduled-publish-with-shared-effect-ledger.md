# ADR-0019: Approved Scheduled Publishing and Process-Shared EffectLedger

- Status: Accepted
- Date: 2026-12-27

## Context

The M2 scheduler already exposed `JobKind.PUBLISH`, and the channel studio could publish an approved distribution run through its HTTP route, but no production handler existed for scheduled publish jobs. The `PUBLISH` job kind therefore always failed with "no handler registered", and `post_scheduler` could only enqueue a legacy stub. Scheduled publishing also needs the same EffectLedger guard as interactive publishing, while API routes historically built their ledger from the per-request graph store or a route-local fallback store that background jobs could not see.

## Decision

1. **Shared EffectLedger runtime**: `backend/services/effect_ledger_runtime.py` provides a process-shared EffectLedger store. The channels route uses the compiled graph store when present and otherwise the shared store; `start_scheduler_runtime(app)` binds the graph store for background jobs and clears it on shutdown. Tests can reset the shared store.
2. **Approved-only schedule API**: `POST /api/channels/runs/{run_id}/schedule` accepts optional `run_at` (ISO-8601, normalized to UTC), `dry_run` and `idempotency_key`. The run must belong to the caller and be `approved`; draft/rejected/published/unknown runs return 409, failed compliance returns 409, malformed `run_at` returns 400. The route enqueues a `JobKind.PUBLISH` job with payload `{run_id, dry_run}` and channel scope.
3. **Scheduler publish handler**: `handle_scheduled_publish` validates `payload.run_id` and channel ownership, then calls the existing `publish_distribution_run` with the shared EffectLedger and the binding config. Approval, compliance and pre-claim guarantees stay in the service; a duplicate/retry hits `EffectBlockedError` and no second artifact or side effect occurs. Registered on the shared runtime service alongside `PERIODIC_REVIEW` and `CAPTURE_DIGEST`.
4. **Cockpit**: the Multi-Channel Studio shows a "Schedule Publish" action for approved runs, calls the schedule API with `dry_run=false`, and reports the queued job id.

## Consequences

- Approved channel drafts can now be queued for deterministic background publishing with quota/cooldown enforcement and EffectLedger idempotency; failures (stale approval, compliance, duplicate effect, missing run) become explicit FAILED jobs without side effects.
- Any publish performed from the scheduler and from the HTTP route shares one ledger in a process, so retry across both surfaces cannot double-publish. The legacy `post_scheduler` payload without `run_id` now fails honestly instead of hanging as queued forever.
