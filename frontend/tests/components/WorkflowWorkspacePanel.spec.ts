import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import WorkflowWorkspacePanel from '@/components/WorkflowWorkspacePanel.vue'
import { getWorkflowWorkspace } from '@/api/workflow'

vi.mock('@/api/workflow', () => ({ getWorkflowWorkspace: vi.fn() }))

const mocked = vi.mocked(getWorkflowWorkspace)

const RESPONSE = {
  thread_id: 't1',
  generated_at: '2026-12-23T00:00:00+00:00',
  state: '草稿：v1\n约束：保持一致的语气',
  messages: [],
  counts: { constraints: 1, todos: 0, messages: 0, candidates: 0, truncated: false },
}

beforeEach(() => {
  mocked.mockReset()
})

describe('WorkflowWorkspacePanel', () => {
  it('does not fetch without a thread', async () => {
    const wrapper = mount(WorkflowWorkspacePanel, { props: {} })
    await flushPromises()

    expect(mocked).not.toHaveBeenCalled()
    expect(wrapper.find('[data-test="review-workspace-snapshot"]').exists()).toBe(false)
  })

  it('loads and renders the bounded snapshot', async () => {
    mocked.mockResolvedValue(RESPONSE)
    const wrapper = mount(WorkflowWorkspacePanel, { props: { threadId: 't1' } })
    await flushPromises()

    expect(mocked).toHaveBeenCalledWith('t1')
    expect(wrapper.text()).toContain('工作区快照')
    expect(wrapper.text()).toContain('保持一致的语气')
    expect(wrapper.find('details').exists()).toBe(true)
  })

  it('hides the panel when loading fails', async () => {
    mocked.mockRejectedValue(new Error('network'))
    const wrapper = mount(WorkflowWorkspacePanel, { props: { threadId: 't1' } })
    await flushPromises()

    expect(wrapper.find('[data-test="review-workspace-snapshot"]').exists()).toBe(false)
  })
})
