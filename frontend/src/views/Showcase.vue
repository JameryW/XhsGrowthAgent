<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import AnimatedCounter from '@/components/AnimatedCounter.vue'
import AppIcon from '@/components/AppIcon.vue'
import ErrorState from '@/components/ErrorState.vue'
import { ShowcaseSkeleton } from '@/components/skeletons'
import PublicReplayResult from '@/components/replay/PublicReplayResult.vue'
import ThemeToggle from '@/components/ThemeToggle.vue'
import LanguageSwitcher from '@/components/LanguageSwitcher.vue'
import PalettePicker from '@/components/PalettePicker.vue'
import BrandMark from '@/components/BrandMark.vue'
import PlatformMark from '@/components/PlatformMark.vue'
import workspaceDashboardShot from '@/assets/showcase/workspace-dashboard.png'
import workspaceReviewShot from '@/assets/showcase/workspace-review.png'
import workspaceAnalyticsShot from '@/assets/showcase/workspace-analytics.png'
import workspaceGovernanceShot from '@/assets/showcase/workspace-governance.png'
import workspaceHistoryShot from '@/assets/showcase/workspace-history.png'
import WorkflowTheatre from '@/components/showcase/WorkflowTheatre.vue'
import FeatureGallery from '@/components/showcase/FeatureGallery.vue'
import { vMotionPause } from '@/directives/motionPause'
import { vPointerGlow } from '@/directives/pointerGlow'
import { vReveal } from '@/directives/reveal'
import { vSpotlight } from '@/directives/spotlight'
import { getPublicCase, listPublicCases } from '@/api/publicShowcase'
import type { PublicCase, PublicCaseStatus, PublicWorkflowMode } from '@/types/publicShowcase'
import { useAuthStore } from '@/stores/auth'
import { trackInteraction } from '@/utils/interactionTelemetry'
import { setPublicPageMeta } from '@/utils/publicMeta'

const { t, locale } = useI18n()
const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()
const seoTitle = computed(() => t('showcase.seo.title'))
const seoDescription = computed(() => t('showcase.seo.description'))
// Watch the resolved translations (not just locale): the English catalog is
// lazy-loaded after mount while locale is already "en", so a locale-only
// watcher would leave the browser tab on the Chinese fallback.
watch([seoTitle, seoDescription], ([title, description]) => {
  setPublicPageMeta({ title, description })
}, { immediate: true })

type StatusFilter = 'all' | PublicCaseStatus
type ModeFilter = 'all' | PublicWorkflowMode
type SortKey = 'recent' | 'title'

const cases = ref<PublicCase[]>([])
const loading = ref(true)
const loaded = ref(false)
const loadError = ref<string | null>(null)
const retrying = ref(false)
const search = ref('')
const statusFilter = ref<StatusFilter>('all')
const modeFilter = ref<ModeFilter>('all')
const sortKey = ref<SortKey>('recent')
const detailState = ref<Record<string, 'idle' | 'loading' | 'ready' | 'error'>>({})
const detailCache = ref<Map<string, PublicCase>>(new Map())
const firstCaseTracked = ref(false)
const totalCases = ref(0)
const loadingMore = ref(false)
const loadMoreError = ref(false)
const impressionTracker = new Set<string>()
let impressionObserver: IntersectionObserver | null = null

const CACHE_VERSION = 2
const CACHE_KEY = `showcase:public-cases:v${CACHE_VERSION}`
const CACHE_TTL = 30_000
let queryReady = false
let listRequestToken = 0
let listAbortController: AbortController | null = null
let loadMoreAbortController: AbortController | null = null
const detailAbortControllers = new Map<string, AbortController>()
const SHOWCASE_PAGE_SIZE = 20
const marqueeBadges = ['badgeTrend', 'badgeStrategy', 'badgeCopy', 'badgeShooting', 'badgeVisual', 'badgePublish', 'badgeAnalytics'] as const
const guideItems = ['source', 'replay', 'available', 'results'] as const
const platformPillars = ['capture', 'studio', 'audience', 'kernel', 'scorecard', 'sovereignty'] as const
const primaryChannels = ['x', 'xhs', 'hongguo', 'douyin', 'bilibili', 'zhihu', 'weibo', 'wechat_mp'] as const
const sampleCases = [
  { key: 'x_thread', platform: 'x', points: ['p1', 'p2', 'p3'] },
  { key: 'hongguo_drama', platform: 'hongguo', points: ['p1', 'p2', 'p3'] },
  { key: 'douyin_video', platform: 'douyin', points: ['p1', 'p2', 'p3'] },
  { key: 'bilibili_video', platform: 'bilibili', points: ['p1', 'p2', 'p3'] },
  { key: 'zhihu_answer', platform: 'zhihu', points: ['p1', 'p2', 'p3'] },
  { key: 'weibo_post', platform: 'weibo', points: ['p1', 'p2', 'p3'] },
] as const
const workspaceShots = [
  { key: 'dashboard', image: workspaceDashboardShot, route: '/dashboard/thread-lumi-winter-20261226' },
  { key: 'review', image: workspaceReviewShot, route: '/review/thread-lumi-winter-20261226' },
  { key: 'analytics', image: workspaceAnalyticsShot, route: '/analytics' },
  { key: 'governance', image: workspaceGovernanceShot, route: '/settings?tab=channels-governance' },
  { key: 'history', image: workspaceHistoryShot, route: '/history' },
] as const

const isAuthenticated = computed(() => authStore.isAuthenticated)
const featuredCase = computed(() => {
  const explicit = cases.value.find(item => item.featured && item.status !== 'attention')
  return explicit || cases.value.find(item => item.status === 'completed') || cases.value.find(item => item.status !== 'attention') || null
})

const filteredCases = computed(() => {
  const normalizedSearch = search.value.trim().toLocaleLowerCase(locale.value)
  const result = cases.value.filter((item) => {
    // When the featured case is the only public one, keep it in the grid —
    // excluding it would leave the section showing "0 cases" plus an empty state.
    if (cases.value.length > 1 && item.public_id === featuredCase.value?.public_id) return false
    if (statusFilter.value !== 'all' && item.status !== statusFilter.value) return false
    if (modeFilter.value !== 'all' && item.workflow_mode !== modeFilter.value) return false
    if (normalizedSearch) {
      const haystack = `${item.title} ${item.summary} ${item.workflow_mode} ${item.result_preview?.topic || ''} ${(item.result_preview?.hashtags || []).join(' ')}`.toLocaleLowerCase(locale.value)
      if (!haystack.includes(normalizedSearch)) return false
    }
    return true
  })
  return result.sort((a, b) => {
    if (sortKey.value === 'title') return a.title.localeCompare(b.title, locale.value)
    // ponytail: featured_rank first when present (recommended sort), else recency.
    const ra = a.featured_rank ?? Number.MAX_SAFE_INTEGER
    const rb = b.featured_rank ?? Number.MAX_SAFE_INTEGER
    if (ra !== rb) return ra - rb
    return new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
  })
})

const resultCount = computed(() => filteredCases.value.length)
const showSearch = computed(() => cases.value.length >= 8)
const hasMoreCases = computed(() => cases.value.length < totalCases.value)

const statusChips = computed(() => [
  { value: 'all' as StatusFilter, label: t('showcase.filterAll') },
  { value: 'completed' as StatusFilter, label: t('showcase.filterCompleted') },
  { value: 'in_progress' as StatusFilter, label: t('showcase.filterInProgress') },
])

function setStatusFilter(value: StatusFilter) {
  statusFilter.value = value
}

let searchDebounce: ReturnType<typeof setTimeout> | null = null
const searchInput = ref('')
watch(searchInput, (value) => {
  if (searchDebounce) clearTimeout(searchDebounce)
  searchDebounce = setTimeout(() => {
    search.value = value
  }, 300)
})

function trackFirstCaseVisible(cached: boolean, startedAt: number) {
  if (firstCaseTracked.value || !cases.value.length) return
  firstCaseTracked.value = true
  trackInteraction('showcase_first_case_visible', {
    source: 'showcase',
    cached,
    duration_ms: typeof performance !== 'undefined' ? Math.round(performance.now() - startedAt) : undefined,
  })
}

function queryValue(value: unknown): string | undefined {
  if (Array.isArray(value)) return typeof value[0] === 'string' ? value[0] : undefined
  return typeof value === 'string' ? value : undefined
}

function restoreQuery() {
  const status = queryValue(route.query.status) as StatusFilter | undefined
  const mode = queryValue(route.query.mode) as ModeFilter | undefined
  const sort = queryValue(route.query.sort) as SortKey | undefined
  const q = queryValue(route.query.q)
  // `attention` is an internal/public-status value, not a user-facing filter.
  statusFilter.value = ['all', 'completed', 'in_progress'].includes(status || '') ? status || 'all' : 'all'
  modeFilter.value = ['all', 'trend', 'brief'].includes(mode || '') ? mode || 'all' : 'all'
  sortKey.value = ['recent', 'title'].includes(sort || '') ? sort || 'recent' : 'recent'
  search.value = q || ''
  // Keep the visible search box in sync with ?q= restores.
  searchInput.value = q || ''
}

function queryState() {
  const query: Record<string, string> = {}
  if (statusFilter.value !== 'all') query.status = statusFilter.value
  if (modeFilter.value !== 'all') query.mode = modeFilter.value
  if (sortKey.value !== 'recent') query.sort = sortKey.value
  if (search.value.trim()) query.q = search.value.trim()
  return query
}

watch([statusFilter, modeFilter, sortKey, search], () => {
  if (!queryReady) return
  void router.replace({ query: queryState() })
  trackInteraction('showcase_filter_change', {
    source: 'showcase',
    status: statusFilter.value,
    mode: modeFilter.value,
  })
})

function readCache(): { cases: PublicCase[]; total: number } | null {
  try {
    const parsed = JSON.parse(sessionStorage.getItem(CACHE_KEY) || '') as { version?: number; savedAt?: number; cases?: PublicCase[]; total?: number }
    if (parsed.version !== CACHE_VERSION || !parsed.savedAt || Date.now() - parsed.savedAt > CACHE_TTL || !Array.isArray(parsed.cases)) return null
    return { cases: parsed.cases, total: typeof parsed.total === 'number' ? parsed.total : parsed.cases.length }
  } catch {
    return null
  }
}

function writeCache(nextCases: PublicCase[], total = nextCases.length) {
  try {
    sessionStorage.setItem(CACHE_KEY, JSON.stringify({ version: CACHE_VERSION, savedAt: Date.now(), cases: nextCases, total }))
  } catch {
    // A full/private session store must not block the public page.
  }
}

/** Seed detail cache from list payloads so cards paint topic/tags immediately. */
function seedDetailFromList(items: PublicCase[]) {
  for (const item of items) {
    if (!item?.public_id || detailCache.value.has(item.public_id)) continue
    detailCache.value.set(item.public_id, item)
    detailState.value = { ...detailState.value, [item.public_id]: 'ready' }
  }
}

function hydrate(cached: { cases: PublicCase[]; total: number }) {
  cases.value = cached.cases
  totalCases.value = cached.total
  loaded.value = true
  seedDetailFromList(cached.cases)
  // Full detail still upgrades the featured panel (complete result payload).
  if (featuredCase.value) void loadCaseDetail(featuredCase.value.public_id)
}

async function loadCaseDetail(publicId: string) {
  if (detailCache.value.has(publicId) || detailState.value[publicId] === 'loading') return
  const abortController = new AbortController()
  detailAbortControllers.get(publicId)?.abort()
  detailAbortControllers.set(publicId, abortController)
  detailState.value = { ...detailState.value, [publicId]: 'loading' }
  try {
    const detail = await getPublicCase(publicId, { suppressToast: true, signal: abortController.signal })
    if (abortController.signal.aborted) return
    detailCache.value.set(publicId, detail)
    detailState.value = { ...detailState.value, [publicId]: 'ready' }
  } catch {
    if (!abortController.signal.aborted) detailState.value = { ...detailState.value, [publicId]: 'error' }
  } finally {
    if (detailAbortControllers.get(publicId) === abortController) detailAbortControllers.delete(publicId)
  }
}

async function loadCases(useCache = true) {
  listAbortController?.abort()
  const abortController = new AbortController()
  listAbortController = abortController
  const requestToken = ++listRequestToken
  const startedAt = typeof performance !== 'undefined' ? performance.now() : 0
  loading.value = true
  loadError.value = null
  if (useCache) {
    const cached = readCache()
    if (cached) {
      hydrate(cached)
      loading.value = false
      trackFirstCaseVisible(true, startedAt)
    }
  }
  try {
    const response = await listPublicCases(
      { limit: SHOWCASE_PAGE_SIZE, offset: 0, sort: 'recent' },
      { suppressToast: true, signal: abortController.signal },
    )
    if (abortController.signal.aborted || requestToken !== listRequestToken) return
    cases.value = response.cases || []
    totalCases.value = response.total ?? cases.value.length
    loaded.value = true
    seedDetailFromList(cases.value)
    writeCache(cases.value, totalCases.value)
    trackFirstCaseVisible(false, startedAt)
    // Only re-fetch featured for the full `result` body; grid cards already have preview.
    if (featuredCase.value) void loadCaseDetail(featuredCase.value.public_id)
    trackInteraction('showcase_cases_loaded', {
      source: 'showcase',
      count: cases.value.length,
      cached: false,
    })
  } catch (error: any) {
    if (abortController.signal.aborted || requestToken !== listRequestToken) return
    if (!loaded.value) loadError.value = error?.message || t('showcase.casesLoadFailed')
    trackInteraction('showcase_cases_error', { source: 'showcase', error_type: 'public_cases' })
  } finally {
    if (listAbortController === abortController) {
      listAbortController = null
      loading.value = false
    }
  }
}

async function loadMoreCases() {
  if (!hasMoreCases.value || loadingMore.value) return
  loadMoreAbortController?.abort()
  const abortController = new AbortController()
  loadMoreAbortController = abortController
  const requestToken = listRequestToken
  loadingMore.value = true
  loadMoreError.value = false
  try {
    const response = await listPublicCases(
      { limit: SHOWCASE_PAGE_SIZE, offset: cases.value.length, sort: 'recent' },
      { suppressToast: true, signal: abortController.signal },
    )
    if (abortController.signal.aborted || requestToken !== listRequestToken) return
    const existing = new Set(cases.value.map(item => item.public_id))
    const incoming = (response.cases || []).filter(item => !existing.has(item.public_id))
    cases.value = [...cases.value, ...incoming]
    seedDetailFromList(incoming)
    totalCases.value = response.total ?? totalCases.value
    writeCache(cases.value, totalCases.value)
    await nextTick()
    observeCaseCards()
  } catch {
    if (!abortController.signal.aborted && requestToken === listRequestToken) {
      loadMoreError.value = true
    }
  } finally {
    if (loadMoreAbortController === abortController) {
      loadMoreAbortController = null
      loadingMore.value = false
    }
  }
}

async function retryCases() {
  retrying.value = true
  try {
    await loadCases(false)
  } finally {
    retrying.value = false
  }
}

function clearFilters() {
  search.value = ''
  statusFilter.value = 'all'
  modeFilter.value = 'all'
  sortKey.value = 'recent'
  trackInteraction('showcase_filters_clear', { source: 'showcase' })
}

function goCreate(position: 'nav' | 'hero' | 'empty' | 'features' | 'samples' = 'hero') {
  trackInteraction('showcase_cta_click', {
    source: 'showcase',
    auth_state: isAuthenticated.value ? 'authenticated' : 'guest',
    position,
  })
  if (isAuthenticated.value) {
    void router.push({ name: 'home', query: { source: 'showcase' } })
  } else {
    void router.push({ name: 'login', query: { redirect: '/start?source=showcase' } })
  }
}

function openReplay(publicId: string) {
  const caseItem = cases.value.find(item => item.public_id === publicId)
  trackInteraction('showcase_case_open', {
    source: 'showcase',
    has_public_id: true,
    mode: caseItem?.workflow_mode || 'trend',
    status: caseItem?.status || 'completed',
  })
  try { sessionStorage.setItem('showcase:last-card', publicId) } catch { /* public page must not block */ }
  const from = route.fullPath || '/'
  void router.push({ name: 'replay', params: { publicId }, query: { from } })
}

function replayHref(publicId: string): string {
  const from = encodeURIComponent(route.fullPath || '/')
  return `/replay/${encodeURIComponent(publicId)}?from=${from}`
}

function openFeaturedReplay(publicId: string) {
  trackInteraction('showcase_featured_open', { source: 'showcase', has_public_id: true })
  void openReplay(publicId)
}

function retryFeaturedDetail() {
  const publicId = featuredCase.value?.public_id
  if (!publicId) return
  detailState.value = { ...detailState.value, [publicId]: 'idle' }
  detailCache.value.delete(publicId)
  trackInteraction('showcase_detail_retry', { source: 'showcase', has_public_id: true })
  void loadCaseDetail(publicId)
}

function formatDate(value: string): string {
  if (!value) return ''
  return new Intl.DateTimeFormat(locale.value || undefined, { month: 'short', day: 'numeric' }).format(new Date(value))
}

function caseDetail(item: PublicCase): PublicCase {
  return detailCache.value.get(item.public_id) || item
}

function statusLabel(status: PublicCaseStatus): string {
  return t(`showcase.caseStatus.${status}`)
}

function modeLabel(mode: PublicWorkflowMode): string {
  return t(`showcase.mode.${mode}`)
}

function observeCaseCards() {
  if (typeof IntersectionObserver === 'undefined') return
  if (!impressionObserver) {
    impressionObserver = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue
        const publicId = (entry.target as HTMLElement).dataset.casePublicId
        if (!publicId || impressionTracker.has(publicId)) continue
        impressionTracker.add(publicId)
        trackInteraction('showcase_case_impression', { source: 'showcase' })
      }
    }, { threshold: 0.5 })
  }
  const cards = document.querySelectorAll<HTMLElement>('.case-card[data-case-public-id]')
  cards.forEach(card => impressionObserver!.observe(card))
}

onMounted(async () => {
  restoreQuery()
  queryReady = true
  trackInteraction('showcase_view', { source: 'showcase' })
  await loadCases()
  await nextTick()
  observeCaseCards()
  // SH-06: restore focus to the last-clicked case card when returning from replay.
  const lastCardId = sessionStorage.getItem('showcase:last-card')
  if (lastCardId) {
    sessionStorage.removeItem('showcase:last-card')
    const card = document.querySelector<HTMLElement>(`.case-card[data-case-public-id="${CSS.escape(lastCardId)}"] a`)
    card?.focus()
  }
})

onUnmounted(() => {
  listAbortController?.abort()
  loadMoreAbortController?.abort()
  detailAbortControllers.forEach(controller => controller.abort())
  detailAbortControllers.clear()
  impressionObserver?.disconnect()
  impressionObserver = null
  impressionTracker.clear()
})

watch(filteredCases, async () => {
  await nextTick()
  observeCaseCards()
})
</script>

<template>
  <div class="showcase-v2 showcase-studio">
    <!-- Soft editorial backdrop: neutral paper wash, four drifting colour
         fields, a slowly moving grain layer and faint static contour rings.
         All motion is transform/opacity only and sits behind content. -->
    <div class="showcase-atmosphere" aria-hidden="true">
      <span class="showcase-aura showcase-aura-warm" />
      <span class="showcase-aura showcase-aura-gold" />
      <span class="showcase-aura showcase-aura-pine" />
      <span class="showcase-aura showcase-aura-plum" />
      <span class="showcase-engraving showcase-engraving-top" />
      <span class="showcase-engraving showcase-engraving-bottom" />
    </div>

    <a href="#cases" class="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-modal focus:rounded-lg focus:bg-[color:var(--studio-ink)] focus:px-4 focus:py-3 focus:text-sm focus:font-semibold focus:text-[color:var(--studio-canvas)]">{{ t('common.skipToContent') }}</a>

    <!-- Top bar -->
    <nav class="showcase-nav">
      <div class="showcase-nav-inner">
        <button type="button" class="showcase-brand group" @click="router.push({ name: 'showcase' })">
          <span class="showcase-brand-mark" aria-hidden="true">
            <BrandMark />
          </span>
          <span class="min-w-0 text-left">
            <span class="showcase-brand-name block">{{ t('showcase.title') }}</span>
            <span class="showcase-brand-sub block">{{ t('showcase.navShowcase') }}</span>
          </span>
        </button>
        <div class="flex items-center gap-2">
          <a href="#platform" class="showcase-nav-link">{{ t('showcase.navPlatform') }}</a>
          <a href="#channels" class="showcase-nav-link">{{ t('showcase.navChannels') }}</a>
          <a href="#studio-tour" class="showcase-nav-link">{{ t('showcase.navTour') }}</a>
          <a href="#cases" class="showcase-nav-link">{{ t('showcase.navCases') }}</a>
          <span class="hidden sm:inline-flex">
            <button type="button" class="studio-btn studio-btn-primary studio-btn-sm" @click="goCreate('nav')">
              {{ t('showcase.startCreating') }}
              <AppIcon name="ArrowRight" size="xs" variant="white" aria-hidden="true" />
            </button>
          </span>
          <span class="hidden sm:inline-flex"><LanguageSwitcher /></span>
          <span class="inline-flex sm:hidden"><LanguageSwitcher compact /></span>
          <PalettePicker compact />
          <ThemeToggle binary />
        </div>
      </div>
    </nav>

    <main id="main-content" class="showcase-main">
      <!-- Magazine cover hero -->
      <section v-motion-pause v-pointer-glow class="hero-stage studio-rise" aria-labelledby="showcase-title">
        <span class="pointer-glow-layer hero-pointer-glow" aria-hidden="true" />
        <span class="hero-stage-glow" aria-hidden="true" />
        <span class="hero-stage-glow hero-stage-glow-gold" aria-hidden="true" />
        <span class="hero-stage-glow hero-stage-glow-pine" aria-hidden="true" />
        <span class="hero-stage-glow hero-stage-glow-plum" aria-hidden="true" />
        <span class="hero-stage-rule studio-rule-draw" style="--studio-delay: 240ms" aria-hidden="true" />
        <div class="hero-copy">
          <p class="hero-tag hero-enter" style="--hero-delay: 60ms">
            <span class="hero-tag-dot" aria-hidden="true" />
            {{ t('showcase.heroTagline') }}
          </p>
          <h1 id="showcase-title" class="hero-title studio-display">
            <span class="hero-title-line">{{ t('showcase.heroTitleA') }}</span>
            <span class="hero-title-line">{{ t('showcase.heroTitleB') }}</span>
            <span class="hero-title-line hero-title-accent">{{ t('showcase.heroTitleC') }}</span>
          </h1>
          <p class="hero-desc hero-enter" style="--hero-delay: 280ms">{{ t('showcase.heroDesc') }}</p>
          <div class="hero-actions hero-enter" style="--hero-delay: 360ms">
            <button type="button" class="studio-btn studio-btn-primary studio-btn-lg" @click="goCreate('hero')">
              {{ t('showcase.startCreating') }}
              <AppIcon name="ArrowRight" size="sm" variant="white" aria-hidden="true" />
            </button>
            <a href="#cases" class="studio-btn studio-btn-stage-line studio-btn-lg">
              {{ t('showcase.browseCases') }}
              <AppIcon name="ArrowRight" size="sm" variant="white" class="rotate-90" aria-hidden="true" />
            </a>
          </div>
          <p class="hero-proof hero-enter" style="--hero-delay: 440ms">
            <AppIcon name="CheckCircle" size="xs" variant="cyan" aria-hidden="true" />
            {{ t('showcase.heroProof') }}
          </p>
        </div>

        <div v-if="featuredCase" class="hero-case-wrap hero-enter" style="--hero-delay: 260ms">
          <div class="hero-case-backplate" aria-hidden="true" />
          <article class="hero-case-card" data-case-public-id="hero-featured">
            <header class="flex items-center justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <span class="hero-case-index">01</span>
                <span class="hero-case-label">{{ t('showcase.featuredCaseBadge') }}</span>
              </div>
              <AppIcon name="Sparkles" size="md" variant="pink" aria-hidden="true" />
            </header>
            <h2 class="hero-case-title">{{ caseDetail(featuredCase).title }}</h2>
            <div class="hero-case-meta">
              <span class="case-mode">{{ modeLabel(featuredCase.workflow_mode) }}</span>
              <span
                class="case-status"
                :class="featuredCase.status === 'completed' ? 'case-status-complete' : featuredCase.status === 'attention' ? 'case-status-attention' : 'case-status-live'"
              >{{ statusLabel(featuredCase.status) }}</span>
              <span class="text-[11px] text-[color:var(--studio-muted)]">{{ t('showcase.caseUpdated', { date: formatDate(featuredCase.updated_at) }) }}</span>
            </div>
            <p v-if="caseDetail(featuredCase).result_preview.topic" class="hero-case-topic">
              <span>{{ t('showcase.detail.topic') }}</span>
              <strong>{{ caseDetail(featuredCase).result_preview.topic }}</strong>
            </p>
            <div class="hero-case-track" aria-hidden="true">
              <span v-for="n in 5" :key="n" :class="n <= 4 ? 'hero-case-track-on' : ''" />
            </div>
            <a
              :href="replayHref(featuredCase.public_id)"
              class="studio-btn studio-btn-ink w-full"
              @click.prevent="openFeaturedReplay(featuredCase.public_id)"
            >
              {{ t('showcase.featuredOpenReplay') }}
              <AppIcon name="ArrowRight" size="sm" variant="white" aria-hidden="true" />
            </a>
          </article>
        </div>
      </section>

      <!-- Capability index strip: a single compositor-only marquee on desktop
           (pauses on hover and whenever offscreen via v-motion-pause). Mobile
           and reduced-motion users get the native horizontally scrollable
           index instead. -->
      <div v-motion-pause class="showcase-rail" aria-hidden="true">
        <div class="rail-track">
          <div v-for="copy in 2" :key="copy" class="rail-copy">
            <span v-for="(badge, index) in marqueeBadges" :key="badge" class="rail-item">
              <span class="rail-index">{{ String(index + 1).padStart(2, '0') }}</span>
              {{ t(`replay.${badge}`) }}
            </span>
          </div>
        </div>
      </div>

      <!-- Personal Growth OS platform pillars -->
      <section id="platform" class="showcase-section" aria-labelledby="platform-heading">
        <div class="section-heading-row">
          <div class="min-w-0">
            <p class="studio-eyebrow">{{ t('showcase.platform.eyebrow') }}</p>
            <h2 id="platform-heading" class="section-title mt-2">{{ t('showcase.platform.title') }}</h2>
            <p class="guide-desc">{{ t('showcase.platform.description') }}</p>
          </div>
          <span class="section-index" aria-hidden="true">OS</span>
        </div>
        <div class="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <article v-for="(pillar, index) in platformPillars" :key="pillar" class="studio-card-soft p-5 space-y-2">
            <div class="flex items-center justify-between gap-2">
              <span class="studio-eyebrow text-[11px]">{{ t(`showcase.platform.pillars.${pillar}.tag`) }}</span>
              <span class="section-index" aria-hidden="true">0{{ index + 1 }}</span>
            </div>
            <h3 class="text-base font-semibold text-[var(--studio-ink)]">{{ t(`showcase.platform.pillars.${pillar}.title`) }}</h3>
            <p class="text-sm leading-relaxed text-[var(--studio-muted)]">{{ t(`showcase.platform.pillars.${pillar}.description`) }}</p>
          </article>
        </div>
      </section>

      <!-- Mainstream channel matrix: 8 platforms with dedicated marks -->
      <section id="channels" class="showcase-section" aria-labelledby="channels-heading">
        <div class="section-heading-row">
          <div class="min-w-0">
            <p class="studio-eyebrow">{{ t('showcase.channels.eyebrow') }}</p>
            <h2 id="channels-heading" class="section-title mt-2">{{ t('showcase.channels.title') }}</h2>
            <p class="guide-desc">{{ t('showcase.channels.description') }}</p>
          </div>
          <span class="section-index" aria-hidden="true">08</span>
        </div>
        <div class="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <article
            v-for="channel in primaryChannels"
            :key="channel"
            class="studio-card-soft flex h-full items-start gap-3 p-4"
          >
            <PlatformMark :platform="channel" size="md" />
            <div class="min-w-0 space-y-1">
                <h4 class="text-sm font-semibold text-[var(--studio-ink)]">
                  {{ t(`showcase.channels.items.${channel}.name`) }}
                </h4>
                <p class="text-xs leading-relaxed text-[var(--studio-muted)]">
                  {{ t(`showcase.channels.items.${channel}.format`) }}
                </p>
                <p class="text-[10px] font-semibold uppercase tracking-[0.08em] text-[var(--studio-accent-ink)]">
                  {{ t(`showcase.channels.items.${channel}.delivery`) }}
                </p>
            </div>
          </article>
        </div>
      </section>

      <!-- Workspace gallery: current internal operation surfaces, deterministic demo data -->
      <section id="workspace" v-reveal class="showcase-section" aria-labelledby="workspace-heading">
        <div class="section-heading-row">
          <div class="min-w-0">
            <p class="studio-eyebrow">{{ t('showcase.workspace.eyebrow') }}</p>
            <h2 id="workspace-heading" class="section-title mt-2">{{ t('showcase.workspace.title') }}</h2>
            <p class="guide-desc">{{ t('showcase.workspace.description') }}</p>
          </div>
          <span class="section-index" aria-hidden="true">UI</span>
        </div>
        <div class="mt-6 grid gap-4 lg:grid-cols-2">
          <figure
            v-for="(shot, index) in workspaceShots"
            :key="shot.key"
            class="workspace-shot studio-card-soft"
            :class="{ 'lg:col-span-2': index === 0 }"
          >
            <div class="workspace-shot-bar">
              <span class="workspace-shot-dots" aria-hidden="true"><i /><i /><i /></span>
              <span class="workspace-shot-route">{{ shot.route }}</span>
              <span class="studio-chip studio-chip-gold">{{ t('showcase.workspace.demoBadge') }}</span>
            </div>
            <div class="workspace-shot-view" :class="{ 'workspace-shot-view--wide': index === 0 }">
              <img
                :src="shot.image"
                :alt="t(`showcase.workspace.items.${shot.key}.alt`)"
                width="1440"
                height="1000"
                loading="lazy"
                decoding="async"
              />
            </div>
            <figcaption class="workspace-shot-caption">
              <h3 class="text-sm font-semibold text-[var(--studio-ink)]">
                {{ t(`showcase.workspace.items.${shot.key}.title`) }}
              </h3>
              <p class="mt-1 text-xs leading-relaxed text-[var(--studio-muted)]">
                {{ t(`showcase.workspace.items.${shot.key}.description`) }}
              </p>
            </figcaption>
          </figure>
        </div>
        <p class="mt-4 text-xs leading-relaxed text-[var(--studio-muted)]">
          {{ t('showcase.workspace.disclaimer') }}
        </p>
      </section>

      <!-- Signature feature tour: interactive six-stage pipeline -->
      <WorkflowTheatre />

      <!-- Featured dossier -->
      <section v-if="featuredCase" class="showcase-section" aria-labelledby="featured-heading">
        <div class="section-heading-row">
          <div>
            <p class="studio-eyebrow">{{ t('showcase.featuredLabel') }}</p>
            <h2 id="featured-heading" class="section-title mt-2">{{ caseDetail(featuredCase).title }}</h2>
          </div>
          <span class="section-index" aria-hidden="true">02</span>
        </div>

        <div v-spotlight class="featured-dossier studio-card">
          <div class="featured-side">
            <p class="featured-side-label">{{ t('showcase.resultEvidence') }}</p>
            <h3 class="featured-side-title">{{ caseDetail(featuredCase).title }}</h3>
            <p class="featured-side-copy">{{ caseDetail(featuredCase).summary }}</p>
            <div class="featured-side-meta">
              <span class="case-status case-status-complete">{{ statusLabel(featuredCase.status) }}</span>
              <span class="case-mode">{{ modeLabel(featuredCase.workflow_mode) }}</span>
              <span>{{ t('showcase.caseUpdated', { date: formatDate(featuredCase.updated_at) }) }}</span>
            </div>
            <div class="featured-side-foot">
              <a
                :href="replayHref(featuredCase.public_id)"
                class="studio-btn studio-btn-stage"
                @click.prevent="openFeaturedReplay(featuredCase.public_id)"
              >
                {{ t('showcase.caseReplay') }}
                <AppIcon name="ArrowRight" size="sm" variant="pink" aria-hidden="true" />
              </a>
            </div>
          </div>
          <div class="featured-result">
            <div v-if="detailState[featuredCase.public_id] === 'loading'" class="space-y-4" aria-busy="true">
              <div class="h-5 w-2/3 animate-pulse rounded-lg bg-[color:var(--studio-surface-soft)]" />
              <div class="h-24 animate-pulse rounded-xl bg-[color:var(--studio-surface-soft)]" />
            </div>
            <div
              v-else-if="detailState[featuredCase.public_id] === 'error'"
              class="flex flex-col items-center gap-3 rounded-xl bg-[color:var(--studio-plum-soft)] p-6 text-center"
              role="alert"
            >
              <p class="text-sm font-medium text-[color:var(--studio-plum-ink)]">{{ t('replay.publicDetailFailed') }}</p>
              <button type="button" class="studio-btn studio-btn-ink studio-btn-sm" @click="retryFeaturedDetail">{{ t('replay.detailRetry') }}</button>
            </div>
            <PublicReplayResult v-else :result="caseDetail(featuredCase).result || caseDetail(featuredCase).result_preview" compact />
          </div>
        </div>
      </section>

      <!-- Case library -->
      <section id="cases" class="showcase-section cases-section" aria-labelledby="cases-heading">
        <div class="section-heading-row">
          <div>
            <p class="studio-eyebrow">{{ t('showcase.sectionTitle') }}</p>
            <h2 id="cases-heading" class="section-title mt-2">{{ t('showcase.evidenceTitle') }}</h2>
            <i18n-t keypath="showcase.caseCount" tag="p" class="section-count">
              <template #count><AnimatedCounter :value="resultCount" :duration="420" class="font-semibold text-[color:var(--studio-ink)]" /></template>
            </i18n-t>
          </div>
          <span class="section-index" aria-hidden="true">03</span>
        </div>

        <div class="case-toolbar studio-card">
          <label v-if="showSearch" class="case-search">
            <span class="sr-only">{{ t('showcase.searchPlaceholder') }}</span>
            <AppIcon name="Search" size="sm" variant="muted" class="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2" aria-hidden="true" />
            <input
              v-model="searchInput"
              type="search"
              class="studio-field !pl-10"
              :placeholder="t('showcase.searchPlaceholder')"
            />
          </label>
          <div class="filter-chips">
            <button
              v-for="chip in statusChips"
              :key="chip.value"
              type="button"
              class="filter-chip"
              :class="statusFilter === chip.value ? 'filter-chip-active' : ''"
              :aria-pressed="statusFilter === chip.value"
              @click="setStatusFilter(chip.value)"
            >{{ chip.label }}</button>
          </div>
          <div class="filter-selects">
            <label class="sr-only" for="showcase-mode-filter">{{ t('showcase.filterMode') }}</label>
            <select id="showcase-mode-filter" v-model="modeFilter" class="studio-field filter-select">
              <option value="all">{{ t('showcase.filterAll') }}</option>
              <option value="trend">{{ t('showcase.filterTrend') }}</option>
              <option value="brief">{{ t('showcase.filterBrief') }}</option>
            </select>
            <label class="sr-only" for="showcase-sort">{{ t('showcase.sortRecent') }}</label>
            <select id="showcase-sort" v-model="sortKey" class="studio-field filter-select">
              <option value="recent">{{ t('showcase.sortRecent') }}</option>
              <option value="title">{{ t('showcase.sortTitle') }}</option>
            </select>
          </div>
        </div>

        <ShowcaseSkeleton v-if="loading && !loaded" class="mt-5" />
        <ErrorState
          v-else-if="loadError && !loaded"
          class="mt-5"
          variant="api"
          :title="t('showcase.casesLoadFailed')"
          :message="t('showcase.casesLoadFailedDesc')"
          :retrying="retrying"
          hide-dismiss
          @retry="retryCases"
        />
        <div v-else-if="loaded && !cases.length" class="case-empty studio-card">
          <span class="case-empty-icon"><AppIcon name="Layers" size="lg" variant="pink" aria-hidden="true" /></span>
          <h3 class="case-empty-title">{{ t('showcase.noPublicCases') }}</h3>
          <p class="case-empty-copy">{{ t('showcase.noPublicCasesDesc') }}</p>
          <button type="button" class="studio-btn studio-btn-primary" @click="goCreate('empty')">{{ t('showcase.startCreating') }}</button>
        </div>
        <div v-else-if="loaded && !filteredCases.length" class="case-empty studio-card">
          <span class="case-empty-icon"><AppIcon name="SearchX" size="lg" variant="pink" aria-hidden="true" /></span>
          <h3 class="case-empty-title">{{ t('showcase.noResults') }}</h3>
          <button type="button" class="studio-btn studio-btn-line mt-4" @click="clearFilters">{{ t('showcase.resetFilters') }}</button>
        </div>
        <div v-else class="case-grid">
          <article
            v-for="(item, index) in filteredCases"
            :key="item.public_id"
            v-reveal="(index % 4) * 70"
            v-spotlight
            class="case-card studio-card studio-card-hover"
            :data-case-public-id="item.public_id"
          >
            <header class="case-card-top">
              <span class="case-mode">{{ modeLabel(item.workflow_mode) }}</span>
              <span
                class="case-status"
                :class="item.status === 'completed' ? 'case-status-complete' : item.status === 'attention' ? 'case-status-attention' : 'case-status-live'"
              >{{ statusLabel(item.status) }}</span>
            </header>
            <h3 class="case-card-title">{{ caseDetail(item).title }}</h3>
            <p class="case-card-summary">{{ caseDetail(item).summary }}</p>
            <div v-if="caseDetail(item).result_preview.topic" class="case-topic">
              <span class="case-topic-label">{{ t('showcase.detail.topic') }}</span>
              <p class="case-topic-text">{{ caseDetail(item).result_preview.topic }}</p>
            </div>
            <footer class="case-card-foot">
              <span class="case-date">{{ t('showcase.caseUpdated', { date: formatDate(item.updated_at) }) }}</span>
              <a
                :href="replayHref(item.public_id)"
                class="case-link"
                @click.prevent="openReplay(item.public_id)"
              >
                {{ t('showcase.caseReplay') }}
                <AppIcon name="ArrowRight" size="xs" variant="pink" class="transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
              </a>
            </footer>
          </article>
        </div>

        <div v-if="loaded && cases.length" class="mt-7 flex flex-col items-center gap-2.5" aria-live="polite">
          <button
            v-if="hasMoreCases"
            type="button"
            class="studio-btn studio-btn-line"
            :disabled="loadingMore"
            @click="loadMoreCases"
          >
            {{ loadingMore ? t('common.loadingState') : t('showcase.loadMore') }}
            <AppIcon name="ArrowRight" size="sm" variant="muted" class="rotate-90" aria-hidden="true" />
          </button>
          <p v-if="hasMoreCases && loadMoreError" class="flex items-center gap-2 text-xs text-[color:var(--studio-accent-ink)]" role="alert">
            <span>{{ t('showcase.loadMoreFailed') }}</span>
            <button type="button" class="min-h-11 rounded-lg px-3 font-semibold underline" @click="loadMoreCases">{{ t('common.retry') }}</button>
          </p>
          <p class="text-xs text-[color:var(--studio-muted)]">
            {{ hasMoreCases
              ? t('showcase.loadedCount', { loaded: cases.length, total: totalCases })
              : t('showcase.allLoaded', { total: totalCases }) }}
          </p>
        </div>
      </section>

      <!-- Showcase samples: six illustrative native deliverables across channels -->
      <section id="samples" v-reveal class="showcase-section" aria-labelledby="samples-heading">
        <div class="section-heading-row">
          <div class="min-w-0">
            <p class="studio-eyebrow">{{ t('showcase.samples.eyebrow') }}</p>
            <h2 id="samples-heading" class="section-title mt-2">{{ t('showcase.samples.title') }}</h2>
            <p class="guide-desc">{{ t('showcase.samples.description') }}</p>
          </div>
          <span class="section-index" aria-hidden="true">06</span>
        </div>
        <div class="mt-6 grid items-start gap-4 md:grid-cols-2 xl:grid-cols-3">
          <details
            v-for="(sample, index) in sampleCases"
            :key="sample.key"
            :open="index === 0"
            class="sample-case studio-card-soft"
          >
            <summary class="sample-case-summary">
              <span class="flex flex-wrap items-center gap-2">
                <PlatformMark :platform="sample.platform" size="sm" />
                <span class="studio-chip studio-chip-accent">{{ t(`showcase.samples.items.${sample.key}.channel`) }}</span>
                <span class="studio-chip">{{ t(`showcase.samples.items.${sample.key}.format`) }}</span>
              </span>
              <h3 class="text-base font-semibold leading-snug text-[var(--studio-ink)]">
                {{ t(`showcase.samples.items.${sample.key}.title`) }}
              </h3>
              <p class="text-xs leading-relaxed text-[var(--studio-muted)]">
                {{ t(`showcase.samples.items.${sample.key}.summary`) }}
              </p>
              <span class="sr-only">{{ t('showcase.samples.openDetail') }}</span>
              <span class="sample-case-marker" aria-hidden="true">+</span>
            </summary>
            <div class="sample-case-body">
              <div>
                <p class="studio-eyebrow text-[10px]">{{ t('showcase.samples.angleLabel') }}</p>
                <p class="mt-1 text-sm leading-relaxed text-[var(--studio-ink-soft)]">
                  {{ t(`showcase.samples.items.${sample.key}.angle`) }}
                </p>
              </div>
              <div class="mt-4">
                <p class="studio-eyebrow text-[10px]">{{ t('showcase.samples.pointsLabel') }}</p>
                <ol class="sample-case-points">
                  <li v-for="point in sample.points" :key="point" class="flex gap-2">
                    <span class="sample-case-bullet" aria-hidden="true">·</span>
                    <span>{{ t(`showcase.samples.items.${sample.key}.points.${point}`) }}</span>
                  </li>
                </ol>
              </div>
              <div class="sample-case-deliverable">
                <p class="studio-eyebrow text-[10px]">{{ t('showcase.samples.deliverableLabel') }}</p>
                <p class="mt-1 text-xs leading-relaxed text-[var(--studio-ink-soft)]">
                  {{ t(`showcase.samples.items.${sample.key}.deliverable`) }}
                </p>
              </div>
            </div>
          </details>
        </div>
        <div class="mt-5 flex flex-wrap items-center justify-between gap-3">
          <p class="max-w-3xl text-xs leading-relaxed text-[var(--studio-muted)]">
            {{ t('showcase.samples.disclaimer') }}
          </p>
          <button type="button" class="studio-btn studio-btn-primary studio-btn-sm" @click="goCreate('samples')">
            {{ t('showcase.samples.cta') }}
            <AppIcon name="ArrowRight" size="xs" variant="white" aria-hidden="true" />
          </button>
        </div>
      </section>

      <!-- Three signature creation modes, illustrated with CSS-only miniatures -->
      <FeatureGallery @start="goCreate('features')" />

      <!-- Method -->
      <section v-spotlight class="method-section studio-card" aria-labelledby="how-heading">
        <div v-reveal class="method-intro">
          <p class="studio-eyebrow">{{ t('showcase.heroTagline') }}</p>
          <h2 id="how-heading" class="method-title studio-display">{{ t('showcase.howItWorks') }}</h2>
          <p class="method-copy">{{ t('showcase.evidenceDesc') }}</p>
        </div>
        <div class="method-steps">
          <div v-for="(step, index) in ['scouting', 'creating', 'analyzing']" :key="step" v-reveal="index * 110" class="method-step">
            <span class="method-num">0{{ index + 1 }}</span>
            <h3 class="method-step-title">{{ t(`showcase.phase.${step}`) }}</h3>
            <p class="method-step-copy">{{ t(`showcase.steps.${step}`) }}</p>
          </div>
        </div>
      </section>

      <!-- Reading guide: native disclosure list keeps answers available without JS state -->
      <section id="public-guide" v-reveal class="guide-section" aria-labelledby="guide-heading">
        <div class="section-heading-row">
          <div class="min-w-0">
            <p class="studio-eyebrow">{{ t('showcase.guide.eyebrow') }}</p>
            <h2 id="guide-heading" class="section-title mt-2">{{ t('showcase.guide.title') }}</h2>
            <p class="guide-desc">{{ t('showcase.guide.description') }}</p>
          </div>
          <span class="section-index" aria-hidden="true">05</span>
        </div>
        <div class="guide-list studio-card">
          <details v-for="(item, index) in guideItems" :key="item" class="guide-item" :open="index === 0">
            <summary class="guide-question">
              <span class="guide-num" aria-hidden="true">0{{ index + 1 }}</span>
              <span class="guide-question-text">{{ t(`showcase.guide.items.${item}.question`) }}</span>
              <span class="guide-toggle" aria-hidden="true"><AppIcon name="Plus" size="sm" variant="muted" /></span>
            </summary>
            <p class="guide-answer">{{ t(`showcase.guide.items.${item}.answer`) }}</p>
          </details>
        </div>
      </section>
    </main>

    <footer class="showcase-footer">
      <span class="showcase-footer-mark" aria-hidden="true">✦</span>
      <span>{{ t('showcase.footer') }}</span>
    </footer>
  </div>
</template>

<style scoped>
.showcase-studio {
  position: relative;
  isolation: isolate;
  min-height: 100vh;
  overflow-x: clip;
  background: var(--studio-canvas);
  color: var(--studio-ink);
}

/* Full-viewport atmosphere stays behind content and travels gently with the
   page. A neutral ivory / graphite paper base carries expressive but soft
   watercolour fields (coral, saffron, teal, plum) — colour without sepia. */
.showcase-atmosphere {
  position: fixed;
  inset: 0;
  z-index: -2;
  overflow: hidden;
  pointer-events: none;
  background-color: var(--studio-canvas);
  background-image:
    radial-gradient(64rem 42rem at 100% -6%, rgba(var(--studio-accent-rgb), 0.11), transparent 64%),
    radial-gradient(50rem 38rem at -8% 2%, rgba(var(--studio-gold-rgb), 0.11), transparent 68%),
    radial-gradient(56rem 42rem at 106% 76%, rgba(var(--studio-pine-rgb), 0.09), transparent 70%),
    radial-gradient(46rem 38rem at 10% 98%, rgba(var(--studio-plum-rgb), 0.08), transparent 72%);
}

html.dark .showcase-atmosphere {
  background-image:
    radial-gradient(68rem 44rem at 100% -6%, rgba(var(--studio-accent-rgb), 0.14), transparent 64%),
    radial-gradient(52rem 40rem at -8% 2%, rgba(var(--studio-gold-rgb), 0.11), transparent 68%),
    radial-gradient(58rem 44rem at 106% 76%, rgba(var(--studio-pine-rgb), 0.12), transparent 70%),
    radial-gradient(48rem 40rem at 10% 98%, rgba(var(--studio-plum-rgb), 0.1), transparent 72%);
}

.showcase-atmosphere::after {
  content: '';
  position: absolute;
  inset: -24px;
  pointer-events: none;
  background-image: radial-gradient(rgba(var(--studio-ink-rgb), 0.065) 0.7px, transparent 0.9px);
  background-size: 22px 22px;
  -webkit-mask-image: linear-gradient(180deg, rgba(0, 0, 0, 0.85), rgba(0, 0, 0, 0.42) 46%, rgba(0, 0, 0, 0.24) 76%, transparent);
  mask-image: linear-gradient(180deg, rgba(0, 0, 0, 0.85), rgba(0, 0, 0, 0.42) 46%, rgba(0, 0, 0, 0.24) 76%, transparent);
  will-change: transform;
  animation: showcase-grain-drift 28s linear infinite;
}

html.dark .showcase-atmosphere::after {
  background-image: radial-gradient(rgba(var(--studio-ink-rgb), 0.075) 0.7px, transparent 0.9px);
}

.showcase-aura {
  position: absolute;
  border-radius: 999px;
  will-change: transform, opacity;
}

.showcase-aura-warm {
  right: -14rem;
  top: -20rem;
  width: 46rem;
  height: 46rem;
  background: radial-gradient(circle at 46% 48%, rgba(var(--studio-accent-rgb), 0.3), rgba(var(--studio-accent-rgb), 0.11) 40%, transparent 72%);
  animation: showcase-aura-warm-drift 22s ease-in-out infinite;
}

.showcase-aura-gold {
  left: -12rem;
  top: -2rem;
  width: 32rem;
  height: 32rem;
  background: radial-gradient(circle, rgba(var(--studio-gold-rgb), 0.27), rgba(var(--studio-gold-rgb), 0.09) 42%, transparent 72%);
  animation: showcase-aura-gold-drift 25s ease-in-out infinite;
}

.showcase-aura-pine {
  right: -14rem;
  bottom: -17rem;
  width: 40rem;
  height: 40rem;
  background: radial-gradient(circle, rgba(var(--studio-pine-rgb), 0.24), rgba(var(--studio-pine-rgb), 0.075) 42%, transparent 72%);
  animation: showcase-aura-pine-drift 28s ease-in-out infinite;
}

.showcase-aura-plum {
  left: 18%;
  bottom: -20rem;
  width: 38rem;
  height: 38rem;
  background: radial-gradient(circle, rgba(var(--studio-plum-rgb), 0.24), rgba(var(--studio-plum-rgb), 0.075) 42%, transparent 72%);
  animation: showcase-aura-plum-drift 31s ease-in-out infinite;
}

html.dark .showcase-aura-warm {
  background: radial-gradient(circle at 46% 48%, rgba(var(--studio-accent-rgb), 0.24), rgba(var(--studio-accent-rgb), 0.09) 40%, transparent 72%);
}

html.dark .showcase-aura-gold {
  background: radial-gradient(circle, rgba(var(--studio-gold-rgb), 0.19), rgba(var(--studio-gold-rgb), 0.07) 42%, transparent 72%);
}

html.dark .showcase-aura-pine {
  background: radial-gradient(circle, rgba(var(--studio-pine-rgb), 0.21), rgba(var(--studio-pine-rgb), 0.075) 42%, transparent 72%);
}

html.dark .showcase-aura-plum {
  background: radial-gradient(circle, rgba(var(--studio-plum-rgb), 0.19), rgba(var(--studio-plum-rgb), 0.07) 42%, transparent 72%);
}

/* Quiet concentric contour rings — no sun-burst rays and no rotation. They
   read as a letterpress plate watermark rather than a moving spotlight. */
.showcase-engraving {
  position: absolute;
  border-radius: 50%;
  background-image: repeating-radial-gradient(circle, transparent 0 2.35rem, rgba(var(--studio-ink-rgb), 0.04) 2.35rem 2.4rem);
  -webkit-mask-image: radial-gradient(circle, transparent 0 32%, #000 39% 67%, transparent 75%);
  mask-image: radial-gradient(circle, transparent 0 32%, #000 39% 67%, transparent 75%);
}

.showcase-engraving-top {
  right: -12rem;
  top: -15rem;
  width: 56rem;
  height: 56rem;
  opacity: 0.55;
}

.showcase-engraving-bottom {
  left: -16rem;
  bottom: -17rem;
  width: 48rem;
  height: 48rem;
  opacity: 0.4;
}

html.dark .showcase-engraving {
  background-image: repeating-radial-gradient(circle, transparent 0 2.35rem, rgba(var(--studio-ink-rgb), 0.055) 2.35rem 2.4rem);
}

@keyframes showcase-aura-warm-drift {
  0%, 100% { opacity: 0.55; transform: translate3d(0, 0, 0) scale(1); }
  42% { opacity: 0.94; transform: translate3d(-2.4rem, 1.6rem, 0) scale(1.03); }
  72% { opacity: 0.62; transform: translate3d(0.6rem, 2.2rem, 0) scale(0.985); }
}

@keyframes showcase-aura-gold-drift {
  0%, 100% { opacity: 0.55; transform: translate3d(0, 0, 0) scale(1); }
  46% { opacity: 0.92; transform: translate3d(2rem, 1.3rem, 0) scale(1.035); }
  78% { opacity: 0.6; transform: translate3d(0.7rem, 1.9rem, 0) scale(0.98); }
}

@keyframes showcase-aura-pine-drift {
  0%, 100% { opacity: 0.52; transform: translate3d(0, 0, 0) scale(1); }
  46% { opacity: 0.92; transform: translate3d(-1.8rem, -1.2rem, 0) scale(1.04); }
  76% { opacity: 0.58; transform: translate3d(-0.5rem, -2rem, 0) scale(0.985); }
}

@keyframes showcase-aura-plum-drift {
  0%, 100% { opacity: 0.5; transform: translate3d(0, 0, 0) scale(1); }
  48% { opacity: 0.9; transform: translate3d(1.5rem, -1.7rem, 0) scale(1.04); }
  78% { opacity: 0.56; transform: translate3d(0.4rem, -2.3rem, 0) scale(0.985); }
}

@keyframes showcase-grain-drift {
  from { transform: translate3d(0, 0, 0); }
  to { transform: translate3d(22px, 22px, 0); }
}

/* A second, static contour ornament anchors the case-library half of the page.
   It is the root's only decorative pseudo and sits behind the content. */
.showcase-studio::after {
  content: '';
  position: absolute;
  left: -24rem;
  top: 82rem;
  z-index: -1;
  width: 52rem;
  height: 52rem;
  border-radius: 50%;
  pointer-events: none;
  background-image: repeating-radial-gradient(circle, transparent 0 2.7rem, rgba(var(--studio-ink-rgb), 0.038) 2.7rem 2.76rem);
  -webkit-mask-image: radial-gradient(circle, transparent 0 30%, #000 38% 68%, transparent 77%);
  mask-image: radial-gradient(circle, transparent 0 32%, #000 39% 67%, transparent 76%);
}

html.dark .showcase-studio::after {
  background-image: repeating-radial-gradient(circle, transparent 0 2.7rem, rgba(var(--studio-ink-rgb), 0.05) 2.7rem 2.76rem);
}

/* Navigation */
.showcase-nav {
  position: sticky;
  top: 0;
  z-index: 10;
  border-bottom: 1px solid var(--studio-line);
  background: var(--studio-canvas);
}

.showcase-nav-inner {
  display: flex;
  min-height: 4.5rem;
  width: 100%;
  max-width: 82rem;
  margin-inline: auto;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding: 0.65rem 1rem;
}

.showcase-nav-link {
  display: none;
  min-height: 2.75rem;
  align-items: center;
  border-radius: 10px;
  padding-inline: 0.65rem;
  color: var(--studio-muted);
  font-size: 0.78rem;
  font-weight: 650;
  line-height: 1.4;
  white-space: nowrap;
  transition: color 0.2s ease, background-color 0.2s ease;
}

.showcase-nav-link:hover {
  color: var(--studio-ink);
  background: var(--studio-surface-soft);
}

.showcase-nav-link:focus-visible {
  outline: 2px solid var(--studio-accent);
  outline-offset: 2px;
}

.showcase-brand {
  display: flex;
  min-height: 2.75rem;
  align-items: center;
  gap: 0.7rem;
  border-radius: 12px;
  text-align: left;
}

.showcase-brand-mark {
  display: inline-flex;
  width: 2.4rem;
  height: 2.4rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  background: var(--studio-accent-fill);
  box-shadow: 0 12px 24px -14px rgba(var(--studio-accent-rgb), 0.6);
  transition: transform 0.25s cubic-bezier(0.22, 1, 0.36, 1);
}

.showcase-brand:hover .showcase-brand-mark {
  transform: rotate(-5deg) scale(1.04);
}

.showcase-brand-name {
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: 0.98rem;
  font-weight: 700;
  letter-spacing: 0.01em;
  line-height: 1.35;
}

.showcase-brand-sub {
  color: var(--studio-muted);
  font-size: 10px;
  font-weight: 500;
  letter-spacing: 0.13em;
  line-height: 1.5;
}

.showcase-main {
  position: relative;
  z-index: 1;
  width: 100%;
  max-width: 82rem;
  margin-inline: auto;
  padding: clamp(1.25rem, 3vw, 2.4rem) 1rem clamp(3rem, 6vw, 5rem);
}

.hero-stage {
  position: relative;
  isolation: isolate;
  display: grid;
  gap: clamp(2rem, 4vw, 4rem);
  overflow: hidden;
  border: 1px solid var(--studio-stage-line);
  border-radius: clamp(24px, 3.5vw, 38px);
  background: var(--studio-stage);
  padding: clamp(1.5rem, 4.2vw, 3.75rem);
  color: var(--studio-stage-ink);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.1), var(--studio-shadow-lg);
}

.hero-stage::before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: -1;
  background-image:
    linear-gradient(rgba(var(--studio-ink-rgb), 0.04) 1px, transparent 1px),
    linear-gradient(90deg, rgba(var(--studio-ink-rgb), 0.04) 1px, transparent 1px);
  background-size: 48px 48px;
  -webkit-mask-image: linear-gradient(100deg, rgba(0, 0, 0, 0.9), transparent 68%);
  mask-image: linear-gradient(100deg, rgba(0, 0, 0, 0.9), transparent 68%);
}

.hero-stage::after {
  content: '';
  position: absolute;
  right: -8rem;
  bottom: -12rem;
  z-index: -1;
  width: 34rem;
  height: 34rem;
  border: 1px solid rgba(var(--studio-ink-rgb), 0.06);
  border-radius: 50%;
  box-shadow: 0 0 0 4rem rgba(var(--studio-ink-rgb), 0.022), 0 0 0 8rem rgba(var(--studio-ink-rgb), 0.014);
  pointer-events: none;
}

.hero-stage-glow {
  position: absolute;
  right: -6rem;
  top: -15rem;
  z-index: -1;
  width: 38rem;
  height: 38rem;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(var(--studio-accent-rgb), 0.24) 0%, rgba(var(--studio-accent-rgb), 0.08) 40%, transparent 70%);
  pointer-events: none;
  animation: hero-glow-drift 20s ease-in-out infinite;
  will-change: transform, opacity;
}

.hero-stage-glow-gold {
  left: -10rem;
  top: -11rem;
  right: auto;
  width: 32rem;
  height: 32rem;
  background: radial-gradient(circle, rgba(var(--studio-gold-rgb), 0.19), rgba(var(--studio-gold-rgb), 0.055) 44%, transparent 72%);
  animation: hero-glow-gold 24s ease-in-out infinite;
}

.hero-stage-glow-pine {
  right: -8rem;
  bottom: -18rem;
  top: auto;
  width: 36rem;
  height: 36rem;
  background: radial-gradient(circle, rgba(var(--studio-pine-rgb), 0.18), rgba(var(--studio-pine-rgb), 0.05) 44%, transparent 72%);
  animation: hero-glow-pine 27s ease-in-out infinite;
}

.hero-stage-glow-plum {
  left: 24%;
  bottom: -24rem;
  right: auto;
  top: auto;
  width: 34rem;
  height: 34rem;
  background: radial-gradient(circle, rgba(var(--studio-plum-rgb), 0.16), rgba(var(--studio-plum-rgb), 0.045) 44%, transparent 72%);
  animation: hero-glow-plum 30s ease-in-out infinite;
}

/* Fine-pointer ambient pearl that follows the cursor inside the hero. The
   directive only writes --pgx/--pgy; the pre-painted gradient moves via
   translate3d on the compositor. Touch/reduced-motion never activate it. */
.hero-stage .pointer-glow-layer {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: -1;
  width: 34rem;
  height: 34rem;
  margin: -17rem 0 0 -17rem;
  border-radius: 50%;
  pointer-events: none;
  background: radial-gradient(
    circle,
    rgba(var(--studio-ink-rgb), 0.1),
    rgba(var(--studio-accent-rgb), 0.08) 28%,
    rgba(var(--studio-gold-rgb), 0.05) 44%,
    rgba(var(--studio-pine-rgb), 0.04) 58%,
    transparent 72%
  );
  opacity: 0;
  transform: translate3d(var(--pgx, 0px), var(--pgy, 0px), 0);
  transition: opacity 0.45s ease;
}

.hero-stage.pointer-glow-active .pointer-glow-layer {
  opacity: 1;
  will-change: transform;
}

.hero-stage-rule {
  position: absolute;
  left: clamp(1.5rem, 4.2vw, 3.75rem);
  top: clamp(1.5rem, 4.2vw, 3.75rem);
  width: 2.8rem;
  height: 2px;
  background: var(--studio-accent);
}

.hero-copy {
  min-width: 0;
  padding-top: 1.5rem;
}

.hero-tag {
  display: inline-flex;
  align-items: center;
  gap: 0.55rem;
  margin: 0;
  color: var(--studio-accent-strong);
  font-size: 0.72rem;
  font-weight: 650;
  letter-spacing: 0.09em;
  line-height: 1.5;
}

.hero-tag-dot {
  position: relative;
  display: inline-block;
  width: 0.45rem;
  height: 0.45rem;
  flex: none;
  border-radius: 999px;
  background: var(--studio-accent);
}

.hero-tag-dot::after {
  content: '';
  position: absolute;
  inset: -0.22rem;
  border: 1px solid rgba(var(--studio-accent-rgb), 0.4);
  border-radius: inherit;
  animation: hero-tag-ring 2.8s cubic-bezier(0.22, 1, 0.36, 1) infinite;
}

.hero-title {
  margin-top: 1.25rem;
  max-width: 42rem;
  color: var(--studio-stage-ink);
  font-size: clamp(2.35rem, 4.2vw, 4.1rem);
  letter-spacing: -0.045em;
  line-height: 1.14;
}

.hero-title-line {
  display: block;
  animation: hero-title-rise 0.72s cubic-bezier(0.16, 1, 0.3, 1) both;
}

.hero-title-line:nth-child(1) {
  animation-delay: 110ms;
}

.hero-title-line:nth-child(2) {
  animation-delay: 190ms;
}

.hero-title-line:nth-child(3) {
  animation-delay: 270ms;
}

.hero-title-accent {
  color: var(--studio-accent-strong);
}

.hero-desc {
  margin-top: 1.35rem;
  max-width: 34rem;
  color: var(--studio-stage-muted);
  font-size: 0.95rem;
  line-height: 1.9;
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.65rem;
  margin-top: 1.9rem;
}

.hero-proof {
  display: flex;
  align-items: flex-start;
  gap: 0.45rem;
  margin-top: 1.15rem;
  color: var(--studio-stage-muted);
  font-size: 0.75rem;
  line-height: 1.65;
}

.hero-case-wrap {
  position: relative;
  min-width: 0;
  max-width: 27rem;
  width: 100%;
  justify-self: center;
}

.hero-case-backplate {
  position: absolute;
  inset: 0.6rem -0.6rem -0.6rem 0.6rem;
  border: 1px solid rgba(var(--studio-ink-rgb), 0.16);
  border-radius: 24px;
  transform: rotate(2.6deg);
  pointer-events: none;
  animation: hero-backplate-float 7.5s ease-in-out infinite;
}

.hero-case-card {
  position: relative;
  border: 1px solid var(--studio-line);
  border-radius: 24px;
  background: var(--studio-surface-raised);
  padding: clamp(1.15rem, 2.1vw, 1.65rem);
  color: var(--studio-ink);
  box-shadow: 0 30px 54px -26px rgba(var(--studio-shadow-rgb), 0.34);
  transform: rotate(-0.9deg);
  transition: transform 0.5s cubic-bezier(0.16, 1, 0.3, 1);
}

html.dark .hero-case-card {
  border-color: var(--studio-line-strong);
  box-shadow: 0 32px 60px -24px rgba(var(--studio-shadow-rgb), 0.72), inset 0 1px 0 rgba(255, 255, 255, 0.08);
}

.hero-case-card .studio-btn-ink :deep(svg) {
  color: currentColor !important;
}

.hero-case-wrap:hover .hero-case-card {
  transform: rotate(0deg) translateY(-4px);
}

.hero-enter {
  animation: hero-enter-rise 0.76s cubic-bezier(0.16, 1, 0.3, 1) both;
  animation-delay: var(--hero-delay, 0ms);
}

@keyframes hero-glow-drift {
  0%, 100% {
    opacity: 0.78;
    transform: translate3d(0, 0, 0) scale(1);
  }
  50% {
    opacity: 0.96;
    transform: translate3d(-1.6%, 1.8%, 0) scale(1.035);
  }
}

@keyframes hero-glow-gold {
  0%, 100% { opacity: 0.58; transform: translate3d(0, 0, 0) scale(1); }
  50% { opacity: 0.9; transform: translate3d(1.4rem, 1rem, 0) scale(1.035); }
}

@keyframes hero-glow-pine {
  0%, 100% { opacity: 0.55; transform: translate3d(0, 0, 0) scale(1); }
  48% { opacity: 0.9; transform: translate3d(-1.3rem, -1.1rem, 0) scale(1.04); }
}

@keyframes hero-glow-plum {
  0%, 100% { opacity: 0.52; transform: translate3d(0, 0, 0) scale(1); }
  52% { opacity: 0.88; transform: translate3d(1.2rem, -0.9rem, 0) scale(1.03); }
}

@keyframes hero-tag-ring {
  0% {
    opacity: 0.72;
    transform: scale(1);
  }
  72%, 100% {
    opacity: 0;
    transform: scale(2.35);
  }
}

@keyframes hero-backplate-float {
  0%, 100% {
    transform: rotate(2.1deg) translate3d(0, -3px, 0);
  }
  50% {
    transform: rotate(3.15deg) translate3d(0, 4px, 0);
  }
}

@keyframes hero-enter-rise {
  from {
    opacity: 0;
    transform: translate3d(0, 16px, 0);
  }
  to {
    opacity: 1;
    transform: translate3d(0, 0, 0);
  }
}

@keyframes hero-title-rise {
  from {
    opacity: 0;
    transform: translate3d(0, 0.6em, 0);
  }
  to {
    opacity: 1;
    transform: translate3d(0, 0, 0);
  }
}

.hero-stage.motion-paused .hero-stage-glow,
.hero-stage.motion-paused .hero-tag-dot::after,
.hero-stage.motion-paused .hero-case-backplate {
  animation-play-state: paused;
}

.hero-case-index {
  font-family: var(--studio-font-display);
  font-size: 1.5rem;
  font-weight: 700;
  font-style: italic;
  line-height: 1;
  color: var(--studio-accent-strong);
}

.hero-case-label {
  color: var(--studio-muted);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.15em;
  text-transform: uppercase;
}

.hero-case-title {
  margin-top: 1.1rem;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: clamp(1.35rem, 2.2vw, 1.8rem);
  font-weight: 700;
  letter-spacing: -0.025em;
  line-height: 1.36;
  text-wrap: balance;
}

.hero-case-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.45rem;
  margin-top: 0.85rem;
}

.hero-case-topic {
  display: flex;
  flex-direction: column;
  gap: 0.15rem;
  margin-top: 1.15rem;
  border-left: 2px solid var(--studio-accent);
  border-radius: 0 10px 10px 0;
  background: var(--studio-surface-soft);
  padding: 0.6rem 0.75rem;
  color: var(--studio-ink-soft);
  font-size: 0.75rem;
  line-height: 1.6;
}

.hero-case-topic span {
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.06em;
  opacity: 0.7;
}

.hero-case-topic strong {
  color: var(--studio-ink);
  font-weight: 650;
}

.hero-case-track {
  display: flex;
  gap: 0.35rem;
  margin: 1.15rem 0 1.05rem;
}

.hero-case-track span {
  height: 3px;
  flex: 1;
  border-radius: 999px;
  background: rgba(var(--studio-ink-rgb), 0.14);
}

.hero-case-track .hero-case-track-on {
  background: var(--studio-accent-fill);
}

html.dark .hero-case-track .hero-case-track-on {
  background: var(--studio-accent);
}

/* Capability strip */
.showcase-rail {
  display: flex;
  position: relative;
  overflow: hidden;
  margin-top: 1.9rem;
  border-top: 1px solid var(--studio-line);
  border-bottom: 1px solid var(--studio-line);
  padding: 0.85rem 0;
  -webkit-mask-image: linear-gradient(to right, transparent, #000 7%, #000 93%, transparent);
  mask-image: linear-gradient(to right, transparent, #000 7%, #000 93%, transparent);
  scrollbar-width: none;
}

.showcase-rail::-webkit-scrollbar {
  display: none;
}

.rail-track {
  display: flex;
  width: max-content;
  flex: none;
  animation: rail-marquee 46s linear infinite;
  will-change: transform;
}

.rail-copy {
  display: flex;
  flex: none;
  align-items: center;
}

.showcase-rail:hover .rail-track,
.showcase-rail.motion-paused .rail-track {
  animation-play-state: paused;
}

@keyframes rail-marquee {
  from { transform: translate3d(0, 0, 0); }
  to { transform: translate3d(-50%, 0, 0); }
}

.rail-item {
  display: inline-flex;
  flex: none;
  align-items: baseline;
  gap: 0.6rem;
  padding: 0 1.35rem;
  border-right: 1px solid var(--studio-line);
  color: var(--studio-ink-soft);
  font-family: var(--studio-font-display);
  font-size: 0.85rem;
  font-weight: 600;
  white-space: nowrap;
}

.rail-index {
  color: var(--studio-accent);
  font-family: var(--studio-font-sans);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.08em;
}

/* Shared section chrome */
.showcase-section {
  margin-top: clamp(3.5rem, 7vw, 6.2rem);
  scroll-margin-top: 5.5rem;
}

.section-heading-row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1.25rem;
}

.section-title {
  max-width: 44rem;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: clamp(1.75rem, 3.2vw, 2.6rem);
  font-weight: 700;
  letter-spacing: -0.03em;
  line-height: 1.24;
  text-wrap: balance;
}

.section-count {
  margin-top: 0.6rem;
  color: var(--studio-muted);
  font-size: 0.8rem;
  line-height: 1.6;
}

.section-index {
  flex: none;
  color: transparent;
  font-family: var(--studio-font-display);
  font-size: clamp(3rem, 6vw, 5rem);
  font-weight: 700;
  font-style: italic;
  letter-spacing: -0.05em;
  line-height: 0.9;
  -webkit-text-stroke: 1px var(--studio-line-strong);
  user-select: none;
}

.case-mode {
  display: inline-flex;
  align-items: center;
  border: 1px solid var(--studio-line);
  border-radius: 999px;
  background: var(--studio-surface-soft);
  padding: 0.2rem 0.55rem;
  color: var(--studio-ink-soft);
  font-size: 10px;
  font-weight: 600;
  line-height: 1.5;
  white-space: nowrap;
}

.case-status {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  border-radius: 999px;
  padding: 0.2rem 0.55rem;
  font-size: 10px;
  font-weight: 650;
  line-height: 1.5;
  white-space: nowrap;
}

.case-status::before {
  content: '';
  width: 0.3rem;
  height: 0.3rem;
  border-radius: 999px;
  background: currentColor;
}

.case-status-complete {
  background: var(--studio-pine-soft);
  color: var(--studio-pine-ink);
}

.case-status-live {
  background: var(--studio-gold-soft);
  color: var(--studio-gold-ink);
}

.case-status-attention {
  background: var(--studio-accent-soft);
  color: var(--studio-accent-ink);
}

/* Featured dossier */
.featured-dossier {
  display: grid;
  overflow: hidden;
  margin-top: 1.75rem;
}

.featured-side {
  position: relative;
  display: flex;
  flex-direction: column;
  background: var(--studio-stage);
  padding: clamp(1.5rem, 3.2vw, 2.5rem);
  color: var(--studio-stage-ink);
}

.featured-side::after {
  content: '✎';
  position: absolute;
  right: 1.7rem;
  bottom: 1rem;
  color: rgba(var(--studio-ink-rgb), 0.06);
  font-family: var(--studio-font-display);
  font-size: 7rem;
  line-height: 1;
  pointer-events: none;
}

.featured-side-label {
  color: var(--studio-accent-strong);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}

.featured-side-title {
  margin-top: 0.9rem;
  color: var(--studio-stage-ink);
  font-family: var(--studio-font-display);
  font-size: clamp(1.5rem, 2.6vw, 2.15rem);
  font-weight: 700;
  letter-spacing: -0.025em;
  line-height: 1.3;
  text-wrap: balance;
}

.featured-side-copy {
  margin-top: 0.85rem;
  max-width: 30rem;
  color: var(--studio-stage-muted);
  font-size: 0.84rem;
  line-height: 1.85;
}

.featured-side-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.45rem;
  margin-top: 1.25rem;
  color: var(--studio-stage-muted);
  font-size: 11px;
}

.featured-side-meta .case-mode {
  border-color: var(--studio-stage-line);
  background: rgba(255, 255, 255, 0.06);
  color: var(--studio-stage-muted);
}

.featured-side-foot {
  margin-top: auto;
  padding-top: 2rem;
}

.featured-result {
  min-width: 0;
  background: var(--studio-surface);
  padding: clamp(1.25rem, 3.2vw, 2.3rem);
}

/* Case library */
.cases-section {
  scroll-margin-top: 6rem;
}

.case-toolbar {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  margin-top: 1.4rem;
  border-radius: 18px;
  padding: 0.8rem;
}

.case-search {
  position: relative;
  display: block;
  min-width: 0;
  flex: 1 1 15rem;
}

.filter-chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
}

.filter-chip {
  display: inline-flex;
  min-height: 2.75rem;
  align-items: center;
  border: 1px solid var(--studio-line);
  border-radius: 999px;
  background: var(--studio-surface);
  padding: 0.35rem 0.95rem;
  color: var(--studio-muted);
  font-size: 0.76rem;
  font-weight: 600;
  line-height: 1.4;
  transition: background-color 0.2s ease, border-color 0.2s ease, color 0.2s ease;
}

.filter-chip:hover {
  border-color: var(--studio-line-strong);
  color: var(--studio-ink);
}

.filter-chip-active,
.filter-chip-active:hover {
  border-color: var(--studio-ink);
  background: var(--studio-ink);
  color: var(--studio-canvas);
}

.filter-selects {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.filter-select {
  width: auto;
  min-height: 2.75rem;
  padding: 0.45rem 2rem 0.45rem 0.75rem;
  font-size: 0.75rem;
}

.case-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 1rem;
  margin-top: 1.15rem;
}

.case-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
  border-radius: 20px;
  padding: clamp(1.1rem, 2vw, 1.5rem);
  content-visibility: auto;
  contain-intrinsic-size: auto 310px;
  transition: transform 0.24s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.24s ease;
}

.case-card:hover {
  transform: translateY(-3px);
  border-color: var(--studio-line-strong);
}

.case-card-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.45rem;
}

.case-card-title {
  margin-top: 1.05rem;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: clamp(1.18rem, 1.8vw, 1.42rem);
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.4;
  text-wrap: balance;
}

.case-card-summary {
  margin-top: 0.7rem;
  display: -webkit-box;
  overflow: hidden;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  color: var(--studio-muted);
  font-size: 0.82rem;
  line-height: 1.85;
}

.case-topic {
  margin-top: 1rem;
  border-radius: 12px;
  background: var(--studio-surface-soft);
  padding: 0.65rem 0.75rem;
}

.case-topic-label {
  display: block;
  color: var(--studio-faint);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.08em;
  line-height: 1.5;
}

.case-topic-text {
  margin-top: 0.1rem;
  color: var(--studio-ink-soft);
  font-size: 0.76rem;
  font-weight: 600;
  line-height: 1.6;
}

.case-card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  margin-top: auto;
  padding-top: 1.3rem;
}

.case-date {
  color: var(--studio-faint);
  font-size: 11px;
  line-height: 1.5;
}

.case-link {
  display: inline-flex;
  min-height: 2.75rem;
  flex: none;
  align-items: center;
  gap: 0.35rem;
  border-radius: 999px;
  padding: 0 0.35rem;
  color: var(--studio-accent-ink);
  font-size: 0.76rem;
  font-weight: 650;
  line-height: 1.4;
  transition: gap 0.2s ease, color 0.2s ease;
}

.case-link:hover {
  gap: 0.6rem;
  color: var(--studio-accent);
}

.case-link :deep(svg) {
  color: currentColor !important;
}

.case-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  margin-top: 1.15rem;
  border-style: dashed;
  padding: 2.5rem 1.25rem;
  text-align: center;
}

.case-empty-icon {
  display: inline-flex;
  width: 3.35rem;
  height: 3.35rem;
  align-items: center;
  justify-content: center;
  border-radius: 16px;
  background: var(--studio-accent-soft);
}

.case-empty-title {
  margin-top: 0.9rem;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: 1.15rem;
  font-weight: 700;
}

.case-empty-copy {
  max-width: 28rem;
  margin: 0.4rem 0 1.1rem;
  color: var(--studio-muted);
  font-size: 0.82rem;
  line-height: 1.75;
}

/* Method */
.method-section {
  display: grid;
  gap: 2rem;
  margin-top: clamp(3.5rem, 7vw, 6rem);
  border-radius: 28px;
  padding: clamp(1.5rem, 4vw, 3rem);
  background: var(--studio-surface);
}

.method-intro {
  max-width: 31rem;
}

.method-title {
  margin-top: 0.8rem;
  font-size: clamp(2rem, 3.6vw, 3.1rem);
  letter-spacing: -0.04em;
}

.method-copy {
  margin-top: 0.9rem;
  color: var(--studio-muted);
  font-size: 0.86rem;
  line-height: 1.85;
}

.method-steps {
  display: grid;
  gap: 0;
}

.method-step {
  position: relative;
  border-top: 1px solid var(--studio-line);
  padding: 1.15rem 0 1.15rem 3rem;
}

.method-step:last-child {
  border-bottom: 1px solid var(--studio-line);
}

.method-num {
  position: absolute;
  left: 0;
  top: 1.15rem;
  color: var(--studio-accent);
  font-family: var(--studio-font-display);
  font-size: 1.1rem;
  font-weight: 700;
  font-style: italic;
  line-height: 1.4;
}

.method-step-title {
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: 1.12rem;
  font-weight: 700;
  line-height: 1.4;
}

.method-step-copy {
  margin-top: 0.3rem;
  color: var(--studio-muted);
  font-size: 0.8rem;
  line-height: 1.8;
}

/* Reading guide */
.guide-section {
  --guide-pad: clamp(1.1rem, 3vw, 1.75rem);
  margin-top: clamp(3.5rem, 7vw, 6rem);
  scroll-margin-top: 5.5rem;
}

.guide-desc {
  max-width: 42rem;
  margin-top: 0.7rem;
  color: var(--studio-muted);
  font-size: 0.86rem;
  line-height: 1.8;
}

.guide-list {
  overflow: hidden;
  margin-top: 1.6rem;
  border-radius: 24px;
}

.guide-item {
  border-bottom: 1px solid var(--studio-line);
  transition: background-color 0.2s ease;
}

.guide-item:last-child {
  border-bottom: 0;
}

.guide-item[open] {
  background:
    radial-gradient(60% 100% at 100% 0%, var(--studio-gold-soft), transparent 75%),
    var(--studio-surface);
}

.guide-question {
  display: flex;
  min-height: 3.75rem;
  align-items: center;
  gap: 0.9rem;
  cursor: pointer;
  list-style: none;
  padding: 1rem var(--guide-pad);
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: clamp(1rem, 1.5vw, 1.14rem);
  font-weight: 700;
  line-height: 1.5;
}

.guide-question::-webkit-details-marker {
  display: none;
}

.guide-question:hover {
  background: var(--studio-surface-soft);
}

.guide-question:focus-visible {
  outline: 2px solid var(--studio-accent);
  outline-offset: -3px;
}

.guide-num {
  flex: none;
  min-width: 1.6rem;
  color: var(--studio-gold-ink);
  font-family: var(--studio-font-display);
  font-size: 0.86rem;
  font-style: italic;
  font-weight: 700;
  line-height: 1.4;
}

.guide-question-text {
  min-width: 0;
  flex: 1;
}

.guide-toggle {
  display: inline-flex;
  width: 2.05rem;
  height: 2.05rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--studio-line);
  border-radius: 50%;
  transition: transform 0.25s cubic-bezier(0.22, 1, 0.36, 1), background-color 0.2s ease, border-color 0.2s ease;
}

.guide-toggle :deep(svg) {
  color: var(--studio-muted);
  transition: color 0.2s ease;
}

.guide-item[open] .guide-toggle {
  border-color: var(--studio-gold);
  background: var(--studio-gold-soft);
  transform: rotate(45deg);
}

.guide-item[open] .guide-toggle :deep(svg) {
  color: var(--studio-gold-ink);
}

.guide-answer {
  max-width: 60rem;
  margin: 0;
  padding: 0 var(--guide-pad) 1.4rem calc(var(--guide-pad) + 2.5rem);
  color: var(--studio-muted);
  font-size: 0.85rem;
  line-height: 1.9;
}

.showcase-footer {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.55rem;
  border-top: 1px solid var(--studio-line);
  padding: 2rem 1rem;
  color: var(--studio-muted);
  font-size: 0.75rem;
  line-height: 1.6;
  text-align: center;
}

.showcase-footer-mark {
  color: var(--studio-accent);
  font-size: 1rem;
}

@media (min-width: 640px) {
  .showcase-nav-inner {
    padding-inline: 1.5rem;
  }

  .showcase-main {
    padding-inline: 1.5rem;
  }

  .case-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .method-steps {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 1.25rem;
  }

  .method-step,
  .method-step:last-child {
    border: 0;
    border-top: 1px solid var(--studio-line);
    padding: 1.15rem 0 0;
  }

  .method-num {
    position: static;
    display: block;
    margin-bottom: 0.55rem;
  }
}

@media (min-width: 820px) {
  .showcase-nav-link {
    display: inline-flex;
  }
}

@media (min-width: 900px) {
  .case-toolbar {
    flex-direction: row;
    align-items: center;
    padding: 0.65rem 0.75rem;
  }

  .filter-chips {
    flex: none;
  }

  .filter-selects {
    margin-left: auto;
    flex: none;
  }
}

@media (min-width: 1024px) {
  .showcase-nav-inner {
    padding-inline: 2rem;
  }

  .showcase-main {
    padding-inline: 2rem;
  }

  .hero-stage {
    grid-template-columns: minmax(0, 1.12fr) minmax(0, 0.88fr);
    align-items: center;
    min-height: 35rem;
  }

  .hero-case-wrap {
    justify-self: end;
  }

  .featured-dossier {
    grid-template-columns: minmax(0, 0.8fr) minmax(0, 1.2fr);
  }

  .case-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .method-section {
    grid-template-columns: minmax(0, 0.72fr) minmax(0, 1.28fr);
    align-items: start;
    gap: clamp(2rem, 5vw, 4.5rem);
  }
}

@media (max-width: 639px) {
  .showcase-aura,
  .showcase-engraving,
  .showcase-atmosphere::after {
    animation: none;
    will-change: auto;
  }

  .showcase-aura {
    opacity: 0.68;
  }

  .hero-stage-glow {
    animation: none;
    will-change: auto;
    opacity: 0.78;
  }

  .showcase-aura-warm {
    right: -14rem;
    top: -12rem;
    width: 28rem;
    height: 28rem;
  }

  .showcase-aura-gold {
    left: -10rem;
    top: -1rem;
    width: 22rem;
    height: 22rem;
  }

  .showcase-aura-pine {
    right: -12rem;
    bottom: -12rem;
    width: 26rem;
    height: 26rem;
  }

  .showcase-aura-plum {
    left: -10rem;
    bottom: -14rem;
    width: 26rem;
    height: 26rem;
  }

  .showcase-engraving-top {
    right: -18rem;
    top: -18rem;
    width: 40rem;
    height: 40rem;
    opacity: 0.36;
  }

  .showcase-engraving-bottom,
  .showcase-studio::after {
    display: none;
  }

  .showcase-rail {
    overflow-x: auto;
    -webkit-mask-image: none;
    mask-image: none;
  }

  .rail-track {
    animation: none;
    will-change: auto;
  }

  .rail-copy:last-child {
    display: none;
  }

  .rail-item {
    padding-inline: 0.95rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  .hero-case-card,
  .hero-case-wrap:hover .hero-case-card,
  .case-card:hover,
  .showcase-brand:hover .showcase-brand-mark {
    transform: none !important;
    transition: none !important;
  }

  .guide-toggle {
    transition: none !important;
  }

  .hero-stage-glow,
  .hero-tag-dot::after,
  .hero-case-backplate,
  .hero-enter,
  .hero-title-line,
  .rail-track {
    animation: none !important;
  }

  .hero-enter,
  .hero-title-line {
    opacity: 1 !important;
    transform: none !important;
  }

  .hero-case-backplate {
    transform: rotate(2.6deg) !important;
  }

  .showcase-aura,
  .showcase-engraving {
    animation: none !important;
    will-change: auto;
  }

  .showcase-aura {
    opacity: 0.68;
  }

  .showcase-atmosphere::after {
    animation: none !important;
    will-change: auto;
  }

  .showcase-rail {
    overflow-x: auto;
    -webkit-mask-image: none;
    mask-image: none;
  }

  .rail-copy:last-child {
    display: none;
  }
}

/* Light theme: clean neutral sheet with subtle accents. */
html:not(.dark) .hero-stage {
  --studio-stage-ink: var(--studio-ink);
  --studio-stage-muted: var(--studio-muted);
  --studio-stage-line: var(--studio-line);
  border-color: var(--studio-line);
  background:
    radial-gradient(32rem 26rem at 95% -10%, rgba(var(--studio-accent-rgb), 0.1), transparent 70%),
    radial-gradient(26rem 22rem at 5% 108%, rgba(var(--studio-pine-rgb), 0.08), transparent 70%),
    linear-gradient(135deg, var(--studio-surface) 0%, var(--studio-surface-soft) 100%);
  color: var(--studio-ink);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.9), 0 32px 58px -40px rgba(var(--studio-shadow-rgb), 0.24);
}

html:not(.dark) .hero-stage::before {
  background-image:
    linear-gradient(rgba(var(--studio-ink-rgb), 0.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(var(--studio-ink-rgb), 0.05) 1px, transparent 1px);
}

html:not(.dark) .hero-stage::after {
  border-color: rgba(var(--studio-ink-rgb), 0.07);
  box-shadow: 0 0 0 4rem rgba(var(--studio-ink-rgb), 0.025), 0 0 0 8rem rgba(var(--studio-ink-rgb), 0.015);
}

html:not(.dark) .hero-stage-glow {
  background: radial-gradient(circle, rgba(var(--studio-accent-rgb), 0.14) 0%, rgba(var(--studio-accent-rgb), 0.05) 40%, transparent 70%);
}

html:not(.dark) .hero-stage-glow-gold {
  background: radial-gradient(circle, rgba(var(--studio-gold-rgb), 0.14), rgba(var(--studio-gold-rgb), 0.04) 44%, transparent 72%);
}

html:not(.dark) .hero-stage-glow-pine {
  background: radial-gradient(circle, rgba(var(--studio-pine-rgb), 0.14), rgba(var(--studio-pine-rgb), 0.04) 44%, transparent 72%);
}

html:not(.dark) .hero-stage-glow-plum {
  background: radial-gradient(circle, rgba(var(--studio-plum-rgb), 0.12), rgba(var(--studio-plum-rgb), 0.035) 44%, transparent 72%);
}

html:not(.dark) .hero-stage .pointer-glow-layer {
  background: radial-gradient(
    circle,
    rgba(var(--studio-accent-rgb), 0.14),
    rgba(var(--studio-gold-rgb), 0.1) 28%,
    rgba(var(--studio-pine-rgb), 0.08) 45%,
    rgba(var(--studio-plum-rgb), 0.05) 60%,
    transparent 74%
  );
}

html:not(.dark) .hero-stage-rule {
  background: var(--studio-accent);
}

html:not(.dark) .hero-tag {
  color: var(--studio-accent-ink);
}

html:not(.dark) .hero-tag-dot {
  background: var(--studio-accent);
}

html:not(.dark) .hero-tag-dot::after {
  border-color: rgba(var(--studio-accent-rgb), 0.36);
}

html:not(.dark) .hero-title-accent {
  color: var(--studio-accent-ink);
}

html:not(.dark) .hero-desc {
  color: var(--studio-ink-soft);
}

html:not(.dark) .hero-proof {
  color: var(--studio-muted);
}

html:not(.dark) .hero-proof :deep(svg) {
  color: var(--studio-pine) !important;
}

html:not(.dark) .hero-actions .studio-btn-stage-line {
  border-color: var(--studio-line-strong);
  background: rgba(var(--studio-surface-rgb), 0.85);
  color: var(--studio-ink);
}

html:not(.dark) .hero-actions .studio-btn-stage-line:hover {
  border-color: var(--studio-accent);
  background: #ffffff;
  color: var(--studio-accent-ink);
}

html:not(.dark) .hero-actions .studio-btn-stage-line :deep(svg) {
  color: currentColor !important;
}

html:not(.dark) .hero-case-backplate {
  border-color: var(--studio-line-strong);
}

html:not(.dark) .filter-chip-active,
html:not(.dark) .filter-chip-active:hover {
  border-color: rgba(var(--studio-accent-rgb), 0.32);
  background: var(--studio-accent-soft);
  color: var(--studio-accent-ink);
}

html.dark .filter-chip-active,
html.dark .filter-chip-active:hover {
  border-color: rgba(var(--studio-accent-rgb), 0.52);
  background: var(--studio-accent-soft);
  color: var(--studio-accent-ink);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.07);
}

html:not(.dark) .featured-side {
  --studio-stage-ink: var(--studio-ink);
  --studio-stage-muted: var(--studio-muted);
  border-right: 1px solid var(--studio-line);
  background:
    radial-gradient(20rem 18rem at 100% 100%, rgba(var(--studio-accent-rgb), 0.09), transparent 70%),
    linear-gradient(140deg, var(--studio-surface) 0%, var(--studio-surface-soft) 100%);
  color: var(--studio-ink);
}

html:not(.dark) .featured-side::after {
  color: rgba(var(--studio-ink-rgb), 0.05);
}

html:not(.dark) .featured-side-label {
  color: var(--studio-accent-ink);
}

html:not(.dark) .featured-side-title {
  color: var(--studio-ink);
}

html:not(.dark) .featured-side-copy,
html:not(.dark) .featured-side-meta {
  color: var(--studio-ink-soft);
}

html:not(.dark) .featured-side-meta .case-mode {
  border-color: var(--studio-line);
  background: rgba(var(--studio-surface-rgb), 0.8);
  color: var(--studio-ink-soft);
}

html:not(.dark) .featured-side-foot .studio-btn-stage {
  background: var(--studio-accent-fill);
  color: var(--studio-on-fill);
  box-shadow: 0 12px 24px -16px rgba(var(--studio-accent-rgb), 0.55);
}

html:not(.dark) .featured-side-foot .studio-btn-stage:hover {
  background: var(--studio-accent-fill-hover);
}

html:not(.dark) .featured-side-foot .studio-btn-stage :deep(svg) {
  color: var(--studio-on-fill) !important;
}

/* Showcase samples: native <details> cards expose structure without JS state. */
.sample-case {
  padding: 0;
  overflow: hidden;
}

.sample-case-summary {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
  padding: 1.1rem 2.6rem 1.1rem 1.2rem;
  cursor: pointer;
  list-style: none;
}

.sample-case-summary::-webkit-details-marker {
  display: none;
}

.sample-case-summary:focus-visible {
  outline: 2px solid var(--studio-accent);
  outline-offset: -3px;
  border-radius: 1.1rem;
}

.sample-case-marker {
  position: absolute;
  top: 1rem;
  right: 1rem;
  display: flex;
  width: 1.45rem;
  height: 1.45rem;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--studio-line-strong);
  border-radius: 999px;
  color: var(--studio-muted);
  font-size: 1rem;
  line-height: 1;
  transition: transform 0.2s ease, color 0.2s ease;
}

.sample-case[open] .sample-case-marker {
  transform: rotate(45deg);
  color: var(--studio-accent-ink);
}

.sample-case-body {
  padding: 0.2rem 1.2rem 1.2rem;
  border-top: 1px solid var(--studio-line);
}

.sample-case-points {
  margin: 0.55rem 0 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 0.5rem;
  font-size: 0.75rem;
  line-height: 1.65;
  color: var(--studio-ink-soft);
}

.sample-case-bullet {
  color: var(--studio-accent-ink);
  font-weight: 700;
}

.sample-case-deliverable {
  margin-top: 1rem;
  padding: 0.8rem 0.9rem;
  border-radius: 0.85rem;
  background: var(--studio-surface);
  border: 1px solid var(--studio-line);
}

/* Workspace gallery: framed operation screens with explicit demo labels. */
.workspace-shot {
  margin: 0;
  padding: 0;
  overflow: hidden;
}

.workspace-shot-bar {
  display: flex;
  align-items: center;
  gap: 0.7rem;
  padding: 0.6rem 0.9rem;
  border-bottom: 1px solid var(--studio-line);
  background: var(--studio-surface);
}

.workspace-shot-dots {
  display: inline-flex;
  gap: 0.32rem;
}

.workspace-shot-dots i {
  display: block;
  width: 0.48rem;
  height: 0.48rem;
  border-radius: 999px;
  background: var(--studio-line-strong);
}

.workspace-shot-dots i:nth-child(1) {
  background: #f08f83;
}

.workspace-shot-dots i:nth-child(2) {
  background: #f3ca80;
}

.workspace-shot-dots i:nth-child(3) {
  background: #83d9cc;
}

.workspace-shot-route {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.68rem;
  color: var(--studio-muted);
}

.workspace-shot-view {
  aspect-ratio: 16 / 10.5;
  overflow: hidden;
  background: #0b1220;
}

.workspace-shot-view--wide {
  aspect-ratio: 16 / 8.6;
}

.workspace-shot-view img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: top left;
}

.workspace-shot-caption {
  padding: 0.9rem 1rem 1rem;
}
</style>
