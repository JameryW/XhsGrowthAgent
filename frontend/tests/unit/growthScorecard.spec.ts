import { describe, expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { createPinia, setActivePinia } from 'pinia'
import GrowthScorecardPanel from '@/components/GrowthScorecardPanel.vue'
import en from '@/locales/en.json'
import zhCN from '@/locales/zh-CN.json'

const mocks = vi.hoisted(() => ({
  getGrowthScorecard: vi.fn(),
  createScorecardSnapshot: vi.fn(),
  listPeriodicReviews: vi.fn(),
  generatePeriodicReview: vi.fn(),
  getPersonalGrowthEvalGate: vi.fn(),
  getAdaptiveHarnessGate: vi.fn(),
}))

vi.mock('@/api/growth', () => mocks)

function makeI18n() {
  return createI18n({
    legacy: false,
    locale: 'en',
    messages: { en, 'zh-CN': zhCN },
  })
}

describe('GrowthScorecardPanel', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    mocks.getGrowthScorecard.mockResolvedValue({
      person_id: 'p1',
      period_days: 7,
      generated_at: '2026-12-27T00:00:00Z',
      composite_score: null,
      observed_dimensions: 0,
      has_any_data: false,
      dimensions: {
        cognitive_compounding: {
          key: 'cognitive_compounding',
          weight: 0.3,
          value: null,
          has_data: false,
          sample_count: 0,
          metrics: {},
          empty_reason: 'no_captures_or_model_evidence',
        },
        cross_channel_reach: {
          key: 'cross_channel_reach',
          weight: 0.25,
          value: null,
          has_data: false,
          sample_count: 0,
          metrics: {},
          empty_reason: 'no_canonical_assets_or_distributions',
        },
        relationship_trust: {
          key: 'relationship_trust',
          weight: 0.25,
          value: null,
          has_data: false,
          sample_count: 0,
          metrics: {},
          empty_reason: 'no_audience_decisions_or_feedback',
        },
        personal_leverage_roi: {
          key: 'personal_leverage_roi',
          weight: 0.2,
          value: null,
          has_data: false,
          sample_count: 0,
          metrics: {},
          empty_reason: 'no_completed_runs_or_spend',
        },
      },
    })
    mocks.listPeriodicReviews.mockResolvedValue([])
    mocks.getPersonalGrowthEvalGate.mockResolvedValue({
      version: 1,
      all_passed: true,
      adaptive_harness_eligible: true,
      gates: {
        voice_fidelity: { score: 1, threshold: 0.85, passed: true, checks_passed: 5, checks_total: 5 },
      },
    })
    mocks.generatePeriodicReview.mockResolvedValue({
      review_id: 'rev_1',
      snapshot_id: 'snap_1',
      person_id: 'p1',
      owner_user_id: 'u1',
      period_days: 7,
      created_at: '2026-12-27T00:00:00Z',
      scorecard: {},
      next_cycle_topics: ['Topic Alpha'],
      model_suggestions: [],
      markdown_brief: '# Growth Review (7d)',
    })
    mocks.getAdaptiveHarnessGate.mockResolvedValue({
      version: 1,
      status: 'awaiting_opt_in',
      allowed: false,
      eligible: true,
      opted_in: false,
      reason: 'offline gates passed; set XHS_ADAPTIVE_HARNESS=1',
      gates_passed: {
        voice_fidelity: true,
        grounding_rate: true,
        native_fit: true,
        compliance_zero_leak: true,
      },
      failed_gates: [],
      default_policy_unchanged: true,
      env_flag: 'XHS_ADAPTIVE_HARNESS',
    })
  })

  it('shows honest empty states, eval gate pass chip, and generates periodic review', async () => {
    const wrapper = mount(GrowthScorecardPanel, {
      global: {
        plugins: [makeI18n()],
        stubs: { AppIcon: true },
      },
    })
    await flushPromises()

    expect(wrapper.text()).toContain(en.growth.noDataYet)
    expect(wrapper.text()).toContain('no_captures_or_model_evidence')
    expect(wrapper.text()).toContain(en.growth.harnessEligible)
    expect(wrapper.text()).toContain(en.growth.adaptiveStatus.awaiting_opt_in)

    const genBtn = wrapper.findAll('button').find(b => b.text().includes(en.growth.generateReviewBtn))
    expect(genBtn).toBeTruthy()
    await genBtn!.trigger('click')
    await flushPromises()

    expect(mocks.generatePeriodicReview).toHaveBeenCalledWith(7)
    expect(wrapper.text()).toContain('# Growth Review (7d)')
    expect(wrapper.text()).toContain('Topic Alpha')
  })

  it('shows synced channel metric chip when metrics_with_data is positive', async () => {
    mocks.getGrowthScorecard.mockResolvedValueOnce({
      person_id: 'p1',
      period_days: 7,
      generated_at: '2026-12-28T00:00:00Z',
      composite_score: 66.67,
      observed_dimensions: 1,
      has_any_data: true,
      dimensions: {
        cross_channel_reach: {
          key: 'cross_channel_reach',
          weight: 0.25,
          value: 66.67,
          has_data: true,
          sample_count: 2,
          metrics: {
            metrics_with_data: 1,
            synced_impressions: 200,
            synced_engagements: 20,
          },
          empty_reason: null,
        },
      },
    })
    const wrapper = mount(GrowthScorecardPanel, {
      global: {
        plugins: [makeI18n()],
        stubs: { AppIcon: true },
      },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('200 synced views · 20 engagements')
    expect(wrapper.text()).toContain('66.7')
  })
})
