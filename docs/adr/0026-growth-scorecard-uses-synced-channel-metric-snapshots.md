# ADR-0026: Growth Scorecard Consumes Synced Channel Metric Snapshots

- Status: Accepted
- Date: 2026-12-27

## Context

M11 introduced `ChannelMetricSnapshot` persistence and the daily `METRICS_SYNC` pass, but `compute_growth_scorecard` still computed Cross-Channel Reach only from canonical assets and distribution runs. Real metrics returned by `ChannelAdapter.sync_metrics` (e.g. impressions / engagements) were stored but invisible to the 4D scorecard and cockpit.

## Decision

1. **Latest-per-channel facts only**: `compute_growth_scorecard` reads up to 200 metric snapshots for the owner and keeps the newest snapshot per `channel_id` (snapshots are ordered newest-first), so historical syncs never inflate totals. Only snapshots with `has_data=true` contribute impressions/engagements; empty snapshots remain visible as synced-but-empty channels.
2. **Honest scoring rules**:
   - When distribution runs exist, the existing Cross-Channel Reach formula `(breadth × 0.5 + approved_or_published_ratio × 0.5) × 100` is unchanged; synced metrics are attached as extra evidence fields (`metric_snapshots`, `metrics_with_data`, `synced_impressions`, `synced_engagements`, `engagement_rate`) and active platforms include platforms with real metric data.
   - When there are no assets/runs but at least one snapshot has real data, Reach is no longer an empty state: score is `(breadth × 0.5 + min(1, engagement_rate / 0.08) × 0.5) × 100` where breadth = `min(1, platforms_with_data / 3)`; if impressions are missing the score is breadth-only `breadth × 100`.
   - `has_data=false` snapshots never make an otherwise empty dimension non-empty.
3. **Cockpit**: `GrowthScorecardPanel` shows a synced-metrics chip on the Cross-Channel Reach card when `metrics_with_data > 0`, e.g. "200 synced views · 20 engagements", with en/zh localisation.

## Consequences

- Snapshots captured by the Metrics Sync scheduler now visibly feed the scorecard and cockpit; a creator with only a connected own-site/podcast/KB channel can get a real Reach score from synced metrics instead of a permanent empty state.
- Existing run-based scores remain numerically unchanged, and empty-data honesty is preserved (no synthetic zeros, no historical double-counting).
