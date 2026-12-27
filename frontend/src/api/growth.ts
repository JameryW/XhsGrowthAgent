import client from './client'

export interface DimensionScore {
  key: string
  weight: number
  value: number | null
  has_data: boolean
  sample_count: number
  metrics: Record<string, unknown>
  empty_reason: string | null
}

export interface GrowthScorecard {
  person_id: string
  period_days: number
  generated_at: string
  composite_score: number | null
  observed_dimensions: number
  dimensions: Record<string, DimensionScore>
  has_any_data: boolean
}

export interface PeriodicReview {
  review_id: string
  snapshot_id: string
  person_id: string
  owner_user_id: string
  period_days: number
  created_at: string
  scorecard: GrowthScorecard
  next_cycle_topics: string[]
  model_suggestions: Array<{ kind: string; count?: number; message: string }>
  markdown_brief: string
}

export interface PersonalGrowthEvalGate {
  version: number
  gates: Record<
    string,
    {
      score: number
      threshold: number
      passed: boolean
      checks_passed: number
      checks_total: number
    }
  >
  all_passed: boolean
  adaptive_harness_eligible: boolean
}

export async function getGrowthScorecard(periodDays = 7): Promise<GrowthScorecard> {
  return client.get('/growth/scorecard', {
    params: { period_days: periodDays },
    suppressToast: true,
  })
}

export async function createScorecardSnapshot(periodDays = 7): Promise<{ snapshot_id: string }> {
  return client.post('/growth/scorecard/snapshot', { period_days: periodDays })
}

export async function listPeriodicReviews(limit = 10): Promise<PeriodicReview[]> {
  return client.get('/growth/reviews', {
    params: { limit },
    suppressToast: true,
  })
}

export async function generatePeriodicReview(periodDays = 7): Promise<PeriodicReview> {
  return client.post('/growth/reviews/generate', { period_days: periodDays })
}

export async function getPersonalGrowthEvalGate(): Promise<PersonalGrowthEvalGate> {
  return client.get('/growth/eval-gate', { suppressToast: true })
}
