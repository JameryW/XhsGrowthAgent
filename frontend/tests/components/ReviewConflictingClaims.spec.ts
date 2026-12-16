import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ReviewConflictingClaims from '@/components/ReviewConflictingClaims.vue'
import type { ConflictingClaim } from '@/types'

const CLAIMS: ConflictingClaim[] = [
  {
    keyword: '押金',
    claims: [
      { source: 'web:a', value: '300', unit: '元', snippet: '' },
      { source: 'web:b', value: '500', unit: '元', snippet: '' },
    ],
    reason: '押金不同',
  },
]

function mountClaims(claims?: ConflictingClaim[]) {
  return mount(ReviewConflictingClaims, { props: { claims } })
}

describe('ReviewConflictingClaims', () => {
  it('is hidden when absent or empty', () => {
    expect(mountClaims(undefined).find('[data-test="review-conflicting-claims"]').exists()).toBe(
      false,
    )
    expect(mountClaims([]).find('[data-test="review-conflicting-claims"]').exists()).toBe(false)
  })

  it('renders each source and value', () => {
    const wrapper = mountClaims(CLAIMS)

    expect(wrapper.text()).toContain('来源冲突证据')
    expect(wrapper.text()).toContain('押金')
    expect(wrapper.text()).toContain('web:a = 300元')
    expect(wrapper.text()).toContain('web:b = 500元')
  })

  it('is read-only: no controls', () => {
    const wrapper = mountClaims(CLAIMS)

    expect(wrapper.findAll('button').length).toBe(0)
    expect(wrapper.findAll('input').length).toBe(0)
    expect(wrapper.find('[role="note"]').exists()).toBe(true)
  })
})
