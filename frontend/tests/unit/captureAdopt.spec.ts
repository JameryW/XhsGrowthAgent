import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { createPinia, setActivePinia } from 'pinia'
import CaptureInboxPanel from '@/components/CaptureInboxPanel.vue'
import en from '@/locales/en.json'
import zhCN from '@/locales/zh-CN.json'

const mocks = vi.hoisted(() => ({
  createCanonicalAssetFromCapture: vi.fn(),
  createCapture: vi.fn(),
  deleteCapture: vi.fn(),
  distillCapture: vi.fn(),
  listCaptures: vi.fn(),
}))

vi.mock('@/api/captures', () => mocks)

function makeI18n() {
  return createI18n({
    legacy: false,
    locale: 'en',
    messages: { en, 'zh-CN': zhCN },
  })
}

describe('CaptureInboxPanel proposal adoption', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    mocks.listCaptures.mockResolvedValue([
      {
        capture_id: 'cap_1',
        person_id: 'p1',
        owner_user_id: 'u1',
        account_id: 'acc-1',
        source_kind: 'reflection',
        title: 'Compounding note',
        content: 'Long-term compounding beats virality.',
        source_ref: '',
        tags: [],
        privacy_level: 'private',
        trust_class: 'creator_statement',
        verified: false,
        source_version: 'sha256:abc',
        ttl_seconds: null,
        status: 'distilled',
        distilled_card: {
          thesis: 'Long-term compounding beats virality.',
          key_points: [],
          counter_examples: [],
          reusable_frames: [],
          suggested_tags: [],
          distilled_at: '2026-12-28T00:00:00Z',
          provenance: {},
        },
        created_at: '2026-12-28T00:00:00Z',
        updated_at: '2026-12-28T00:00:00Z',
      },
    ])
    mocks.createCanonicalAssetFromCapture.mockResolvedValue({ asset_id: 'asset_from_cap' })
  })

  it('emits adopt-proposal with the capture id for a distilled capture', async () => {
    const wrapper = mount(CaptureInboxPanel, {
      props: { accountId: 'acc-1' },
      global: {
        plugins: [makeI18n()],
        stubs: { AppIcon: true },
      },
    })
    await flushPromises()

    const adoptBtn = wrapper
      .findAll('button')
      .find(btn => btn.text().includes(en.capture.adoptBtn))
    expect(adoptBtn).toBeTruthy()
    await adoptBtn!.trigger('click')
    expect(wrapper.emitted('adopt-proposal')).toEqual([['cap_1']])
    expect(wrapper.emitted('copy-proposal')).toBeUndefined()
  })

  it('disables adoption while the same capture is being adopted', async () => {
    const wrapper = mount(CaptureInboxPanel, {
      props: { accountId: 'acc-1', adoptingId: 'cap_1' },
      global: {
        plugins: [makeI18n()],
        stubs: { AppIcon: true },
      },
    })
    await flushPromises()

    const adoptBtn = wrapper
      .findAll('button')
      .find(btn => btn.text().includes(en.capture.adoptingBtn))
    expect(adoptBtn).toBeTruthy()
    expect(adoptBtn!.attributes('disabled')).toBeDefined()
  })

  it('creates a CanonicalAsset from a distilled capture and emits its id', async () => {
    const wrapper = mount(CaptureInboxPanel, {
      props: { accountId: 'acc-1' },
      global: {
        plugins: [makeI18n()],
        stubs: { AppIcon: true },
      },
    })
    await flushPromises()

    const createBtn = wrapper
      .findAll('button')
      .find(btn => btn.text().includes(en.capture.createAssetBtn))
    expect(createBtn).toBeTruthy()
    await createBtn!.trigger('click')
    await flushPromises()

    expect(mocks.createCanonicalAssetFromCapture).toHaveBeenCalledWith('cap_1')
    expect(wrapper.emitted('asset-created')).toEqual([['asset_from_cap']])
  })
})
