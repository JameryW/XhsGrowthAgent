import client from './client'

export interface ChannelAdapterInfo {
  platform: string
  capabilities: string[]
}

export interface KnowledgeImportResult {
  channel_id: string
  platform: string
  scanned: number
  created: number
  skipped_existing: number
  capture_ids: string[]
}

export interface ChannelMetricSnapshot {
  snapshot_id: string
  owner_user_id: string
  person_id: string
  channel_id: string
  platform: string
  has_data: boolean
  impressions: number | null
  engagements: number | null
  saves_or_shares: number | null
  conversions: number | null
  cursor: string | null
  raw: Record<string, unknown>
  captured_at: string
}

export interface MetricsSyncSummary {
  runs_scanned: number
  reconciled_confirmed: number
  reconciled_failed: number
  still_unknown: number
  bindings_scanned: number
  bindings_synced: number
  metrics_with_data: number
  snapshot_ids: string[]
  errors: string[]
}

export interface CanonicalAsset {
  asset_id: string
  person_id: string
  owner_user_id: string
  account_id: string
  source_capture_ids: string[]
  evidence_ids: string[]
  model_revision: number
  thesis: string
  structured_body: Record<string, unknown>
  visual_concepts: Array<Record<string, unknown>>
  audience_intent: string
  sensitivity: 'public' | 'unlisted' | 'private'
  version: number
  created_at: string
  updated_at: string
}

export interface ChannelDistributionRun {
  run_id: string
  asset_id: string
  person_id: string
  owner_user_id: string
  channel_id: string
  platform: string
  draft: {
    platform: string
    title: string
    body: string
    sections: string[]
    tags: string[]
    format_kind: string
    content_digest: string
  }
  compliance: {
    allowed: boolean
    blocking_reasons: string[]
    warnings: string[]
    rules_checked: string[]
  }
  effect_key: string
  status: 'draft' | 'approved' | 'rejected' | 'published' | 'failed' | 'unknown'
  review_note: string
  publish_result: Record<string, unknown>
  latency_ms: number
  created_at: string
  updated_at: string
}

export async function listChannelAdapters(): Promise<ChannelAdapterInfo[]> {
  return client.get('/channels/adapters', { suppressToast: true })
}

export async function listCanonicalAssets(): Promise<CanonicalAsset[]> {
  return client.get('/channels/assets', { suppressToast: true })
}

export async function createCanonicalAsset(payload: {
  thesis: string
  structured_body?: Record<string, unknown>
  audience_intent?: string
  evidence_ids?: string[]
  account_id?: string
}): Promise<CanonicalAsset> {
  return client.post('/channels/assets', payload)
}

export async function adaptCanonicalAsset(
  assetId: string,
  payload: { channel_ids?: string[]; context?: Record<string, unknown> } = {},
): Promise<ChannelDistributionRun[]> {
  return client.post(`/channels/assets/${encodeURIComponent(assetId)}/adapt`, payload)
}

export async function listAssetRuns(assetId: string): Promise<ChannelDistributionRun[]> {
  return client.get(`/channels/assets/${encodeURIComponent(assetId)}/runs`, { suppressToast: true })
}

export async function approveDistributionRun(
  runId: string,
  approved: boolean,
  reviewNote = '',
): Promise<ChannelDistributionRun> {
  return client.post(`/channels/runs/${encodeURIComponent(runId)}/approve`, {
    approved,
    review_note: reviewNote,
  })
}

export async function publishDistributionRun(
  runId: string,
  dryRun = true,
): Promise<ChannelDistributionRun> {
  return client.post(`/channels/runs/${encodeURIComponent(runId)}/publish`, { dry_run: dryRun })
}

export async function reconcileDistributionRun(runId: string): Promise<ChannelDistributionRun> {
  return client.post(`/channels/runs/${encodeURIComponent(runId)}/reconcile`)
}

export async function importKnowledgeFromChannel(
  channelId: string,
  limit = 50,
): Promise<KnowledgeImportResult> {
  return client.post(`/channels/bindings/${encodeURIComponent(channelId)}/import-knowledge`, {
    limit,
  })
}

export interface ScheduledPublishJob {
  job_id: string
  kind: string
  status: string
  run_at: string
  channel_id: string
  payload: Record<string, unknown>
}

export async function scheduleDistributionRun(
  runId: string,
  payload: { run_at?: string; dry_run?: boolean; idempotency_key?: string } = {},
): Promise<ScheduledPublishJob> {
  return client.post(`/channels/runs/${encodeURIComponent(runId)}/schedule`, payload)
}

export async function listChannelMetricSnapshots(limit = 20): Promise<ChannelMetricSnapshot[]> {
  return client.get('/channels/metrics/snapshots', { params: { limit }, suppressToast: true })
}

export async function syncChannelMetrics(limit = 50): Promise<MetricsSyncSummary> {
  return client.post('/channels/metrics/sync', { limit })
}
