import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ReviewSurfacePrint from '@/components/ReviewSurfacePrint.vue'
import type { SurfacePrintReport } from '@/types'

const REPORT: SurfacePrintReport = {
  checked: true,
  text_length: 42,
  fingerprint: 0.42,
  issues: [
    { kind: 'markdown_bold', message: '检测到 Markdown 加粗', severity: 0.7 },
    { kind: 'em_dash', message: '检测到连续破折号', severity: 0.5 },
  ],
}

function mountReport(report?: SurfacePrintReport) {
  return mount(ReviewSurfacePrint, {
    props: { report },
    global: {
      stubs: {
        AppIcon: { template: '<span />' },
      },
    },
  })
}

describe('ReviewSurfacePrint', () => {
  it('is hidden when absent, switched off, or clean', () => {
    expect(mountReport(undefined).find('[data-test="review-surface-print"]').exists()).toBe(false)
    expect(
      mountReport({ ...REPORT, checked: false }).find('[data-test="review-surface-print"]').exists(),
    ).toBe(false)
    expect(
      mountReport({ ...REPORT, issues: [] }).find('[data-test="review-surface-print"]').exists(),
    ).toBe(false)
  })

  it('renders issues and the fingerprint', () => {
    const wrapper = mountReport(REPORT)

    expect(wrapper.text()).toContain('排版指纹体检')
    expect(wrapper.text()).toContain('检测到 Markdown 加粗')
    expect(wrapper.text()).toContain('检测到连续破折号')
    expect(wrapper.text()).toContain('0.42')
  })

  it('is read-only: no controls', () => {
    const wrapper = mountReport(REPORT)

    expect(wrapper.findAll('button').length).toBe(0)
    expect(wrapper.findAll('input').length).toBe(0)
    expect(wrapper.find('[role="note"]').exists()).toBe(true)
  })
})
