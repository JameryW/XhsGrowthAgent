<script setup lang="ts">
import { onMounted, onUnmounted, computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import WorkflowTabBar from '@/components/dashboard/WorkflowTabBar.vue'
import WorkflowHeader from '@/components/dashboard/WorkflowHeader.vue'
import WorkflowTimeline from '@/components/dashboard/WorkflowTimeline.vue'
import ContentCards from '@/components/dashboard/ContentCards.vue'
import OptimizationPanel from '@/components/dashboard/OptimizationPanel.vue'
import ActionButtons from '@/components/dashboard/ActionButtons.vue'
import WorkflowWorkspacePanel from '@/components/WorkflowWorkspacePanel.vue'
import BloggerSelectionPanel from '@/components/dashboard/BloggerSelectionPanel.vue'
import BriefFileUpload from '@/components/BriefFileUpload.vue'
import CelebrationModal from '@/components/CelebrationModal.vue'
import { DashboardSkeleton } from '@/components/skeletons'
import ErrorState from '@/components/ErrorState.vue'
import NeonButton from '@/components/NeonButton.vue'
import AccountViewNotice from '@/components/AccountViewNotice.vue'
import { getDashboardHero } from '@/composables/dashboardHero'
import { useWorkflowStore, useToastStore, useErrorStore, useAccountsStore } from '@/stores'
import { useRealtimeStore } from '@/stores/realtime'
import { trackInteraction } from '@/utils/interactionTelemetry'
import { accountIdFromThreadId } from '@/utils/threadAccount'
import { accountQuery } from '@/utils/accountViewSession'
import { navigateToStart, prefetchStartWorkspace } from '@/utils/routePrefetch'
import { vMotionPause } from '@/directives/motionPause'
import { vPointerGlow } from '@/directives/pointerGlow'

const { t } = useI18n()
const router = useRouter()
const route = router.currentRoute
const workflowStore = useWorkflowStore()
const toastStore = useToastStore()
const errorStore = useErrorStore()
const accountsStore = useAccountsStore()
const isPromotingWorkspace = ref(false)

/** Thread owner may differ from workspace active when opened from History. */
const threadAccountId = computed(() => {
  // Prefer authoritative status payload; fall back to thread-id minting scheme.
  const fromState = workflowStore.effectiveState?.account_id
  if (fromState) return fromState
  return accountIdFromThreadId(workflowStore.activeThreadId)
})
const isThreadFromOtherAccount = computed(() => {
  const tid = threadAccountId.value
  const active = accountsStore.activeAccountId
  return !!(tid && active && tid !== active)
})
const threadAccountName = computed(() => {
  const id = threadAccountId.value
  if (!id) return t('nav.accountSelect')
  return accountsStore.accounts.find(a => a.id === id)?.name?.trim() || id.slice(0, 8)
})
const workspaceAccountName = computed(
  () => accountsStore.activeAccount?.name?.trim() || t('nav.accountSelect'),
)

async function promoteThreadAccountToWorkspace() {
  const accountId = threadAccountId.value
  if (!accountId || accountId === accountsStore.activeAccountId || isPromotingWorkspace.value) return
  isPromotingWorkspace.value = true
  try {
    await accountsStore.setActiveAccount(accountId)
    toastStore.success(
      t('history.workspaceSwitched'),
      t('history.workspaceSwitchedDetail', { name: threadAccountName.value }),
    )
  } catch (e: unknown) {
    toastStore.error(
      t('history.switchAccountFailed'),
      e instanceof Error ? e.message : String(e),
    )
  } finally {
    isPromotingWorkspace.value = false
  }
}

const showOptimization = computed(() =>
  workflowStore.currentPhase === 'creating' ||
  workflowStore.isAwaitingDraft ||
  workflowStore.isAwaitingChoice
)
const showBloggerSelection = computed(() =>
  workflowStore.isAwaitingBloggerSelection
)
const showBriefUpload = computed(() =>
  !workflowStore.isReplayMode &&
  (workflowStore.isAwaitingBrief ||
  (workflowStore.currentPhase === 'briefing' && !workflowStore.briefUploadedText))
)
const showBriefContent = computed(() => {
  const bc = workflowStore.effectiveState?.brief_content
  return bc && Object.keys(bc).length > 0 && (bc.brand_name || bc.raw_text)
})
const isLoading = computed(() => workflowStore.isLoading && !workflowStore.workflowState)
const hasError = computed(() => workflowStore.error !== null)

// DB-06: chips that jump straight to the decision/input panel.
const todoChips = computed(() => {
  const chips: { anchor: string; label: string }[] = []
  if (workflowStore.isAwaitingBrief) {
    chips.push({ anchor: 'panel-brief', label: t('dashboard.hero.todoBrief') })
  }
  if (
    workflowStore.isAwaitingDraft ||
    workflowStore.isAwaitingChoice ||
    workflowStore.isAwaitingRippleDecision ||
    workflowStore.isAwaitingBloggerSelection
  ) {
    chips.push({ anchor: 'panel-action', label: t('dashboard.hero.todoAction') })
  }
  if (workflowStore.isAwaitingReview) {
    chips.push({ anchor: 'panel-action', label: t('dashboard.hero.todoReview') })
  }
  return chips
})

/** Preserve thread ownership when jumping to review / history. */
function reviewPathForThread(threadId: string | null | undefined): string {
  const base = threadId ? `/review/${threadId}` : '/review'
  const q = accountQuery(threadAccountId.value, {
    omitIfEquals: accountsStore.activeAccountId,
  })
  if (!('account' in q)) return base
  return `${base}?account=${encodeURIComponent(q.account)}`
}

function historyPathForThreadAccount(): string {
  const q = accountQuery(threadAccountId.value, {
    omitIfEquals: accountsStore.activeAccountId,
  })
  if (!('account' in q)) return '/history'
  return `/history?account=${encodeURIComponent(q.account)}`
}

const nextAction = computed(() => {
  // Trust status gates first — never offer review when already completed.
  if (workflowStore.isAwaitingReview) {
    return {
      icon: 'CheckCircle',
      title: t('dashboard.nextAction.reviewTitle'),
      description: t('dashboard.nextAction.reviewDesc'),
      label: t('dashboard.nextAction.reviewCta'),
      path: reviewPathForThread(workflowStore.activeThreadId),
      action: 'navigate' as const,
    }
  }
  // DB-04: awaiting_* CTAs jump to the relevant panel (anchor + focus) instead
  // of being a no-op path:'/dashboard'. Brief → brief panel; everything else
  // (draft/choice/ripple/blogger) → ActionButtons zone.
  if (workflowStore.isAwaitingBrief) {
    return {
      icon: 'Pencil',
      title: t('dashboard.nextAction.continueTitle'),
      description: t('dashboard.nextAction.continueDesc'),
      label: t('dashboard.nextAction.continueCta'),
      anchor: 'panel-brief',
      action: 'scroll' as const,
    }
  }
  if (
    workflowStore.isAwaitingDraft ||
    workflowStore.isAwaitingChoice ||
    workflowStore.isAwaitingRippleDecision ||
    workflowStore.isAwaitingBloggerSelection
  ) {
    return {
      icon: 'Pencil',
      title: t('dashboard.nextAction.continueTitle'),
      description: t('dashboard.nextAction.continueDesc'),
      label: t('dashboard.nextAction.continueCta'),
      anchor: 'panel-action',
      action: 'scroll' as const,
    }
  }
  // Stale: graph still has next nodes but no live task — resume is the only fix.
  if (workflowStore.isStale) {
    return {
      icon: 'Play',
      title: t('workflow.staleDetected'),
      description: t('workflow.staleHint'),
      label: t('dashboard.actionButtons.resume'),
      action: 'resume' as const,
    }
  }
  // DB-05: error recovery is a single source — retry resumes the current
  // thread (mirrors ErrorState "retry=resume"), not a fresh /start.
  // Check status as well as phase (terminal status can lag mid-flight phase).
  if (
    workflowStore.currentPhase === 'error'
    || workflowStore.currentStatus === 'error'
  ) {
    return {
      icon: 'RefreshCw',
      title: t('dashboard.hero.errorTitle'),
      description: t('dashboard.hero.errorDescription'),
      label: t('dashboard.nextAction.retryCta'),
      action: 'resume' as const,
    }
  }
  if (
    workflowStore.currentPhase === 'cancelled'
    || workflowStore.currentStatus === 'cancelled'
  ) {
    return {
      icon: 'Rocket',
      title: t('dashboard.nextAction.startTitle'),
      description: t('dashboard.nextAction.startDesc'),
      label: t('dashboard.nextAction.startCta'),
      path: '/start',
      action: 'navigate' as const,
    }
  }
  // Completed: primary outlet is History for the thread's account scope.
  if (
    workflowStore.currentPhase === 'completed'
    || workflowStore.currentStatus === 'completed'
  ) {
    return {
      icon: 'History',
      title: t('dashboard.hero.completedTitle'),
      description: t('dashboard.hero.completedDescription'),
      label: t('dashboard.hero.completedCta'),
      path: historyPathForThreadAccount(),
      action: 'navigate' as const,
    }
  }
  if (workflowStore.currentPhase === 'idle' && workflowStore.currentStatus === 'idle') {
    return {
      icon: 'Rocket',
      title: t('dashboard.nextAction.startTitle'),
      description: t('dashboard.nextAction.startDesc'),
      label: t('dashboard.nextAction.startCta'),
      path: '/start',
      action: 'navigate' as const,
    }
  }
  return null
})

const dashboardHero = computed(() => {
  return getDashboardHero({
    phase: workflowStore.currentPhase,
    status: workflowStore.currentStatus,
    progress: workflowStore.displayProgress,
    isReplay: workflowStore.isReplayMode,
  }, t)
})

// Celebration state
const showCelebration = ref(false)
const hasShownCelebration = ref(false)
// DB-10: real artifact counts for the celebration modal.
const celebrationCopyCount = computed(() => workflowStore.effectiveState?.content_versions?.length ?? null)
const celebrationImageCount = computed(() => {
  const visualPlan = workflowStore.effectiveState?.visual_plan as {
    image_paths?: string[]
    generated_images?: string[]
    image_urls?: string[]
  } | undefined
  // image_prompts/image_count describe a plan, not generated artifacts. Use
  // persisted paths/URLs from the publish pipeline only; an absent list is
  // shown as unavailable by CelebrationModal rather than inventing a count.
  return visualPlan?.image_paths?.length
    ?? visualPlan?.generated_images?.length
    ?? visualPlan?.image_urls?.length
    ?? null
})
const celebrationPostUrl = computed(() => {
  const postUrl = workflowStore.effectiveState?.publish_result?.post_url
  return typeof postUrl === 'string' && postUrl.trim() ? postUrl.trim() : null
})
const canReplayCelebration = computed(() => !workflowStore.isReplayMode)

// Watch for workflow completion — replay snapshots must never trigger the
// "completed" celebration (DB-02/D4: isReplay guards all completed semantics).
watch(
  () => workflowStore.currentPhase,
  (newPhase, oldPhase) => {
    if (workflowStore.isReplayMode) return
    if (newPhase === 'completed' && oldPhase !== 'completed' && !hasShownCelebration.value) {
      showCelebration.value = true
      hasShownCelebration.value = true
      toastStore.success(t('dashboard.completed'), t('dashboard.completedMessage'))
    }
  }
)

const handleCloseCelebration = () => {
  showCelebration.value = false
}

function handleViewCelebrationPost() {
  // A replay snapshot must not turn a historical link into a live action.
  if (workflowStore.isReplayMode || !celebrationPostUrl.value) return
  showCelebration.value = false
}

function handleReplayCelebration() {
  // Keep the replay guard at the Dashboard boundary as well as in the modal.
  if (workflowStore.isReplayMode) return
  showCelebration.value = false
  navigateToStart(router)
}

// Shared ErrorState handlers — API and workflow failures use the same surface.
const handleErrorRetry = () => {
  errorStore.clearError()
  if (workflowStore.activeThreadId) {
    void workflowStore.refreshStatus()
  } else {
    navigateToStart(router)
  }
}

const warmStart = () => {
  void prefetchStartWorkspace({ deep: false, data: true })
}

const handleErrorDismiss = () => {
  errorStore.clearError()
}

// DB-04: scroll to the awaiting panel and focus the first interactive control.
// Respects prefers-reduced-motion (instant jump) per D11.
function scrollToPanel(anchor: string) {
  const el = document.getElementById(anchor)
  if (!el) return
  const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  el.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'center' })
  const focusable = el.querySelector<HTMLElement>(
    'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
  )
  focusable?.focus()
}

function handleNextAction(action: { action: string; path?: string; anchor?: string }) {
  trackInteraction('dashboard_cta_click', { method: action.action })
  if (action.action === 'scroll' && action.anchor) {
    scrollToPanel(action.anchor)
  } else if (action.action === 'resume') {
    void workflowStore.resumeWorkflow()
  } else if (action.path) {
    router.push(action.path)
  }
}

// DB-08: switching tabs must sync the URL so a refresh stays on the active
// thread instead of snapping back to the old route param.
function handleSwitchTab(threadId: string) {
  trackInteraction('dashboard_tab_switch', { method: 'click' })
  workflowStore.switchTab(threadId)
  if (route.value.params.threadId !== threadId) {
    void router.replace({ name: 'dashboard', params: { threadId } })
  }
}

async function handleBriefConfirm(_text: string) {
  // Upload already updated state; resume workflow to proceed with brief_analyzer
  await workflowStore.resumeWorkflow()
  toastStore.success(t('brief.uploadSuccess'), t('brief.confirmed'))
}

async function handleBriefSkip() {
  // Resume with skip decision — brief_gate will mark clarification as resolved
  await workflowStore.resumeWorkflow({ action: 'skip' })
  toastStore.success(t('brief.skipped'))
}

function handleBriefClear() {
  workflowStore.clearBriefUpload()
}

onMounted(async () => {
  const threadId = route.value.params.threadId
  if (typeof threadId === 'string' && threadId && threadId !== workflowStore.activeThreadId) {
    workflowStore.setThreadId(threadId)
  }
  // DB-01: enter replay mode AFTER setThreadId resolves the route param, so a
  // fresh session opening /dashboard/X?replay=true loads the correct thread
  // snapshot instead of silently no-op'ing on an unset activeThreadId.
  if (route.value.query.replay === 'true' && workflowStore.activeThreadId) {
    trackInteraction('dashboard_replay_enter', { method: 'deep_link' })
    workflowStore.enterReplayMode()
  }
  const realtimeStore = useRealtimeStore()
  realtimeStore.connect()
  // Refresh all tabs first — this also cleans up stale IDs from localStorage
  if (workflowStore.openTabIds.length > 0) {
    await workflowStore.refreshAllTabs()
  }
  // Subscribe WebSocket for valid open tabs only (after cleanup)
  const validIds = workflowStore.openTabIds
  if (validIds.length > 0) {
    for (const id of validIds) {
      realtimeStore.subscribeWorkflow(id)
    }
    workflowStore.startPolling(workflowStore.currentPhase === 'planning' ? 3000 : 5000)
  } else if (workflowStore.activeThreadId && workflowStore.workflowStates.has(workflowStore.activeThreadId)) {
    // Only subscribe if the active thread has valid state
    realtimeStore.subscribeWorkflow(workflowStore.activeThreadId)
    workflowStore.refreshStatus()
    workflowStore.startPolling(workflowStore.currentPhase === 'planning' ? 3000 : 5000)
  }
})

onUnmounted(() => {
  workflowStore.stopPolling()
})
</script>

<template>
  <div>
    <!-- Workflow Tab Bar (sticky) -->
    <div class="pb-1">
      <WorkflowTabBar
        v-if="workflowStore.openTabIds.length > 0"
        :tabs="workflowStore.visibleTabs"
        :active-thread-id="workflowStore.activeThreadId"
        :has-overflow="workflowStore.hasOverflow"
        :overflow-tabs="workflowStore.overflowTabs"
        :workspace-account-id="accountsStore.activeAccountId"
        @switch="handleSwitchTab"
        @close="workflowStore.closeTab($event)"
        @rename="(id, label) => workflowStore.renameTab(id, label)"
      />
    </div>

    <div v-if="isThreadFromOtherAccount" class="app-page-content px-0 pb-0 pt-2 md:pt-3">
      <AccountViewNotice
        variant="viewOnly"
        data-testid="dashboard-cross-account"
        :message="t('dashboard.crossAccountBanner', {
          view: threadAccountName,
          workspace: workspaceAccountName,
        })"
      >
        <template #actions>
          <NeonButton
            variant="cyan"
            size="sm"
            class="min-h-11"
            :loading="isPromotingWorkspace"
            @click="promoteThreadAccountToWorkspace"
          >
            {{ t('history.useAsWorkspace', { name: threadAccountName }) }}
          </NeonButton>
          <NeonButton
            variant="ghost"
            size="sm"
            class="min-h-11"
            @click="router.push({ name: 'history', query: threadAccountId ? { account: threadAccountId } : {} })"
          >
            {{ t('dashboard.openAccountHistory') }}
          </NeonButton>
        </template>
      </AccountViewNotice>
    </div>

    <DashboardSkeleton v-if="isLoading" />
    <div v-else class="space-y-3 md:space-y-5">
      <ErrorState v-if="hasError" />

      <!-- API errors use the same component in presentational mode. Keep one
           primary error surface when workflow and request errors overlap. -->
      <ErrorState
        v-else-if="errorStore.hasError && errorStore.errorType"
        :variant="errorStore.errorType"
        :message="errorStore.errorMessage"
        :retry-count="errorStore.retryCount"
        @retry="handleErrorRetry"
        @dismiss="handleErrorDismiss"
      />

      <!-- State-aware hero: the visual hierarchy starts with the current state. -->
      <section
        v-motion-pause
        v-pointer-glow
        class="dash-hero studio-card studio-rise"
        :class="`dash-hero-${dashboardHero.tone}`"
        :aria-label="t('dashboard.hero.eyebrow')"
      >
        <span class="pointer-glow-layer dash-hero-pointer-glow" aria-hidden="true" />
        <span class="dash-hero-watermark" aria-hidden="true">{{ String(dashboardHero.progress).padStart(2, '0') }}</span>
        <div class="dash-hero-top">
          <div class="dash-hero-copy">
            <div class="dash-hero-mark" aria-hidden="true">
              <AppIcon :name="dashboardHero.icon" size="lg" :variant="dashboardHero.tone === 'rose' ? 'pink' : dashboardHero.tone === 'violet' ? 'purple' : dashboardHero.tone === 'amber' ? 'peach' : 'cyan'" aria-hidden="true" />
            </div>
            <div class="min-w-0">
              <p class="studio-eyebrow studio-eyebrow-plain">{{ t('dashboard.hero.eyebrow') }}</p>
              <h1 class="dash-hero-title studio-display">{{ dashboardHero.title }}</h1>
              <p class="dash-hero-desc">{{ dashboardHero.description }}</p>
            </div>
          </div>
          <!-- Status pill flips only on state transitions — the one polite
               live region in the hero (progress % ticks stay silent). -->
          <span class="dash-hero-status studio-chip" role="status">
            <span class="dash-hero-status-dot" aria-hidden="true" />
            {{ dashboardHero.status }}
          </span>
        </div>
        <div class="dash-hero-progress">
          <div class="dash-hero-track" role="progressbar" :aria-valuenow="dashboardHero.progress" aria-valuemin="0" aria-valuemax="100" :aria-label="t('dashboard.header.progress')">
            <div class="dash-hero-fill" :style="{ width: `${dashboardHero.progress}%` }" />
          </div>
          <span class="dash-hero-percent studio-num">{{ t('dashboard.hero.progressLabel', { percent: dashboardHero.progress }) }}</span>
        </div>
      </section>

      <!-- DB-06: quick "待办" chips under the hero to reach the decision panel
           without scrolling a long page. Reuses DB-04 anchors. -->
      <div
        v-if="todoChips.length"
        class="dash-todo-row flex flex-wrap items-center gap-2"
        role="navigation"
        :aria-label="t('dashboard.hero.todoLabel')"
      >
        <span class="studio-label">{{ t('dashboard.hero.todoLabel') }}</span>
        <button
          v-for="chip in todoChips"
          :key="chip.anchor"
          type="button"
          class="dash-todo-chip"
          @click="scrollToPanel(chip.anchor)"
        >
          {{ chip.label }}
        </button>
      </div>

      <!-- One prominent next step prevents users from scanning the full timeline. -->
      <div v-if="nextAction" class="dash-next studio-card flex flex-col items-stretch gap-3 md:flex-row md:items-center">
        <div class="dash-next-icon flex shrink-0 items-center justify-center" aria-hidden="true">
          <AppIcon :name="nextAction.icon" size="md" variant="white" />
        </div>
        <div class="min-w-0 flex-1">
          <div class="dash-next-title">{{ nextAction.title }}</div>
          <p class="dash-next-desc mt-0.5">{{ nextAction.description }}</p>
        </div>
        <NeonButton variant="pink" size="sm" class="min-h-11 shrink-0" @click="handleNextAction(nextAction)">
          {{ nextAction.label }}
          <AppIcon name="ArrowRight" size="sm" variant="white" aria-hidden="true" />
        </NeonButton>
      </div>

      <!-- Stale Workflow Recovery -->
      <div v-if="workflowStore.isStale" class="rounded-xl p-3 md:p-4 liquid-glass-amber liquid-glass-hover">
        <div class="flex items-start gap-2 md:gap-3">
          <div class="w-8 h-8 md:w-10 md:h-10 rounded-lg bg-amber-100 flex items-center justify-center flex-shrink-0">
            <AppIcon name="AlertTriangle" size="md" variant="peach" />
          </div>
          <div class="flex-1 min-w-0">
            <div class="text-amber-700 font-semibold text-sm mb-1">{{ t('workflow.staleDetected') }}</div>
            <p class="text-amber-600 text-xs md:text-sm mb-2">{{ t('workflow.staleHint') }}</p>
            <button
              @click="workflowStore.resumeWorkflow()"
              class="btn-sm bg-amber-100 text-amber-600 hover:bg-amber-200 text-xs"
            >
              {{ t('dashboard.actionButtons.resume') }}
            </button>
          </div>
        </div>
      </div>

      <!-- Publish Error Recovery -->
      <div v-if="workflowStore.publishError" class="liquid-glass-rose rounded-xl p-3 md:p-4">
        <div class="flex items-start gap-2 md:gap-3">
          <div class="w-8 h-8 md:w-10 md:h-10 rounded-lg bg-rose-100 flex items-center justify-center flex-shrink-0">
            <AppIcon name="AlertTriangle" size="md" variant="pink" />
          </div>
          <div class="flex-1 min-w-0">
            <div class="text-rose-700 font-semibold text-sm mb-1">{{ t('dashboard.publishFailed') }}</div>
            <p class="text-rose-600 text-xs md:text-sm mb-2">{{ workflowStore.publishError.message }}</p>
            <div v-if="workflowStore.publishError.recovery" class="space-y-2">
              <p class="text-xs text-rose-500">{{ workflowStore.publishError.recovery.hint }}</p>
              <div class="flex flex-wrap items-center gap-2">
                <button
                  v-if="workflowStore.publishError.recovery.action === 'retry'"
                  @click="workflowStore.retryPublish()"
                  class="btn-sm bg-rose-100 text-rose-600 hover:bg-rose-200 text-xs"
                >
                  {{ workflowStore.publishError.recovery.action_label }}
                </button>
                <button
                  v-if="workflowStore.publishError.recovery.action === 'revise_content'"
                  @click="router.push(reviewPathForThread(workflowStore.activeThreadId))"
                  class="btn-sm bg-amber-100 text-amber-600 hover:bg-amber-200 text-xs"
                >
                  {{ workflowStore.publishError.recovery.action_label }}
                </button>
                <button
                  v-if="workflowStore.publishError.recovery.action === 'reconfigure'"
                  type="button"
                  @mouseenter="warmStart"
                  @focus="warmStart"
                  @click="navigateToStart(router)"
                  class="btn-sm bg-violet-100 text-violet-600 hover:bg-violet-200 text-xs"
                >
                  {{ workflowStore.publishError.recovery.action_label }}
                </button>
                <button
                  v-if="workflowStore.publishError.recovery.action === 'retry_later'"
                  @click="workflowStore.resumeWorkflow()"
                  class="btn-sm bg-amber-100 text-amber-600 hover:bg-amber-200 text-xs"
                >
                  {{ workflowStore.publishError.recovery.action_label }}
                </button>
                <button
                  v-if="workflowStore.publishError.recovery.action === 'provide_images'"
                  @click="router.push(reviewPathForThread(workflowStore.activeThreadId))"
                  class="btn-sm bg-teal-100 text-teal-600 hover:bg-teal-200 text-xs"
                >
                  {{ workflowStore.publishError.recovery.action_label }}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <WorkflowHeader />

      <!-- Replay mode banner -->
      <div v-if="workflowStore.isReplayMode" class="rounded-xl p-3 md:p-4 liquid-glass-violet liquid-glass-hover">
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-2 md:gap-3 min-w-0">
            <div class="w-8 h-8 md:w-10 md:h-10 rounded-lg bg-violet-100 flex items-center justify-center flex-shrink-0">
              <AppIcon name="History" size="md" variant="purple" />
            </div>
            <div class="min-w-0">
              <div class="text-violet-700 font-semibold text-sm">{{ t('workflow.replayMode') }}</div>
              <p class="text-violet-500 text-xs truncate">{{ t('workflow.replayModeDesc') }}</p>
            </div>
          </div>
          <NeonButton variant="ghost" size="sm" @click="workflowStore.exitReplayMode()">
            {{ t('workflow.exitReplay') }}
          </NeonButton>
        </div>
      </div>

      <!-- Brief Content Summary (shown after brief is parsed) -->
      <div v-if="showBriefContent && !showBriefUpload" class="rounded-xl p-3 md:p-4 liquid-glass">
        <div class="flex items-center gap-2 mb-3">
          <AppIcon name="FileText" size="sm" variant="pink" />
          <span class="text-sm font-semibold text-slate-700">{{ t('brief.contentTitle') }}</span>
          <span v-if="workflowStore.effectiveState?.brief_content?.confidence != null" class="text-[10px] px-1.5 py-0.5 rounded-full"
            :class="(workflowStore.effectiveState?.brief_content?.confidence ?? 0) >= 0.6 ? 'bg-teal-50 text-teal-600' : 'bg-amber-50 text-amber-600'">
            {{ Math.round((workflowStore.effectiveState?.brief_content?.confidence ?? 0) * 100) }}%
          </span>
        </div>
        <div class="space-y-2">
          <div v-if="workflowStore.effectiveState?.brief_content?.brand_name" class="flex items-start gap-2">
            <span class="text-xs text-slate-400 min-w-[60px]">{{ t('brief.brand') }}</span>
            <span class="text-sm text-slate-700 font-medium">{{ workflowStore.effectiveState.brief_content.brand_name }}</span>
          </div>
          <div v-if="workflowStore.effectiveState?.brief_content?.product_name" class="flex items-start gap-2">
            <span class="text-xs text-slate-400 min-w-[60px]">{{ t('brief.product') }}</span>
            <span class="text-sm text-slate-700 font-medium">{{ workflowStore.effectiveState.brief_content.product_name }}</span>
          </div>
          <div v-if="workflowStore.effectiveState?.brief_content?.content_direction" class="flex items-start gap-2">
            <span class="text-xs text-slate-400 min-w-[60px]">{{ t('brief.direction') }}</span>
            <span class="text-sm text-slate-700">{{ workflowStore.effectiveState.brief_content.content_direction }}</span>
          </div>
          <div v-if="workflowStore.effectiveState?.brief_content?.selling_points?.length" class="flex items-start gap-2">
            <span class="text-xs text-slate-400 min-w-[60px]">{{ t('brief.sellingPoints') }}</span>
            <div class="flex flex-wrap gap-1">
              <span v-for="sp in workflowStore.effectiveState.brief_content.selling_points" :key="sp" class="text-[11px] px-1.5 py-0.5 rounded bg-pink-50 text-pink-600">{{ sp }}</span>
            </div>
          </div>
          <div v-if="workflowStore.effectiveState?.brief_content?.required_hashtags?.length" class="flex items-start gap-2">
            <span class="text-xs text-slate-400 min-w-[60px]">{{ t('brief.hashtags') }}</span>
            <div class="flex flex-wrap gap-1">
              <span v-for="tag in workflowStore.effectiveState.brief_content.required_hashtags" :key="tag" class="text-[11px] px-1.5 py-0.5 rounded bg-teal-50 text-teal-600">#{{ tag }}</span>
            </div>
          </div>
          <details v-if="workflowStore.effectiveState?.brief_content?.raw_text" class="mt-2">
            <summary class="text-xs text-slate-400 cursor-pointer hover:text-slate-600">{{ t('brief.viewRaw') }}</summary>
            <pre class="mt-1.5 p-2.5 rounded-lg bg-slate-50 text-xs text-slate-600 whitespace-pre-wrap max-h-40 overflow-y-auto dark-explicit dark:bg-slate-800/70 dark:text-slate-300">{{ workflowStore.effectiveState.brief_content.raw_text }}</pre>
          </details>
        </div>
      </div>

      <!-- Brief PDF Upload (shown when awaiting brief input) -->
      <div v-if="showBriefUpload" id="panel-brief" class="rounded-xl p-3 md:p-4 bg-gradient-to-br from-neon-pink/5 to-neon-peach/5 border border-neon-pink/20">
        <BriefFileUpload
          :is-uploading="workflowStore.isBriefUploading"
          :uploaded-text="workflowStore.briefUploadedText"
          :source-type="workflowStore.briefSourceType"
          :thread-id="workflowStore.currentThreadId || ''"
          @upload="(file: File) => workflowStore.uploadBriefPdf(workflowStore.currentThreadId!, file)"
          @confirm="handleBriefConfirm"
          @clear="handleBriefClear"
        />
        <!-- Skip button when brief_gate interrupted (has clarification questions) -->
        <div v-if="workflowStore.isAwaitingBrief && workflowStore.effectiveState?.brief_content?.raw_text" class="flex justify-end mt-3">
          <NeonButton variant="ghost" size="sm" @click="handleBriefSkip">
            <span class="text-xs">{{ t('brief.skipClarification') }}</span>
          </NeonButton>
        </div>
      </div>

      <WorkflowTimeline />
      <ContentCards />
      <WorkflowWorkspacePanel :thread-id="workflowStore.activeThreadId ?? undefined" />
      <BloggerSelectionPanel v-if="showBloggerSelection" />
      <OptimizationPanel v-if="showOptimization" />
      <div id="panel-action">
        <ActionButtons />
      </div>
    </div>

    <!-- Celebration Modal -->
    <CelebrationModal
      :show="showCelebration"
      :copy-count="celebrationCopyCount"
      :image-count="celebrationImageCount"
      :post-url="celebrationPostUrl"
      :can-replay="canReplayCelebration"
      @close="handleCloseCelebration"
      @view-post="handleViewCelebrationPost"
      @replay="handleReplayCelebration"
    />
  </div>
</template>

<style scoped>
.dash-hero {
  --dash-tone: var(--studio-accent);
  --dash-tone-soft: var(--studio-accent-soft);
  isolation: isolate;
  overflow: hidden;
  padding: clamp(1.15rem, 2.6vw, 2.1rem);
  background: var(--studio-surface);
}

.dash-hero-emerald,
.dash-hero-cyan {
  --dash-tone: var(--studio-pine);
  --dash-tone-soft: var(--studio-pine-soft);
}

.dash-hero-violet,
.dash-hero-pink {
  --dash-tone: var(--studio-accent);
}

.dash-hero-amber {
  --dash-tone: var(--studio-gold);
  --dash-tone-soft: var(--studio-gold-soft);
}

.dash-hero::before {
  content: '';
  position: absolute;
  right: -3rem;
  top: -5rem;
  width: 24rem;
  height: 24rem;
  border-radius: 50%;
  background: radial-gradient(circle, var(--dash-tone-soft), transparent 68%);
  opacity: 0.9;
  pointer-events: none;
  animation: dash-aura-drift 18s ease-in-out infinite;
  will-change: transform, opacity;
}

.dash-hero::after {
  content: '';
  position: absolute;
  left: 24%;
  bottom: -13rem;
  z-index: -1;
  width: 28rem;
  height: 28rem;
  border-radius: 50%;
  pointer-events: none;
  background:
    radial-gradient(circle at 42% 48%, rgba(var(--studio-pine-rgb), 0.13), transparent 56%),
    radial-gradient(circle at 68% 52%, rgba(var(--studio-plum-rgb), 0.115), transparent 60%);
  opacity: 0.72;
  animation: dash-aura-cool-drift 24s ease-in-out infinite;
  will-change: transform, opacity;
}

/* The state-aware hero joins Start and Showcase with one cursor-following
   pearly light. The directive installs listeners only for fine pointers;
   touch, coarse pointers and reduced-motion keep this layer invisible. */
.dash-hero .pointer-glow-layer {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 0;
  width: 32rem;
  height: 32rem;
  margin: -16rem 0 0 -16rem;
  border-radius: 50%;
  pointer-events: none;
  background: radial-gradient(
    circle,
    rgba(var(--studio-accent-rgb), 0.14),
    rgba(var(--studio-gold-rgb), 0.08) 30%,
    rgba(var(--studio-pine-rgb), 0.05) 52%,
    transparent 72%
  );
  opacity: 0;
  transform: translate3d(var(--pgx, 0px), var(--pgy, 0px), 0);
  transition: opacity 0.45s ease;
}

html.dark .dash-hero .pointer-glow-layer {
  background: radial-gradient(
    circle,
    rgba(var(--studio-ink-rgb), 0.1),
    rgba(var(--studio-accent-rgb), 0.08) 28%,
    rgba(var(--studio-gold-rgb), 0.05) 44%,
    rgba(var(--studio-pine-rgb), 0.04) 58%,
    transparent 72%
  );
}

.dash-hero.pointer-glow-active .pointer-glow-layer {
  opacity: 1;
  will-change: transform;
}

@keyframes dash-aura-cool-drift {
  0%, 100% { opacity: 0.56; transform: translate3d(0, 0, 0) scale(1); }
  50% { opacity: 0.9; transform: translate3d(1.1rem, -0.8rem, 0) scale(1.045); }
}

@keyframes dash-aura-drift {
  0%, 100% {
    opacity: 0.72;
    transform: translate3d(0, 0, 0) scale(1);
  }
  50% {
    opacity: 0.95;
    transform: translate3d(-0.65rem, 0.45rem, 0) scale(1.035);
  }
}

.dash-hero-watermark {
  position: absolute;
  right: clamp(1rem, 3vw, 2.4rem);
  top: 50%;
  color: transparent;
  font-family: var(--studio-font-display);
  font-size: clamp(4.8rem, 9vw, 8rem);
  font-weight: 700;
  font-style: italic;
  letter-spacing: -0.06em;
  line-height: 1;
  -webkit-text-stroke: 1px var(--studio-line-strong);
  transform: translateY(-56%);
  user-select: none;
  pointer-events: none;
}

.dash-hero-top {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.dash-hero-copy {
  display: flex;
  min-width: 0;
  align-items: flex-start;
  gap: 0.65rem;
}

.dash-hero-mark {
  display: inline-flex;
  width: 2rem;
  height: 2rem;
  flex: none;
  align-items: center;
  justify-content: center;
  margin-top: 0.15rem;
  border: 1px solid var(--studio-line);
  border-radius: 11px;
  background: var(--studio-surface-soft);
}

.dash-hero-title {
  margin-top: 0.3rem;
  color: var(--studio-ink);
  font-size: 1.4rem;
  letter-spacing: -0.035em;
  line-height: 1.18;
}

.dash-hero-desc {
  margin-top: 0.45rem;
  max-width: 38rem;
  color: var(--studio-muted);
  font-size: 0.84rem;
  line-height: 1.75;
}

.dash-hero-status {
  align-self: flex-start;
  min-height: 2rem;
  padding-inline: 0.75rem;
  background: var(--studio-surface);
}

.dash-hero-status-dot {
  position: relative;
  width: 0.38rem;
  height: 0.38rem;
  border-radius: 999px;
  background: var(--dash-tone);
}

.dash-hero-status-dot::after {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: inherit;
  background: var(--dash-tone);
  animation: dash-status-ring 2.7s cubic-bezier(0.22, 1, 0.36, 1) infinite;
  pointer-events: none;
}

@keyframes dash-status-ring {
  0% {
    opacity: 0.6;
    transform: scale(1);
  }
  72%, 100% {
    opacity: 0;
    transform: scale(3.1);
  }
}

.dash-hero-progress {
  position: relative;
  display: flex;
  align-items: center;
  gap: 0.85rem;
  margin-top: 1.35rem;
  padding-top: 1.15rem;
  border-top: 1px solid var(--studio-line);
}

.dash-hero-track {
  height: 0.45rem;
  min-width: 0;
  flex: 1;
  overflow: hidden;
  border-radius: 999px;
  background: var(--studio-surface-soft);
}

.dash-hero-fill {
  position: relative;
  height: 100%;
  overflow: hidden;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--studio-accent-fill-hover), var(--studio-accent));
  transition: width 0.5s cubic-bezier(0.22, 1, 0.36, 1);
}

.dash-hero-fill::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(100deg, transparent 22%, rgba(255, 255, 255, 0.42) 50%, transparent 78%);
  transform: translate3d(-110%, 0, 0);
  animation: dash-progress-sheen 3.6s cubic-bezier(0.4, 0, 0.2, 1) infinite;
  pointer-events: none;
}

@keyframes dash-progress-sheen {
  0%, 38% {
    transform: translate3d(-110%, 0, 0);
  }
  68%, 100% {
    transform: translate3d(110%, 0, 0);
  }
}

.dash-hero.motion-paused::before,
.dash-hero.motion-paused::after,
.dash-hero.motion-paused .dash-hero-status-dot::after,
.dash-hero.motion-paused .dash-hero-fill::after {
  animation-play-state: paused;
}

.dash-hero-percent {
  flex: none;
  color: var(--studio-ink-soft);
  font-size: 0.72rem;
  font-weight: 650;
  line-height: 1.5;
}

.dash-todo-row {
  padding-inline: 0.2rem;
}

.dash-todo-chip {
  display: inline-flex;
  min-height: 2.75rem;
  align-items: center;
  border: 1px solid rgba(var(--studio-accent-rgb), 0.24);
  border-radius: 999px;
  background: var(--studio-accent-soft);
  padding: 0.35rem 0.95rem;
  color: var(--studio-accent-ink);
  font-size: 0.76rem;
  font-weight: 650;
  line-height: 1.4;
  transition: transform 0.2s ease, border-color 0.2s ease;
}

.dash-todo-chip:hover {
  transform: translateY(-1px);
  border-color: var(--studio-accent);
}

.dash-next {
  gap: 0.85rem;
  border-color: var(--studio-stage-line);
  border-radius: 20px;
  background: var(--studio-stage);
  padding: 0.9rem 1rem;
  color: var(--studio-stage-ink);
  box-shadow: var(--studio-shadow-md);
}

.dash-next-icon {
  width: 2.35rem;
  height: 2.35rem;
  border-radius: 12px;
  background: rgba(var(--studio-accent-rgb), 0.18);
  color: #fff;
}

.dash-next-title {
  color: var(--studio-stage-ink);
  font-family: var(--studio-font-display);
  font-size: 0.98rem;
  font-weight: 700;
  line-height: 1.4;
}

.dash-next-desc {
  color: var(--studio-stage-muted);
  font-size: 0.76rem;
  line-height: 1.65;
}

html:not(.dark) .dash-next {
  border-color: rgba(var(--studio-accent-rgb), 0.16);
  background:
    radial-gradient(20rem 12rem at 96% 10%, rgba(var(--studio-gold-rgb), 0.1), transparent 68%),
    linear-gradient(135deg, var(--studio-surface) 0%, var(--studio-surface-soft) 100%);
  color: var(--studio-ink);
  box-shadow: 0 20px 38px -28px rgba(var(--studio-shadow-rgb), 0.26);
}

html:not(.dark) .dash-next-icon {
  background: var(--studio-accent-soft);
  color: var(--studio-accent-ink);
}

html:not(.dark) .dash-next-icon :deep(svg) {
  color: var(--studio-accent-ink) !important;
}

html:not(.dark) .dash-next-title {
  color: var(--studio-ink);
}

html:not(.dark) .dash-next-desc {
  color: var(--studio-ink-soft);
}

@media (min-width: 640px) {
  .dash-hero-top {
    flex-direction: row;
    align-items: flex-start;
    justify-content: space-between;
    gap: 1.5rem;
  }

  .dash-hero-status {
    flex: none;
  }
}

@media (min-width: 768px) {
  .dash-hero-mark {
    width: 3.2rem;
    height: 3.2rem;
    border-radius: 16px;
  }

  .dash-hero-copy {
    gap: 0.9rem;
  }

  .dash-hero-title {
    font-size: clamp(1.6rem, 2.7vw, 2.25rem);
  }

  .dash-hero-progress {
    margin-top: 1.6rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  .dash-hero-fill,
  .dash-todo-chip {
    transition: none;
  }

  .dash-hero::before,
  .dash-hero::after,
  .dash-hero-status-dot::after,
  .dash-hero-fill::after {
    animation: none !important;
  }

  .dash-hero-status-dot::after {
    opacity: 0 !important;
  }

  .dash-todo-chip:hover {
    transform: none;
  }
}

@media (max-width: 639px) {
  .dash-hero::before,
  .dash-hero::after {
    animation: none;
    will-change: auto;
  }
}
</style>
