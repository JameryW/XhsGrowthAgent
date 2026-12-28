import { describe, expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { createPinia, setActivePinia } from 'pinia'
import ChannelsGovernancePanel from '@/components/settings/ChannelsGovernancePanel.vue'
import en from '@/locales/en.json'
import zhCN from '@/locales/zh-CN.json'

const mocks = vi.hoisted(() => ({
  getPersonalIdentity: vi.fn(),
  updatePersonalIdentity: vi.fn(),
  bindChannel: vi.fn(),
  unbindChannel: vi.fn(),
  importKnowledgeFromChannel: vi.fn(),
  listChannelMetricSnapshots: vi.fn(),
  syncChannelMetrics: vi.fn(),
  listScheduledJobs: vi.fn(),
  getQuotas: vi.fn(),
  updateQuotas: vi.fn(),
  triggerSchedulerTick: vi.fn(),
  cancelScheduledJob: vi.fn(),
}))

vi.mock('@/api/creatorAgent', () => ({
  getPersonalIdentity: mocks.getPersonalIdentity,
  updatePersonalIdentity: mocks.updatePersonalIdentity,
  bindChannel: mocks.bindChannel,
  unbindChannel: mocks.unbindChannel,
}))
vi.mock('@/api/channels', () => ({
  importKnowledgeFromChannel: mocks.importKnowledgeFromChannel,
  listChannelMetricSnapshots: mocks.listChannelMetricSnapshots,
  syncChannelMetrics: mocks.syncChannelMetrics,
}))
vi.mock('@/api/scheduler', () => ({
  listScheduledJobs: mocks.listScheduledJobs,
  getQuotas: mocks.getQuotas,
  updateQuotas: mocks.updateQuotas,
  triggerSchedulerTick: mocks.triggerSchedulerTick,
  cancelScheduledJob: mocks.cancelScheduledJob,
}))

function makeI18n() {
  return createI18n({
    legacy: false,
    locale: 'zh-CN',
    messages: { en, 'zh-CN': zhCN },
  })
}

describe('ChannelsGovernancePanel multi-channel binding', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    mocks.getPersonalIdentity.mockResolvedValue({
      identity: { person_id: 'p1', display_name: 'Alice', bio: '' },
      channels: [
        { channel_id: 'ch_x', platform: 'x', display_name: 'Alice on X', account_ref: '@alice' },
        { channel_id: 'ch_hg', platform: 'hongguo', display_name: '红果工作室', account_ref: 'hg-1' },
      ],
    })
    mocks.listScheduledJobs.mockResolvedValue([])
    mocks.getQuotas.mockResolvedValue({ policy: null, usage: null })
    mocks.listChannelMetricSnapshots.mockResolvedValue([])
    mocks.bindChannel.mockResolvedValue({ channel_id: 'ch_new' })
  })

  it('lists only the eight mainstream platforms with localized labels and X/Red Fruit hints', async () => {
    const wrapper = mount(ChannelsGovernancePanel, {
      global: { plugins: [makeI18n()], stubs: { AppIcon: true } },
    })
    await flushPromises()

    const options = wrapper.findAll('option')
    expect(options).toHaveLength(8)
    expect(options.map(option => option.text())).toContain('小红书')
    expect(options.map(option => option.text())).toContain('X（Twitter）')
    expect(options.map(option => option.text())).toContain('红果短剧')
    expect(options.map(option => option.text())).toContain('抖音')
    expect(options.map(option => option.text())).toContain('哔哩哔哩')
    expect(options.map(option => option.text())).toContain('知乎')
    expect(options.map(option => option.text())).toContain('微博')
    expect(options.map(option => option.text())).toContain('微信公众号')
    for (const removed of ['即刻', 'Notion', 'GitHub', '播客']) {
      expect(options.map(option => option.text())).not.toContain(removed)
    }
    expect(wrapper.text()).toContain('Alice on X')
    expect(wrapper.text()).toContain('红果短剧')
    expect(wrapper.findAll('.platform-mark[data-platform="x"]')).toHaveLength(1)
    expect(wrapper.findAll('.platform-mark[data-platform="hongguo"]')).toHaveLength(1)

    const select = wrapper.find('select')
    await select.setValue('x')
    expect(wrapper.text()).toContain('X_OAUTH2_ACCESS_TOKEN')
    await select.setValue('hongguo')
    expect(wrapper.text()).toContain('本地导出包')
    await select.setValue('weibo')
    expect(wrapper.text()).toContain('本地导出包')
  })
})
