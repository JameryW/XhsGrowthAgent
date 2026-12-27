import { describe, expect, it, beforeEach, afterEach, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ErrorState from '@/components/ErrorState.vue'
import WorkflowReplay from '@/views/WorkflowReplay.vue'

const routerMock = vi.hoisted(() => ({
  push: vi.fn(() => Promise.resolve()),
  replace: vi.fn(() => Promise.resolve()),
  resolve: vi.fn(() => ({ href: '/replay/case-1' })),
}))
const routeMock = vi.hoisted(() => ({ params: { publicId: 'case-1' }, query: {} as Record<string, string>, fullPath: '/replay/case-1' }))
const getManifestMock = vi.hoisted(() => vi.fn())
const getCheckpointMock = vi.hoisted(() => vi.fn())
const getSummaryMock = vi.hoisted(() => vi.fn())
const initializeAuthMock = vi.hoisted(() => vi.fn())
const authState = vi.hoisted(() => ({ isAuthenticated: false, isInitialized: true }))
const toastMock = vi.hoisted(() => ({ warning: vi.fn(), info: vi.fn(), success: vi.fn(), error: vi.fn(), addToast: vi.fn(), removeToast: vi.fn(), clearAll: vi.fn() }))

vi.mock('vue-router', () => ({
  useRouter: () => routerMock,
  useRoute: () => routeMock,
}))
vi.mock('@/api/publicShowcase', () => ({
  getPublicReplayManifest: getManifestMock,
  getPublicReplayCheckpoint: getCheckpointMock,
  getPublicFinalSummary: getSummaryMock,
}))
vi.mock('@/stores', () => ({
  useAuthStore: () => ({ get isAuthenticated() { return authState.isAuthenticated }, get isInitialized() { return authState.isInitialized }, initialize: initializeAuthMock }),
}))
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ get isAuthenticated() { return authState.isAuthenticated }, get isInitialized() { return authState.isInitialized }, initialize: initializeAuthMock }),
}))
vi.mock('@/stores/toast', () => ({
  useToastStore: () => toastMock,
}))

const steps = [
  { public_id: 'step-1', step: 1, phase: 'scouting', title: '趋势洞察', summary: '找到方向', created_at: null, has_result: true, result_kind: 'scouting', result: { topic: '测试主题' } },
  { public_id: 'step-2', step: 2, phase: 'creating', title: '内容产出', summary: '完成标题和正文', created_at: null, has_result: true, result_kind: 'creating', result: { title: '测试标题', summary: '测试产出' } },
]

function buildManifest(stepList: unknown[] = steps) {
  return {
    public_id: 'case-1',
    view: 'key' as const,
    steps: stepList,
    offset: 0,
    limit: 20,
    total_steps: stepList.length,
    key_step_count: stepList.length,
    technical_step_count: stepList.length,
    has_more: false,
    technical_steps_available: false,
    workflow: {
      public_id: 'case-1',
      title: '公开案例',
      summary: '案例摘要',
      status: 'completed' as const,
      phase: 'completed',
      workflow_mode: 'trend' as const,
      created_at: '2026-07-16T10:00:00Z',
      updated_at: '2026-07-16T10:00:00Z',
      featured: true,
      replay_available: true,
      result_preview: { title: '测试标题' },
    },
  }
}

describe('WorkflowReplay public UX contract', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    sessionStorage.clear()
    routeMock.params = { publicId: 'case-1' }
    routeMock.query = {}
    authState.isAuthenticated = false
    authState.isInitialized = true
    initializeAuthMock.mockReset()
    getManifestMock.mockResolvedValue(buildManifest(steps))
    getCheckpointMock.mockImplementation(async (_publicId: string, stepId: string) => steps.find(step => step.public_id === stepId))
    getSummaryMock.mockResolvedValue({ public_id: 'case-1', status: 'completed', result: { title: '最终标题' }, stable: true })
  })

  afterEach(() => {
    vi.useRealTimers()
    // Restore requestIdleCallback if a test nulled it (happy-dom defines it
    // on window; leaving it undefined could skew other idle-scheduling tests).
    delete (window as any).requestIdleCallback
  })

  it('does not initialize auth when mounted as a public guest page', async () => {
    authState.isInitialized = false
    const wrapper = mount(WorkflowReplay, {
      global: {
        stubs: {
          AppIcon: { template: '<span />' },
          PublicReplayResult: { template: '<div />' },
          ThemeToggle: { template: '<button aria-label="theme" />' },
          LanguageSwitcher: { template: '<span />' },
          PalettePicker: { template: '<span />' },
        },
      },
    })
    await flushPromises()

    expect(initializeAuthMock).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('loads the public manifest and first result together', async () => {
    const wrapper = mount(WorkflowReplay, {
      global: {
        stubs: {
          AppIcon: { template: '<span />' },
          PublicReplayResult: { template: '<div class="public-result-stub" />' },
          ThemeToggle: { template: '<button aria-label="theme" />' },
          LanguageSwitcher: { template: '<span />' },
          PalettePicker: { template: '<span />' },
        },
      },
    })

    await flushPromises()
    expect(getManifestMock).toHaveBeenCalledWith('case-1', false, expect.objectContaining({ suppressToast: true, limit: 20, offset: 0, signal: expect.any(AbortSignal) }))
    // Key steps embed their result in the manifest — the first result paints without a checkpoint round-trip.
    expect(getCheckpointMock).not.toHaveBeenCalled()
    expect(wrapper.find('#replay-steps-heading').exists()).toBe(true)
    expect(wrapper.findAll('[data-step-id][aria-current="step"]')).toHaveLength(1)
    expect(wrapper.find('#replay-results').classes()).not.toContain('reveal-base')
    expect(wrapper.find('.public-result-stub').exists()).toBe(true)
    expect(wrapper.findAll('[data-phase-index]')).toHaveLength(2)
    expect(wrapper.find('[data-phase-index="0"]').attributes('tabindex')).toBe('0')
    expect(wrapper.find('[data-phase-index="1"]').attributes('tabindex')).toBe('-1')
  })

  it('keeps a phase available when a later step carries its business result', async () => {
    const mixedPhaseSteps = [
      { ...steps[0], has_result: false, result: null },
      { ...steps[0], public_id: 'step-1b', step: 2, has_result: true, result: { topic: '后续洞察' } },
      { ...steps[1], public_id: 'step-2', step: 3 },
    ]
    getManifestMock.mockResolvedValue(buildManifest(mixedPhaseSteps))

    const wrapper = mount(WorkflowReplay, {
      global: {
        stubs: {
          AppIcon: { template: '<span />' },
          PublicReplayResult: { template: '<div />' },
          ThemeToggle: { template: '<button aria-label="theme" />' },
          LanguageSwitcher: { template: '<span />' },
          PalettePicker: { template: '<span />' },
        },
      },
    })

    await flushPromises()

    expect(wrapper.find('[data-phase-index="0"]').attributes('disabled')).toBeUndefined()
    expect(wrapper.find('[data-phase-index="1"]').attributes('disabled')).toBeUndefined()
  })

  it('uses the shared error surface when a step detail cannot be loaded', async () => {
    const stepWithoutResult = { ...steps[0], result: null }
    getManifestMock.mockResolvedValue(buildManifest([stepWithoutResult]))
    getCheckpointMock.mockRejectedValue(new Error('checkpoint unavailable'))

    const wrapper = mount(WorkflowReplay, {
      global: {
        stubs: {
          AppIcon: { template: '<span />' },
          PublicReplayResult: { template: '<div />' },
          ThemeToggle: { template: '<button aria-label="theme" />' },
          LanguageSwitcher: { template: '<span />' },
          PalettePicker: { template: '<span />' },
        },
      },
    })

    await flushPromises()

    const errorState = wrapper.findComponent(ErrorState)
    expect(getCheckpointMock).toHaveBeenCalledWith(
      'case-1',
      'step-1',
      false,
      expect.objectContaining({ suppressToast: true, signal: expect.any(AbortSignal) }),
    )
    expect(errorState.exists()).toBe(true)
    expect(errorState.props('variant')).toBe('api')
    expect(errorState.attributes('role')).toBe('alert')
    expect(errorState.text()).toContain('这一步详情暂时无法加载')
  })

  it('prefetches the next step during idle time', async () => {
    // Drive the component's requestIdleCallback path deterministically: define
    // rIC to fire its callback synchronously (the routePrefetch.spec.ts pattern).
    // This exercises the production rIC branch without depending on happy-dom's
    // version-dependent rIC support or on fake-timer advancing past a 700ms idle
    // timeout, which is what made the prior setTimeout-fallback approach flaky
    // under full-suite CI load.
    Object.defineProperty(window, 'requestIdleCallback', {
      configurable: true,
      value: (cb: () => void) => { cb(); return 1 },
    })
    // Only steps without an embedded manifest result need a network prefetch.
    getManifestMock.mockResolvedValue(buildManifest([steps[0], { ...steps[1], result: null }]))
    const wrapper = mount(WorkflowReplay, {
      global: {
        stubs: {
          AppIcon: { template: '<span />' },
          PublicReplayResult: { template: '<div />' },
          ThemeToggle: { template: '<button aria-label="theme" />' },
          LanguageSwitcher: { template: '<span />' },
          PalettePicker: { template: '<span />' },
        },
      },
    })
    await flushPromises()
    // rIC fires synchronously on manifest settle; the prefetch network call
    // resolves on the next microtask flush.
    await vi.waitFor(() => {
      expect(getCheckpointMock).toHaveBeenCalledWith(
        'case-1',
        'step-2',
        false,
        expect.objectContaining({ suppressToast: true, signal: expect.any(AbortSignal) }),
      )
    })
    wrapper.unmount()
  })

  it('moves to the next key step and updates the deep link', async () => {
    const interactions: Record<string, unknown>[] = []
    const onInteraction = (event: Event) => interactions.push((event as CustomEvent).detail)
    window.addEventListener('xhs:interaction', onInteraction)
    // Step without an embedded manifest result is fetched on demand.
    getManifestMock.mockResolvedValue(buildManifest([steps[0], { ...steps[1], result: null }]))
    const wrapper = mount(WorkflowReplay, {
      global: {
        stubs: {
          AppIcon: { template: '<span />' },
          PublicReplayResult: { template: '<div />' },
          ThemeToggle: { template: '<button aria-label="theme" />' },
          LanguageSwitcher: { template: '<span />' },
          PalettePicker: { template: '<span />' },
        },
      },
    })
    await flushPromises()

    const next = wrapper.findAll('button').find(button => button.text().includes('下一步'))
    await next?.trigger('click')
    // The click races an opportunistic idle prefetch scheduled on mount;
    // either path loads step-2. Assert the user-visible contract (selected
    // step marker + deep link) rather than the specific fetch call, which is
    // timing-dependent under the full suite.
    await vi.waitFor(() => {
      expect(wrapper.find('[data-step-id="step-2"]').attributes('aria-current')).toBe('step')
      expect(routerMock.replace).toHaveBeenCalledWith({ query: { step: 'step-2' } })
    })
    expect(interactions).toContainEqual(expect.objectContaining({ event: 'replay_step_navigate', source: 'replay', method: 'next' }))
    window.removeEventListener('xhs:interaction', onInteraction)
  })

  it('renders the selected result before a slow URL update completes', async () => {
    let resolveRoute!: () => void
    const routeUpdate = new Promise<void>(resolve => { resolveRoute = resolve })
    routerMock.replace.mockReturnValueOnce(routeUpdate)
    const wrapper = mount(WorkflowReplay, {
      global: {
        stubs: {
          AppIcon: { template: '<span />' },
          PublicReplayResult: { template: '<div />' },
          ThemeToggle: { template: '<button aria-label="theme" />' },
          LanguageSwitcher: { template: '<span />' },
          PalettePicker: { template: '<span />' },
        },
      },
    })
    await flushPromises()

    const next = wrapper.findAll('button').find(button => button.text().includes('下一步'))
    let selectionSettled = false
    const selection = next!.trigger('click').then(() => { selectionSettled = true })
    await flushPromises()

    expect(wrapper.find('#step-detail-heading').text()).toContain('内容产出')
    expect(selectionSettled).toBe(true)
    resolveRoute()
    await selection
  })

  it('paginates replay steps and keeps the first page visible while loading more', async () => {
    const firstPage = {
      public_id: 'case-1',
      view: 'key' as const,
      steps: [steps[0]],
      offset: 0,
      limit: 1,
      total_steps: 2,
      key_step_count: 2,
      technical_step_count: 2,
      has_more: true,
      technical_steps_available: false,
      workflow: {
        public_id: 'case-1',
        title: '公开案例',
        summary: '案例摘要',
        status: 'completed' as const,
        phase: 'completed',
        workflow_mode: 'trend' as const,
        created_at: '2026-07-16T10:00:00Z',
        updated_at: '2026-07-16T10:00:00Z',
        featured: true,
        replay_available: true,
        result_preview: { title: '测试标题' },
      },
    }
    const secondPage = { ...firstPage, steps: [steps[1]], offset: 1, has_more: false }
    getManifestMock.mockImplementation(async (_publicId: string, _technical: boolean, options: { offset?: number }) => options.offset ? secondPage : firstPage)

    const wrapper = mount(WorkflowReplay, {
      global: {
        stubs: {
          AppIcon: { template: '<span />' },
          PublicReplayResult: { template: '<div />' },
          ThemeToggle: { template: '<button aria-label="theme" />' },
          LanguageSwitcher: { template: '<span />' },
          PalettePicker: { template: '<span />' },
        },
      },
    })
    await flushPromises()
    expect(wrapper.findAll('[data-step-id]')).toHaveLength(1)

    const loadMore = wrapper.findAll('button').find(button => button.text().includes('加载更多'))
    await loadMore?.trigger('click')
    await flushPromises()

    expect(getManifestMock).toHaveBeenLastCalledWith('case-1', false, expect.objectContaining({ suppressToast: true, limit: 20, offset: 1, signal: expect.any(AbortSignal) }))
    expect(wrapper.findAll('[data-step-id]')).toHaveLength(2)
    expect(wrapper.find('[data-step-id="step-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-step-id="step-2"]').exists()).toBe(true)
  })
})
