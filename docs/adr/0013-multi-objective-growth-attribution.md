# ADR-0013: Multi-Objective Growth Attribution and Human-Review Boundary

- Status: Accepted
- Date: 2026-12-27

## Context

Optimizing a personal growth engine around a single platform's vanity engagement metrics leads to clickbait drift and fragile single-channel lock-in. At the same time, automated scoring or periodic reviews must never silently mutate the creator's Personal Model or invent observations when real data is absent.

## Decision

1. **Four-dimensional weighted scorecard**: Personal growth compounding is evaluated across four explicit dimensions summing to 1.0:
   - `cognitive_compounding` (0.30): distilled capture ratio and richness of evidence, knowledge claims, and skill nodes.
   - `cross_channel_reach` (0.25): breadth of active platforms and approved or published distribution ratio from canonical assets.
   - `relationship_trust` (0.25): evidence coverage and feedback ratio across creator decisions and learning signals.
   - `personal_leverage_roi` (0.20): scheduled job reliability and completed outputs relative to recorded LLM spend.
2. **Honest empty states**: Any dimension lacking real durable records reports `has_data=False`, `value=None`, and an explicit `empty_reason`. The composite score averages strictly across observed dimensions and returns `None` when none are observed.
3. **Read-only periodic reviews**: Weekly or custom-period reviews generate a snapshot, Markdown digest, next-cycle topic suggestions, and reviewable suggestions. They never mutate the Personal Model automatically.
4. **Offline quality gate before adaptive harness**: An offline, zero-network, zero-LLM four-gate benchmark evaluates `voice_fidelity`, `grounding_rate`, `native_fit`, and `compliance_zero_leak`. Adaptive Harness escalation is eligible only when all four gates pass simultaneously.

## Consequences

- Operators can track compounding progress across cognition, reach, trust, and leverage without distorting existing Xiaohongshu analytics tables or evaluator configuration.
- Missing observations stay explicitly visible rather than masked by synthetic placeholder numbers.
- Model Gateway v2 enforces budget caps and recovery audit trails directly on top of the existing recovery policy classifier.
