import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import SafetyGatesPanel from '@/components/settings/SafetyGatesPanel.vue'
import { getSafetyGates, type SafetyGatesResponse } from '@/api/system'

vi.mock('@/api/system', () => ({
  getSafetyGates: vi.fn(),
}))

const mockedGetSafetyGates = vi.mocked(getSafetyGates)

const SNAPSHOT: SafetyGatesResponse = {
  gates: [
    {
      key: 'jev_gate',
      env: 'XHS_JEV_GATE',
      category: 'publish',
      description: 'JevAct 发布决策门',
      enabled: true,
    },
    {
      key: 'claim_audit',
      env: 'XHS_CLAIM_AUDIT',
      category: 'publish',
      description: '共识声明挑战',
      enabled: false,
    },
    {
      key: 'reply_guard',
      env: 'XHS_REPLY_GUARD',
      category: 'dm',
      description: '私信回复护栏',
      enabled: true,
    },
  ],
  total: 3,
  enabled: 2,
  recent_refusals: {
    window_hours: 24,
    total: 3,
    counts: { jev_gate_blocked: 2, matrix_collision: 1 },
  },
  generated_at: '2026-11-30T12:46:33+00:00',
}

function mountPanel() {
  return mount(SafetyGatesPanel, {
    global: {
      stubs: {
        AppIcon: { template: '<span />' },
      },
    },
  })
}

describe('SafetyGatesPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockedGetSafetyGates.mockResolvedValue(SNAPSHOT)
  })

  it('shows enabled count, grouped gates and their state', async () => {
    const wrapper = mountPanel()
    await flushPromises()

    expect(mockedGetSafetyGates).toHaveBeenCalled()
    expect(wrapper.text()).toContain('已开启 2 / 3')
    expect(wrapper.text()).toContain('JevAct 决策门')
    expect(wrapper.text()).toContain('XHS_CLAIM_AUDIT')
    expect(wrapper.text()).toContain('已关闭')

    const jev = wrapper.find('[data-gate="jev_gate"]')
    expect(jev.attributes('data-enabled')).toBe('true')
    const claim = wrapper.find('[data-gate="claim_audit"]')
    expect(claim.attributes('data-enabled')).toBe('false')
  })

  it('is read-only: no toggles or form controls when loaded', async () => {
    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.findAll('button').length).toBe(0)
    expect(wrapper.findAll('input').length).toBe(0)
    expect(wrapper.findAll('select').length).toBe(0)
    expect(wrapper.text()).toContain('只读')
  })

  it('summarises recent publish refusals by reason', async () => {
    const wrapper = mountPanel()
    await flushPromises()

    const refusals = wrapper.find('[data-test="safety-gates-refusals"]')
    expect(refusals.text()).toContain('最近 24h 发布阻断')
    expect(refusals.text()).toContain('JevAct 拒绝')
    expect(refusals.text()).toContain('矩阵撞题')
    expect(refusals.text()).toContain('2')
    expect(refusals.text()).toContain('1')
  })

  it('shows an empty-window message when nothing was refused', async () => {
    mockedGetSafetyGates.mockResolvedValueOnce({
      ...SNAPSHOT,
      recent_refusals: { window_hours: 24, total: 0, counts: {} },
    })

    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.text()).toContain('窗口内没有发布阻断记录')
  })

  it('offers a retry after a failed load', async () => {
    mockedGetSafetyGates.mockRejectedValueOnce(new Error('down'))

    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.text()).toContain('无法加载安全门禁状态。')
    const retry = wrapper.find('button')
    expect(retry.exists()).toBe(true)

    await retry.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('已开启 2 / 3')
    expect(wrapper.find('[data-test="safety-gates-summary"]').exists()).toBe(true)
  })

  it('translates canonical publish-gate refusal reasons instead of leaking raw keys', async () => {
    mockedGetSafetyGates.mockResolvedValueOnce({
      ...SNAPSHOT,
      recent_refusals: {
        window_hours: 24,
        total: 4,
        counts: {
          human_refusal: 1,
          interlock_incomplete: 1,
          completion_incomplete: 1,
          claim_challenge_unresolved: 1,
        },
      },
    })

    const wrapper = mountPanel()
    await flushPromises()
    const refusals = wrapper.find('[data-test="safety-gates-refusals"]').text()

    expect(refusals).not.toContain('human_refusal')
    expect(refusals).not.toContain('interlock_incomplete')
    expect(refusals).not.toContain('completion_incomplete')
    expect(refusals).not.toContain('claim_challenge_unresolved')
    expect(refusals).toMatch(/人工拒绝|Declined by human/i)
    expect(refusals).toMatch(/联锁未满足|interlock incomplete/i)
    expect(refusals).toMatch(/交付物不完整|Incomplete deliverables/i)
    expect(refusals).toMatch(/未证实的价格|Unsupported price/i)
  })
})
