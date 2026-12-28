import { describe, expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { createPinia, setActivePinia } from 'pinia'
import MultiChannelStudioPanel from '@/components/MultiChannelStudioPanel.vue'
import en from '@/locales/en.json'
import zhCN from '@/locales/zh-CN.json'

const mocks = vi.hoisted(() => ({
  listCanonicalAssets: vi.fn(),
  listAssetRuns: vi.fn(),
  createCanonicalAsset: vi.fn(),
  adaptCanonicalAsset: vi.fn(),
  approveDistributionRun: vi.fn(),
  publishDistributionRun: vi.fn(),
  reconcileDistributionRun: vi.fn(),
  scheduleDistributionRun: vi.fn(),
}))

vi.mock('@/api/channels', () => mocks)

function makeI18n(locale: 'en' | 'zh-CN' = 'en') {
  return createI18n({
    legacy: false,
    locale,
    messages: { en, 'zh-CN': zhCN },
  })
}

describe('MultiChannelStudioPanel', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    mocks.listCanonicalAssets.mockResolvedValue([
      {
        asset_id: 'asset_1',
        person_id: 'person_1',
        owner_user_id: 'u1',
        account_id: 'acc_1',
        thesis: 'Canonical local-first growth thesis',
        audience_intent: 'Indie founders',
        structured_body: { title: 'Canonical', summary: 'Summary', key_points: ['Point A'], tags: ['growth'] },
        evidence_ids: [],
        source_capture_id: '',
        created_at: '2026-12-27T00:00:00Z',
        updated_at: '2026-12-27T00:00:00Z',
      },
    ])
    mocks.listAssetRuns.mockResolvedValue([
      {
        run_id: 'run_1',
        asset_id: 'asset_1',
        channel_id: 'ch_site',
        platform: 'own_site',
        person_id: 'person_1',
        owner_user_id: 'u1',
        status: 'draft',
        latency_ms: 12,
        draft: {
          title: 'Own Site Essay',
          body: '---\ntitle: Own Site Essay\n---\nBody text',
          format_kind: 'markdown_essay',
        },
        compliance: {
          allowed: true,
          rules_checked: ['frontmatter_ok'],
          violations: [],
        },
      },
    ])
    mocks.createCanonicalAsset.mockResolvedValue({
      asset_id: 'asset_2',
      thesis: 'New idea',
    })
    mocks.adaptCanonicalAsset.mockResolvedValue([])
    mocks.approveDistributionRun.mockResolvedValue({ run_id: 'run_1', status: 'approved' })
    mocks.publishDistributionRun.mockResolvedValue({ run_id: 'run_1', status: 'published' })
    mocks.reconcileDistributionRun.mockResolvedValue({ run_id: 'run_1', status: 'published' })
    mocks.scheduleDistributionRun.mockResolvedValue({ job_id: 'job_1', status: 'queued' })
  })

  it('loads canonical assets and runs, supports parallel fan-out and human approval', async () => {
    const wrapper = mount(MultiChannelStudioPanel, {
      props: { accountId: 'acc_1' },
      global: {
        plugins: [makeI18n('en')],
        stubs: { AppIcon: true },
      },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('Canonical local-first growth thesis')
    expect(wrapper.text()).toContain('Own Site Essay')
    expect(wrapper.text()).toContain('Own site')
    expect(wrapper.text()).toContain('markdown_essay')

    const adaptBtn = wrapper.findAll('button').find(b => b.text().includes(en.studio.adaptAllBtn))
    expect(adaptBtn).toBeTruthy()
    await adaptBtn!.trigger('click')
    await flushPromises()
    expect(mocks.adaptCanonicalAsset).toHaveBeenCalledWith('asset_1', {})

    const approveBtn = wrapper.findAll('button').find(b => b.text().includes(en.studio.approveBtn))
    expect(approveBtn).toBeTruthy()
    await approveBtn!.trigger('click')
    await flushPromises()
    expect(mocks.approveDistributionRun).toHaveBeenCalledWith('run_1', true)
  })

  it('renders localized labels and native format kinds for X and Hongguo Short Drama', async () => {
    mocks.listAssetRuns.mockResolvedValueOnce([
      {
        run_id: 'run_x',
        asset_id: 'asset_1',
        channel_id: 'ch_x',
        platform: 'x',
        person_id: 'person_1',
        owner_user_id: 'u1',
        status: 'draft',
        latency_ms: 8,
        draft: {
          title: 'X thread',
          body: '1/ thread',
          format_kind: 'x_thread',
        },
        compliance: { allowed: true, rules_checked: ['x_weighted_280_limit'], blocking_reasons: [], warnings: [] },
      },
      {
        run_id: 'run_hg',
        asset_id: 'asset_1',
        channel_id: 'ch_hg',
        platform: 'hongguo',
        person_id: 'person_1',
        owner_user_id: 'u1',
        status: 'draft',
        latency_ms: 14,
        draft: {
          title: '红果短剧',
          body: '## 分集大纲',
          format_kind: 'hongguo_short_drama_bundle',
        },
        compliance: { allowed: true, rules_checked: ['hongguo_vertical_9_16'], blocking_reasons: [], warnings: [] },
      },
    ])
    const wrapper = mount(MultiChannelStudioPanel, {
      props: { accountId: 'acc_1' },
      global: {
        plugins: [makeI18n('en')],
        stubs: { AppIcon: true },
      },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('X (Twitter)')
    expect(wrapper.text()).toContain('Hongguo Short Drama')
    expect(wrapper.text()).toContain('x_thread')
    expect(wrapper.text()).toContain('hongguo_short_drama_bundle')
    expect(wrapper.find('.platform-mark[data-platform="x"]').exists()).toBe(true)
    expect(wrapper.find('.platform-mark[data-platform="hongguo"]').exists()).toBe(true)
  })
})
