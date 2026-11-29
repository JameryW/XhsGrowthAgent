import client from './client'
import { shouldRetryReview } from './reviewGuard'
import type { PendingReview, ReviewDecisionRequest, ReviewSubmitResponse, VersionHistoryResponse, CopyUpdateRequest, CopyUpdateResponse } from '@/types/review'
import { useRetry } from '@/composables/useRetry'

// 获取待审核内容（不重试，无待审核是正常场景）
export async function getPendingReview(threadId: string): Promise<PendingReview> {
  return client.get(`/review/pending/${threadId}`) as unknown as PendingReview
}

// 提交审核决定
// 守卫失败（409：账号绑定不符 / ETag 过期）是确定性错误，重试只会把同样的 409
// 再打三次，因此显式关掉该分支的重试。
export async function submitReview(
  threadId: string,
  request: ReviewDecisionRequest
): Promise<ReviewSubmitResponse> {
  const { retryWithBackoff, DEFAULT_CONFIG } = useRetry()
  return retryWithBackoff(
    async () => {
      const result = await client.post(`/review/submit/${threadId}`, request) as ReviewSubmitResponse
      return result
    },
    { ...DEFAULT_CONFIG, shouldRetry: shouldRetryReview }
  )
}

// 获取内容版本历史
export async function getVersionHistory(threadId: string): Promise<VersionHistoryResponse> {
  return client.get(`/review/versions/${threadId}`) as unknown as VersionHistoryResponse
}

// 手动覆盖文案 — 保存后自动重跑 evaluator，返回新 evaluation_result
export async function updateCopy(
  threadId: string,
  body: CopyUpdateRequest
): Promise<CopyUpdateResponse> {
  const { retryWithBackoff } = useRetry()
  return retryWithBackoff(async () => {
    try {
      return await client.post(`/review/update-copy/${threadId}`, body) as CopyUpdateResponse
    } catch (error) {
      throw error
    }
  })
}
