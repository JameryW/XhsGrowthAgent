export interface MemoryFact {
  fact_id: string
  text: string
  supersedes?: string
  reason?: string
  kind?: string
  source?: string
  created_at?: string
  evidence_count?: number
  raw_artifact_ref?: string
  raw_artifact_thread_id?: string
}

export interface MemoryReasoning {
  instructions: string[]
  activated: string[]
  masked: string[]
}

export interface MemoryFactsResponse {
  account_id: string
  facts: MemoryFact[]
  reasoning: MemoryReasoning
  fact_count: number
  history?: MemoryFact[]
}
