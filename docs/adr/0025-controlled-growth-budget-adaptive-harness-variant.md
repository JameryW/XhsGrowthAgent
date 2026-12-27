# ADR-0025: Controlled Growth-Budget Adaptive Harness Variant

- Status: Accepted
- Date: 2026-12-27

## Context

M4/M5 delivered the offline 4-gate personal growth evaluation and an explicit opt-in Adaptive Harness gate, but there was no concrete Personal Growth harness variant to run through the E2 `HarnessPolicy` injection and E3 `run_gate.py --variant` path. The Adaptive Harness therefore had eligibility and a gate, but no bounded, reviewable experiment target.

## Decision

1. **One bounded variant, one decision axis**: `backend/harness/adaptive.py::GrowthBudgetPolicy` subclasses `DefaultHarnessPolicy` and overrides only `context_budget(phase=...)` for eight workflow phases (briefing 3000, scouting 3500, planning 4500, creating 3500, reviewing 3000, publishing 3500, analyzing 3000, engaging 2500). Every budget lies inside `MIN_PHASE_BUDGET=1500..MAX_PHASE_BUDGET=6000`; phases outside the map return the default `None`; model routing, tool limits and escalation targets are inherited unchanged.
2. **Explicit activation only**: the variant is loaded via the existing `XHS_HARNESS_POLICY=backend.harness.adaptive:make_growth_budget_policy` or `scripts/eval/run_gate.py --variant backend.harness.adaptive:make_growth_budget_policy`. Importing/validating it never changes the process-wide policy (default remains `DefaultHarnessPolicy`).
3. **Gate-aware availability**: `resolve_controlled_adaptive_policy()` consults the M5 Adaptive Harness gate and returns a `GrowthBudgetPolicy` only when the offline 4-gate eval passes and `XHS_ADAPTIVE_HARNESS=1` is explicitly set; otherwise `allowed=false` and `policy=None`. It never calls `configure_policy`. A read-only endpoint `GET /api/growth/adaptive-harness/variant` returns the manifest, current gate decision and whether the variant is available (`policy_available`), never applying it.
4. **Verified through E3**: running `scripts/eval/run_gate.py --variant backend.harness.adaptive:make_growth_budget_policy` passes the policy check and reports `decisions changed: context_budgets` only; unit tests assert the exact single-axis diff and budget bounds.

## Consequences

- Operators now have a concrete, bounded, opt-in Adaptive Harness experiment target for Personal Growth phases with no change to default routing, tool limits, publish gates, or current behaviour.
- Enabling the gate only permits A/B evaluation of this variant; production activation still requires an explicit policy injection decision after reviewing gate evidence.
