import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ReviewIntentBranch from '@/components/ReviewIntentBranch.vue'

function mountBranch(branch?: string) {
  return mount(ReviewIntentBranch, { props: { branch } })
}

describe('ReviewIntentBranch', () => {
  it('is hidden when absent or general', () => {
    expect(mountBranch(undefined).find('[data-test="review-intent-branch"]').exists()).toBe(false)
    expect(mountBranch('general').find('[data-test="review-intent-branch"]').exists()).toBe(false)
  })

  it('renders the localized branch label', () => {
    const wrapper = mountBranch('decision_compare')

    expect(wrapper.text()).toContain('搜索意图')
    expect(wrapper.text()).toContain('决策对比型')
  })

  it('falls back to the raw branch for an unknown value', () => {
    const wrapper = mountBranch('new_branch')

    expect(wrapper.text()).toContain('new_branch')
    expect(wrapper.find('[role="note"]').exists()).toBe(true)
  })
})
