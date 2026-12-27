<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'
import { useWorkflowStore, useAuthStore, useRealtimeStore, useShortcutsStore, useAccountsStore } from '@/stores'
import { useBreakpoints } from '@/composables/useBreakpoints'
import AppIcon from '@/components/AppIcon.vue'
import HelpCenter from '@/components/HelpCenter.vue'
import LanguageSwitcher from '@/components/LanguageSwitcher.vue'
import PalettePicker from '@/components/PalettePicker.vue'
import BrandMark from '@/components/BrandMark.vue'
import NeonButton from '@/components/NeonButton.vue'
import ThemeToggle from '@/components/ThemeToggle.vue'
import { useCrossAccountHintsStore } from '@/stores/crossAccountHints'
import { prefetchRouteByPath, prefetchStartWorkspace } from '@/utils/routePrefetch'
import { localizeNiche } from '@/utils/niche'

const { t } = useI18n()

type NavColor = 'pink' | 'cyan' | 'purple' | 'peach'

interface NavItem {
  path: string
  icon: string
  label: string
  hint: string
  color: NavColor
  needsAttention?: boolean
  /** Optional numeric badge (e.g. multi-account pending reviews). */
  badgeCount?: number
}

interface NavSection {
  key: string
  label: string
  items: NavItem[]
}

const route = useRoute()
const router = useRouter()
const workflowStore = useWorkflowStore()
const authStore = useAuthStore()
const realtimeStore = useRealtimeStore()
const shortcutsStore = useShortcutsStore()
const accountsStore = useAccountsStore()
const crossAccountHints = useCrossAccountHintsStore()
const { isTablet } = useBreakpoints()

const currentPath = computed(() => route.path)

const multiAccountReviewCount = computed(() => crossAccountHints.reviewAwaitingCount)
const reviewNeedsAttention = computed(
  () => workflowStore.isAwaitingReview || multiAccountReviewCount.value > 0,
)

const navSections = computed<NavSection[]>(() => [
  {
    key: 'workspace',
    label: t('nav.sections.workspace'),
    items: [
      {
        path: '/dashboard',
        icon: 'Home',
        label: t('nav.dashboard'),
        hint: t('nav.hints.dashboard'),
        color: 'pink',
      },
      {
        path: '/review',
        icon: 'CheckCircle',
        label: t('nav.review'),
        hint: multiAccountReviewCount.value > 0 && !workflowStore.isAwaitingReview
          ? t('nav.hints.reviewOtherAccounts', { count: multiAccountReviewCount.value })
          : t('nav.hints.review'),
        color: 'peach',
        needsAttention: reviewNeedsAttention.value,
        badgeCount: multiAccountReviewCount.value > 0
          ? multiAccountReviewCount.value
          : undefined,
      },
      {
        path: '/brain',
        icon: 'Brain',
        label: t('nav.brain'),
        hint: t('nav.hints.brain'),
        color: 'cyan',
      },
      {
        path: '/audience',
        icon: 'Users',
        label: t('nav.audience'),
        hint: t('nav.hints.audience'),
        color: 'peach',
      },
    ],
  },
  {
    key: 'insights',
    label: t('nav.sections.insights'),
    items: [
      {
        path: '/analytics',
        icon: 'BarChart3',
        label: t('nav.analytics'),
        hint: t('nav.hints.analytics'),
        color: 'cyan',
      },
      {
        path: '/evaluation',
        icon: 'ClipboardCheck',
        label: t('nav.evaluation'),
        hint: t('nav.hints.evaluation'),
        color: 'purple',
      },
      {
        path: '/history',
        icon: 'History',
        label: t('nav.history'),
        hint: t('nav.hints.history'),
        color: 'pink',
      },
    ],
  },
])

const navigateTo = (path: string) => router.push(path)

/** Hover / keyboard focus intent → warm Home chunk + accounts/health caches. */
const warmStartRoute = () => {
  void prefetchStartWorkspace({ deep: false, data: true })
}

/** Prefetch the destination chunk when the user aims at a nav item. */
const warmNavPath = (path: string) => {
  if (path === '/start') {
    warmStartRoute()
    return
  }
  void prefetchRouteByPath(path)
}

const goStart = () => {
  // Pointerdown/click: ensure warm started even without prior hover (touch).
  warmStartRoute()
  void router.push('/start')
}

const isItemActive = (path: string) =>
  currentPath.value === path || currentPath.value.startsWith(`${path}/`)

const activeNavItem = computed(() =>
  navSections.value.flatMap(section => section.items).find(item => isItemActive(item.path))
)

const currentPhase = computed(() => workflowStore.currentPhase)

const phaseLabel = computed(() => {
  if (workflowStore.isAwaitingDraft) return t('dashboard.phase.awaitingDraft')
  if (workflowStore.isAwaitingChoice) return t('dashboard.phase.awaitingChoice')
  if (workflowStore.isAwaitingReview) return t('dashboard.phase.awaitingReview')
  if (workflowStore.isAwaitingBrief) return t('dashboard.phase.awaitingBrief')
  if (workflowStore.isAwaitingRippleDecision) return t('showcase.status.awaitingRipple')
  if (workflowStore.isAwaitingBloggerSelection) return t('dashboard.phase.awaitingBlogger')

  const phase = currentPhase.value
  const key = `dashboard.phase.${phase}`
  // Only use translation if the key exists, otherwise show raw phase
  const translated = t(key)
  return translated !== key ? translated : phase
})

const workspaceStatus = computed(() => {
  if (workflowStore.isAwaitingReview) {
    return { label: t('nav.status.reviewNeeded'), tone: 'rose' as const, icon: 'CheckCircle' }
  }
  if (
    workflowStore.isAwaitingBrief ||
    workflowStore.isAwaitingDraft ||
    workflowStore.isAwaitingChoice ||
    workflowStore.isAwaitingRippleDecision ||
    workflowStore.isAwaitingBloggerSelection
  ) {
    return { label: t('nav.status.inputNeeded'), tone: 'amber' as const, icon: 'Clock' }
  }
  if (workflowStore.currentStatus === 'running') {
    return { label: t('nav.status.running'), tone: 'cyan' as const, icon: 'Sparkles' }
  }
  if (workflowStore.currentPhase === 'completed') {
    return { label: t('nav.status.completed'), tone: 'emerald' as const, icon: 'CheckCircle' }
  }
  return { label: t('nav.status.idle'), tone: 'slate' as const, icon: 'Rocket' }
})

const activeAccountName = computed(() => accountsStore.activeAccount?.name || t('nav.accountSelect'))
const activeAccountNiche = computed(() => accountsStore.activeAccount?.niche?.trim())
const accountInitial = computed(() =>
  accountsStore.activeAccount?.name?.trim().slice(0, 1).toUpperCase() || t('nav.accountInitialFallback')
)

const statusDotClass = computed(() => ({
  'bg-emerald-400 shadow-[0_0_0_4px_rgba(var(--studio-pine-rgb),0.14)]': realtimeStore.connectionStatus === 'connected',
  'bg-amber-400 shadow-[0_0_0_4px_rgba(var(--studio-gold-rgb),0.16)]': realtimeStore.connectionStatus === 'connecting' || realtimeStore.connectionStatus === 'reconnecting',
  'bg-rose-400 shadow-[0_0_0_4px_rgba(var(--studio-plum-rgb),0.16)]': realtimeStore.connectionStatus === 'disconnected',
}))

const connectionLabel = computed(() => {
  if (realtimeStore.connectionStatus === 'connected') return t('nav.ws.connected')
  if (realtimeStore.connectionStatus === 'reconnecting') return t('nav.ws.reconnecting')
  if (realtimeStore.connectionStatus === 'connecting') return t('nav.ws.connecting')
  return t('nav.ws.disconnected')
})

const handleAccountClick = () => router.push('/settings?tab=xhs-accounts')

// HelpCenter handlers
const handleOpenFaq = () => {
  router.push('/help')
}

const handleOpenShortcuts = () => {
  shortcutsStore.showShortcutsPanel()
}

const handleSendFeedback = () => {
  router.push({ name: 'help', query: { section: 'feedback' } })
}

// Logout handler
const handleLogout = async () => {
  await authStore.logout()
  router.push('/login')
}

onMounted(() => {
  if (!accountsStore.activeAccount) void accountsStore.fetchAccounts()
  crossAccountHints.hydrateFromSession()
  void crossAccountHints.refreshReviewAwaitingTotals()
})

// Re-sync when entering review/history (Review writes totals into the shared store).
watch(
  () => route.path,
  (path) => {
    if (path.startsWith('/review') || path.startsWith('/history')) {
      crossAccountHints.hydrateFromSession()
      void crossAccountHints.refreshReviewAwaitingTotals()
    }
  },
)
</script>

<template>
  <nav
    class="app-sidebar"
    :class="isTablet ? 'w-[82px] px-3 py-4' : 'w-[272px] px-4 py-5'"
    role="navigation"
    :aria-label="t('nav.home')"
  >
    <div class="sidebar-ambient" aria-hidden="true" />

    <!-- Brand -->
    <div class="sidebar-brand relative mb-5" :class="isTablet ? 'justify-center' : ''">
      <div class="sidebar-logo" aria-hidden="true">
        <BrandMark />
      </div>
      <div v-if="!isTablet" class="min-w-0">
        <div class="sidebar-brand-eyebrow">{{ t('nav.brandEyebrow') }}</div>
        <div class="sidebar-brand-name">{{ t('nav.appName') }}</div>
      </div>
    </div>

    <!-- Workspace pulse -->
    <div
      v-if="!isTablet"
      class="sidebar-status relative mb-4"
      role="status"
      aria-live="polite"
      :aria-label="t('nav.workspaceStatus')"
    >
      <div class="flex items-center gap-2.5">
        <span class="sidebar-status-icon" aria-hidden="true">
          <AppIcon :name="workspaceStatus.icon" size="sm" variant="white" />
        </span>
        <div class="min-w-0 flex-1">
          <div class="sidebar-status-label">{{ t('nav.workspaceStatus') }}</div>
          <div class="sidebar-status-value truncate">{{ workspaceStatus.label }}</div>
        </div>
        <span
          class="h-2 w-2 shrink-0 rounded-full"
          :class="workspaceStatus.tone === 'rose' ? 'bg-rose-400' : workspaceStatus.tone === 'amber' ? 'bg-amber-400' : workspaceStatus.tone === 'cyan' ? 'bg-teal-400' : workspaceStatus.tone === 'emerald' ? 'bg-emerald-400' : 'bg-stone-500'"
          aria-hidden="true"
        />
      </div>
      <div class="sidebar-helper mt-2.5 flex items-center justify-between gap-2 text-[11px]">
        <span class="truncate">{{ t('nav.phase') }} · {{ phaseLabel }}</span>
        <span v-if="activeNavItem" class="sidebar-current shrink-0">{{ activeNavItem.label }}</span>
      </div>
    </div>
    <div v-else class="relative mb-4 flex justify-center" role="status" :aria-label="workspaceStatus.label">
      <span class="sidebar-status-icon" aria-hidden="true">
        <AppIcon :name="workspaceStatus.icon" size="sm" variant="white" />
      </span>
    </div>

    <!-- Primary creation action -->
    <NeonButton
      class="group relative mb-5 min-h-12 w-full"
      :aria-label="t('nav.startWorkflow')"
      :title="isTablet ? t('nav.startWorkflow') : undefined"
      @click="goStart"
      @mouseenter="warmStartRoute"
      @focus="warmStartRoute"
      @pointerdown="warmStartRoute"
    >
      <AppIcon name="Rocket" size="sm" variant="white" />
      <span v-if="!isTablet">{{ t('nav.startWorkflow') }}</span>
      <AppIcon v-if="!isTablet" name="ArrowRight" size="xs" variant="white" class="ml-auto transition-transform duration-200 group-hover:translate-x-0.5" aria-hidden="true" />
    </NeonButton>

    <!-- Navigation -->
    <div class="sidebar-nav app-nav-scroll relative min-h-0 flex-1 space-y-5 overflow-y-auto" role="list" :aria-label="t('nav.home')">
      <section v-for="section in navSections" :key="section.key" :aria-labelledby="`nav-section-${section.key}`">
        <div class="sidebar-section-heading mb-2 flex items-center" :class="isTablet ? 'justify-center' : ''">
          <span :id="`nav-section-${section.key}`" :class="isTablet ? 'sr-only' : ''">{{ section.label }}</span>
        </div>
        <div class="space-y-1">
          <button
            v-for="item in section.items"
            :key="item.path"
            type="button"
            @click="navigateTo(item.path)"
            @mouseenter="warmNavPath(item.path)"
            @focus="warmNavPath(item.path)"
            @pointerdown="warmNavPath(item.path)"
            :class="[
              'sidebar-nav-item group relative flex min-h-12 w-full items-center rounded-2xl text-left',
              isTablet ? 'justify-center px-1' : 'gap-3 px-3',
              isItemActive(item.path) ? 'sidebar-nav-active' : '',
            ]"
            :aria-current="isItemActive(item.path) ? 'page' : undefined"
            :aria-label="item.hint ? `${item.label}: ${item.hint}` : item.label"
            :title="isTablet ? `${item.label} · ${item.hint}` : undefined"
          >
            <span v-if="isItemActive(item.path)" class="sidebar-nav-marker" aria-hidden="true" />
            <span class="sidebar-icon flex shrink-0 items-center justify-center" aria-hidden="true">
              <AppIcon :name="item.icon" size="md" :variant="isItemActive(item.path) ? item.color : 'muted'" />
            </span>
            <span v-if="!isTablet" class="min-w-0 flex-1">
              <span class="sidebar-nav-label block truncate">{{ item.label }}</span>
              <span class="sidebar-nav-hint mt-0.5 block truncate">{{ item.hint }}</span>
            </span>
            <span
              v-if="item.badgeCount"
              class="sidebar-badge"
              :aria-label="t('nav.status.reviewCount', { count: item.badgeCount })"
            >
              {{ item.badgeCount > 99 ? '99+' : item.badgeCount }}
            </span>
            <span
              v-else-if="item.needsAttention"
              class="sidebar-badge"
              :aria-label="t('nav.status.reviewNeeded')"
            >
              !
            </span>
          </button>
        </div>
      </section>
    </div>

    <!-- Account + utilities -->
    <div class="sidebar-footer relative mt-4 pt-4" :aria-label="t('nav.systemInfo')">
      <template v-if="!isTablet">
        <button
          class="sidebar-account group mb-3 flex min-h-14 w-full items-center gap-3 text-left"
          :aria-label="t('nav.account')"
          :title="t('nav.accountManage')"
          @click="handleAccountClick"
        >
          <span class="sidebar-avatar shrink-0" aria-hidden="true">{{ accountInitial }}</span>
          <span class="min-w-0 flex-1">
            <span class="sidebar-account-label block">{{ t('nav.activeAccount') }}</span>
            <span class="sidebar-account-name block truncate">{{ activeAccountName }}</span>
            <span class="sidebar-account-niche block truncate">{{ activeAccountNiche ? t('nav.accountNiche', { niche: localizeNiche(activeAccountNiche, t) }) : t('nav.accountPending') }}</span>
          </span>
          <AppIcon name="Settings" size="sm" variant="muted" class="opacity-70 transition-opacity group-hover:opacity-100" aria-hidden="true" />
        </button>

        <div class="sidebar-utils mb-2 flex items-center justify-between gap-2">
          <div class="flex min-w-0 items-center gap-2">
            <span class="shrink-0 rounded-full" :class="[statusDotClass, 'h-1.5 w-1.5']" aria-hidden="true" />
            <span class="sidebar-helper truncate text-[11px]">{{ connectionLabel }}</span>
            <button
              v-if="realtimeStore.connectionStatus === 'disconnected'"
              @click="realtimeStore.connect()"
              class="sidebar-reconnect shrink-0 rounded-md px-1.5 text-[10px] font-bold"
            >
              {{ t('nav.ws.reconnect') }}
            </button>
          </div>
          <div class="flex shrink-0 items-center gap-0.5">
            <LanguageSwitcher tone="sidebar" />
            <PalettePicker compact tone="sidebar" />
            <ThemeToggle :binary="route.name === 'home'" />
          </div>
        </div>

        <div class="flex items-center gap-1">
          <div class="sidebar-help">
            <HelpCenter
              @open-faq="handleOpenFaq"
              @open-shortcuts="handleOpenShortcuts"
              @send-feedback="handleSendFeedback"
            />
          </div>
          <button
            @click="router.push('/settings')"
            class="sidebar-link flex min-h-11 items-center gap-1.5 rounded-lg px-2 text-xs"
            :aria-label="t('nav.settings')"
            :title="t('nav.settings')"
          >
            <AppIcon name="Settings" size="xs" variant="muted" />
            <span>{{ t('nav.settings') }}</span>
          </button>
          <button
            v-if="authStore.isAuthenticated"
            @click="handleLogout"
            class="sidebar-link sidebar-link-danger ml-auto flex min-h-11 items-center gap-1.5 rounded-lg px-2 text-xs"
            :aria-label="t('nav.logout')"
          >
            <AppIcon name="LogOut" size="xs" variant="muted" />
            <span>{{ t('nav.logout') }}</span>
          </button>
        </div>
      </template>

      <template v-else>
        <div class="flex flex-col items-center gap-2">
          <div
            class="h-2 w-2 rounded-full"
            :class="statusDotClass"
            :title="connectionLabel"
            role="status"
            :aria-label="connectionLabel"
          >
            <span class="sr-only">{{ connectionLabel }}</span>
          </div>
          <button
            class="sidebar-avatar flex h-10 w-10 items-center justify-center text-xs"
            :aria-label="t('nav.account')"
            :title="`${t('nav.activeAccount')}: ${activeAccountName}`"
            @click="handleAccountClick"
          >
            {{ accountInitial }}
          </button>
          <div class="sidebar-tablet-help">
            <HelpCenter
              @open-faq="handleOpenFaq"
              @open-shortcuts="handleOpenShortcuts"
              @send-feedback="handleSendFeedback"
            />
          </div>
          <button
            @click="router.push('/settings')"
            class="sidebar-tablet-btn flex h-11 w-11 items-center justify-center rounded-xl"
            :aria-label="t('nav.settings')"
            :title="t('nav.settings')"
          >
            <AppIcon name="Settings" size="sm" variant="muted" />
          </button>
          <ThemeToggle :binary="route.name === 'home'" />
          <PalettePicker compact tone="sidebar" />
          <LanguageSwitcher tone="sidebar" class="flex-col [&_button]:min-h-11 [&_button]:w-10" />
          <button
            v-if="authStore.isAuthenticated"
            @click="handleLogout"
            class="sidebar-tablet-btn sidebar-link-danger flex h-11 w-11 items-center justify-center rounded-xl"
            :aria-label="t('nav.logout')"
            :title="t('nav.logout')"
          >
            <AppIcon name="LogOut" size="sm" variant="muted" />
          </button>
        </div>
      </template>
    </div>
  </nav>
</template>

<style scoped>
.app-sidebar {
  position: relative;
  display: flex;
  flex-shrink: 0;
  flex-direction: column;
  overflow: hidden;
  border-right: 1px solid var(--studio-sidebar-line);
  background: var(--studio-sidebar);
  color: var(--studio-sidebar-ink);
}

.sidebar-ambient {
  position: absolute;
  inset: 0;
  pointer-events: none;
  background:
    radial-gradient(220px 220px at 0% 0%, rgba(var(--studio-accent-rgb), 0.13), transparent 72%),
    radial-gradient(220px 240px at 100% 100%, rgba(var(--studio-pine-rgb), 0.12), transparent 72%);
}

.sidebar-brand {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.sidebar-logo {
  display: flex;
  width: 2.75rem;
  height: 2.75rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 14px;
  background: var(--studio-accent-fill);
  box-shadow: 0 14px 26px -14px rgba(var(--studio-accent-rgb), 0.65), inset 0 1px 0 rgba(255, 255, 255, 0.24);
}

.sidebar-brand-eyebrow {
  color: var(--studio-sidebar-muted);
  font-size: 9px;
  font-weight: 600;
  letter-spacing: 0.19em;
  line-height: 1.4;
  text-transform: uppercase;
}

.sidebar-brand-name {
  margin-top: 0.15rem;
  color: var(--studio-sidebar-ink);
  font-family: var(--studio-font-display);
  font-size: 1.42rem;
  font-weight: 700;
  letter-spacing: 0.01em;
  line-height: 1.25;
}

.sidebar-status {
  border: 1px solid var(--studio-sidebar-line);
  border-radius: 16px;
  background: var(--studio-sidebar-raised);
  padding: 0.75rem 0.8rem;
}

.sidebar-status-icon {
  display: inline-flex;
  width: 2rem;
  height: 2rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: rgba(var(--studio-accent-rgb), 0.15);
  color: var(--studio-accent-ink);
}

.sidebar-status-icon :deep(svg) {
  color: currentColor !important;
}

.sidebar-status-label {
  color: var(--studio-sidebar-faint);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.08em;
  line-height: 1.4;
}

.sidebar-status-value {
  margin-top: 0.05rem;
  color: var(--studio-sidebar-ink);
  font-size: 0.78rem;
  font-weight: 650;
  line-height: 1.4;
}

.sidebar-helper {
  color: var(--studio-sidebar-muted);
  line-height: 1.5;
}

.sidebar-current {
  color: var(--studio-accent-strong);
  font-weight: 600;
}

.sidebar-section-heading {
  padding: 0 0.65rem 0.4rem;
  color: var(--studio-sidebar-faint);
  font-size: 10px;
  font-weight: 650;
  letter-spacing: 0.18em;
  line-height: 1.4;
  text-transform: uppercase;
}

.sidebar-nav-item {
  border: 1px solid transparent;
  color: var(--studio-sidebar-muted);
  transition: background-color 0.2s ease, border-color 0.2s ease, transform 0.28s cubic-bezier(0.16, 1, 0.3, 1);
}

.sidebar-nav-item:hover {
  border-color: var(--studio-sidebar-line);
  background: rgba(var(--studio-ink-rgb), 0.05);
}

.sidebar-nav-item:not(.sidebar-nav-active):hover {
  transform: translateX(2px);
}

.sidebar-nav-active,
.sidebar-nav-active:hover {
  border-color: var(--studio-sidebar-line);
  background: var(--studio-sidebar-raised);
  box-shadow: inset 0 1px 0 rgba(var(--studio-ink-rgb), 0.07), 0 14px 28px -22px rgba(var(--studio-shadow-rgb), 0.5);
}

.sidebar-nav-marker {
  position: absolute;
  left: 0;
  top: 50%;
  width: 3px;
  height: 1.45rem;
  border-radius: 0 4px 4px 0;
  background: var(--studio-accent);
  transform: translateY(-50%);
  transform-origin: left center;
  animation: sidebar-marker-in 0.32s cubic-bezier(0.16, 1, 0.3, 1) both;
}

@keyframes sidebar-marker-in {
  from {
    opacity: 0;
    transform: translateY(-50%) scaleY(0.25);
  }
  to {
    opacity: 1;
    transform: translateY(-50%) scaleY(1);
  }
}

.sidebar-icon {
  width: 2.2rem;
  height: 2.2rem;
  border-radius: 11px;
  background: rgba(var(--studio-ink-rgb), 0.055);
  transition: background-color 0.2s ease;
}

.sidebar-nav-item:hover .sidebar-icon {
  background: rgba(var(--studio-ink-rgb), 0.09);
}

.sidebar-nav-active .sidebar-icon {
  background: rgba(var(--studio-accent-rgb), 0.13);
}

.sidebar-nav-label {
  color: var(--studio-ink-soft);
  font-size: 0.82rem;
  font-weight: 650;
  line-height: 1.45;
  transition: color 0.2s ease;
}

.sidebar-nav-item:hover .sidebar-nav-label,
.sidebar-nav-active .sidebar-nav-label {
  color: var(--studio-sidebar-ink);
}

.sidebar-nav-hint {
  color: var(--studio-sidebar-faint);
  font-size: 10.5px;
  line-height: 1.45;
}

.sidebar-nav-active .sidebar-nav-hint {
  color: var(--studio-sidebar-muted);
}

.sidebar-nav-item :deep(.text-slate-400),
.sidebar-nav-item :deep(.dark\:text-slate-500) {
  color: var(--studio-sidebar-muted);
}

.sidebar-badge {
  display: inline-flex;
  min-width: 1.25rem;
  height: 1.25rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  background: var(--studio-accent-fill);
  padding: 0 0.35rem;
  color: var(--studio-on-fill);
  font-size: 10px;
  font-weight: 700;
  line-height: 1;
}

.sidebar-footer {
  border-top: 1px solid var(--studio-sidebar-line);
}

.sidebar-account {
  border: 1px solid transparent;
  border-radius: 14px;
  padding: 0.4rem 0.5rem;
  transition: background-color 0.2s ease, border-color 0.2s ease;
}

.sidebar-account:hover {
  border-color: var(--studio-sidebar-line);
  background: var(--studio-sidebar-raised);
}

.sidebar-avatar {
  display: inline-flex;
  width: 2.2rem;
  height: 2.2rem;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(var(--studio-gold-rgb), 0.24);
  border-radius: 999px;
  background: var(--studio-gold-soft);
  color: var(--studio-gold-ink);
  font-family: var(--studio-font-display);
  font-size: 0.85rem;
  font-weight: 700;
}

.sidebar-account-label {
  color: var(--studio-sidebar-faint);
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.08em;
  line-height: 1.4;
}

.sidebar-account-name {
  color: var(--studio-sidebar-ink);
  font-size: 0.78rem;
  font-weight: 650;
  line-height: 1.45;
}

.sidebar-account-niche {
  color: var(--studio-sidebar-muted);
  font-size: 10.5px;
  line-height: 1.45;
}

.sidebar-utils {
  min-height: 2.75rem;
  border: 1px solid var(--studio-sidebar-line);
  border-radius: 12px;
  background: rgba(var(--studio-ink-rgb), 0.035);
  padding: 0.25rem 0.55rem;
}

.sidebar-utils :deep(.theme-toggle) {
  width: 2.25rem;
  min-width: 2.25rem;
  height: 2.25rem;
  min-height: 2.25rem;
  border-color: transparent;
  background: transparent;
  box-shadow: none;
}

.sidebar-utils :deep(.theme-toggle:hover) {
  background: rgba(var(--studio-ink-rgb), 0.08);
}

.sidebar-utils :deep(.theme-toggle svg) {
  color: var(--studio-ink-soft) !important;
}

.sidebar-utils :deep(button) {
  min-height: 2rem;
}

.sidebar-utils :deep(.flex.items-center.gap-1 > button) {
  border-radius: 8px;
  background: transparent !important;
  padding: 0.25rem 0.42rem;
  color: var(--studio-sidebar-muted) !important;
  font-size: 0.65rem;
  font-weight: 650;
  line-height: 1;
}

.sidebar-utils :deep(.flex.items-center.gap-1 > button:hover) {
  background: rgba(var(--studio-ink-rgb), 0.08) !important;
  color: var(--studio-sidebar-ink) !important;
}

.sidebar-utils :deep(.flex.items-center.gap-1 > button.bg-teal-500) {
  background: rgba(var(--studio-accent-rgb), 0.18) !important;
  color: var(--studio-accent-ink) !important;
}

.sidebar-reconnect {
  min-height: 1.75rem;
  color: var(--studio-accent-strong);
}

.sidebar-reconnect:hover {
  background: rgba(var(--studio-accent-rgb), 0.12);
}

.sidebar-link {
  color: var(--studio-sidebar-muted);
  transition: color 0.2s ease, background-color 0.2s ease;
}

.sidebar-link:hover {
  background: rgba(var(--studio-ink-rgb), 0.06);
  color: var(--studio-sidebar-ink);
}

.sidebar-link-danger:hover {
  background: rgba(var(--studio-accent-rgb), 0.12);
  color: var(--studio-accent-ink);
}

.sidebar-link :deep(svg) {
  color: var(--studio-muted) !important;
}

.sidebar-help :deep(button) {
  width: 2.75rem !important;
  height: 2.75rem !important;
  border-color: transparent !important;
  border-radius: 10px !important;
  background: transparent !important;
  color: var(--studio-muted) !important;
}

.sidebar-help :deep(button:hover) {
  background: rgba(var(--studio-ink-rgb), 0.06) !important;
}

.sidebar-help :deep(button svg) {
  color: var(--studio-muted) !important;
}

.sidebar-help :deep(.help-menu),
.sidebar-tablet-help :deep(.help-menu) {
  left: 0;
  right: auto;
  bottom: calc(100% + 0.5rem);
  z-index: 60;
  margin-top: 0;
}

.sidebar-tablet-help :deep(.help-menu) {
  left: 0;
  width: 11rem;
}

.sidebar-tablet-btn,
.sidebar-tablet-help :deep(button) {
  display: inline-flex;
  width: 2.75rem !important;
  height: 2.75rem !important;
  align-items: center;
  justify-content: center;
  border-radius: 12px !important;
  background: transparent !important;
  color: var(--studio-sidebar-muted) !important;
}

.sidebar-tablet-help :deep(button svg),
.sidebar-tablet-btn :deep(svg) {
  color: var(--studio-sidebar-muted) !important;
}

.app-sidebar :deep(.app-mobile-tabbar .text-slate-400) {
  color: var(--studio-sidebar-muted);
}

.app-sidebar > :deep(.theme-toggle) {
  border-color: var(--studio-sidebar-line);
  background: transparent;
  box-shadow: none;
}

@media (max-width: 1023px) {
  .sidebar-nav-item:hover {
    background: transparent;
  }
}

/* Light theme uses a clean neutral paper sidebar instead of a dark slab. */
html:not(.dark) .app-sidebar {
  background: var(--studio-sidebar);
  color: var(--studio-sidebar-ink);
  box-shadow: 10px 0 34px -28px rgba(var(--studio-shadow-rgb), 0.16);
}

html:not(.dark) .sidebar-ambient {
  background:
    radial-gradient(230px 220px at 0% 0%, rgba(var(--studio-accent-rgb), 0.08), transparent 72%),
    radial-gradient(240px 260px at 100% 100%, rgba(var(--studio-pine-rgb), 0.07), transparent 72%);
}

html:not(.dark) .sidebar-logo {
  box-shadow: 0 12px 24px -16px rgba(var(--studio-accent-rgb), 0.55), inset 0 1px 0 rgba(255, 255, 255, 0.3);
}

html:not(.dark) .sidebar-status-icon {
  background: var(--studio-accent-soft);
  color: var(--studio-accent-ink);
}

html:not(.dark) .sidebar-status-icon :deep(svg) {
  color: var(--studio-accent-ink) !important;
}

html:not(.dark) .sidebar-current {
  color: var(--studio-accent-ink);
}

html:not(.dark) .sidebar-nav-item:hover {
  background: rgba(var(--studio-ink-rgb), 0.055);
}

html:not(.dark) .sidebar-nav-active,
html:not(.dark) .sidebar-nav-active:hover {
  border-color: var(--studio-line-strong);
  background: var(--studio-sidebar-raised);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.8), 0 14px 26px -22px rgba(var(--studio-shadow-rgb), 0.24);
}

html:not(.dark) .sidebar-nav-marker {
  background: var(--studio-accent);
}

html:not(.dark) .sidebar-icon {
  background: rgba(var(--studio-ink-rgb), 0.045);
}

html:not(.dark) .sidebar-nav-item:hover .sidebar-icon {
  background: rgba(var(--studio-ink-rgb), 0.08);
}

html:not(.dark) .sidebar-nav-active .sidebar-icon {
  background: var(--studio-accent-soft);
}

html:not(.dark) .sidebar-nav-label {
  color: var(--studio-sidebar-ink);
}

html:not(.dark) .sidebar-nav-hint {
  color: var(--studio-sidebar-faint);
}

html:not(.dark) .sidebar-nav-active .sidebar-nav-hint {
  color: var(--studio-sidebar-muted);
}

html:not(.dark) .sidebar-nav-item :deep(.text-slate-400),
html:not(.dark) .sidebar-nav-item :deep(.dark\:text-slate-500) {
  color: var(--studio-sidebar-muted);
}

html:not(.dark) .sidebar-avatar {
  border: 1px solid rgba(var(--studio-gold-rgb), 0.2);
  background: var(--studio-gold-soft);
  color: var(--studio-gold-ink);
}

html:not(.dark) .sidebar-utils {
  background: rgba(var(--studio-surface-rgb), 0.78);
}

html:not(.dark) .sidebar-utils :deep(.theme-toggle:hover) {
  background: rgba(var(--studio-ink-rgb), 0.06);
}

html:not(.dark) .sidebar-utils :deep(.theme-toggle svg) {
  color: var(--studio-sidebar-muted) !important;
}

html:not(.dark) .sidebar-utils :deep(.flex.items-center.gap-1 > button:hover) {
  background: rgba(var(--studio-ink-rgb), 0.06) !important;
  color: var(--studio-sidebar-ink) !important;
}

html:not(.dark) .sidebar-utils :deep(.flex.items-center.gap-1 > button.bg-teal-500) {
  background: var(--studio-accent-soft) !important;
  color: var(--studio-accent-ink) !important;
}

html:not(.dark) .sidebar-reconnect {
  color: var(--studio-accent-ink);
}

html:not(.dark) .sidebar-reconnect:hover {
  background: var(--studio-accent-soft);
}

html:not(.dark) .sidebar-link:hover {
  background: rgba(var(--studio-ink-rgb), 0.055);
  color: var(--studio-sidebar-ink);
}

html:not(.dark) .sidebar-link-danger:hover {
  background: var(--studio-accent-soft);
  color: var(--studio-accent-ink);
}

html:not(.dark) .sidebar-link :deep(svg) {
  color: var(--studio-sidebar-muted) !important;
}

html:not(.dark) .sidebar-link-danger:hover :deep(svg) {
  color: var(--studio-accent-ink) !important;
}

html:not(.dark) .sidebar-help :deep(button:hover) {
  background: rgba(var(--studio-ink-rgb), 0.06) !important;
}

html:not(.dark) .sidebar-help :deep(button),
html:not(.dark) .sidebar-help :deep(button svg),
html:not(.dark) .sidebar-tablet-btn,
html:not(.dark) .sidebar-tablet-help :deep(button),
html:not(.dark) .sidebar-tablet-help :deep(button svg),
html:not(.dark) .sidebar-tablet-btn :deep(svg) {
  color: var(--studio-sidebar-muted) !important;
}

@media (prefers-reduced-motion: reduce) {
  .sidebar-nav-item,
  .sidebar-nav-label,
  .sidebar-account,
  .sidebar-link {
    transition: none;
  }

  .sidebar-nav-marker {
    animation: none;
  }

  .sidebar-nav-item:not(.sidebar-nav-active):hover {
    transform: none;
  }
}
</style>
