import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ReviewLongArticle from '@/components/ReviewLongArticle.vue'
import type { LongArticlePlan } from '@/types'

const PLAN: LongArticlePlan = {
  checked: true,
  mode: 'long_article',
  total_chars: 900,
  sections: ['第一段', '第二段', '第三段'],
  render_pages: 3,
  poi: '川西',
}

function mountPlan(plan?: LongArticlePlan) {
  return mount(ReviewLongArticle, {
    props: { plan },
    global: {
      stubs: {
        AppIcon: { template: '<span />' },
      },
    },
  })
}

describe('ReviewLongArticle', () => {
  it('is hidden when absent, switched off, or without a mode', () => {
    expect(mountPlan(undefined).find('[data-test="review-long-article"]').exists()).toBe(false)
    expect(
      mountPlan({ checked: false }).find('[data-test="review-long-article"]').exists(),
    ).toBe(false)
    expect(
      mountPlan({ checked: true }).find('[data-test="review-long-article"]').exists(),
    ).toBe(false)
  })

  it('renders mode, counts, POI and sections', () => {
    const wrapper = mountPlan(PLAN)

    expect(wrapper.text()).toContain('长文排版规划')
    expect(wrapper.text()).toContain('long_article')
    expect(wrapper.text()).toContain('900')
    expect(wrapper.text()).toContain('川西')
    expect(wrapper.text()).toContain('第一段')
    expect(wrapper.text()).toContain('第三段')
    expect(wrapper.text()).toContain('3')
  })

  it('is read-only: no controls', () => {
    const wrapper = mountPlan(PLAN)

    expect(wrapper.findAll('button').length).toBe(0)
    expect(wrapper.findAll('input').length).toBe(0)
    expect(wrapper.find('[role="note"]').exists()).toBe(true)
  })
})
