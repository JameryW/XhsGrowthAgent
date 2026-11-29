// @vitest-environment node
// frontend/tests/stores/review.guard.spec.ts
//
// Wiring test for ledger #39/#48 on the client side: the store must echo the
// pending review's account + ETag, and a 409 guard failure must refresh the
// row (never blind-retry) and report whether the review is still pending.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

const mocks = vi.hoisted(() => ({
  submitReview: vi.fn(),
  getPendingReview: vi.fn(),
  updateCopy: vi.fn(),
  getVersionHistory: vi.fn(),
}))

vi.mock('@/api/review', () => ({
  submitReview: mocks.submitReview,
  getPendingReview: mocks.getPendingReview,
  updateCopy: mocks.updateCopy,
  getVersionHistory: mocks.getVersionHistory,
}))

vi.mock('@/stores/realtime', () => ({
  useRealtimeStore: () => ({ wsService: { onEvent: vi.fn() } }),
}))

import { ApiError } from '@/api/client'
import { ACCOUNT_BINDING_MISMATCH, REVIEW_DECISION_INVALID, STALE_REVIEW_ETAG } from '@/api/reviewGuard'
import { useReviewStore } from '@/stores/review'
import type { PendingReview } from '@/types/review'

function pending(overrides: Partial<PendingReview> = {}): PendingReview {
  return {
    status: 'awaiting_review',
    review_etag: 'etag-1',
    account_id: 'acc-1',
    ...overrides,
  }
}

function staleError(): ApiError {
  return new ApiError('Review decision rejected', REVIEW_DECISION_INVALID, {
    code: STALE_REVIEW_ETAG,
    expected_etag: 'etag-1',
    current_etag: 'etag-2',
  })
}

describe('review store — guard echo', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    mocks.submitReview.mockResolvedValue({ thread_id: 't1', status: 'resumed', next_phase: 'publishing' })
    mocks.getPendingReview.mockResolvedValue(pending({ review_etag: 'etag-2' }))
  })

  it('echoes review_etag and account_id from the queued review', async () => {
    const store = useReviewStore()
    store.pendingReviews.set('t1', pending())

    await store.submitQueueDecision('t1', 'approved')

    expect(mocks.submitReview).toHaveBeenCalledWith(
      't1',
      expect.objectContaining({ expected_review_etag: 'etag-1', expected_account_id: 'acc-1' }),
    )
    expect(store.pendingReviews.has('t1')).toBe(false)
  })

  it('falls back to the legacy single-review state for the current thread', async () => {
    const store = useReviewStore()
    store.threadId = 't9'
    store.pendingReview = pending({ review_etag: 'etag-legacy', account_id: 'acc-legacy' })

    await store.submitQueueDecision('t9', 'needs_revision')

    expect(mocks.submitReview).toHaveBeenCalledWith(
      't9',
      expect.objectContaining({
        expected_review_etag: 'etag-legacy',
        expected_account_id: 'acc-legacy',
      }),
    )
  })

  it('sends no guard fields when the review carries none', async () => {
    const store = useReviewStore()
    store.pendingReviews.set('t2', pending({ review_etag: undefined, account_id: null }))

    await store.submitQueueDecision('t2', 'rejected')

    const payload = mocks.submitReview.mock.calls[0][1]
    expect(payload.expected_review_etag).toBeUndefined()
    expect(payload.expected_account_id).toBeUndefined()
  })
})

describe('review store — guard recovery', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('refreshes the row and reports it still pending on a stale ETag', async () => {
    const store = useReviewStore()
    store.pendingReviews.set('t1', pending())
    mocks.submitReview.mockRejectedValue(staleError())
    mocks.getPendingReview.mockResolvedValue(pending({ review_etag: 'etag-2' }))

    await expect(store.submitQueueDecision('t1', 'approved')).rejects.toBeInstanceOf(ApiError)

    expect(mocks.getPendingReview).toHaveBeenCalledWith('t1')
    expect(store.guardRecovery).toEqual({ threadId: 't1', kind: 'stale_etag', stillPending: true })
    // Refreshed row keeps the new ETag so the next click can win.
    expect(store.pendingReviews.get('t1')?.review_etag).toBe('etag-2')
    expect(store.error).toBeTruthy()
  })

  it('drops the row when the other client already decided it', async () => {
    const store = useReviewStore()
    store.pendingReviews.set('t1', pending())
    mocks.submitReview.mockRejectedValue(staleError())
    mocks.getPendingReview.mockRejectedValue(new ApiError('not pending', 'ERROR_REVIEW_NOT_PENDING'))

    await expect(store.submitQueueDecision('t1', 'approved')).rejects.toBeInstanceOf(ApiError)

    expect(store.guardRecovery).toEqual({ threadId: 't1', kind: 'stale_etag', stillPending: false })
    expect(store.pendingReviews.has('t1')).toBe(false)
  })

  it('keeps the row and reports unknown when the refresh itself fails', async () => {
    const store = useReviewStore()
    store.pendingReviews.set('t1', pending())
    mocks.submitReview.mockRejectedValue(staleError())
    // A 500 on the refresh must not be read as "already decided": guessing
    // would delete a review the operator still has to handle.
    mocks.getPendingReview.mockRejectedValue(new ApiError('boom', 'ERROR_INTERNAL'))

    await expect(store.submitQueueDecision('t1', 'approved')).rejects.toBeInstanceOf(ApiError)

    expect(store.guardRecovery).toEqual({
      threadId: 't1',
      kind: 'stale_etag',
      stillPending: null,
    })
    expect(store.pendingReviews.has('t1')).toBe(true)
    expect(store.pendingReviews.get('t1')?.review_etag).toBe('etag-1')
  })

  it('records an account-binding failure without touching reviews', async () => {
    const store = useReviewStore()
    store.pendingReviews.set('t1', pending())
    mocks.submitReview.mockRejectedValue(
      new ApiError('Review decision rejected', REVIEW_DECISION_INVALID, {
        code: ACCOUNT_BINDING_MISMATCH,
        expected_account_id: 'acc-page',
        actual_account_id: 'acc-workflow',
      }),
    )
    mocks.getPendingReview.mockResolvedValue(pending())

    await expect(store.submitQueueDecision('t1', 'approved')).rejects.toBeInstanceOf(ApiError)

    expect(store.guardRecovery).toEqual({
      threadId: 't1',
      kind: 'account_binding',
      stillPending: true,
    })
  })

  it('does not refresh on ordinary failures', async () => {
    const store = useReviewStore()
    store.pendingReviews.set('t1', pending())
    mocks.submitReview.mockRejectedValue(new ApiError('boom', 'ERROR_INTERNAL'))

    await expect(store.submitQueueDecision('t1', 'approved')).rejects.toBeInstanceOf(ApiError)

    expect(mocks.getPendingReview).not.toHaveBeenCalled()
    expect(store.guardRecovery).toBeNull()
    expect(store.pendingReviews.has('t1')).toBe(true)
  })

  it('clears a previous recovery marker on the next submit', async () => {
    const store = useReviewStore()
    store.pendingReviews.set('t1', pending())
    mocks.submitReview.mockRejectedValueOnce(staleError())
    mocks.getPendingReview.mockResolvedValue(pending({ review_etag: 'etag-2' }))

    await expect(store.submitQueueDecision('t1', 'approved')).rejects.toBeInstanceOf(ApiError)
    expect(store.guardRecovery).not.toBeNull()

    mocks.submitReview.mockResolvedValueOnce({ thread_id: 't1', status: 'resumed', next_phase: 'publishing' })
    await store.submitQueueDecision('t1', 'approved')

    expect(store.guardRecovery).toBeNull()
  })
})
