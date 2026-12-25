import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ReviewMatrixCollision from '@/components/ReviewMatrixCollision.vue'
import type { MatrixCollisionReport } from '@/types'

const REPORT: MatrixCollisionReport = {
  checked: true,
  blocked: true,
  ledger_size: 12,
  findings: [
    {
      other_note_id: 'note-2',
      other_account_id: 'acc-b',
      similarity: 0.72,
      hours_apart: 6.5,
      reasons: ['topic_similarity', 'hashtag_overlap'],
      actions: ['switch_narrative', 'rotate_hashtags'],
    },
  ],
}

function mountReport(report?: MatrixCollisionReport) {
  return mount(ReviewMatrixCollision, { props: { report } })
}

describe('ReviewMatrixCollision', () => {
  it('is hidden when absent, unchecked, or without findings', () => {
    expect(mountReport(undefined).find('[data-test="review-matrix-collision"]').exists()).toBe(false)
    expect(
      mountReport({ ...REPORT, checked: false })
        .find('[data-test="review-matrix-collision"]')
        .exists(),
    ).toBe(false)
    expect(
      mountReport({ ...REPORT, findings: [] })
        .find('[data-test="review-matrix-collision"]')
        .exists(),
    ).toBe(false)
  })

  it('renders the colliding account, similarity, reasons and actions', () => {
    const wrapper = mountReport(REPORT)

    expect(wrapper.text()).toContain('矩阵防碰撞提示')
    expect(wrapper.text()).toContain('命中阻断')
    expect(wrapper.text()).toContain('acc-b')
    expect(wrapper.text()).toContain('note-2')
    expect(wrapper.text()).toContain('72%')
    expect(wrapper.text()).toContain('6.5h')
    expect(wrapper.text()).toContain('topic_similarity')
    expect(wrapper.text()).toContain('rotate_hashtags')
  })

  it('is read-only: no controls', () => {
    const wrapper = mountReport(REPORT)

    expect(wrapper.findAll('button').length).toBe(0)
    expect(wrapper.findAll('input').length).toBe(0)
    expect(wrapper.find('[role="note"]').exists()).toBe(true)
  })
})
