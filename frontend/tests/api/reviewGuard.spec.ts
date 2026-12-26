// @vitest-environment node
// frontend/tests/api/reviewGuard.spec.ts
//
// The review guard is the frontend half of ledger #39/#48: echo the pending
// review's account + ETag back so the backend can assert "this is still the
// review I think it is", and recognise the 409 when it is not.
import { describe, it, expect } from 'vitest'
import { ApiError } from '@/api/client'
import {
  ACCOUNT_BINDING_MISMATCH,
  REVIEW_DECISION_INVALID,
  STALE_REVIEW_ETAG,
  buildReviewGuard,
  guardFailure,
  shouldRetryReview,
} from '@/api/reviewGuard'
import type { PendingReview } from '@/types/review'

function pending(overrides: Partial<PendingReview> = {}): PendingReview {
  return { status: 'awaiting_review', ...overrides }
}

function stalePageError(): ApiError {
  return new ApiError('Review decision rejected', REVIEW_DECISION_INVALID, {
    code: STALE_REVIEW_ETAG,
    expected_etag: 'etag-old',
    current_etag: 'etag-new',
  })
}

function bindingError(): ApiError {
  return new ApiError('Review decision rejected', REVIEW_DECISION_INVALID, {
    code: ACCOUNT_BINDING_MISMATCH,
    expected_account_id: 'acc-page',
    actual_account_id: 'acc-workflow',
  })
}

describe('buildReviewGuard', () => {
  it('returns nothing when there is no pending review', () => {
    expect(buildReviewGuard(null)).toEqual({})
    expect(buildReviewGuard(undefined)).toEqual({})
  })

  it('omits empty server values instead of sending empty strings', () => {
    expect(buildReviewGuard(pending())).toEqual({})
    expect(buildReviewGuard(pending({ review_etag: '', account_id: null }))).toEqual({})
  })

  it('echoes both guard fields when the payload carries them', () => {
    expect(buildReviewGuard(pending({ review_etag: 'etag-1', account_id: 'acc-1' }))).toEqual({
      expected_review_etag: 'etag-1',
      expected_account_id: 'acc-1',
    })
  })

  it('echoes only the field that exists', () => {
    expect(buildReviewGuard(pending({ review_etag: 'etag-1' }))).toEqual({
      expected_review_etag: 'etag-1',
    })
  })

  it('echoes the interrupt task/context pair when present', () => {
    expect(
      buildReviewGuard(
        pending({ interrupt_context: { task_id: 't1', context_id: 'ctx-1' } }),
      ),
    ).toEqual({
      expected_task_id: 't1',
      expected_context_id: 'ctx-1',
    })
  })
})

describe('guardFailure', () => {
  it('returns null for unrelated errors', () => {
    expect(guardFailure(new ApiError('boom', 'ERROR_INTERNAL'))).toBeNull()
    expect(guardFailure(new Error('network down'))).toBeNull()
    expect(guardFailure(undefined)).toBeNull()
    expect(guardFailure('not an error')).toBeNull()
  })

  it('returns null when only the outer code matches', () => {
    // A decision-invalid rejection without a recognised inner code is not a
    // stale page: we must not tell the operator to refresh on a guess.
    expect(guardFailure(new ApiError('nope', REVIEW_DECISION_INVALID))).toBeNull()
    expect(
      guardFailure(new ApiError('nope', REVIEW_DECISION_INVALID, { code: 'something_else' })),
    ).toBeNull()
  })

  it('parses a stale ETag rejection', () => {
    expect(guardFailure(stalePageError())).toEqual({
      kind: 'stale_etag',
      expectedAccountId: '',
      actualAccountId: '',
      expectedEtag: 'etag-old',
      currentEtag: 'etag-new',
    })
  })

  it('parses an account-binding rejection', () => {
    expect(guardFailure(bindingError())).toEqual({
      kind: 'account_binding',
      expectedAccountId: 'acc-page',
      actualAccountId: 'acc-workflow',
      expectedEtag: '',
      currentEtag: '',
    })
  })

  it('tolerates a plain object in the same shape (test doubles, serialized errors)', () => {
    const plain = {
      code: REVIEW_DECISION_INVALID,
      details: { code: STALE_REVIEW_ETAG, expected_etag: 'a', current_etag: 'b' },
    }
    expect(guardFailure(plain)?.kind).toBe('stale_etag')
  })
})

describe('shouldRetryReview', () => {
  it('does not retry a guard failure', () => {
    expect(shouldRetryReview(stalePageError())).toBe(false)
    expect(shouldRetryReview(bindingError())).toBe(false)
  })

  it('still retries ordinary failures', () => {
    expect(shouldRetryReview(new ApiError('timeout', 'ERROR_TIMEOUT'))).toBe(true)
    expect(shouldRetryReview(new Error('network down'))).toBe(true)
  })
})
