import client from './client'
import type { WorkflowStartRequest, WorkflowResponse, WorkflowStateResponse, WorkflowListResponse, CheckpointHistoryResponse } from '@/types/workflow'
import type { WorkspaceSnapshot } from '@/types/review'
import { useRetry } from '@/composables/useRetry'

type RequestOptions = { suppressToast?: boolean; signal?: AbortSignal }

// Brief upload result from backend
export interface BriefUploadResult {
  thread_id: string
  brief_text: string
  source_type: string
}

// 工作流列表
export async function listWorkflows(params?: {
  account_id?: string
  status?: string
  limit?: number
  offset?: number
}, options?: RequestOptions): Promise<WorkflowListResponse> {
  return client.get('/workflow/list', { params, ...options }) as unknown as WorkflowListResponse
}

/** Owned-account workflow counts for history/review chip badges (single round-trip). */
export async function getWorkflowAccountTotals(
  params?: { status?: string },
  options?: RequestOptions,
): Promise<{ totals: Record<string, number>; status?: string | null }> {
  return client.get('/workflow/account-totals', {
    params,
    ...options,
  }) as unknown as { totals: Record<string, number>; status?: string | null }
}

// 启动固定工作流（简单模式）
export async function startWorkflow(req: WorkflowStartRequest): Promise<WorkflowResponse> {
  // No retry: POST /start is create-once. Retrying after a lost response would
  // spawn a duplicate workflow (in auto_publish mode, publish twice).
  return client.post('/workflow/start', req) as unknown as WorkflowResponse
}

// 获取工作流状态（不重试，404 是正常场景）
export async function getWorkflowStatus(threadId: string, options?: RequestOptions): Promise<WorkflowStateResponse> {
  return client.get(`/workflow/status/${threadId}`, options) as unknown as WorkflowStateResponse
}

// 暂停工作流
export async function pauseWorkflow(threadId: string): Promise<{ thread_id: string; status: string }> {
  const { retryWithBackoff } = useRetry()
  return retryWithBackoff(async () => {
    try {
      const result = await client.post(`/workflow/pause/${threadId}`) as { thread_id: string; status: string }
      return result
    } catch (error) {
      throw error
    }
  })
}

// 恢复工作流
// humanDecision：RQGM/资格 fail-closed 暂停（status=paused +
// pause_reason="evaluator_fail_closed"）时，后端要求的显式人工决定
// （"approve" 批准继续发布 / "revise" 要求修订）。AI 评分仅供参考。
// 其他暂停不需要它。
export async function resumeWorkflow(
  threadId: string,
  resumeValue?: Record<string, unknown>,
  humanDecision?: 'approve' | 'revise',
): Promise<WorkflowResponse> {
  const { retryWithBackoff } = useRetry()
  return retryWithBackoff(async () => {
    try {
      const payload = {
        ...(resumeValue ? { resume_value: resumeValue } : {}),
        ...(humanDecision ? { human_decision: humanDecision } : {}),
      }
      const body = Object.keys(payload).length ? payload : undefined
      const result = await client.post(`/workflow/resume/${threadId}`, body) as WorkflowResponse
      return result
    } catch (error) {
      throw error
    }
  })
}

// 取消工作流
export async function cancelWorkflow(threadId: string): Promise<{ thread_id: string; status: string; message: string }> {
  const { retryWithBackoff } = useRetry()
  return retryWithBackoff(async () => {
    try {
      const result = await client.post(`/workflow/cancel/${threadId}`) as { thread_id: string; status: string; message: string }
      return result
    } catch (error) {
      throw error
    }
  })
}

// 删除工作流历史记录
export async function deleteWorkflow(threadId: string): Promise<{ thread_id: string; message: string }> {
  return client.delete(`/workflow/${threadId}`) as unknown as { thread_id: string; message: string }
}

// 重试 Ripple 分析
export async function retryRippleAnalysis(threadId: string): Promise<{ thread_id: string; status: string; message: string }> {
  return client.post(`/workflow/ripple-retry/${threadId}`) as unknown as { thread_id: string; status: string; message: string }
}

// 重试发布：用工作流现有内容重跑发布步骤（不重走创作链路）
export async function retryPublish(threadId: string): Promise<{ thread_id: string; status: string; message: string }> {
  return client.post(`/workflow/publish-retry/${threadId}`) as unknown as { thread_id: string; status: string; message: string }
}

// 提交 Ripple 决策（接受/换角度/换话题）
export async function submitRippleDecision(threadId: string, action: 'accept' | 'reangle' | 'retopic'): Promise<{ thread_id: string; status: string; action: string; next_phase: string }> {
  const { retryWithBackoff } = useRetry()
  return retryWithBackoff(async () => {
    const result = await client.post(`/review/ripple-decision/${threadId}`, { action }) as { thread_id: string; status: string; action: string; next_phase: string }
    return result
  })
}

// 获取 Ripple 决策等待状态
export async function getPendingRippleDecision(threadId: string): Promise<{
  status: string
  ripple_prediction: Record<string, unknown>
  ripple_pmf: Record<string, unknown>
  reselect_count: number
  max_reselect: number
  options: string[]
}> {
  return client.get(`/review/ripple-pending/${threadId}`) as unknown as any
}

// 提交草稿到优化流程
export async function submitDraft(threadId: string, data: {
  title?: string
  text: string
  hashtags?: string[]
  viral_links?: string[]
}): Promise<{ thread_id: string; status: string }> {
  const { retryWithBackoff } = useRetry()
  return retryWithBackoff(async () => {
    const result = await client.post(`/optimization/draft/${threadId}`, data) as { thread_id: string; status: string }
    return result
  })
}

// 选择优化版本
export async function selectVersion(threadId: string, choice: {
  version_id: string
  version_type?: string
}): Promise<{ thread_id: string; status: string; next_phase: string }> {
  const { retryWithBackoff } = useRetry()
  return retryWithBackoff(async () => {
    const result = await client.post(`/optimization/select/${threadId}`, choice) as { thread_id: string; status: string; next_phase: string }
    return result
  })
}

// Extract brief text from PDF without requiring a thread ID
export async function extractBriefFile(file: File): Promise<{ brief_text: string; source_type: string }> {
  const formData = new FormData()
  formData.append('file', file)

  return client.post('/workflow/brief/extract', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 120000,
  }) as unknown as { brief_text: string; source_type: string }
}

// Upload brief PDF file — uses FormData, can't go through axios JSON interceptor
export async function uploadBriefFile(threadId: string, file: File): Promise<BriefUploadResult> {
  const formData = new FormData()
  formData.append('file', file)

  return client.post(`/workflow/brief/upload/${threadId}`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 120000,
  }) as unknown as BriefUploadResult
}

// Get checkpoint history for replay
export async function getCheckpointHistory(threadId: string, params?: {
  limit?: number
  before?: string
}, options?: RequestOptions): Promise<CheckpointHistoryResponse> {
  return client.get(`/workflow/history/${threadId}`, { params, ...options }) as unknown as CheckpointHistoryResponse
}

// Bounded workspace snapshot of one thread (ledger #83, read-only)
export type WorkflowWorkspaceResponse = WorkspaceSnapshot & {
  thread_id: string
  generated_at: string
}

export async function getWorkflowWorkspace(
  threadId: string,
): Promise<WorkflowWorkspaceResponse> {
  return client.get(`/workflow/workspace/${encodeURIComponent(threadId)}`) as unknown as WorkflowWorkspaceResponse
}

// Read one stored artifact body by ref (ledger #107, read-only)
export interface WorkflowArtifactResponse {  thread_id: string
  ref: string
  body: unknown
}

export async function getWorkflowArtifact(
  threadId: string,
  ref: string,
): Promise<WorkflowArtifactResponse> {
  return client.get(`/workflow/artifacts/${encodeURIComponent(threadId)}`, {
    params: { ref },
  }) as unknown as WorkflowArtifactResponse
}

// Select a blogger from candidates — resume blogger_gate
export async function selectBlogger(threadId: string, selection: {
  user_id: string
  nickname: string
} | { skip: true }): Promise<{ thread_id: string; status: string; next_phase?: string }> {
  const { retryWithBackoff } = useRetry()
  return retryWithBackoff(async () => {
    const result = await client.post(`/optimization/blogger-select/${threadId}`, selection) as { thread_id: string; status: string; next_phase?: string }
    return result
  })
}

// Upload images for a workflow (before publishing)
export async function uploadImages(threadId: string, files: File[]): Promise<{ image_paths: string[]; count: number }> {
  const formData = new FormData()
  for (const f of files) {
    formData.append('files', f)
  }
  return client.post(`/workflow/images/upload/${threadId}`, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 120000,
  }) as unknown as { image_paths: string[]; count: number }
}

// Manually trigger analytics (analyst node) after publishing
export async function triggerAnalytics(threadId: string): Promise<{ thread_id: string; status: string; phase?: string; message?: string }> {
  const { retryWithBackoff } = useRetry()
  return retryWithBackoff(async () => {
    return await client.post(`/workflow/trigger-analytics/${threadId}`) as { thread_id: string; status: string; phase?: string; message?: string }
  })
}

// Get pending blogger selection — candidate list and config
export async function getPendingBloggerSelection(threadId: string): Promise<{
  thread_id: string
  blogger_candidates: Array<Record<string, unknown>>
  blogger_candidate_limit: number
  blogger_note_limit: number
  is_pending: boolean
}> {
  return client.get(`/optimization/blogger-pending/${threadId}`) as unknown as any
}
