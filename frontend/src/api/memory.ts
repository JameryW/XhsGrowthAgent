import client from './client'
import type { MemoryFactsResponse } from '@/types'

// 只读事实链：当前叶事实 + 激活/屏蔽推理态（ledger #100/#107）
export async function getMemoryFacts(accountId: string): Promise<MemoryFactsResponse> {
  return client.get(`/memory/facts/${encodeURIComponent(accountId)}`) as unknown as MemoryFactsResponse
}
