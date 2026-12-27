# Lightweight deterministic scheduler and quota governance boundary

## Status

Accepted (M2).

## Context

The repository previously had only a placeholder `post_scheduler` tool in `backend/tools/xhs/publisher.py` with no durable queue, cooldown window, or daily LLM budget ceiling. Introducing a heavy external workflow engine (such as Temporal) would raise operational complexity disproportionately for a single-creator or small-team deployment.

## Decision

1. **Built-in persistent queue with lease guards (`backend/scheduler/`).** Jobs (`publish`, `periodic_review`, `metrics_sync`, `capture_digest`) are stored in dual-backend storage (`scheduled_jobs` and `quota_policies` via `backend/scheduler/store.py`) with `(owner_user_id, idempotency_key)` uniqueness and explicit lease expiry fields.
2. **Deterministic quota enforcement before dispatch (`evaluate_quota` in `backend/scheduler/service.py`).** Every tick checks `max_concurrent_jobs`, `daily_llm_budget_usd`, `daily_publish_limit`, `channel_cooldown_seconds`, and `daily_outreach_limit`. Exceeding any limit transitions the job to `paused_quota` with an explicit reason rather than silently overspending or violating channel cooldowns.
3. **Static plan verification (`verify_plan` in `backend/graph/plan.py`).** Ordered DAG stages (`export_ordered_plan`) and human-gate reachability proofs (`_human_publish_gate_preserved`) run alongside `TAKEOVER_HAZARDS` coverage checks without altering `export_plan` sorting or `docs/planning.md` claim tables.
4. **Legacy tool compatibility.** `backend/tools/xhs/publisher.py:post_scheduler` enqueues through `SchedulerService` while preserving its existing name, signature, and `UNGATED_TOOLS` audit declaration.

## Consequences

- Single-process deployments gain durable scheduling, cooldown protection, and hard budget caps with zero extra infrastructure.
- External orchestration engines remain unnecessary until multi-node horizontal scale is actually required.
