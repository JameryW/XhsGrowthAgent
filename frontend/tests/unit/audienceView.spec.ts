import { describe, expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { createPinia, setActivePinia } from 'pinia'
import AudienceView from '@/views/AudienceView.vue'
import { useAccountsStore } from '@/stores/accounts'
import en from '@/locales/en.json'
import zhCN from '@/locales/zh-CN.json'

const mcpMocks = vi.hoisted(() => ({
  askDigitalTwin: vi.fn(),
}))

const caMocks = vi.hoisted(() => ({
  listDecisionDataset: vi.fn(),
  listActions: vi.fn(),
  getRelationship: vi.fn(),
  exportAudienceMember: vi.fn(),
  deleteAudienceMember: vi.fn(),
  resolveAction: vi.fn(),
  executeAction: vi.fn(),
}))

vi.mock('@/api/mcp', () => mcpMocks)
vi.mock('@/api/creatorAgent', () => caMocks)

function makeI18n() {
  return createI18n({
    legacy: false,
    locale: 'en',
    messages: { en, 'zh-CN': zhCN },
  })
}

describe('AudienceView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    const accountsStore = useAccountsStore()
    accountsStore.accounts = [
      { id: 'acc_1', name: 'Main Account', niche: 'tech' } as any,
    ]
    accountsStore.activeAccountId = 'acc_1'
    caMocks.listDecisionDataset.mockResolvedValue({ items: [], total: 0, limit: 10, next_cursor: null })
    caMocks.listActions.mockResolvedValue([])
  })

  it('renders grounded Digital Twin citations and honest insufficient-evidence state', async () => {
    mcpMocks.askDigitalTwin.mockResolvedValueOnce({
      account_id: 'acc_1',
      model_revision: 3,
      status: 'grounded',
      answer: 'Prefer calm, evidence-backed writing.',
      citations: [
        {
          evidence_id: 'ev_tone',
          source_kind: 'creator_statement',
          source_ref: 'note://tone',
          claim: 'Calm tone outperforms clickbait.',
          source_section: 'preference',
        },
      ],
      applied_boundaries: ['No fabricated metrics'],
      relationship_summary: null,
      proposed_action: null,
      answered_at: '2026-12-27T00:00:00Z',
    })

    const wrapper = mount(AudienceView, {
      global: {
        plugins: [makeI18n()],
        stubs: { AppIcon: true, PageHeader: true },
      },
    })
    await flushPromises()

    await wrapper.find('textarea').setValue('What is my brand tone?')
    const askBtn = wrapper.findAll('button').find(b => b.text().includes(en.audience.askBtn))
    expect(askBtn).toBeTruthy()
    await askBtn!.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain(en.audience.statusGrounded)
    expect(wrapper.text()).toContain('ev_tone')
    expect(wrapper.text()).toContain('Calm tone outperforms clickbait.')

    mcpMocks.askDigitalTwin.mockResolvedValueOnce({
      account_id: 'acc_1',
      model_revision: 3,
      status: 'insufficient_evidence',
      answer: 'Insufficient verified evidence.',
      citations: [],
      applied_boundaries: [],
      relationship_summary: null,
      proposed_action: null,
      answered_at: '2026-12-27T00:00:01Z',
    })

    await wrapper.find('textarea').setValue('Unrelated question')
    await askBtn!.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain(en.audience.statusInsufficient)
  })
})
