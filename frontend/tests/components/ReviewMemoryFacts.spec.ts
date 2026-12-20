import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ReviewMemoryFacts from '@/components/ReviewMemoryFacts.vue'
import { getMemoryFacts } from '@/api/memory'
import { getWorkflowArtifact } from '@/api/workflow'

vi.mock('@/api/memory', () => ({ getMemoryFacts: vi.fn() }))
vi.mock('@/api/workflow', () => ({ getWorkflowArtifact: vi.fn() }))

const mocked = vi.mocked(getMemoryFacts)
const mockedArtifact = vi.mocked(getWorkflowArtifact)

const RESPONSE = {
  account_id: 'acct',
  fact_count: 1,
  facts: [
    {
      fact_id: 'fact:1',
      text: '周末发布收藏更高',
      source: 'analyst',
      evidence_count: 2,
      raw_artifact_ref: 'artifact://copy_content/latest',
      raw_artifact_thread_id: 'thread-1',
    },
  ],
  history: [
    { fact_id: 'fact:old', text: '旧规则 300' },
    { fact_id: 'fact:1', text: '周末发布收藏更高' },
  ],
  reasoning: { instructions: ['激活：fact:1'], activated: ['fact:1'], masked: ['fact:old'] },
}

beforeEach(() => {
  mocked.mockReset()
  mockedArtifact.mockReset()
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

    expect(mocked).toHaveBeenCalledWith('acct', true)
    expect(wrapper.text()).toContain('事实链记忆')
    expect(wrapper.text()).toContain('周末发布收藏更高')
    expect(wrapper.text()).toContain('已屏蔽')
    expect(wrapper.text()).toContain('来源 analyst')
    expect(wrapper.text()).toContain('证据 2')
    expect(wrapper.text()).toContain('已屏蔽旧版本')
    expect(wrapper.text()).toContain('旧规则 300')
  })

  it('is hidden when the request fails', async () => {
    mocked.mockRejectedValue(new Error('network'))
    const wrapper = mount(ReviewMemoryFacts, { props: { accountId: 'acct' } })
    await flushPromises()

    expect(wrapper.find('[data-test="review-memory-facts"]').exists()).toBe(false)
  })


  it('loads the raw artifact on demand', async () => {
    mocked.mockResolvedValue(RESPONSE)
    mockedArtifact.mockResolvedValue({
      thread_id: 'thread-1',
      ref: 'artifact://copy_content/latest',
      body: { title: '原文标题' },
    })
    const wrapper = mount(ReviewMemoryFacts, { props: { accountId: 'acct' } })
    await flushPromises()

    await wrapper.find('[data-test="view-fact-artifact"]').trigger('click')
    await flushPromises()

    expect(mockedArtifact).toHaveBeenCalledWith('thread-1', 'artifact://copy_content/latest')
    expect(wrapper.text()).toContain('原文标题')

    await wrapper.find('[data-test="view-fact-artifact"]').trigger('click')
    expect(wrapper.text()).not.toContain('原文标题')
  })
})
