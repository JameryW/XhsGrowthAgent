import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ReviewMemoryInterventions from '@/components/ReviewMemoryInterventions.vue'
import type { MemoryInterventions } from '@/types'

const STATE: MemoryInterventions = {
  checked: true,
  fact_count: 1,
  interventions: [
    {
      fact_id: 'rule:1',
      fact: '禁止使用荧光绿封面',
      matched: '荧光绿封面',
      severity: 'high',
      message: '草稿仍包含已禁止的表达',
    },
  ],
}

function mountState(state?: MemoryInterventions) {
  return mount(ReviewMemoryInterventions, { props: { state } })
}

describe('ReviewMemoryInterventions', () => {
  it('is hidden when absent or empty', () => {
    expect(
      mountState(undefined).find('[data-test="review-memory-interventions"]').exists(),
    ).toBe(false)
    expect(
      mountState({ ...STATE, interventions: [] })
        .find('[data-test="review-memory-interventions"]')
        .exists(),
    ).toBe(false)
  })

  it('renders the matched phrase and the fact', () => {
    const wrapper = mountState(STATE)

    expect(wrapper.text()).toContain('记忆冲突提示')
    expect(wrapper.text()).toContain('荧光绿封面')
    expect(wrapper.text()).toContain('禁止使用荧光绿封面')
  })

  it('is read-only: no controls', () => {
    const wrapper = mountState(STATE)

    expect(wrapper.findAll('button').length).toBe(0)
    expect(wrapper.findAll('input').length).toBe(0)
    expect(wrapper.find('[role="note"]').exists()).toBe(true)
  })
})
