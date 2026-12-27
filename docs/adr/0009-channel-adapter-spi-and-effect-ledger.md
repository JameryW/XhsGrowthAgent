# ChannelAdapter SPI and cross-channel EffectLedger protocol

## Status

Accepted (M2).

## Context

Prior to M2, platform credentials, compliance rules, publishing, and effect idempotency were hardcoded to Xiaohongshu. Adding own-site Markdown essays, newsletters, WeChat MP drafts, or short-insight channels (Jike/X) by copying platform modules would multiply failure modes and break idempotency guarantees.

## Decision

1. **Unified `ChannelAdapter` SPI (`backend/channels/protocol.py`)**: Every channel plugin declares `platform` and `capabilities`, and implements `read_signals`, `adapt_preview`, `check_compliance`, `publish_asset`, `sync_metrics`, and `reconcile_effect`.
2. **Xiaohongshu remains the Tier 0 reference channel (`backend/channels/xhs/adapter.py`)**: Reuses `backend/services/compliance/lexicon.py` rules directly and keeps live publishing gated behind the existing CreatorAgent ToolGateway approval workflow.
3. **Generalized credential isolation (`backend/services/credentials/protocol.py`)**: `resolve_channel_credential` resolves scopes (`channel:read`, `channel:write`, `channel:outreach`) per binding fail-closed, wrapping `backend/services/xhs_credentials.py` with zero cross-account or global fallback.
4. **Cross-channel `EffectLedger` key and reconcile rule**: Every distribution run computes its key via `compute_channel_effect_key(person_id, channel_id, "publish", idempotency_key)` in `backend/state/effects.py`, claims `IN_FLIGHT` before invoking `publish_asset`, treats ambiguous exceptions as `UNKNOWN` (never `FAILED`), and resolves `UNKNOWN` through `RECONCILING` and `reconcile_effect`.
5. **Own-site first**: `OwnSiteChannelAdapter` (`backend/channels/own_site/adapter.py`) writes deterministic frontmatter Markdown artifacts with SHA-256 digest manifests so creators own durable, ban-proof assets whose state can be reconciled directly from disk.

## Consequences

- New channels plug into `ChannelRegistry` without modifying the execution kernel.
- Crash-retry duplicates across channels are blocked deterministically by `EffectLedger`.
