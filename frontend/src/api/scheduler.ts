import client from './client'

export type JobKind = 'publish' | 'periodic_review' | 'metrics_sync' | 'capture_digest'
export type JobStatus = 'queued' | 'leased' | 'completed' | 'failed' | 'paused_quota' | 'cancelled'

export interface ScheduledJob {
  job_id: string
  person_id: string
  channel_id: string
  kind: JobKind
  idempotency_key: string
  run_at: string
  estimated_cost_usd: number
  outreach_units: number
  status: JobStatus
  last_error: string
  created_at: string
}

export interface QuotaPolicy {
  person_id: string
  channel_cooldown_seconds: number
  daily_publish_limit: number
  daily_outreach_limit: number
  max_concurrent_jobs: number
  daily_llm_budget_usd: number
}

export interface QuotaUsage {
  publishes_today: number
  outreach_today: number
  llm_spend_today_usd: number
  active_leases: number
}

export async function listScheduledJobs(): Promise<ScheduledJob[]> {
  return client.get('/scheduler/jobs', { suppressToast: true })
}

export async function cancelScheduledJob(jobId: string): Promise<ScheduledJob> {
  return client.delete(`/scheduler/jobs/${encodeURIComponent(jobId)}`)
}

export async function getQuotas(): Promise<{ policy: QuotaPolicy; usage: QuotaUsage }> {
  return client.get('/scheduler/quotas', { suppressToast: true })
}

export async function updateQuotas(payload: Omit<QuotaPolicy, 'person_id'>): Promise<QuotaPolicy> {
  return client.put('/scheduler/quotas', payload)
}

export async function triggerSchedulerTick(): Promise<ScheduledJob[]> {
  return client.post('/scheduler/tick')
}
