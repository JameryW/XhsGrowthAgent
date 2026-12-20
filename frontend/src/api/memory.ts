import client from './client'
import type { MemoryFactsResponse } from '@/types'

// 只读事实链：当前叶事实 + 激活/屏蔽推理态（ledger #100/#107）
export async function getMemoryFacts(
  accountId: string,
  includeHistory = false,
): Promise<MemoryFactsResponse> {
  const params = includeHistory ? { include_history: 1 } : undefined
  return client.get(`/memory/facts/${encodeURIComponent(accountId)}`, {
    params,
  }) as unknown as MemoryFactsResponse
}
