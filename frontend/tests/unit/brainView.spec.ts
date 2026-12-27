import { describe, expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { createPinia, setActivePinia } from 'pinia'
import zhCN from '@/locales/zh-CN.json'
import en from '@/locales/en.json'
import BrainView from '@/views/BrainView.vue'
import * as creatorApi from '@/api/creatorAgent'
import { useAccountsStore } from '@/stores/accounts'

vi.mock('@/api/creatorAgent', async () => {
  const actual = await vi.importActual<typeof import('@/api/creatorAgent')>('@/api/creatorAgent')
  return {
    ...actual,
    getCreatorModel: vi.fn(),
    saveCreatorModel: vi.fn(),
    listModelRevisions: vi.fn(),
    listLearningSignals: vi.fn(),
    reviewLearningSignal: vi.fn(),
    listEvidence: vi.fn(),
    listEvidenceProposals: vi.fn(),
  }
})

const i18n = createI18n({
  legacy: false,
  locale: 'zh-CN',
  messages: { 'zh-CN': zhCN, en },
})

const sampleModel: creatorApi.CreatorModel = {
  account_id: 'acc-1',
  creator_id: 'cr-1',
  revision: 2,
  identity_summary: 'AI Product Builder',
  domains: ['AI', 'Growth'],
  evidence: [
    {
      evidence_id: 'ev-1',
      source_kind: 'creator_model',
      source_ref: 'brain://init',
      claim: 'Long-term thinking beats virality',
      observed_at: '2026-12-01T00:00:00Z',
      confidence: 0.9,
    },
  ],
  preferences: [],
  knowledge: [],
  policies: [],
  created_at: '2026-12-01T00:00:00Z',
  updated_at: '2026-12-02T00:00:00Z',
}

describe('BrainView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    const accountsStore = useAccountsStore()
    accountsStore.accounts = [
      { id: 'acc-1', name: 'Main Account', is_active: true, created_at: '', chrome_profile_path: '', cdp_port: 0, niche: 'AI', niche_source: 'manual', owner_user_id: 'u1' },
    ]
    accountsStore.activeAccount = accountsStore.accounts[0]

    vi.mocked(creatorApi.getCreatorModel).mockResolvedValue(sampleModel)
    vi.mocked(creatorApi.listModelRevisions).mockResolvedValue({
      items: [{ account_id: 'acc-1', revision: 2, recorded_at: '2026-12-02T00:00:00Z', source: 'manual_update', source_signal_id: null, model: sampleModel }],
      total: 1,
      limit: 50,
      next_cursor: null,
    })
    vi.mocked(creatorApi.listLearningSignals).mockResolvedValue([
      {
        signal_id: 'sig-1',
        account_id: 'acc-1',
        audience_id: 'aud-1',
        decision_id: 'dec-1',
        feedback_id: 'fb-1',
        outcome: 'preferred',
        summary: 'Readers prefer concrete checklists',
        correction: '',
        status: 'pending_review',
        review_note: '',
        reviewed_at: null,
        resulting_revision: null,
        created_at: '2026-12-03T00:00:00Z',
        updated_at: '2026-12-03T00:00:00Z',
      },
    ])
    vi.mocked(creatorApi.listEvidence).mockResolvedValue([])
    vi.mocked(creatorApi.listEvidenceProposals).mockResolvedValue({
      items: [],
      total: 0,
      limit: 50,
      truncated: false,
    })
  })

  it('loads PersonalModel and allows switching to learning signals tab', async () => {
    const wrapper = mount(BrainView, {
      global: { plugins: [i18n] },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('v2')
    expect(wrapper.text()).toContain('Long-term thinking beats virality')

    const signalTab = wrapper.findAll('[role="tab"]').find(btn => btn.text().includes('学习信号'))
    expect(signalTab).toBeTruthy()
    await signalTab!.trigger('click')
    expect(wrapper.text()).toContain('Readers prefer concrete checklists')
  })

  it('saves a new revision with optimistic expected_revision', async () => {
    vi.mocked(creatorApi.saveCreatorModel).mockResolvedValue({ ...sampleModel, revision: 3 })
    const wrapper = mount(BrainView, {
      global: { plugins: [i18n] },
    })
    await flushPromises()

    const saveBtn = wrapper.findAll('button').find(btn => btn.text().includes('保存为 v3'))
    expect(saveBtn).toBeTruthy()
    await saveBtn!.trigger('click')
    await flushPromises()

    expect(creatorApi.saveCreatorModel).toHaveBeenCalledWith(
      'acc-1',
      expect.objectContaining({ identity_summary: 'AI Product Builder' }),
      2,
    )
  })
})
