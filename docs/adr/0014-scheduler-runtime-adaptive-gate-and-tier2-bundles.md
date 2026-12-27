# ADR-0014: Scheduler Runtime Auto-Loop, Opt-In Adaptive Harness Gate, and Tier 2 Local Bundles

- Status: Accepted
- Date: 2026-12-27

## Context

M0–M4 delivered the Personal Growth Engine's data models, services, APIs, and cockpit views, but three lifecycle gaps remained: the deterministic scheduler was only driven by a manual `POST /api/scheduler/tick` call and its `PERIODIC_REVIEW` handler was never registered in production; the omp terminal extension had no Capture Inbox entry point; and offline evaluation eligibility had no explicit activation gate. The roadmap's Tier 2 channel gradient (podcast/video scripts and Notion/Obsidian knowledge vaults) was also not yet implemented.

## Decision

1. **Process-wide scheduler runtime with auto-cadence**: `backend/scheduler/runtime.py` owns one shared `SchedulerService` with the `PERIODIC_REVIEW` handler registered once. Each tick idempotently enqueues `auto_review:weekly:{iso_year}-W{iso_week}` and `auto_review:monthly:{year}-{month}` jobs for existing personal identities, then runs due jobs with the existing lease/quota rules. The FastAPI lifespan starts/stops the loop; `XHS_SCHEDULER_TICK_SECONDS` sets the interval (default 60s; non-positive disables the loop while keeping the manual API). Manual tick routes reuse the same handler-registered service.
2. **omp Capture Inbox entry points in every mode**: `xhsagent-ext` registers `xhs_capture`, `xhs_capture_distill`, `xhs_capture_list`, `xhs_capture_proposals` and the `/xhs-capture` command in both workflow and free-creation modes. Captures stay evidence-only; distillation produces a read-only `EvidenceProposal`.
3. **Explicit opt-in Adaptive Harness gate**: `backend/services/adaptive_harness_gate.py` returns `blocked_gate_failed` when any offline 4-gate check fails, `awaiting_opt_in` when gates pass without operator opt-in, and `enabled_for_ab` only when both hold (`XHS_ADAPTIVE_HARNESS=1`). Enabling only authorizes A/B variants through `scripts/eval/run_gate.py --variant`; it never mutates the default `DefaultHarnessPolicy`, routing, publish gates, or tool limits.
4. **Tier 2 channels as local bundles**: podcast, short-video storyboard, Notion, and Obsidian adapters share `LocalBundleChannelAdapter` and write Markdown + JSON digest sidecars only into an explicitly configured `export_dir`. Reconciliation verifies the recorded digest; metrics report `has_data=false`; compliance uses the shared lexicon. No external platform credentials or network calls are implied.

## Consequences

- Weekly/monthly reviews actually run automatically and survive restarts without duplicate work, while the XHS workflow and manual scheduler API keep their existing semantics.
- Terminal-first quick capture closes the Web / CLI / TUI three-surface Capture Inbox loop without weakening the human-review boundary.
- Adaptive Harness remains fail-closed by default: passing offline evaluation is necessary but not sufficient to enable experiments.
- Creators can export platform-native Tier 2 artifacts locally and reconcile them deterministically, without pretending to have integrations that do not exist.
