# ADR-0017: Verifiable, Additive Portable Archive Restore (Format v2)

- Status: Accepted
- Date: 2026-12-27

## Context

M3 delivered a SHA-256-checksummed Portable Personal Archive export (JSON + Markdown) and clean-room verification, but the roadmap's exit gate requires that an exported archive can actually be restored in a clean environment. The v1 archive carried only rendered Markdown for canonical assets and no raw views for distribution runs or periodic growth reviews, so a faithful restore was impossible.

## Decision

1. **Archive format v2 (additive over v1)**: `export_personal_archive` now writes `canonical_assets.jsonl` (raw `CanonicalAsset` records), `distribution_runs.jsonl`, and `periodic_reviews.jsonl` alongside the existing identity, captures, model revisions, decisions, scorecards, Markdown knowledge cards and rendered assets. Verification accepts format versions `1..2` and rejects unsupported versions inside the checksum-verified report.
2. **Verify before write**: `restore_personal_archive(archive, owner_user_id, dry_run=True)` first runs `verify_personal_archive`; any checksum mismatch, missing/extra file or unsupported version raises `ValueError` before storage is touched. The API maps this to 400 `ERROR_VALIDATION`.
3. **Additive, idempotent restore under the caller's owner scope**: identity/channels are recreated or matched under the authenticated caller; captures, canonical assets, distribution runs, scorecard snapshots and periodic reviews preserve their original ids and are remapped to the target person/owner. Distribution runs are re-pointed to the newly bound channel ids via archived `channel_id → (platform, account_ref)` mapping. Existing rows are skipped, never overwritten; re-importing creates no duplicates.
4. **History-preserving model import**: `DurableCreatorAgentRepository.restore_model_revision` inserts a missing historical `ModelRevision` snapshot with `ON CONFLICT DO NOTHING` and advances the current model pointer only when the snapshot is newer. Restored revisions keep their original revision numbers, sources and model payloads.
5. **Dry-run preview and explicit confirm in the cockpit**: `/api/personal/archive/restore` defaults to `dry_run=true`; the Settings "Data Sovereignty" panel lets the user pick an archive JSON, shows per-section would-restore counts, and only writes after pressing Confirm Restore. The result reports restored vs skipped counts, identity actions and warnings (including `learning_signal_ids_not_restored` when dataset rows referenced linked learning signals).

## Consequences

- A clean environment (or a new owner) can verify and restore captures, knowledge cards, canonical assets, distribution runs, model revision history, decisions, scorecards and periodic reviews from an exported bundle without overwriting existing data.
- Operational secrets (credentials, cookies) remain deliberately outside the archive; restore never imports authentication material, and XHS account rows must still be re-created/owned separately.
- Legacy v1 archives still verify; restore reports missing raw v2 sections as warnings and restores the sections they do contain.
