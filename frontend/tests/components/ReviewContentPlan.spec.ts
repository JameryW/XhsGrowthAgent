import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ReviewContentPlan from '@/components/ReviewContentPlan.vue'
import type { ContentPlan } from '@/types'

const PLAN: ContentPlan = {
  selected_topic: '川西包车怎么选',
  content_angle: '从预算与路线反推车型',
  content_type: 'note',
  target_audience: '第一次去川西的自由行用户',
  key_points: ['预算区间', '路况匹配'],
  suggested_timing: '周末',
  hashtags: ['#川西'],
  urgency: 'medium',
  intent_branch: 'decision_compare',
}

function mountPlan(plan?: ContentPlan) {
  return mount(ReviewContentPlan, { props: { plan } })
}

describe('ReviewContentPlan', () => {
  it('is hidden when absent or without a topic', () => {
    expect(mountPlan(undefined).find('[data-test="review-content-plan"]').exists()).toBe(false)
    expect(
      mountPlan({ ...PLAN, selected_topic: '' })
        .find('[data-test="review-content-plan"]')
        .exists(),
    ).toBe(false)
  })

  it('renders topic, angle, audience and key points', () => {
    const wrapper = mountPlan(PLAN)

    expect(wrapper.text()).toContain('内容策略')
    expect(wrapper.text()).toContain('川西包车怎么选')
    expect(wrapper.text()).toContain('从预算与路线反推车型')
    expect(wrapper.text()).toContain('第一次去川西的自由行用户')
    expect(wrapper.text()).toContain('预算区间')
    expect(wrapper.text()).toContain('路况匹配')
    expect(wrapper.text()).toContain('建议时机')
    expect(wrapper.text()).toContain('周末')
    expect(wrapper.text()).toContain('标签')
    expect(wrapper.text()).toContain('#川西')
  })

  it('is read-only: no controls', () => {
    const wrapper = mountPlan(PLAN)

    expect(wrapper.findAll('button').length).toBe(0)
    expect(wrapper.findAll('input').length).toBe(0)
    expect(wrapper.find('[role="note"]').exists()).toBe(true)
  })
})
