import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ReviewGapHints from '@/components/ReviewGapHints.vue'
import type { GapHints } from '@/types'

const HINTS: GapHints = {
  checked: true,
  gaps: [
    { span: '轻量', reason: 'missing_required_topic', severity: 'high' },
    { span: '500 元', reason: 'unsupported_metric', severity: 'medium' },
  ],
  highlights: [],
  required_topics: ['轻量'],
  supported_metrics: [],
}

function mountHints(hints?: GapHints) {
  return mount(ReviewGapHints, {
    props: { hints },
    global: {
      stubs: {
        AppIcon: { template: '<span />' },
      },
    },
  })
}

describe('ReviewGapHints', () => {
  it('is hidden when hints are absent or the switch was off', () => {
    expect(mountHints(undefined).find('[data-test="review-gap-hints"]').exists()).toBe(false)
    expect(
      mountHints({ ...HINTS, checked: false }).find('[data-test="review-gap-hints"]').exists(),
    ).toBe(false)
    expect(
      mountHints({ ...HINTS, gaps: [] }).find('[data-test="review-gap-hints"]').exists(),
    ).toBe(false)
  })

  it('renders each gap with a text severity and reason', () => {
    const wrapper = mountHints(HINTS)

    expect(wrapper.text()).toContain('知识缺口提示')
    expect(wrapper.text()).toContain('轻量')
    expect(wrapper.text()).toContain('缺少 brief 必填关键词')
    expect(wrapper.text()).toContain('高')
    expect(wrapper.text()).toContain('500 元')
    expect(wrapper.text()).toContain('数字缺少来源支撑')
    expect(wrapper.text()).toContain('中')
  })

  it('renders source cards and only links safe URLs', () => {
    const wrapper = mountHints({
      ...HINTS,
      highlights: [
        {
          gap: HINTS.gaps[0],
          cards: [
            {
              card_id: 'c1',
              title: '装备清单来源',
              snippet: '来自实测记录',
              source_url: 'https://example.com/a',
            },
            {
              card_id: 'c2',
              title: '无链接来源',
              snippet: '',
              source_url: 'javascript:alert(1)',
            },
          ],
        },
      ],
    })

    expect(wrapper.text()).toContain('参考来源')
    expect(wrapper.text()).toContain('装备清单来源')
    expect(wrapper.text()).toContain('来自实测记录')
    const links = wrapper.findAll('a')
    expect(links).toHaveLength(1)
    expect(links[0].attributes('href')).toBe('https://example.com/a')
    expect(links[0].attributes('rel')).toBe('noopener noreferrer')
    expect(wrapper.text()).toContain('无链接来源')
  })

  it('is read-only: no controls', () => {
    const wrapper = mountHints(HINTS)

    expect(wrapper.findAll('button').length).toBe(0)
    expect(wrapper.findAll('input').length).toBe(0)
    expect(wrapper.find('[role="note"]').exists()).toBe(true)
  })
})
