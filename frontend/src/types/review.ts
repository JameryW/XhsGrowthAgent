// Content status - matches backend ContentStatus enum
export type ContentStatus =
  | 'approved'
  | 'needs_revision'
  | 'rejected'
  | 'draft'
  | 'pending_review'
  | 'published'
  | 'failed'

// Review decision - subset of ContentStatus used for review decisions
export type ReviewDecision = 'approved' | 'needs_revision' | 'rejected'

// Review status indicator
export type ReviewStatus = 'awaiting_review' | 'no_pending_review'

// Revision suggestion
export interface Revision {
  field: string
  suggestion: string
}

// Import related types
import type { ContentPlan, CopyContent, VisualPlan } from './workflow'
import type { ContentVersion } from './optimization'
import type { EvaluationResult } from './evaluation'

// Re-export for convenience
export type { ContentVersion }

// Pending review content
export interface KnowledgeGap {
  span: string
  reason: string
  severity: string
}

export interface GapSourceCard {
  card_id: string
  title: string
  snippet: string
  source_url?: string
}

export interface GapHighlight {
  gap: KnowledgeGap
  cards: GapSourceCard[]
}

export interface GapHints {
  checked: boolean
  gaps: KnowledgeGap[]
  highlights: GapHighlight[]
  required_topics: string[]
  supported_metrics: string[]
}

export interface ToolEvidenceEntry {
  source: string
  status: string
  delivered_count: number
  total_exact_or_lower_bound: number
  is_complete: boolean
  snapshot_ts_utc: string
  reason?: string
}

export interface WorkspaceSnapshot {
  state: string
  messages: Array<{ role: string; content: string }>
  counts: {
    constraints: number
    todos: number
    messages: number
    candidates: number
    truncated: boolean
  }
}

export interface SurfacePrintIssue {
  kind: string
  message: string
  severity: number
}

export interface SurfacePrintReport {
  checked: boolean
  text_length?: number
  fingerprint?: number
  issues?: SurfacePrintIssue[]
}

export interface LongArticlePlan {
  checked: boolean
  mode?: string
  total_chars?: number
  sections?: string[]
  render_pages?: number
  poi?: string
}

export interface MemoryIntervention {
  fact_id: string
  fact: string
  matched: string
  severity: string
  message: string
}

export interface ConflictingClaimEvidence {
  source: string
  value: string
  unit: string
  snippet: string
}

export interface ConflictingClaim {
  keyword: string
  claims: ConflictingClaimEvidence[]
  reason: string
}

export interface MemoryInterventions {
  checked: boolean
  fact_count?: number
  interventions: MemoryIntervention[]
  error?: string
}

export interface MatrixCollisionFinding {
  other_note_id: string
  other_account_id: string
  similarity: number
  hours_apart?: number | null
  reasons: string[]
  actions: string[]
}

export interface MatrixCollisionReport {
  checked: boolean
  blocked: boolean
  ledger_size: number
  findings: MatrixCollisionFinding[]
}

export interface InterruptContext {
  task_id: string
  context_id: string
}

export interface PendingReview {
  status: ReviewStatus
  content_plan?: ContentPlan
  copy_content?: CopyContent
  visual_plan?: VisualPlan
  version_history?: ContentVersion[]
  /** Optimistic-lock token over thread + checkpoint ns + content hash (#48). */
  review_etag?: string
  /** Account the workflow belongs to — echoed back as the binding assertion (#39). */
  account_id?: string | null
  /** Ledger #101: read-only missing-keyword/unsupported-number hints. */
  gap_hints?: GapHints
  /** Ledger #92: read-only pre-commit memory conflict scan. */
  memory_interventions?: MemoryInterventions
  /** Ledger #105: cross-source numeric conflicts preserved by the scout. */
  conflicting_claims?: ConflictingClaim[]
  /** Ledger #109/#115: read-only typography fingerprint report. */
  surface_print?: SurfacePrintReport
  /** Ledger #40: read-only long-article render plan. */
  long_article_plan?: LongArticlePlan
  /** Ledger #83: bounded workspace snapshot (constraints, todos, turns). */
  workspace_snapshot?: WorkspaceSnapshot
  /** Ledger #111: per-tool delivery accounting from the scout. */
  tool_evidence?: Record<string, ToolEvidenceEntry>
  /** Ledger #38/#106: read-only cross-account matrix collision preview. */
  matrix_collision?: MatrixCollisionReport
  /** Ledger #108: task/context pair for this interrupt. */
  interrupt_context?: InterruptContext
}

// Version history response
export interface VersionHistoryResponse {
  thread_id: string
  versions: ContentVersion[]
  current: {
    title: string
    body: string
    hashtags: string[]
  }
}

// Publish options for approved decisions
export interface PublishOptions {
  dry_run: boolean
  auto_publish?: boolean
  account_id?: string | null
  /** P0-5 commercial/brief disclosure checkbox — must reach publish_gate. */
  disclosure_confirmed?: boolean
  /** P1-4: contains AI-generated content — default ON in Review confirm UI. */
  ai_content_declared?: boolean
}

// Review decision request
export interface ReviewDecisionRequest {
  decision: ReviewDecision
  comments?: string
  revisions?: Revision[]
  publish_options?: PublishOptions
  /**
   * Account the operator believes this review belongs to (#39). Empty/omitted
   * means "do not assert" and keeps old-client behaviour.
   */
  expected_account_id?: string
  /**
   * ETag from the pending-review payload (#48). A mismatch means another
   * client already decided or the draft changed underneath this page.
   */
  expected_review_etag?: string
  /** Ledger #108: optional task/context pair echoed from the pending review. */
  expected_task_id?: string
  expected_context_id?: string
}

// Review submit response
export interface ReviewSubmitResponse {
  thread_id: string
  status: 'resumed'
  decision: ReviewDecision
  next_phase: string
  publish_skipped?: boolean
  skip_reason?: string
}

// Partial copy_content update — only provided fields are overwritten
export interface CopyUpdateRequest {
  title?: string
  body_text?: string
  hashtags?: string[]
}

// Response from POST /review/update-copy/{thread_id}
// evaluation_result is empty when evaluator degraded (check warning)
export interface CopyUpdateResponse {
  thread_id: string
  status: 'updated' | 'skipped'
  evaluation_result: EvaluationResult | Record<string, never>
  warning?: string
  message?: string
}
