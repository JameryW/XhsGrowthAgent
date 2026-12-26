// frontend/src/api/reviewGuard.ts
//
// Ledger #39/#48 (frontend half): the review submit route asserts that the
// decision targets the account the operator is looking at AND that nobody else
// already decided this review (an ETag over thread + checkpoint namespace +
// content hash). Both checks are optional on the backend: sending nothing keeps
// the pre-existing behaviour.
//
// Everything here is a pure function on purpose — the interesting part is which
// error means "your page is stale", and that must be testable without a server.

import type { PendingReview, ReviewDecisionRequest } from '@/types/review'

/** Rejection code the backend uses for both guard failures (HTTP 409). */
export const REVIEW_DECISION_INVALID = 'ERROR_REVIEW_DECISION_INVALID'

/** `error.details.code` values carried by the two 409 guard failures. */
export const STALE_REVIEW_ETAG = 'stale_review_etag'
export const ACCOUNT_BINDING_MISMATCH = 'account_binding_mismatch'

/** Which guard tripped. */
export type GuardFailureKind = 'stale_etag' | 'account_binding'

export interface GuardFailure {
  kind: GuardFailureKind
  /** Filled for `account_binding`: account the client believed it was acting on. */
  expectedAccountId: string
  /** Filled for `account_binding`: account the workflow actually belongs to. */
  actualAccountId: string
  /** Filled for `stale_etag`: the ETag the client held. */
  expectedEtag: string
  /** Filled for `stale_etag`: the ETag computed from the current draft. */
  currentEtag: string
}

/** The optional guard fields a review decision may carry. */
export type ReviewGuardFields = Pick<
  ReviewDecisionRequest,
  'expected_review_etag' | 'expected_account_id' | 'expected_task_id' | 'expected_context_id'
>

function asText(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' ? (value as Record<string, unknown>) : {}
}

/**
 * Build the guard fields a decision should echo back for `pending`.
 *
 * Empty/absent server values are omitted rather than sent as `''`: an empty
 * expectation is "do not check" on the backend, and sending `expected_review_etag: ''`
 * would look like a (wrong) expectation to a future stricter reader.
 */
export function buildReviewGuard(pending: PendingReview | null | undefined): ReviewGuardFields {
  if (!pending) return {}
  const fields: ReviewGuardFields = {}
  const etag = asText(pending.review_etag)
  if (etag) fields.expected_review_etag = etag
  const accountId = asText(pending.account_id)
  if (accountId) fields.expected_account_id = accountId
  const context = asRecord(pending.interrupt_context)
  const taskId = asText(context.task_id)
  if (taskId) fields.expected_task_id = taskId
  const contextId = asText(context.context_id)
  if (contextId) fields.expected_context_id = contextId
  return fields
}

/**
 * Classify an error as a guard failure, or `null` for anything else.
 *
 * The API client unwraps the envelope into `ApiError` (`code`, `details`), so
 * the discriminating field is `details.code`; the outer `code` must be the
 * decision-invalid rejection — a bare `stale_review_etag` from some other route
 * is not a stale page.
 */
export function guardFailure(error: unknown): GuardFailure | null {
  const err = asRecord(error)
  if (asText(err.code) !== REVIEW_DECISION_INVALID) return null
  const details = asRecord(err.details)
  const inner = asText(details.code)
  if (inner === STALE_REVIEW_ETAG) {
    return {
      kind: 'stale_etag',
      expectedAccountId: '',
      actualAccountId: '',
      expectedEtag: asText(details.expected_etag),
      currentEtag: asText(details.current_etag),
    }
  }
  if (inner === ACCOUNT_BINDING_MISMATCH) {
    return {
      kind: 'account_binding',
      expectedAccountId: asText(details.expected_account_id),
      actualAccountId: asText(details.actual_account_id),
      expectedEtag: '',
      currentEtag: '',
    }
  }
  return null
}

/**
 * Retry predicate for review submissions.
 *
 * A guard failure is deterministic: the same request will fail identically
 * until the page refreshes, so retrying it only delays the real remedy (and
 * re-fires three 409s into the audit trail).
 */
export function shouldRetryReview(error: unknown): boolean {
  return guardFailure(error) === null
}
