import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ReviewMemoryFacts from '@/components/ReviewMemoryFacts.vue'
import { getMemoryFacts } from '@/api/memory'

vi.mock('@/api/memory', () => ({ getMemoryFacts: vi.fn() }))

const mocked = vi.mocked(getMemoryFacts)

const RESPONSE = {
  account_id: 'acct',
  fact_count: 1,
  facts: [
    {
      fact_id: 'fact:1',
      text: '周末发布收藏更高',
      raw_artifact_ref: 'artifact://copy_content/latest',
      raw_artifact_thread_id: 'thread-1',
    },
  ],
  reasoning: { instructions: ['激活：fact:1'], activated: ['fact:1'], masked: ['fact:old'] },
}

beforeEach(() => {
  mocked.mockReset()
})

describe('ReviewMemoryFacts', () => {
  it('is hidden without an account and does not fetch', async () => {
    const wrapper = mount(ReviewMemoryFacts, { props: {} })
    await flushPromises()

    expect(wrapper.find('[data-test="review-memory-facts"]').exists()).toBe(false)
    expect(mocked).not.toHaveBeenCalled()
  })

  it('shows facts after the account is set', async () => {
    mocked.mockResolvedValue(RESPONSE)
    const wrapper = mount(ReviewMemoryFacts, { props: { accountId: 'acct' } })
    await flushPromises()

    expect(mocked).toHaveBeenCalledWith('acct')
    expect(wrapper.text()).toContain('事实链记忆')
    expect(wrapper.text()).toContain('周末发布收藏更高')
    expect(wrapper.text()).toContain('已屏蔽')
  })

  it('is hidden when the request fails', async () => {
    mocked.mockRejectedValue(new Error('network'))
    const wrapper = mount(ReviewMemoryFacts, { props: { accountId: 'acct' } })
    await flushPromises()

    expect(wrapper.find('[data-test="review-memory-facts"]').exists()).toBe(false)
  })
})
