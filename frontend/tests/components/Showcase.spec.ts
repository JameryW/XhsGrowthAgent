import { describe, expect, it, beforeEach, afterEach, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import Showcase from '@/views/Showcase.vue'
import workspaceDashboardShot from '@/assets/showcase/workspace-dashboard.png'
import workspaceReviewShot from '@/assets/showcase/workspace-review.png'
import workspaceAnalyticsShot from '@/assets/showcase/workspace-analytics.png'
import workspaceGovernanceShot from '@/assets/showcase/workspace-governance.png'
import workspaceHistoryShot from '@/assets/showcase/workspace-history.png'

const routerMock = vi.hoisted(() => ({
  replace: vi.fn(() => Promise.resolve()),
  push: vi.fn(() => Promise.resolve()),
}))
const routeMock = vi.hoisted(() => ({ query: {} as Record<string, string> }))
const listPublicCasesMock = vi.hoisted(() => vi.fn())
const getPublicCaseMock = vi.hoisted(() => vi.fn())
const initializeAuthMock = vi.hoisted(() => vi.fn())
const authState = vi.hoisted(() => ({ isAuthenticated: false, isInitialized: true }))

vi.mock('vue-router', () => ({
  useRouter: () => routerMock,
  useRoute: () => routeMock,
}))
vi.mock('@/api/publicShowcase', () => ({
  listPublicCases: listPublicCasesMock,
  getPublicCase: getPublicCaseMock,
}))
vi.mock('@/stores', () => ({
  useAuthStore: () => ({ get isAuthenticated() { return authState.isAuthenticated }, get isInitialized() { return authState.isInitialized }, initialize: initializeAuthMock }),
}))
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ get isAuthenticated() { return authState.isAuthenticated }, get isInitialized() { return authState.isInitialized }, initialize: initializeAuthMock }),
}))

function publicCase(public_id: string, title: string, featured = false) {
  return {
    public_id,
    title,
    summary: `${title} summary`,
    status: 'completed' as const,
    phase: 'completed',
    workflow_mode: 'trend' as const,
    created_at: '2026-07-16T10:00:00Z',
    updated_at: '2026-07-16T10:00:00Z',
    featured,
    replay_available: true,
    result_preview: { title, topic: '测试主题' },
  }
}

function mountShowcase() {
  return mount(Showcase, {
    global: {
      stubs: {
        AppIcon: { template: '<span />' },
        PublicReplayResult: { template: '<div class="public-result-stub" />' },
        LanguageSwitcher: { template: '<span data-test="language-switcher-stub" />' },
        PalettePicker: { template: '<span data-test="palette-picker-stub" />' },
        ThemeToggle: {
          props: { binary: { type: Boolean, default: false } },
          template: '<button aria-label="theme" :data-binary="String(Boolean(binary))" />',
        },
      },
    },
  })
}

describe('Showcase public UX contract', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    sessionStorage.clear()
    routeMock.query = {}
    authState.isAuthenticated = false
    authState.isInitialized = true
    initializeAuthMock.mockReset()
    const featured = publicCase('case-featured', '真实案例标题', true)
    const other = publicCase('case-other', '第二个案例')
    listPublicCasesMock.mockResolvedValue({
      cases: [featured, other],
      total: 2,
      limit: 100,
      offset: 0,
      featured_public_id: featured.public_id,
    })
    getPublicCaseMock.mockImplementation(async (publicId: string) => ({
      ...(publicId === featured.public_id ? featured : other),
      result: { title: publicId === featured.public_id ? featured.title : other.title, topic: '测试主题' },
    }))
  })

  afterEach(() => sessionStorage.clear())

  it('does not initialize auth when mounted as a public guest page', async () => {
    authState.isInitialized = false
    const wrapper = mountShowcase()
    await flushPromises()

    expect(initializeAuthMock).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('renders one featured case and keeps public replay navigation', async () => {
    const wrapper = mountShowcase()
    await flushPromises()

    expect(wrapper.find('#featured-heading').text()).toContain('真实案例标题')
    expect(wrapper.findAll('.case-card')).toHaveLength(1)
    expect(wrapper.findAll('button').some(button => button.text().includes('登录'))).toBe(false)
    await wrapper.find('.case-card a').trigger('click')
    expect(routerMock.push).toHaveBeenCalledWith({ name: 'replay', params: { publicId: 'case-other' }, query: { from: '/' } })
  })

  it('uses the binary dark/light theme control on the public homepage', async () => {
    const wrapper = mountShowcase()
    await flushPromises()
    expect(wrapper.find('button[aria-label="theme"]').attributes('data-binary')).toBe('true')
  })

  it('offers an interactive six-stage feature tour with keyboard support', async () => {
    const wrapper = mountShowcase()
    await flushPromises()
    const tabs = wrapper.findAll('[role="tab"]')

    expect(wrapper.find('#studio-tour').exists()).toBe(true)
    expect(tabs).toHaveLength(6)
    expect(tabs[0].attributes('aria-selected')).toBe('true')
    expect(wrapper.find('#studio-tour .studio-eyebrow').exists()).toBe(true)

    await tabs[2].trigger('click')
    await flushPromises()
    expect(tabs[2].attributes('aria-selected')).toBe('true')
    expect(wrapper.find('[role="tabpanel"]').attributes('id')).toBe('stage-panel-creating')
    expect(wrapper.find('[role="tabpanel"]').text()).toContain('文案与视觉共创')

    await tabs[2].trigger('keydown', { key: 'ArrowRight' })
    await flushPromises()
    expect(wrapper.findAll('[role="tab"]')[3].attributes('aria-selected')).toBe('true')
    expect(wrapper.find('[role="tabpanel"]').attributes('id')).toBe('stage-panel-reviewing')
    wrapper.unmount()
  })

  it('renders three signature creation modes and the public reading guide', async () => {
    const wrapper = mountShowcase()
    await flushPromises()
    const cards = wrapper.findAll('.feature-card')

    expect(cards).toHaveLength(3)
    expect(cards[0].text()).toContain('趋势发现模式')
    expect(cards[1].text()).toContain('商单 Brief 模式')
    expect(cards[2].text()).toContain('自由创作模式')
    expect(wrapper.find('#signature-modes .feature-tags').findAll('li')).toHaveLength(3)
    expect(wrapper.findAll('#public-guide details')).toHaveLength(4)
    expect(wrapper.findAll('.showcase-nav-link').map(link => link.text())).toEqual(['产品全景', '渠道矩阵', '特色展示', '精选案例'])

    await wrapper.find('#signature-modes button.studio-btn-primary').trigger('click')
    expect(routerMock.push).toHaveBeenCalledWith({ name: 'login', query: { redirect: '/start?source=showcase' } })
    wrapper.unmount()
  })

  it('presents the six Personal Growth OS growth planes in the public introduction', async () => {
    const wrapper = mountShowcase()
    await flushPromises()

    const platform = wrapper.find('#platform')
    expect(platform.exists()).toBe(true)
    expect(platform.text()).toContain('六大增长平面')
    expect(platform.findAll('article')).toHaveLength(6)
    expect(wrapper.find('a[href="#platform"]').exists()).toBe(true)
    expect(platform.text()).toContain('个人主权认知核')
    expect(platform.text()).toContain('数据主权与 MCP')
    wrapper.unmount()
  })

  it('highlights the eight mainstream channels with dedicated platform marks', async () => {
    const wrapper = mountShowcase()
    await flushPromises()

    const channels = wrapper.find('#channels')
    expect(channels.exists()).toBe(true)
    expect(channels.text()).toContain('一个想法，八个主流渠道')
    expect(channels.findAll('article')).toHaveLength(8)
    expect(wrapper.find('a[href="#channels"]').exists()).toBe(true)
    for (const expected of ['X（Twitter）', '小红书', '红果短剧', '抖音', '哔哩哔哩', '知乎', '微博', '微信公众号']) {
      expect(channels.text()).toContain(expected)
    }
    for (const removed of ['即刻', 'Notion', 'Obsidian', 'GitHub', '播客']) {
      expect(channels.text()).not.toContain(removed)
    }
    const marks = channels.findAll('.platform-mark')
    expect(marks).toHaveLength(8)
    expect(marks.map(mark => mark.attributes('data-platform'))).toEqual([
      'x', 'xhs', 'hongguo', 'douyin', 'bilibili', 'zhihu', 'weibo', 'wechat_mp',
    ])
    expect(channels.text()).toContain('X API v2')
    wrapper.unmount()
  })

  it('renders six illustrative multi-channel showcase samples with expandable structure', async () => {
    const wrapper = mountShowcase()
    await flushPromises()

    const samples = wrapper.find('#samples')
    expect(samples.exists()).toBe(true)
    const cards = samples.findAll('details.sample-case')
    expect(cards).toHaveLength(6)
    expect(cards[0].attributes('open')).toBeDefined()
    expect(samples.findAll('.platform-mark')).toHaveLength(6)
    expect(samples.text()).toContain('再多六个案例，再看六种原生表达')
    for (const expected of ['X（Twitter）', '红果短剧', '抖音', '哔哩哔哩', '知乎', '微博', '《山路来信》', '演示样例', '不是客户实绩']) {
      expect(samples.text()).toContain(expected)
    }

    const cta = samples.findAll('button').find(button => button.text().includes('用我自己的想法开始'))
    expect(cta?.exists()).toBe(true)
    await cta?.trigger('click')
    expect(routerMock.push).toHaveBeenCalledWith({ name: 'login', query: { redirect: '/start?source=showcase' } })
    wrapper.unmount()
  })

  it('shows five internal workspace operation screenshots with explicit demo labels', async () => {
    const wrapper = mountShowcase()
    await flushPromises()

    const workspace = wrapper.find('#workspace')
    expect(workspace.exists()).toBe(true)
    expect(workspace.text()).toContain('从今日待办到发布决策，走进个人增长驾驶舱')
    expect(workspace.text()).toContain('演示数据')
    expect(workspace.text()).toContain('虚构演示数据')
    const shots = workspace.findAll('figure.workspace-shot')
    expect(shots).toHaveLength(5)
    expect(shots.map(shot => shot.find('img').attributes('src'))).toEqual([
      workspaceDashboardShot,
      workspaceReviewShot,
      workspaceAnalyticsShot,
      workspaceGovernanceShot,
      workspaceHistoryShot,
    ])
    for (const shot of shots) {
      const image = shot.find('img')
      expect(image.attributes('alt')).toBeTruthy()
      expect(image.attributes('loading')).toBe('lazy')
    }
    for (const expected of ['工作流仪表盘', '内容审核', '复利分析', '渠道与治理', '工作流历史']) {
      expect(workspace.text()).toContain(expected)
    }
    wrapper.unmount()
  })

  it('normalizes URL filters and keeps them synchronized', async () => {
    routeMock.query = { status: 'invalid', mode: 'brief', sort: 'title' }
    const wrapper = mountShowcase()
    await flushPromises()

    expect(routerMock.replace).toHaveBeenCalledWith({ query: { mode: 'brief', sort: 'title' } })
    // SH-04: status is a chip row now (not a select); click the "completed" chip.
    const statusButtons = wrapper.findAll('[aria-pressed]')
    const completedChip = statusButtons.find(btn => btn.text().includes('已完成')) || statusButtons[1]
    await completedChip.trigger('click')
    expect(routerMock.replace).toHaveBeenLastCalledWith({ query: { status: 'completed', mode: 'brief', sort: 'title' } })
  })

  it('hydrates public session cache before the refresh resolves', async () => {
    let resolveRefresh!: (value: unknown) => void
    listPublicCasesMock.mockImplementationOnce(() => new Promise((resolve) => { resolveRefresh = resolve }))
    const cached = publicCase('cached-case', '缓存案例', true)
    sessionStorage.setItem('showcase:public-cases:v2', JSON.stringify({ version: 2, savedAt: Date.now(), cases: [cached] }))
    getPublicCaseMock.mockResolvedValue({ ...cached, result: { title: cached.title, topic: '缓存主题' } })

    const wrapper = mountShowcase()
    await flushPromises()
    expect(wrapper.find('#featured-heading').text()).toContain('缓存案例')
    expect(listPublicCasesMock).toHaveBeenCalledTimes(1)

    resolveRefresh({ cases: [cached], total: 1, limit: 100, offset: 0, featured_public_id: cached.public_id })
    await flushPromises()
    wrapper.unmount()
  })

  it('loads public cases in pages and appends the next page', async () => {
    const firstPage = [publicCase('case-featured', '真实案例标题', true), publicCase('case-other', '第二个案例')]
    const nextPage = [publicCase('case-next', '下一页案例')]
    listPublicCasesMock
      .mockResolvedValueOnce({ cases: firstPage, total: 3, limit: 20, offset: 0, featured_public_id: 'case-featured' })
      .mockResolvedValueOnce({ cases: nextPage, total: 3, limit: 20, offset: 2, featured_public_id: 'case-featured' })

    const wrapper = mountShowcase()
    await flushPromises()
    const loadMore = wrapper.findAll('button').find(button => button.text().includes('加载更多'))
    expect(loadMore?.exists()).toBe(true)

    await loadMore?.trigger('click')
    await flushPromises()

    expect(listPublicCasesMock).toHaveBeenLastCalledWith(
      { limit: 20, offset: 2, sort: 'recent' },
      expect.objectContaining({ suppressToast: true, signal: expect.any(AbortSignal) }),
    )
    expect(wrapper.findAll('.case-card')).toHaveLength(2)
    expect(wrapper.text()).toContain('下一页案例')
    wrapper.unmount()
  })

  it('sets localized public page metadata', async () => {
    const wrapper = mountShowcase()
    await flushPromises()

    expect(document.title).toContain('Personal Growth OS')
    expect(document.title).toContain('个人增长操作系统')
    expect(document.head.querySelector('meta[property="og:title"]')?.getAttribute('content')).toContain('Personal Growth OS')
    wrapper.unmount()
  })

  it('redirects unauthenticated start-creating CTA to /start with source attribution', async () => {
    const interactions: Record<string, unknown>[] = []
    const onInteraction = (event: Event) => interactions.push((event as CustomEvent).detail)
    window.addEventListener('xhs:interaction', onInteraction)
    const wrapper = mountShowcase()
    await flushPromises()

    const startButtons = wrapper.findAll('button').filter(button => button.text().includes('打开工作台'))
    expect(startButtons.length).toBeGreaterThan(0)
    await startButtons[0].trigger('click')
    expect(routerMock.push).toHaveBeenCalledWith({ name: 'login', query: { redirect: '/start?source=showcase' } })
    expect(interactions).toContainEqual(expect.objectContaining({ event: 'showcase_cta_click', source: 'showcase', auth_state: 'guest' }))
    wrapper.unmount()
    window.removeEventListener('xhs:interaction', onInteraction)
  })

  it('sends authenticated start-creating CTA to /start with source attribution', async () => {
    authState.isAuthenticated = true
    const wrapper = mountShowcase()
    await flushPromises()

    const startButtons = wrapper.findAll('button').filter(button => button.text().includes('打开工作台'))
    expect(startButtons.length).toBeGreaterThan(0)
    await startButtons[0].trigger('click')
    expect(routerMock.push).toHaveBeenCalledWith({ name: 'home', query: { source: 'showcase' } })
    wrapper.unmount()
  })
})
