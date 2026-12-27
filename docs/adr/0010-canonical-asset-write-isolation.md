# CanonicalAsset write-isolation convention

## Status

Accepted (M2).

## Context

Distributing one idea across multiple platforms ("一思多端") tempts concurrent fan-out into mutating shared workflow state dictionaries, risking lost updates, cross-channel copy leakage, and unreviewable diffs.

## Decision

1. **`CanonicalAsset` is immutable (`frozen=True` Pydantic model in `backend/channels/protocol.py`).** It carries the thesis, structured body, visual concepts, source capture ids, evidence ids, model revision, and sensitivity level as the single platform-agnostic content source.
2. **Read-only fan-in, write-isolated fan-out (`adapt_asset_parallel` in `backend/services/canonical_asset_service.py`).** Each concurrent adapter coroutine receives a deep copy of the frozen `CanonicalAsset` and writes exclusively into its own isolated `ChannelDistributionRun` (`backend/db/canonical_assets.py`) with its own `ChannelDraft`, `ChannelComplianceResult`, `effect_key`, and measured `latency_ms`.
3. **Human approval gate stays mandatory.** Every newly adapted `ChannelDistributionRun` starts in `draft` status; `publish_distribution_run` rejects any run that is not explicitly `approved` or whose compliance check returned `allowed=False`.

## Consequences

- Parallel multi-channel adaptation cannot suffer shared-state write conflicts.
- Reviewers inspect native channel drafts side by side and approve or reject independently per channel.
