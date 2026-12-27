import client from './client'
import type { CreatorModel, EvidenceProposal } from './creatorAgent'
import type { CanonicalAsset } from './channels'

export type CaptureSourceKind =
  | 'note'
  | 'url'
  | 'conversation'
  | 'reflection'
  | 'code'
  | 'rss'
  | 'vault'
export type CaptureStatus = 'inbox' | 'distilled' | 'archived'

export interface DistilledCard {
  thesis: string
  key_points: string[]
  counter_examples: string[]
  reusable_frames: string[]
  suggested_tags: string[]
  distilled_at: string
  provenance: {
    capture_id: string
    source_kind: string
    source_ref: string
    trust_class: string
    verified: boolean
    source_version: string
    ttl_seconds: number | null
  }
}

export interface CaptureItem {
  capture_id: string
  person_id: string
  owner_user_id: string
  account_id: string
  source_kind: CaptureSourceKind
  title: string
  content: string
  source_ref: string
  tags: string[]
  privacy_level: 'public' | 'unlisted' | 'private'
  trust_class: string
  verified: boolean
  source_version: string
  ttl_seconds: number | null
  status: CaptureStatus
  distilled_card: DistilledCard | null
  created_at: string
  updated_at: string
}

export async function listCaptures(params?: {
  status?: CaptureStatus
  source_kind?: CaptureSourceKind
  tag?: string
  q?: string
  limit?: number
}): Promise<CaptureItem[]> {
  return client.get('/captures', { params, suppressToast: true })
}

export async function createCapture(payload: {
  content: string
  source_kind?: CaptureSourceKind
  title?: string
  source_ref?: string
  tags?: string[]
  account_id?: string
}): Promise<CaptureItem> {
  return client.post('/captures', payload)
}

export async function distillCapture(captureId: string): Promise<{
  capture: CaptureItem
  proposal: EvidenceProposal
}> {
  return client.post(`/captures/${encodeURIComponent(captureId)}/distill`)
}

export async function deleteCapture(captureId: string): Promise<{ deleted: boolean }> {
  return client.delete(`/captures/${encodeURIComponent(captureId)}`)
}

export async function listCaptureProposals(limit = 50): Promise<EvidenceProposal[]> {
  return client.get('/captures/proposals', { params: { limit }, suppressToast: true })
}

export interface AdoptCaptureProposalResult {
  adopted: boolean
  already_present: boolean
  revision: number
  model: CreatorModel
  proposal: EvidenceProposal
}

export async function adoptCaptureProposal(
  captureId: string,
  accountId: string,
  expectedRevision: number,
): Promise<AdoptCaptureProposalResult> {
  return client.post(`/captures/${encodeURIComponent(captureId)}/adopt`, {
    account_id: accountId,
    expected_revision: expectedRevision,
  })
}

export async function createCanonicalAssetFromCapture(
  captureId: string,
): Promise<CanonicalAsset> {
  return client.post(`/captures/${encodeURIComponent(captureId)}/canonical-asset`)
}
