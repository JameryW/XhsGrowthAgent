# ADR-0016: Human-Approved Capture Proposal Adoption and Automatic Distillation

- Status: Accepted
- Date: 2026-12-27

## Context

M1 delivered deterministic Capture Inbox distillation into a read-only `EvidenceProposal`, and M0/M4 delivered the append-only `PersonalModel` revision history and scorecard. Two usability gaps remained in the cognition loop: a proposal could only be manually copied into a draft, with no single atomic operation to adopt it into a new revision, and `JobKind.CAPTURE_DIGEST` existed without a handler or an automatic cadence. Captures sat in the inbox until a user manually pressed "Distill".

## Decision

1. **Explicit adoption endpoint**: `POST /api/captures/{capture_id}/adopt` takes `{account_id, expected_revision}`. The route enforces account ownership, the capture must belong to the authenticated owner and be `distilled`, and the target account must already have a `PersonalModel`. Adoption reuses the deterministic `capture_to_evidence_proposal()` projection, appends the proposed Evidence (and optional draft preference) to the current model, and writes a new append-only revision through the existing `CreatorModelStore.save(expected_revision=...)` optimistic-concurrency path. Stale revisions return 409 `ERROR_CREATOR_MODEL_REVISION_CONFLICT`; missing models/captures return 404; undistilled captures return 400.
2. **Idempotent re-adoption**: if the capture's evidence id is already present in the model, the endpoint returns `{adopted: false, already_present: true}` without creating a revision. The proposal itself never mutates the model automatically; only this explicit authenticated call does.
3. **Automatic bounded distillation**: `distill_pending_captures(owner, limit=50)` deterministically distills pending inbox captures (bounded 1–200) and `register_capture_digest_handler` registers the `CAPTURE_DIGEST` job handler on the shared scheduler runtime. Each UTC day the runtime idempotently enqueues one `auto_capture_digest:{YYYY-MM-DD}` job for owners with at least one inbox capture; repeated ticks create no duplicates. Distillation itself stays deterministic (no LLM) and still only produces read-only proposals.
4. **Cockpit action**: the Capture Inbox panel exposes "Adopt into PersonalModel" for distilled captures and emits the action to `/brain`; `BrainView` calls the adopt API with the current model revision, shows success/already-adopted/conflict feedback, and refreshes the model, revisions, signals, evidence and proposals.

## Consequences

- The cognition loop closes end-to-end: capture → distilled card → read-only proposal → explicit human adoption → append-only PersonalModel revision, with optimistic concurrency and idempotency.
- Pending captures are distilled automatically once per day without any model-write side effect; every adopted evidence node remains traceable to its capture id via `ev_cap_<capture_id>`.
