# ADR-0023: Capture-to-CanonicalAsset Seeding and Proposal Adoption Revision Source

- Status: Accepted
- Date: 2026-12-27

## Context

Loop A distilled captures into knowledge cards and read-only evidence proposals, and Loop B works on immutable `CanonicalAsset` masters. The two loops were not connected: creating a canonical asset meant manually re-typing the thesis and key points from a capture card in the Multi-Channel Studio. Separately, M7 proposal adoption wrote its revision through the generic save path, so revision history labelled human review adoptions as plain `creator_edit`.

## Decision

1. **Capture → CanonicalAsset seeding**: `backend/services/capture_to_asset.py::create_canonical_asset_from_capture(owner_user_id, capture_id)` loads an owned capture, requires `distilled` status, and projects its deterministic distilled card into a new CanonicalAsset with `source_capture_ids=[capture_id]`, `structured_body` containing title/summary/key_points/tags from the card, the capture's privacy level mapped to asset `sensitivity`, and the capture's `account_id`. Missing/foreign captures return `None`; undistilled captures raise `ValueError`.
2. **API + cockpit**: `POST /api/captures/{capture_id}/canonical-asset` creates the asset for the authenticated owner (404 missing/foreign, 400 undistilled). The Capture Inbox panel exposes a "Create CanonicalAsset" action for distilled items, calls the API, shows a success toast, and emits `asset-created` with the new asset id.
3. **Distinct revision provenance**: `ModelRevisionSource` gains `proposal_adoption`. `CreatorModelStore.save` and the repository `save_model`/`DurableCreatorAgentRepository` accept an optional `source` (default `creator_edit`); the default call path omits the argument so existing fake repositories and legacy writes stay unchanged. `adopt_capture_proposal` passes `source=ModelRevisionSource.PROPOSAL_ADOPTION`, so accepted capture proposals are distinguishable in revision history while automatic distillation remains read-only.

## Consequences

- A distilled capture can seed a multi-channel idea master without manual retyping; the new asset preserves capture lineage and privacy sensitivity and can immediately fan out through the existing channel adapter SPI.
- Revision history now distinguishes human-approved capture-proposal adoption from ordinary creator edits without changing default save behavior.
