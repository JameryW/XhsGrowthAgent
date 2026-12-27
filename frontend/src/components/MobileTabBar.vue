<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import LanguageSwitcher from '@/components/LanguageSwitcher.vue'
import PalettePicker from '@/components/PalettePicker.vue'
import ThemeToggle from '@/components/ThemeToggle.vue'
import { useAccountsStore, useAuthStore, useRealtimeStore } from '@/stores'
import { useCrossAccountHintsStore } from '@/stores/crossAccountHints'
import { prefetchRouteByPath, prefetchStartWorkspace } from '@/utils/routePrefetch'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const accountsStore = useAccountsStore()
const realtimeStore = useRealtimeStore()
const crossAccountHints = useCrossAccountHintsStore()
const showMore = ref(false)
const moreButtonRef = ref<HTMLButtonElement | null>(null)
const moreMenuRef = ref<HTMLElement | null>(null)
const firstMoreItemRef = ref<HTMLButtonElement | null>(null)
/** Only keyboard-opened menus move focus into the menu; pointer clicks keep
 *  focus on the trigger so a focus ring does not flash across pointer UI. */
let moreOpenedByKeyboard = false

const reviewAwaitingCount = computed(() => crossAccountHints.reviewAwaitingCount)

const tabs = computed(() => [
  { path: '/start', icon: 'Rocket', label: t('nav.startShort') },
  { path: '/dashboard', icon: 'Home', label: t('nav.dashboardShort') },
  {
    path: '/review',
    icon: 'CheckCircle',
    label: t('nav.reviewShort'),
    badgeCount: reviewAwaitingCount.value > 0 ? reviewAwaitingCount.value : undefined,
  },
])

const currentPath = computed(() => route.path)
const moreActive = computed(() => ['/brain', '/audience', '/settings', '/analytics', '/evaluation', '/history'].some(path => currentPath.value === path || currentPath.value.startsWith(`${path}/`)))
const isActiveTab = (path: string) => currentPath.value === path || currentPath.value.startsWith(`${path}/`)
const activeAccountName = computed(() => accountsStore.activeAccount?.name || t('nav.accountSelect'))
const accountInitial = computed(() => accountsStore.activeAccount?.name?.trim().slice(0, 1).toUpperCase() || t('nav.accountInitialFallback'))
const connectionLabel = computed(() => {
  if (realtimeStore.connectionStatus === 'connected') return t('nav.ws.connected')
  if (realtimeStore.connectionStatus === 'reconnecting') return t('nav.ws.reconnecting')
  if (realtimeStore.connectionStatus === 'connecting') return t('nav.ws.connecting')
  return t('nav.ws.disconnected')
})

onMounted(() => {
  if (!accountsStore.activeAccount) void accountsStore.fetchAccounts()
  crossAccountHints.hydrateFromSession()
  void crossAccountHints.refreshReviewAwaitingTotals()
  document.addEventListener('keydown', handleMenuKeydown)
})

function handleMenuKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && showMore.value) {
    showMore.value = false
  }
}

// Disclosure focus management: on open move focus to the first menu item;
// on close return it to the trigger while focus is still inside the menu
// (route navigation hands focus to #main-content afterwards).
watch(showMore, async (open) => {
  if (open) {
    await nextTick()
    if (moreOpenedByKeyboard) firstMoreItemRef.value?.focus()
    moreOpenedByKeyboard = false
    return
  }
  moreOpenedByKeyboard = false
  const active = document.activeElement
  if (moreMenuRef.value && active && moreMenuRef.value.contains(active)) {
    moreButtonRef.value?.focus()
  }
})

function toggleMoreMenu() {
  moreOpenedByKeyboard = false
  showMore.value = !showMore.value
}

function openMoreFromKeyboard() {
  if (showMore.value) {
    showMore.value = false
    return
  }
  moreOpenedByKeyboard = true
  showMore.value = true
}

watch(() => route.path, () => {
  showMore.value = false
})

onUnmounted(() => {
  document.removeEventListener('keydown', handleMenuKeydown)
})

const warmStartRoute = () => {
  void prefetchStartWorkspace({ deep: false, data: true })
}

const warmNavPath = (path: string) => {
  if (path === '/start') {
    warmStartRoute()
    return
  }
  void prefetchRouteByPath(path)
}

const navigate = (path: string) => {
  showMore.value = false
  warmNavPath(path)
  router.push(path)
}

const openSettings = () => {
  navigate('/settings')
}

const handleLogout = async () => {
  showMore.value = false
  await authStore.logout()
  router.push('/login')
}
</script>

<template>
  <nav
    class="app-mobile-tabbar fixed bottom-0 left-0 right-0 z-modal safe-area-bottom"
    role="navigation"
    :aria-label="t('nav.home')"
  >
    <div class="app-mobile-tabbar-inner relative flex h-[4.5rem] items-stretch justify-around gap-1 px-2">
      <button
        v-for="tab in tabs"
        :key="tab.path"
        type="button"
        @click="navigate(tab.path)"
        @mouseenter="warmNavPath(tab.path)"
        @focus="warmNavPath(tab.path)"
        @pointerdown="warmNavPath(tab.path)"
        :class="[
          'app-mobile-tab relative flex min-h-11 flex-1 flex-col items-center justify-center gap-0.5 px-1',
          isActiveTab(tab.path) ? 'app-mobile-tab-active' : ''
        ]"
        :aria-current="isActiveTab(tab.path) ? 'page' : undefined"
        :aria-label="tab.label"
      >
        <span class="app-mobile-tab-icon relative" aria-hidden="true">
          <AppIcon :name="tab.icon" size="md" :variant="isActiveTab(tab.path) ? 'pink' : 'muted'" />
          <span
            v-if="tab.badgeCount"
            class="absolute right-0 top-0 flex h-4 min-w-4 items-center justify-center rounded-full bg-[var(--studio-accent-fill)] px-1 text-[9px] font-bold text-white"
          >
            {{ tab.badgeCount > 99 ? '99+' : tab.badgeCount }}
          </span>
        </span>
        <span class="app-mobile-tab-label max-w-full truncate px-0.5">{{ tab.label }}</span>
        <span v-if="isActiveTab(tab.path)" class="app-mobile-tab-indicator" aria-hidden="true" />
      </button>

      <button
        ref="moreButtonRef"
        type="button"
        @click="toggleMoreMenu"
        @keydown.enter.prevent="openMoreFromKeyboard"
        @keydown.space.prevent="openMoreFromKeyboard"
        :class="[
          'app-mobile-tab relative flex h-full flex-1 flex-col items-center justify-center gap-0.5',
          showMore || moreActive ? 'app-mobile-tab-active' : ''
        ]"
        :aria-expanded="showMore"
        aria-controls="mobile-more-menu"
        :aria-label="t('nav.more')"
      >
        <span class="app-mobile-tab-icon relative" aria-hidden="true">
          <AppIcon name="MoreHorizontal" size="md" :variant="showMore || moreActive ? 'pink' : 'muted'" />
        </span>
        <span class="app-mobile-tab-label max-w-full truncate px-0.5">{{ t('nav.more') }}</span>
        <span v-if="moreActive" class="app-mobile-tab-indicator" aria-hidden="true" />
      </button>

      <!-- Transparent scrim: tapping outside closes the menu. Teleported to
           body because liquid-glass-nav's backdrop-filter would trap a fixed
           scrim inside the tab bar box. -->
      <Teleport to="body">
        <div
          v-if="showMore"
          class="fixed inset-0 z-dropdown"
          aria-hidden="true"
          @click="showMore = false"
        />
      </Teleport>

      <div
        v-if="showMore"
        id="mobile-more-menu"
        ref="moreMenuRef"
        class="app-mobile-more-menu dark-explicit absolute bottom-[calc(4.5rem+env(safe-area-inset-bottom,0px))] right-2 w-64 overflow-hidden rounded-2xl border border-white/70 bg-white/95 shadow-xl shadow-slate-900/10 backdrop-blur-md dark:border-slate-700/60 dark:bg-slate-900/95"
        :aria-label="t('nav.more')"
      >
        <div class="dark-explicit border-b border-slate-100 bg-gradient-to-r from-cyan-50/80 to-white px-4 py-3 dark:border-slate-700/60 dark:from-cyan-950/40 dark:to-slate-900/90" role="status" :aria-label="t('nav.activeAccount')">
          <div class="flex items-center gap-3">
            <span class="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-emerald-400 text-xs font-bold text-white" aria-hidden="true">{{ accountInitial }}</span>
            <div class="min-w-0 flex-1">
              <div class="text-[10px] font-bold uppercase tracking-wider text-slate-400">{{ t('nav.activeAccount') }}</div>
              <div class="truncate text-xs font-bold text-slate-700 dark-explicit dark:text-slate-200">{{ activeAccountName }}</div>
              <div class="flex items-center gap-1.5 text-[10px] text-slate-400">
                <span class="h-1.5 w-1.5 rounded-full" :class="realtimeStore.connectionStatus === 'connected' ? 'bg-emerald-400' : realtimeStore.connectionStatus === 'disconnected' ? 'bg-rose-400' : 'bg-amber-400'" aria-hidden="true" />
                {{ connectionLabel }}
              </div>
            </div>
          </div>
        </div>
        <div class="dark-explicit flex min-h-11 items-center justify-between gap-2 border-b border-slate-100 px-4 py-1.5 dark:border-slate-700/60">
          <span class="text-xs font-medium text-slate-500 dark-explicit dark:text-slate-400">{{ t('nav.language') }}</span>
          <div class="flex items-center gap-1.5">
            <LanguageSwitcher />
            <PalettePicker compact />
            <ThemeToggle :binary="route.name === 'home'" />
          </div>
        </div>
        <button
          ref="firstMoreItemRef"
          type="button"
          class="dark-explicit flex min-h-11 w-full items-center gap-2 px-4 py-3 text-left text-sm text-slate-700 transition-colors hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800"
          @mouseenter="warmNavPath('/brain')"
          @focus="warmNavPath('/brain')"
          @click="navigate('/brain')"
        >
          <AppIcon name="Brain" size="sm" variant="cyan" aria-hidden="true" />
          <span>{{ t('nav.brain') }}</span>
        </button>
        <button
          type="button"
          class="dark-explicit flex min-h-11 w-full items-center gap-2 px-4 py-3 text-left text-sm text-slate-700 transition-colors hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800"
          @mouseenter="warmNavPath('/audience')"
          @focus="warmNavPath('/audience')"
          @click="navigate('/audience')"
        >
          <AppIcon name="Users" size="sm" variant="peach" aria-hidden="true" />
          <span>{{ t('nav.audience') }}</span>
        </button>
        <button
          type="button"
          class="dark-explicit flex min-h-11 w-full items-center gap-2 px-4 py-3 text-left text-sm text-slate-700 transition-colors hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800"
          @mouseenter="warmNavPath('/analytics')"
          @focus="warmNavPath('/analytics')"
          @click="navigate('/analytics')"
        >
          <AppIcon name="BarChart3" size="sm" variant="cyan" aria-hidden="true" />
          <span>{{ t('nav.analytics') }}</span>
        </button>
        <button
          type="button"
          class="dark-explicit flex min-h-11 w-full items-center gap-2 px-4 py-3 text-left text-sm text-slate-700 transition-colors hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800"
          @mouseenter="warmNavPath('/evaluation')"
          @focus="warmNavPath('/evaluation')"
          @click="navigate('/evaluation')"
        >
          <AppIcon name="ClipboardCheck" size="sm" variant="purple" aria-hidden="true" />
          <span>{{ t('nav.evaluation') }}</span>
        </button>
        <button
          type="button"
          class="dark-explicit flex min-h-11 w-full items-center gap-2 px-4 py-3 text-left text-sm text-slate-700 transition-colors hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800"
          @mouseenter="warmNavPath('/history')"
          @focus="warmNavPath('/history')"
          @click="navigate('/history')"
        >
          <AppIcon name="History" size="sm" variant="cyan" aria-hidden="true" />
          <span>{{ t('nav.history') }}</span>
        </button>
        <button
          type="button"
          class="dark-explicit flex min-h-11 w-full items-center gap-2 px-4 py-3 text-left text-sm text-slate-700 transition-colors hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800"
          @mouseenter="warmNavPath('/settings')"
          @focus="warmNavPath('/settings')"
          @click="openSettings"
        >
          <AppIcon name="Settings" size="sm" variant="cyan" aria-hidden="true" />
          <span>{{ t('nav.settings') }}</span>
        </button>
        <button
          type="button"
          class="flex min-h-11 w-full items-center gap-2 px-4 py-3 text-left text-sm text-rose-600 transition-colors hover:bg-rose-50 disabled:opacity-60"
          :disabled="authStore.isLoading"
          @click="handleLogout"
        >
          <AppIcon name="LogOut" size="sm" variant="pink" aria-hidden="true" />
          <span>{{ t('nav.logout') }}</span>
        </button>
      </div>
    </div>
  </nav>
</template>

<style scoped>
.app-mobile-tabbar {
  border-top: 1px solid var(--studio-line);
  background: var(--studio-surface);
  box-shadow:
    0 -1px 2px rgba(var(--studio-shadow-rgb), 0.04),
    0 -12px 26px -22px rgba(var(--studio-shadow-rgb), 0.24);
}

.app-mobile-tabbar::before {
  display: none;
}

.app-mobile-tabbar-inner {
  max-width: 32rem;
  margin-inline: auto;
}

.app-mobile-more-menu {
  border-color: var(--studio-line);
  background: var(--studio-surface);
  color: var(--studio-ink);
  box-shadow:
    0 12px 24px rgba(var(--studio-shadow-rgb), 0.08),
    0 28px 56px rgba(var(--studio-shadow-rgb), 0.14),
    inset 0 1px 0 rgba(255, 255, 255, 0.6);
  animation: mobile-menu-in 0.2s ease-out;
}

.app-mobile-tab {
  border-radius: 16px;
  color: var(--studio-muted);
  transition: color 0.2s ease;
}

.app-mobile-more-menu button:focus-visible {
  border-radius: 10px;
  outline: 2px solid var(--studio-accent);
  outline-offset: -2px;
}

.app-mobile-tab-active {
  color: var(--studio-accent);
}

.app-mobile-tab-icon {
  display: flex;
  width: 2.5rem;
  height: 2rem;
  align-items: center;
  justify-content: center;
  border-radius: 11px;
  transition: background-color 0.2s ease, transform 0.2s ease;
}

.app-mobile-tab-active .app-mobile-tab-icon {
  background: var(--studio-accent-soft);
}

.app-mobile-tab:active .app-mobile-tab-icon {
  transform: scale(0.94);
}

.app-mobile-tab-label {
  font-size: 10px;
  font-weight: 600;
  line-height: 1.35;
}

.app-mobile-tab-indicator {
  position: absolute;
  bottom: 0.15rem;
  width: 0.25rem;
  height: 0.25rem;
  border-radius: 999px;
  background: var(--studio-accent);
}

@keyframes mobile-menu-in {
  from { opacity: 0; transform: translateY(8px) scale(0.98); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

.safe-area-bottom {
  padding-bottom: env(safe-area-inset-bottom, 0px);
}

@media (prefers-reduced-motion: reduce) {
  .app-mobile-more-menu {
    animation: none;
  }
}
</style>
