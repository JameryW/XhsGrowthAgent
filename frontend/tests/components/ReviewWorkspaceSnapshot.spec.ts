import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ReviewWorkspaceSnapshot from '@/components/ReviewWorkspaceSnapshot.vue'
import type { WorkspaceSnapshot } from '@/types'

const SNAPSHOT: WorkspaceSnapshot = {
  state: '草稿：v3\n约束：保持一致的语气\n待办：评论区置顶福利',
  messages: [{ role: 'user', content: '继续' }],
  counts: { constraints: 1, todos: 1, messages: 1, candidates: 2, truncated: true },
}

function mountSnapshot(snapshot?: WorkspaceSnapshot) {
  return mount(ReviewWorkspaceSnapshot, { props: { snapshot } })
}

describe('ReviewWorkspaceSnapshot', () => {
  it('is hidden when absent or empty', () => {
    expect(
      mountSnapshot(undefined).find('[data-test="review-workspace-snapshot"]').exists(),
    ).toBe(false)
    expect(
      mountSnapshot({ ...SNAPSHOT, state: '' }).find('[data-test="review-workspace-snapshot"]').exists(),
    ).toBe(false)
  })

  it('renders the bounded state and counts', () => {
    const wrapper = mountSnapshot(SNAPSHOT)

    expect(wrapper.text()).toContain('工作区快照')
    expect(wrapper.text()).toContain('保持一致的语气')
    expect(wrapper.text()).toContain('评论区置顶福利')
    expect(wrapper.text()).toContain('已截断')
    expect(wrapper.find('details').exists()).toBe(true)
  })

  it('is read-only: no controls', () => {
    const wrapper = mountSnapshot(SNAPSHOT)

    expect(wrapper.findAll('button').length).toBe(0)
    expect(wrapper.findAll('input').length).toBe(0)
    expect(wrapper.find('[role="note"]').exists()).toBe(true)
  })
})
