# ADR-0027: CLI and omp TUI Growth Cockpit Surface

- Status: Accepted
- Date: 2026-12-27

## Context

The Web cockpit and REST/MCP APIs exposed the 4D Growth Scorecard, periodic reviews, Portable Archive and Adaptive Harness gate, while the CLI only offered `capture` and the omp TUI extension only had capture tools. The roadmap's "lightweight high-frequency entry" (CLI / omp TUI sharing the same personal growth brain) was therefore incomplete.

## Decision

1. **CLI growth commands** in `backend/cli/main.py`:
   - `scorecard` — computes the 4D Personal Growth Scorecard for `--owner`/`--period-days`, prints a Rich panel + table, or raw JSON with `--json`.
   - `reviews` / `generate-review` — list saved periodic review briefs or generate one deterministically (read-only with respect to `PersonalModel`).
   - `archive-export` — exports the checksum-verified Portable Personal Archive, optionally writes it to a file via `-o/--output`.
   - `archive-restore` — reads an archive file, follows the same verify-before-write service path, defaults to a dry-run preview and writes only with explicit `--apply`; integrity failures exit 1 with a clear message.
   - `adaptive-harness` — displays the gate status and controlled GrowthBudgetPolicy variant availability without applying it.
2. **omp TUI growth tools** in `xhsagent-ext` (available in every mode, registered alongside capture tools):
   - `xhs_growth_scorecard` → `GET /growth/scorecard` (including synced metrics line when available);
   - `xhs_growth_reviews` → `GET /growth/reviews`;
   - `xhs_growth_generate_review` → `POST /growth/reviews/generate`;
   - `xhs_adaptive_harness` → `GET /growth/adaptive-harness/variant` (read-only gate/variant info);
   - `/xhs-growth` command to guide the agent to these read/cockpit tools.
3. **Remote API path unchanged**: CLI commands call the same backend services directly (local durable stores / configured Postgres); omp tools use authenticated HTTP through `api_client` (service token + optional owner delegation from M15). No new write credentials or bypasses are introduced.

## Consequences

- Terminal-first creators can inspect scorecard/reviews, export or safely restore archives, and check Adaptive Harness gating without opening the browser; the embedded omp TUI agent gains equivalent read tools.
- Archive restore retains the dry-run default and checksum gates in every surface; Adaptive Harness remains opt-in and unapplied.
