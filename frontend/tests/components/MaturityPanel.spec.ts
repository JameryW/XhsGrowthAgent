import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import MaturityPanel from '@/components/settings/MaturityPanel.vue'
import { getMaturity, type MaturityReport } from '@/api/system'

vi.mock('@/api/system', () => ({
  getMaturity: vi.fn(),
}))

const mockedGetMaturity = vi.mocked(getMaturity)

const REPORT: MaturityReport = {
  landed: [
    { layer: 'layer1', scheme: '#41', module: 'backend.services.state_compaction' },
    { layer: 'layer5', scheme: '#55', module: 'backend.services.jev_gate' },
  ],
  landed_count: 2,
  planned_count: 5,
  scheme_gaps: ['layer1:#19', 'layer2:#10', 'layer3:#46'],
  scorecard: {
    layers: [
      { layer: 'layer1', landed: ['#41'], total: 2, ratio: 0.5, gates: [] },
      { layer: 'layer5', landed: ['#55'], total: 3, ratio: 0.3333, gates: [] },
    ],
    overall_ratio: 0.4,
    gaps: ['layer1:#19', 'layer1:metric:db_size_reduction'],
    gates_passed: false,
    next_actions: [],
  },
  gates_measured: false,
  note: '只统计已有生产接缝的 scheme；运行期质量指标尚未接入。',
  missing_modules: [],
  generated_at: '2026-12-10T13:21:46+00:00',
}

function mountPanel() {
  return mount(MaturityPanel, {
    global: {
      stubs: {
        AppIcon: { template: '<span />' },
      },
    },
  })
}

describe('MaturityPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockedGetMaturity.mockResolvedValue(REPORT)
  })

  it('shows landed/planned summary and overall ratio', async () => {
    const wrapper = mountPanel()
    await flushPromises()

    expect(mockedGetMaturity).toHaveBeenCalled()
    expect(wrapper.text()).toContain('已接线 2 / 计划 5')
    expect(wrapper.text()).toContain('整体 40%')
  })

  it('renders layer ratios and wired schemes', async () => {
    const wrapper = mountPanel()
    await flushPromises()

    const layer1 = wrapper.find('[data-layer="layer1"]')
    expect(layer1.exists()).toBe(true)
    expect(layer1.text()).toContain('1 / 2')
    expect(wrapper.find('[data-scheme="#55"]').text()).toContain('backend.services.jev_gate')
  })

  it('marks gates as unmeasured and lists scheme gaps', async () => {
    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.find('[data-test="maturity-gates-note"]').text()).toContain('未测量')
    const gaps = wrapper.find('[data-test="maturity-gaps"]')
    expect(gaps.text()).toContain('layer1:#19')
    expect(gaps.text()).toContain('layer2:#10')
  })

  it('is read-only: no toggles when loaded', async () => {
    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.findAll('button').length).toBe(0)
    expect(wrapper.findAll('input').length).toBe(0)
    expect(wrapper.text()).toContain('只读')
  })

  it('offers a retry after a failed load', async () => {
    mockedGetMaturity.mockRejectedValueOnce(new Error('down'))

    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.text()).toContain('无法加载台账成熟度。')
    const retry = wrapper.find('button')
    await retry.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('已接线 2 / 计划 5')
  })
})
