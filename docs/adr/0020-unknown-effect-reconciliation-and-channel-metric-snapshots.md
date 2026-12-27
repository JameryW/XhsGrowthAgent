# ADR-0020: UNKNOWN Effect Reconciliation, METRICS_SYNC Handler, and Channel Metric Snapshots

- Status: Accepted
- Date: 2026-12-27

## Context

`JobKind.METRICS_SYNC` existed since M2 without a handler. Distribution runs whose external effect was lost or ambiguous stayed `UNKNOWN` until a human called reconcile, and `ChannelAdapter.sync_metrics()` results were never persisted. The scheduler runtime therefore lacked its daily reconciliation/metrics pass and the cockpit could not show whether any channel actually returned metric data.

## Decision

1. **Channel metric snapshot store**: `backend/db/channel_metrics.py` adds `ChannelMetricSnapshot` with `snapshot_id, owner_user_id, person_id, channel_id, platform, has_data, impressions, engagements, saves_or_shares, conversions, cursor, raw, captured_at` backed by an in-memory store and the `channel_metric_snapshots` Postgres table (ensured at startup through `ensure_personal_growth_tables`). Missing metrics remain `has_data=false` with nullable numbers — never synthetic zeros.
2. **Deterministic sync service**: `backend/services/metrics_sync.py::sync_owner_metrics` first lists the owner's distribution runs and reconciles those in `unknown` state with an `effect_key` through the existing `reconcile_distribution_run` and the process-shared EffectLedger; confirmed → `published`, failed → `failed`, anything ambiguous stays `unknown`. It then asks every active channel binding's adapter for `sync_metrics`, stores one snapshot per binding, and isolates per-run/per-binding errors in `errors` instead of aborting the whole pass.
3. **Scheduler handler + daily cadence**: `register_metrics_sync_handler` registers `JobKind.METRICS_SYNC` on the shared runtime service (alongside periodic review, capture digest and publish). `run_once` idempotently enqueues one `auto_metrics_sync:{YYYY-MM-DD}` job per owner per UTC day for owners that have channel bindings; repeated ticks create no duplicates.
4. **Read/manual sync API + cockpit**: `GET /api/channels/metrics/snapshots` lists owner-scoped snapshots (optional `channel_id` filter), `POST /api/channels/metrics/sync` runs the same deterministic pass immediately. The Settings channel governance panel shows a "Sync Channel Metrics" action, the last sync summary, and recent snapshot chips with honest "no data yet" labels.

## Consequences

- Crash-ambiguous distribution effects can be reconciled automatically once an artifact/digest is available; failed reconciliation becomes an explicit `failed` state and ledger verdict, never silently confirmed.
- Channel metric history exists in durable snapshots for future reach dimensions while adapters without real metrics stay explicitly empty.
- The scheduler now has production handlers for all four declared job kinds: `PUBLISH`, `PERIODIC_REVIEW`, `CAPTURE_DIGEST`, `METRICS_SYNC`.
