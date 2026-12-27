<script setup lang="ts">
import { onMounted, onUnmounted, computed, watch, watchEffect, nextTick, ref, defineAsyncComponent } from "vue"
import { useRoute } from "vue-router"
import { useI18n } from "vue-i18n"
import Toast from "@/components/Toast.vue"
import ThemeToggle from "@/components/ThemeToggle.vue"
import LanguageSwitcher from "@/components/LanguageSwitcher.vue"
import PalettePicker from "@/components/PalettePicker.vue"
import ErrorBoundary from "@/components/ErrorBoundary.vue"
import PageTransition from "@/components/PageTransition.vue"
// ponytail: 以下组件仅在 showChrome（已登录、非 showcase 页）块内渲染，首屏（Showcase/Login）不渲染。
// 用 defineAsyncComponent 懒加载，把整条依赖链从 entry chunk 剥离成独立 chunk，首屏不下载。
const ConnectionStatus = defineAsyncComponent(() => import("@/components/ConnectionStatus.vue"))
const OfflineRecovery = defineAsyncComponent(() => import("@/components/OfflineRecovery.vue"))
const KeyboardShortcutsHelp = defineAsyncComponent(() => import("@/components/KeyboardShortcutsHelp.vue"))
const Navbar = defineAsyncComponent(() => import("@/components/Navbar.vue"))
const MobileTabBar = defineAsyncComponent(() => import("@/components/MobileTabBar.vue"))
const OnboardingTour = defineAsyncComponent(() => import("@/components/OnboardingTour.vue"))
import { useRealtimeStore } from "@/stores/realtime"
import { useOnboardingStore } from "@/stores/onboarding"
import { useShortcutsStore } from "@/stores/shortcuts"
import { useAuthStore } from "@/stores/auth"
import { useThemeStore } from "@/stores/theme"
import { useOnboarding } from "@/composables/useOnboarding"
import { useShortcuts } from "@/composables/useShortcuts"
import { useBreakpoints } from "@/composables/useBreakpoints"
import { scheduleIdleStartPrefetch } from "@/utils/routePrefetch"

const { t } = useI18n()
const realtimeStore = useRealtimeStore()
const onboardingStore = useOnboardingStore()
const shortcutsStore = useShortcutsStore()
const authStore = useAuthStore()
const themeStore = useThemeStore()
const route = useRoute()
const { isMobile, isTablet } = useBreakpoints()

// Browser-tab titles for every route. Public Showcase/Replay set their own
// richer SEO metadata + titles; all other pages follow the active locale.
const ROUTE_TITLE_KEYS: Record<string, string> = {
  home: "nav.startWorkflow",
  login: "login.title",
  dashboard: "dashboard.title",
  review: "review.title",
  analytics: "analytics.title",
  evaluation: "evaluation.title",
  "evaluation-detail": "evaluation.title",
  history: "history.title",
  help: "help.pageTitle",
  settings: "settings.title",
  tui: "tui.bannerName",
  "not-found": "notFound.label",
}
const routeDocumentTitle = computed(() => {
  const key = typeof route.name === "string" ? ROUTE_TITLE_KEYS[route.name] : undefined
  const brand = t("showcase.title")
  return key ? `${t(key)} · ${brand}` : brand
})
watchEffect(() => {
  if (typeof document === "undefined" || route.name === "showcase" || route.name === "replay") return
  document.title = routeDocumentTitle.value
})

// Public immersive pages own their full-bleed layout and navigation chrome.
const isImmersivePage = computed(() => route.name === 'showcase' || route.name === 'replay')
const showChrome = computed(() => authStore.isAuthenticated && route.name !== 'login' && !isImmersivePage.value)
// Immersive pages manage their own full-bleed layout — remove App-level mesh background.
const { initOnboarding, skipTour, completeTour, advanceStep } = useOnboarding()
useShortcuts()

// Keyboard shortcuts help
const showShortcutsHelp = computed(() => shortcutsStore.showPanel)

// ponytail: OfflineRecovery 用浏览器 navigator.onLine 误报频繁（容器 recreate / VPN / 远程访问触发 offline 后不复位）。
// 改受控模式：黄条反映真实后端 WS 连通，非网卡状态。未登录或连接中/重连中不亮，仅已认证且 disconnected 才亮。
const isBackendOnline = computed(
  () => !authStore.isAuthenticated || realtimeStore.connectionStatus !== "disconnected"
)

// Onboarding state for OnboardingTour component
const onboardingCurrentStep = computed(() => onboardingStore.currentStep)
const isOnboardingActive = computed(() => onboardingStore.isOnboardingActive)
const onboardingInitialized = ref(false)

async function initializeContextualOnboarding(routeName = route.name) {
  // The tour targets dashboard controls. Starting it on settings, history or
  // the TUI produced a centered tooltip with no actionable target.
  if (onboardingInitialized.value || !authStore.isAuthenticated || routeName !== 'dashboard') return
  await nextTick()
  initOnboarding()
  onboardingInitialized.value = true
}

function ensureHomeTheme(routeName = route.name) {
  if (routeName === 'showcase' || routeName === 'home') themeStore.ensureHomeTheme()
}

const handleGlobalKeyDown = (e: KeyboardEvent) => {
  // Skip shortcuts when typing in input/textarea/contenteditable
  const target = e.target as HTMLElement
  if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable)) {
    return
  }

  // Show shortcuts help with "?" key (Shift+/)
  if (e.key === "?" || (e.shiftKey && e.key === "/")) {
    shortcutsStore.showShortcutsPanel()
  }
  // Ctrl+K to open command palette
  if (e.ctrlKey && e.key === "k") {
    e.preventDefault()
    shortcutsStore.showShortcutsPanel()
  }
}

onMounted(async () => {
  ensureHomeTheme()
  themeStore.init()
  // Auth is already initialized by router guard on first navigation
  // Add global keyboard listener
  window.addEventListener("keydown", handleGlobalKeyDown)
  await initializeContextualOnboarding()
})

watch(() => route.name, (name) => {
  ensureHomeTheme(name)
  void initializeContextualOnboarding(name)
})

// Return keyboard focus to the page shell after navigation.  This keeps route
// changes usable for keyboard and screen-reader users without moving scroll
// position or stealing focus while they are typing in a control.
watch(() => route.path, async () => {
  await nextTick()
  const active = document.activeElement as HTMLElement | null
  if (active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.isContentEditable)) return
  document.getElementById('main-content')?.focus({ preventScroll: true })
})

// Public immersive pages do not render authenticated chrome and do not need a
// realtime workflow socket. Connect only while an authenticated user is on a
// workspace route, and release the socket when entering showcase/replay.
watch(
  [() => authStore.isAuthenticated, () => isImmersivePage.value],
  ([authenticated, immersive]) => {
    if (authenticated && !immersive) {
      realtimeStore.connect()
      // Idle-warm only the lightweight /start chunk. Heavy destinations stay
      // intent-driven so background downloads never compete with interaction.
      scheduleIdleStartPrefetch(2500)
    } else {
      realtimeStore.disconnect()
    }
  },
  { immediate: true }
)

onUnmounted(() => {
  // 应用卸载时断开WebSocket
  realtimeStore.disconnect()
  // Remove keyboard listener
  window.removeEventListener("keydown", handleGlobalKeyDown)
  themeStore.dispose()
})

const handleCloseShortcutsHelp = () => {
  shortcutsStore.hideShortcutsPanel()
}

// Onboarding tour handlers
const handleOnboardingNext = () => {
  advanceStep()
}

const handleOnboardingSkip = () => {
  skipTour()
}

const handleOnboardingComplete = () => {
  completeTour()
}

// ErrorBoundary handler
const handleErrorBoundaryError = (error: Error) => {
  console.error('ErrorBoundary captured:', error)
}

const handleErrorBoundaryRefresh = () => {
  // Force a page refresh to reset state
  window.location.reload()
}
</script>

<template>
  <div
    class="app-shell h-screen h-dvh min-w-0 flex relative overflow-hidden"
    :class="{ 'app-shell-home': route.name === 'home' }"
  >
    <!-- Liquid glass background mesh (hidden on showcase — it has its own) -->
    <div v-if="!isImmersivePage" class="liquid-mesh-bg">
      <div class="mesh-drift-3 absolute w-[55vw] h-[55vw] top-[30%] left-[30%] rounded-full" style="background: radial-gradient(circle, rgba(var(--studio-accent-rgb),0.20) 0%, transparent 60%);" />
      <span v-if="route.name === 'home'" class="home-atmosphere" aria-hidden="true">
        <span class="home-aura home-aura-rose" />
        <span class="home-aura home-aura-gold" />
        <span class="home-aura home-aura-pine" />
        <span class="home-aura home-aura-plum" />
      </span>
      <span v-if="route.name !== 'home' && route.name !== 'tui'" class="workspace-atmosphere" aria-hidden="true">
        <span class="workspace-aura workspace-aura-rose" />
        <span class="workspace-aura workspace-aura-gold" />
        <span class="workspace-aura workspace-aura-pine" />
        <span class="workspace-aura workspace-aura-plum" />
      </span>
    </div>

    <!-- Skip to main content link for keyboard users -->
    <a
      href="#main-content"
      class="sr-only focus:not-sr-only focus:absolute focus:top-4 focus:left-4 focus:z-max focus:px-4 focus:py-2 focus:bg-teal-500 focus:text-white focus:rounded-lg focus:shadow-lg focus:outline-none"
    >
      {{ t('common.skipToContent') }}
    </a>

    <!-- Status indicators (always visible). Hidden on /tui: the terminal page
         has its own fixed palette and the floating toggle covers its status
         bar's search button on mobile. On mobile the toggle docks to the left
         so it cannot cover the ConnectionStatus pill or toast close button. -->
    <Toast />
    <div
      v-if="!isImmersivePage && route.name !== 'tui' && !showChrome"
      class="fixed right-3 top-3 z-chrome flex items-center gap-1.5"
    >
      <PalettePicker />
      <LanguageSwitcher />
      <ThemeToggle />
    </div>

    <!-- Authenticated chrome -->
    <template v-if="showChrome">
      <ConnectionStatus />

      <!-- Keyboard shortcuts help is mounted on demand; no chunk work while closed. -->
      <KeyboardShortcutsHelp v-if="showShortcutsHelp" :is-open="showShortcutsHelp" @close="handleCloseShortcutsHelp" />

      <!-- Onboarding tour -->
      <OnboardingTour
        v-if="isOnboardingActive"
        :is-active="isOnboardingActive"
        :current-step="onboardingCurrentStep"
        @next="handleOnboardingNext"
        @skip="handleOnboardingSkip"
        @complete="handleOnboardingComplete"
      />

      <!-- Offline recovery bar (above navbar) — WS 连通驱动，非 navigator.onLine；
           only loaded when the socket actually drops. -->
      <OfflineRecovery v-if="realtimeStore.connectionStatus === 'disconnected'" :is-online="isBackendOnline" />

      <!-- 左侧导航 (hidden on mobile)。侧栏槽位先占位，避免异步导航到达时把
           主内容整体右推造成 CLS；Navbar 加载完成后无缝替换占位区域。 -->
      <div
        v-if="!isMobile"
        class="app-sidebar-slot"
        :class="isTablet ? 'app-sidebar-slot--tablet' : ''"
      >
        <Navbar />
      </div>

      <!-- 底部 Tab Bar (mobile only) -->
      <MobileTabBar v-if="isMobile" />
    </template>

    <!-- 主内容区 -->
    <main
      id="main-content"
      class="app-main min-w-0 w-full flex-1 overflow-y-auto relative z-sticky"
      :class="isImmersivePage ? 'app-main-immersive' : (isMobile ? 'p-3 pb-20' : isTablet ? 'p-4' : 'p-6')"
      tabindex="-1"
    >
      <ErrorBoundary
        :fallback-message="t('common.pageLoadError')"
        @error="handleErrorBoundaryError"
        @refresh="handleErrorBoundaryRefresh"
      >
        <PageTransition />
      </ErrorBoundary>
    </main>
  </div>
</template>

<style scoped>
/* Fade slide transition styles (legacy, kept for reference) */
.page-transition-enter-active {
  transition: all 0.35s cubic-bezier(0.4, 0, 0.2, 1);
}
.page-transition-leave-active {
  transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
}
.page-transition-enter-from {
  opacity: 0;
  transform: translateY(12px);
}
.page-transition-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}

.slide-fade-enter-active {
  transition: all 0.4s ease-out;
}

.slide-fade-leave-active {
  transition: all 0.3s ease-in;
}

.slide-fade-enter-from {
  transform: translateY(20px);
  opacity: 0;
}

.slide-fade-leave-to {
  transform: translateY(-10px);
  opacity: 0;
}

/* Reserve the sidebar's exact footprint while its async chunk resolves.
   Without this slot the flex main region jumps from x=0 to x=272px after
   hydration, producing a 0.19 CLS on every authenticated route. */
.app-sidebar-slot {
  display: flex;
  width: 272px;
  flex: none;
  align-self: stretch;
}

.app-sidebar-slot--tablet {
  width: 82px;
}
</style>
