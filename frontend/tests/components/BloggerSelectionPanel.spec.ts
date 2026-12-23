import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import BloggerSelectionPanel from '@/components/dashboard/BloggerSelectionPanel.vue'

const store = vi.hoisted(() => ({
  bloggerCandidates: [] as Array<Record<string, unknown>>,
  activeThreadId: 't1',
  effectiveState: null as Record<string, unknown> | null,
  refreshStatus: vi.fn(),
  isRunning: false,
  startPolling: vi.fn(),
}))

vi.mock('@/stores', () => ({ useWorkflowStore: () => store }))
vi.mock('@/api/workflow', () => ({ selectBlogger: vi.fn() }))

function mountPanel() {
  return mount(BloggerSelectionPanel, {
    global: {
      stubs: {
        NeonButton: { template: '<button><slot /></button>' },
        AppIcon: { template: '<span />' },
      },
    },
  })
}

beforeEach(() => {
  store.bloggerCandidates = []
  store.effectiveState = null
})

describe('BloggerSelectionPanel calibration', () => {
  it('shows the real-audience baseline and candidate tags', () => {
    store.bloggerCandidates = [
      {
        user_id: 'u1',
        nickname: '候选一',
        synthetic: true,
        calibration: 'mock_calibrated',
      },
      {
        user_id: 'u2',
        nickname: '候选二',
        synthetic: true,
        calibration: 'mock_uncalibrated',
      },
    ]
    store.effectiveState = {
      blogger_calibration: {
        checked: true,
        calibrated: true,
        sample_count: 20,
        engagement_rate_p25: 0.02,
        engagement_rate_p50: 0.05,
        engagement_rate_p75: 0.1,
      },
    }
    const wrapper = mountPanel()

    expect(wrapper.find('[data-test="blogger-calibration"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('真实受众校准')
    expect(wrapper.text()).toContain('真实笔记 20 篇')
    expect(wrapper.text()).toContain('P25 2.0%')
    expect(wrapper.text()).toContain('P50 5.0%')
    expect(wrapper.text()).toContain('P75 10.0%')
    expect(wrapper.text()).toContain('合成候选')
    expect(wrapper.text()).toContain('已校准')
    expect(wrapper.text()).toContain('未校准')
  })

  it('explains insufficient history instead of showing a baseline', () => {
    store.effectiveState = {
      blogger_calibration: { checked: true, calibrated: false, sample_count: 3 },
    }
    const wrapper = mountPanel()

    expect(wrapper.text()).toContain('不足 14 篇')
    expect(wrapper.text()).toContain('3 篇')
    expect(wrapper.text()).not.toContain('P25')
  })

  it('shows nothing when the switch is off', () => {
    store.bloggerCandidates = [{ user_id: 'u1', nickname: '候选一' }]
    store.effectiveState = {}
    const wrapper = mountPanel()

    expect(wrapper.find('[data-test="blogger-calibration"]').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('合成候选')
  })
})
