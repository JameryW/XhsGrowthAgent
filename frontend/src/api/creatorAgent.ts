import client from './client'

export type EvidenceSourceKind =
  | 'creator_model'
  | 'audience_interaction'
  | 'external_reference'
  | 'creator_content'
  | 'decision_feedback'

export type PreferenceStance = 'prefer' | 'avoid' | 'require'
export type LearningSignalStatus = 'pending_review' | 'approved' | 'dismissed'
export type ModelRevisionSource =
  | 'manual_update'
  | 'learning_review'
  | 'imported_history'
export type ActionCapability =
  | 'compare_options'
  | 'save_shortlist'
  | 'request_more_evidence'
  | 'publish'
export type ActionStatus =
  | 'pending_confirmation'
  | 'confirmed'
  | 'cancelled'
  | 'rejected'
  | 'executed'
  | 'failed'

export interface Evidence {
  evidence_id: string
  source_kind: EvidenceSourceKind
  source_ref: string
  claim: string
  observed_at: string
  confidence: number
}

export interface Preference {
  preference_id: string
  label: string
  stance: PreferenceStance
  strength: number
  tags: string[]
  applies_when: Record<string, string>
  rationale: string
  evidence_ids: string[]
}

export interface KnowledgeClaim {
  claim_id: string
  statement: string
  confidence: number
  evidence_ids: string[]
}

export interface DecisionPolicy {
  policy_id: string
  label: string
  applies_when: Record<string, string>
  signal_weights: Record<string, number>
  preferred_tags: string[]
  excluded_tags: string[]
  rationale: string
  evidence_ids: string[]
}

export interface ValueBoundary {
  boundary_id: string
  principle: string
  category: string
  non_negotiable: boolean
  rationale: string
  evidence_ids: string[]
}

export interface GrowthGoal {
  goal_id: string
  title: string
  horizon: 'weekly' | 'monthly' | 'quarterly' | 'yearly'
  target_audience: string
  metric_target: string
  cadence: string
  status: 'active' | 'paused' | 'achieved'
}

export interface SkillNode {
  skill_id: string
  name: string
  domain: string
  proficiency: number
  signature_works: string[]
  blind_spots: string[]
}

export interface CreatorModelDefinition {
  identity_summary: string
  domains: string[]
  preferences: Preference[]
  knowledge: KnowledgeClaim[]
  policies: DecisionPolicy[]
  evidence: Evidence[]
  values_and_boundaries?: ValueBoundary[]
  growth_goals?: GrowthGoal[]
  skill_graph?: SkillNode[]
}

export interface CreatorModel extends CreatorModelDefinition {
  account_id: string
  creator_id: string
  revision: number
  created_at: string
  updated_at: string
}

export interface ModelRevision {
  account_id: string
  revision: number
  recorded_at: string
  source: ModelRevisionSource
  source_signal_id: string | null
  model: CreatorModel
}

export interface ModelRevisionPage {
  items: ModelRevision[]
  total: number
  limit: number
  next_cursor: string | null
}

export interface EvidenceProposal {
  proposal_id: string
  evidence: Evidence
  draft_preference: Preference | null
}

export interface EvidenceProposalPage {
  items: EvidenceProposal[]
  total: number
  limit: number
  truncated: boolean
}

export interface EvidenceReference {
  reference_type: string
  target_id: string
  label: string
}

export interface EvidenceGraphEntry {
  evidence: Evidence
  references: EvidenceReference[]
}

export interface LearningSignal {
  signal_id: string
  account_id: string
  audience_id: string
  decision_id: string
  feedback_id: string
  outcome: string
  summary: string
  correction: string
  status: LearningSignalStatus
  review_note: string
  reviewed_at: string | null
  resulting_revision: number | null
  created_at: string
  updated_at: string
}

export interface DecisionRecord {
  decision_id: string
  account_id: string
  audience_id: string
  creator_id: string
  model_revision: number
  goal: string
  context: Record<string, string>
  status: string
  matched_policy_ids: string[]
  recommendations: Array<{
    candidate_id: string
    label: string
    score: number
    rationale: string[]
    evidence_ids: string[]
  }>
  excluded_candidates: Array<{
    candidate_id: string
    label: string
    reasons: string[]
  }>
  evidence: Evidence[]
  evidence_coverage: number
  confidence: number
  feedback: Array<{
    feedback_id: string
    audience_id: string
    outcome: string
    selected_candidate_id: string
    note: string
    correction: string
    created_at: string
  }>
  created_at: string
  updated_at: string
}

export interface DecisionDatasetPage {
  items: DecisionRecord[]
  total: number
  limit: number
  next_cursor: string | null
}

export interface RelationshipMemory {
  account_id: string
  audience_id: string
  interaction_count: number
  summary?: string
  preferred_topics?: string[]
  last_decision_id?: string | null
  last_outcome?: string | null
  updated_at?: string
  accepted_candidate_ids?: string[]
  rejected_candidate_ids?: string[]
  latest_correction?: string
  last_interaction_at?: string
}

export interface ActionIntent {
  action_id: string
  account_id: string
  decision_id: string
  action_kind: ActionCapability
  status: ActionStatus
  idempotency_key: string
  rationale: string
  payload: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface ActionExecution {
  execution_id: string
  account_id: string
  action_id: string
  attempt: number
  decision_id: string
  model_revision: number
  status: string
  result: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface PersonalIdentity {
  person_id: string
  owner_user_id: string
  display_name: string
  bio: string
  primary_language: string
  created_at: string
  updated_at: string
}

export interface ChannelBinding {
  channel_id: string
  person_id: string
  owner_user_id: string
  platform: string
  account_ref: string
  display_name: string
  scopes: string[]
  config: Record<string, unknown>
  is_active: boolean
  created_at: string
  updated_at: string
}

export async function getCreatorModel(accountId: string): Promise<CreatorModel> {
  return client.get('/creator-agent/model', {
    params: { account_id: accountId },
    suppressToast: true,
  })
}

export async function saveCreatorModel(
  accountId: string,
  model: CreatorModelDefinition,
  expectedRevision: number,
): Promise<CreatorModel> {
  return client.put('/creator-agent/model', {
    account_id: accountId,
    expected_revision: expectedRevision,
    model,
  })
}

export async function listModelRevisions(
  accountId: string,
  limit = 20,
  cursor?: string,
): Promise<ModelRevisionPage> {
  return client.get('/creator-agent/model/revisions', {
    params: { account_id: accountId, limit, cursor },
    suppressToast: true,
  })
}

export async function getModelRevision(
  accountId: string,
  revision: number,
): Promise<ModelRevision> {
  return client.get(`/creator-agent/model/revisions/${revision}`, {
    params: { account_id: accountId },
    suppressToast: true,
  })
}

export async function listEvidenceProposals(
  accountId: string,
  limit = 50,
): Promise<EvidenceProposalPage> {
  return client.get('/creator-agent/model/evidence-proposals', {
    params: { account_id: accountId, limit },
    suppressToast: true,
  })
}

export async function listLearningSignals(
  accountId: string,
  status?: LearningSignalStatus,
): Promise<LearningSignal[]> {
  return client.get('/creator-agent/learning-signals', {
    params: { account_id: accountId, status },
    suppressToast: true,
  })
}

export async function reviewLearningSignal(
  accountId: string,
  signalId: string,
  payload: {
    disposition: 'approved' | 'dismissed'
    review_note?: string
    expected_revision?: number
    model?: CreatorModelDefinition
  },
): Promise<{ signal: LearningSignal; model?: CreatorModel | null }> {
  return client.post(`/creator-agent/learning-signals/${encodeURIComponent(signalId)}/review`, {
    account_id: accountId,
    ...payload,
  })
}

export async function listEvidence(accountId: string): Promise<EvidenceGraphEntry[]> {
  return client.get('/creator-agent/evidence', {
    params: { account_id: accountId },
    suppressToast: true,
  })
}

export async function listDecisionDataset(
  accountId: string,
  params?: {
    audience_id?: string
    status?: string
    has_feedback?: boolean
    limit?: number
    cursor?: string
  },
): Promise<DecisionDatasetPage> {
  return client.get('/creator-agent/dataset/decisions', {
    params: { account_id: accountId, ...params },
    suppressToast: true,
  })
}

export async function getRelationship(
  accountId: string,
  audienceId: string,
): Promise<RelationshipMemory> {
  return client.get(`/creator-agent/relationships/${encodeURIComponent(audienceId)}`, {
    params: { account_id: accountId },
    suppressToast: true,
  })
}

export async function exportAudienceMember(
  accountId: string,
  audienceId: string,
): Promise<Record<string, unknown>> {
  return client.get(`/creator-agent/audience/${encodeURIComponent(audienceId)}/export`, {
    params: { account_id: accountId },
    suppressToast: true,
  })
}

export async function deleteAudienceMember(
  accountId: string,
  audienceId: string,
): Promise<Record<string, unknown>> {
  return client.delete(`/creator-agent/audience/${encodeURIComponent(audienceId)}`, {
    params: { account_id: accountId },
  })
}

export async function listActions(
  accountId: string,
  status?: ActionStatus,
): Promise<ActionIntent[]> {
  return client.get('/creator-agent/actions', {
    params: { account_id: accountId, status },
    suppressToast: true,
  })
}

export async function resolveAction(
  accountId: string,
  actionId: string,
  disposition: 'confirmed' | 'cancelled',
): Promise<ActionIntent> {
  return client.post(`/creator-agent/actions/${encodeURIComponent(actionId)}/resolve`, {
    account_id: accountId,
    disposition,
  })
}

export async function executeAction(
  accountId: string,
  actionId: string,
): Promise<ActionExecution> {
  return client.post(`/creator-agent/actions/${encodeURIComponent(actionId)}/execute`, {
    account_id: accountId,
  })
}

export async function getActionExecution(
  accountId: string,
  actionId: string,
): Promise<ActionExecution> {
  return client.get(`/creator-agent/actions/${encodeURIComponent(actionId)}/execution`, {
    params: { account_id: accountId },
    suppressToast: true,
  })
}

export async function getPersonalIdentity(): Promise<{
  identity: PersonalIdentity
  channels: ChannelBinding[]
}> {
  return client.get('/personal/identity', { suppressToast: true })
}

export async function updatePersonalIdentity(payload: {
  display_name?: string
  bio?: string
  primary_language?: string
}): Promise<PersonalIdentity> {
  return client.put('/personal/identity', payload)
}

export async function listChannelBindings(platform?: string): Promise<ChannelBinding[]> {
  return client.get('/personal/channels', {
    params: platform ? { platform } : undefined,
    suppressToast: true,
  })
}

export async function bindChannel(payload: {
  platform: string
  account_ref: string
  display_name: string
  scopes?: string[]
  config?: Record<string, unknown>
}): Promise<ChannelBinding> {
  return client.post('/personal/channels', payload)
}

export async function updateChannelBinding(
  channelId: string,
  payload: {
    display_name?: string
    scopes?: string[]
    config?: Record<string, unknown>
    is_active?: boolean
  },
): Promise<ChannelBinding> {
  return client.patch(`/personal/channels/${encodeURIComponent(channelId)}`, payload)
}

export async function unbindChannel(channelId: string): Promise<{ deleted: boolean }> {
  return client.delete(`/personal/channels/${encodeURIComponent(channelId)}`)
}
