import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ReviewToolEvidence from '@/components/ReviewToolEvidence.vue'
import type { ToolEvidenceEntry } from '@/types'

const EVIDENCE: Record<string, ToolEvidenceEntry> = {
  'xhs.trending': {
    source: 'xhs.trending',
    status: 'ok',
    delivered_count: 5,
    total_exact_or_lower_bound: 10,
    is_complete: false,
    snapshot_ts_utc: '2026-12-22T00:00:00Z',
    reason: 'first page only',
  },
  'web.search': {
    source: 'web.search',
    status: 'ok',
    delivered_count: 3,
    total_exact_or_lower_bound: 3,
    is_complete: true,
    snapshot_ts_utc: '2026-12-22T00:00:00Z',
    reason: '',
  },
}

function mountEvidence(evidence?: Record<string, ToolEvidenceEntry>) {
  return mount(ReviewToolEvidence, { props: { evidence } })
}

describe('ReviewToolEvidence', () => {
  it('is hidden when absent or empty', () => {
    expect(mountEvidence(undefined).find('[data-test="review-tool-evidence"]').exists()).toBe(false)
    expect(mountEvidence({}).find('[data-test="review-tool-evidence"]').exists()).toBe(false)
  })

  it('renders delivery accounting per tool', () => {
    const wrapper = mountEvidence(EVIDENCE)

    expect(wrapper.text()).toContain('工具证据')
    expect(wrapper.text()).toContain('xhs.trending')
    expect(wrapper.text()).toContain('5/10')
    expect(wrapper.text()).toContain('不完整')
    expect(wrapper.text()).toContain('first page only')
    expect(wrapper.text()).toContain('web.search')
    expect(wrapper.text()).toContain('3/3')
    expect(wrapper.text()).toContain('完整')
  })

  it('is read-only: no controls', () => {
    const wrapper = mountEvidence(EVIDENCE)

    expect(wrapper.findAll('button').length).toBe(0)
    expect(wrapper.findAll('input').length).toBe(0)
    expect(wrapper.find('[role="note"]').exists()).toBe(true)
  })
})
