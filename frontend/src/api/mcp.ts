import client from './client'
import type { ActionCapability, ActionIntent } from './creatorAgent'

export interface DigitalTwinCitation {
  evidence_id: string
  source_kind: string
  source_ref: string
  claim: string
  source_section:
    | 'knowledge'
    | 'preference'
    | 'policy'
    | 'value_boundary'
    | 'evidence'
    | 'relationship'
}

export interface DigitalTwinResponse {
  account_id: string
  model_revision: number
  status: 'grounded' | 'insufficient_evidence'
  answer: string
  citations: DigitalTwinCitation[]
  applied_boundaries: string[]
  relationship_summary: string | null
  proposed_action: ActionIntent | null
  answered_at: string
}

export interface McpToolDescriptor {
  name: string
  description: string
  access: 'read_only' | 'intent_only'
  input_schema: Record<string, unknown>
  mutates_external_state: boolean
}

export interface McpAuditResponse {
  server: {
    tool_count: number
    allowed_tools: string[]
    direct_write_tools: string[]
    passed: boolean
  }
  client: {
    server_count: number
    servers: Array<{
      server_id: string
      display_name: string
      allowed_tools: string[]
      timeout_seconds: number
      max_response_bytes: number
    }>
    forced_trust_class: string
    forced_verified: boolean
    forced_layer: string
  }
}

export interface ArchiveExportResponse {
  archive: {
    manifest: {
      format_version: number
      exported_at: string
      person_id: string
      owner_user_id: string
      file_count: number
      checksums: Record<string, string>
    }
    files: Record<string, string>
  }
  verification: {
    valid: boolean
    verified_files: number
    mismatches: string[]
    missing_files: string[]
    extra_files: string[]
  }
}

export interface ErasureResult {
  scope: 'channel' | 'person'
  person_id: string
  channel_id?: string
  deleted_db_rows: Record<string, number>
  complete: boolean
  warnings: string[]
}

export interface ArchiveRestoreSection {
  restored: number
  skipped_existing: number
}

export interface ArchiveRestoreResult {
  dry_run: boolean
  format_version: number
  valid: boolean
  source_owner_user_id: string
  source_person_id: string
  person_id: string
  identity: { created: boolean; updated: boolean }
  channels: ArchiveRestoreSection
  captures: ArchiveRestoreSection
  canonical_assets: ArchiveRestoreSection
  distribution_runs: ArchiveRestoreSection
  model_revisions: ArchiveRestoreSection
  decisions: ArchiveRestoreSection
  scorecard_snapshots: ArchiveRestoreSection
  periodic_reviews: ArchiveRestoreSection
  warnings: string[]
}

export async function askDigitalTwin(payload: {
  account_id: string
  question: string
  audience_id?: string
  decision_id?: string
  propose_action_kind?: ActionCapability
  candidate_ids?: string[]
  rationale?: string
  max_citations?: number
}): Promise<DigitalTwinResponse> {
  return client.post('/creator-agent/digital-twin/ask', payload)
}

export async function listMcpTools(): Promise<McpToolDescriptor[]> {
  return client.get('/mcp/tools', { suppressToast: true })
}

export async function getMcpAudit(): Promise<McpAuditResponse> {
  return client.get('/mcp/audit', { suppressToast: true })
}

export async function exportPersonalArchive(): Promise<ArchiveExportResponse> {
  return client.post('/personal/archive/export', {})
}

export async function restorePersonalArchive(
  archive: ArchiveExportResponse['archive'],
  dryRun = true,
): Promise<ArchiveRestoreResult> {
  return client.post(
    '/personal/archive/restore',
    { archive, dry_run: dryRun },
    { suppressToast: true },
  )
}

export async function eraseChannelData(channelId: string): Promise<ErasureResult> {
  return client.delete(`/personal/channels/${encodeURIComponent(channelId)}/erase`)
}

export async function erasePersonData(confirmPersonId: string): Promise<ErasureResult> {
  return client.delete('/personal/erase', {
    data: { confirm_person_id: confirmPersonId },
  })
}
