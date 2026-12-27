<script setup lang="ts">
import { useRouter, useRoute } from 'vue-router'
import { ref, onMounted, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { vPointerGlow } from '@/directives/pointerGlow'
import AppIcon from '@/components/AppIcon.vue'
import BrandMark from '@/components/BrandMark.vue'
import PreLaunchChecklist from '@/components/PreLaunchChecklist.vue'
import WorkflowStartForm from '@/components/WorkflowStartForm.vue'
import ConfirmStartModal from '@/components/ConfirmStartModal.vue'
import LearningRecommendationsPanel from '@/components/LearningRecommendationsPanel.vue'
import type { WorkflowConfig, WorkflowMode } from '@/components/WorkflowStartForm.vue'
import { useAccountsStore, useWorkflowStore } from '@/stores'
import { prefetchAgentTuiChunk } from '@/api/agent'
import { localizeNiche } from '@/utils/niche'
import { prefetchRouteChunk } from '@/utils/routePrefetch'
import { vMotionPause } from '@/directives/motionPause'

const { t } = useI18n()

const router = useRouter()
const route = useRoute()
const workflowStore = useWorkflowStore()
const accountsStore = useAccountsStore()
const isStarting = ref(false)
const showConfirm = ref(false)
const startFormRef = ref<InstanceType<typeof WorkflowStartForm> | null>(null)
const checklistRef = ref<InstanceType<typeof PreLaunchChecklist> | null>(null)

// Pre-filled topic from analytics
const prefilledTopic = ref<string | null>(null)
const prefilledNiche = computed(() => {
  const niche = route.query.niche
  return typeof niche === 'string' && niche.trim() ? niche : undefined
})

// Form state
const formConfig = ref<WorkflowConfig>({
  accountId: '',
  phase: 'scouting',
  dryRun: false,
  autoPublish: false,
  niche: '母婴',
  workflowMode: 'trend' as WorkflowMode,
})

// ConfirmStartModal only receives trend/brief (free mode never opens it).
// Narrow the form's WorkflowMode to the modal's strict prop type.
const confirmWorkflowMode = computed<'trend' | 'brief'>(() =>
  formConfig.value.workflowMode === 'brief' ? 'brief' : 'trend'
)
const selectedAccountName = computed(() =>
  accountsStore.accounts.find((account) => account.id === formConfig.value.accountId)?.name || ''
)
const selectedAccountNiche = computed(() =>
  accountsStore.accounts.find((account) => account.id === formConfig.value.accountId)?.niche?.trim() || formConfig.value.niche
)
const hasSelectedAccount = computed(() => Boolean(formConfig.value.accountId && selectedAccountName.value))

// Surface required-check failures near the primary CTA (hint only, no gating).
const checklistBlocked = computed(() => checklistRef.value?.readiness?.status === 'blocked')

const handleAccountChange = (accountId: string) => {
  // Keep the summary Hero in sync with the form's internal selection. The form
  // remains the source of truth for the complete submitted configuration.
  formConfig.value.accountId = accountId
}

const applyRecommendedTopic = (topic: string) => {
  const next = (topic || '').trim()
  if (!next) return
  prefilledTopic.value = next
  startFormRef.value?.applyTopic?.(next)
}

// Check for topic and niche query params from analytics
onMounted(() => {
  // Heavy chunks are intent-driven: selecting Free mode warms TUI in the
  // WorkflowStartForm watcher; submitting/dashboard actions warm their route.
  const topic = route.query.topic as string
  const niche = route.query.niche as string
  if (topic) {
    prefilledTopic.value = topic
  }
  if (niche) {
    formConfig.value.niche = niche
  }
})

const goToDashboard = () => {
  void prefetchRouteChunk('dashboard')
  router.push('/dashboard')
}

const goToHistory = () => {
  void prefetchRouteChunk('history')
  router.push('/history')
}

// Single submit entry: form emit('submit') → getConfig → branch by mode.
// Async so the free branch can guard against rapid double-clicks (router.push
// is a Promise; isStarting disables the submit button via :is-loading while
// the navigation is in flight, mirroring the trend/brief confirmStart guard).
const handleSubmit = async () => {
  if (startFormRef.value) {
    formConfig.value = startFormRef.value.getConfig()
  }
  // Trend/brief confirm dialog is about to open — warm dashboard for after start.
  if (formConfig.value.workflowMode !== 'free') {
    void prefetchRouteChunk('dashboard')
  }
  if (formConfig.value.workflowMode === 'free') {
    isStarting.value = true
    try {
      // Ensure chunk is warm before navigation (no-op if already cached).
      prefetchAgentTuiChunk()
      const query: Record<string, string> = { mode: 'free' }
      // Free Creation is a goal hand-off, not a trend topic. Keep the legacy
      // topic query as a read-only fallback so old bookmarks still work.
      const goal = formConfig.value.goal
        || prefilledTopic.value
        || (route.query.goal as string)
        || (route.query.topic as string)
      const niche = formConfig.value.niche || (route.query.niche as string)
      if (goal) query.goal = goal
      if (niche) query.niche = niche
      if (formConfig.value.accountId) query.account_id = formConfig.value.accountId
      await router.push({ name: 'tui', query })
    } finally {
      isStarting.value = false
    }
    return
  }
  showConfirm.value = true
}

const confirmStart = async () => {
  // ConfirmStartModal is only shown for trend/brief (free mode returns early in handleSubmit),
  // but narrow the type here so the API request type stays strict (trend|brief only).
  const mode = formConfig.value.workflowMode
  if (mode === 'free') return
  isStarting.value = true
  try {
    const result = await workflowStore.startWorkflow(
      formConfig.value.accountId,
      {
        dryRun: formConfig.value.dryRun,
        autoPublish: formConfig.value.autoPublish,
        topic: formConfig.value.topic,
        niche: formConfig.value.niche,
        workflowMode: mode,
        briefText: formConfig.value.briefText,
      }
    )
    // If a PDF was queued before the workflow started, upload it now
    const threadId = result?.thread_id
    if (threadId && threadId !== 'pending' && startFormRef.value?.pendingPdfFile) {
      await startFormRef.value.uploadPendingPdf(threadId)
    }
    showConfirm.value = false
    // Chunk should already be warm from onMounted; ensure before navigate.
    void prefetchRouteChunk('dashboard')
    router.push('/dashboard')
  } finally {
    isStarting.value = false
  }
}
</script>

<template>
  <div class="home-page home-studio">
    <!-- Editorial studio cover -->
    <section v-motion-pause v-pointer-glow class="home-hero studio-card-stage studio-rise" aria-labelledby="home-welcome-title">
      <span class="pointer-glow-layer home-pointer-glow" aria-hidden="true" />
      <div class="home-hero-grid" aria-hidden="true" />
      <div class="home-hero-glow" aria-hidden="true" />
      <div class="home-hero-glow home-hero-glow-gold" aria-hidden="true" />
      <div class="home-hero-glow home-hero-glow-pine" aria-hidden="true" />
      <div class="home-hero-glow home-hero-glow-plum" aria-hidden="true" />
      <div class="home-hero-body">
        <div class="min-w-0 max-w-3xl">
          <p class="studio-eyebrow home-hero-eyebrow home-enter" style="--home-delay: 70ms">{{ t('home.eyebrow') }}</p>
          <h1 id="home-welcome-title" class="studio-display home-hero-title home-enter" style="--home-delay: 140ms">{{ t('home.welcomeTitle') }}</h1>
          <p class="home-hero-subtitle home-enter" style="--home-delay: 220ms">{{ t('home.welcomeSubtitle') }}</p>
        </div>

        <div class="home-context home-enter" style="--home-delay: 300ms">
          <div class="flex items-center gap-3">
            <span class="home-context-icon" aria-hidden="true">
              <AppIcon name="UserCheck" size="md" variant="white" />
            </span>
            <div class="min-w-0 flex-1">
              <p class="home-context-label">{{ t('home.currentContext') }}</p>
              <p class="home-context-name truncate">{{ selectedAccountName || t('home.noAccountSelected') }}</p>
              <p class="home-context-niche truncate">
                {{ hasSelectedAccount ? t('home.accountNiche', { niche: localizeNiche(selectedAccountNiche, t) }) : t('home.accountPending') }}
              </p>
            </div>
            <span v-if="hasSelectedAccount" class="home-context-ready">
              <span class="h-1.5 w-1.5 rounded-full bg-emerald-400" aria-hidden="true" />
              {{ t('home.readyBadge') }}
            </span>
          </div>
        </div>
      </div>

      <ol class="home-hero-steps home-enter" style="--home-delay: 360ms" :aria-label="t('home.formIntro')">
        <li v-for="(step, index) in [t('home.stepConfigure'), t('home.stepReview'), t('home.stepCreate')]" :key="step" class="home-hero-step">
          <span class="home-hero-step-num">0{{ index + 1 }}</span>
          <span class="home-hero-step-line" aria-hidden="true" />
          <span class="home-hero-step-label">{{ step }}</span>
        </li>
      </ol>
    </section>

    <!-- Pre-filled topic from analytics -->
    <div v-if="prefilledTopic" class="home-topic-banner studio-card studio-rise" style="--studio-delay: 80ms">
      <span class="home-topic-icon" aria-hidden="true">
        <AppIcon name="Sparkles" size="sm" variant="pink" />
      </span>
      <div class="min-w-0 flex-1">
        <span class="studio-label">{{ t('home.recommendedTopic') }}</span>
        <p class="home-topic-text truncate">{{ prefilledTopic }}</p>
      </div>
      <button
        type="button"
        @click="prefilledTopic = null"
        class="studio-btn studio-btn-quiet studio-btn-sm !min-h-11 !px-3"
        :aria-label="t('common.close')"
      >
        <AppIcon name="X" size="sm" variant="muted" aria-hidden="true" />
      </button>
    </div>

    <PersonalPulseStrip :account-id="formConfig.accountId" />

    <div class="home-layout">
      <div class="home-main">
        <!-- Configuration canvas -->
        <section class="studio-card home-start-panel" aria-labelledby="home-start-title">
          <header class="home-panel-heading">
            <div class="min-w-0">
              <p class="studio-eyebrow studio-eyebrow-plain">{{ t('nav.brandEyebrow') }}</p>
              <h2 id="home-start-title" class="studio-section-title mt-1.5">{{ t('home.startWorkflow') }}</h2>
              <p class="home-panel-desc">{{ t('home.formIntro') }}</p>
            </div>
            <span class="home-panel-seal" aria-hidden="true">
              <BrandMark />
            </span>
          </header>

          <WorkflowStartForm
            ref="startFormRef"
            :initial-topic="prefilledTopic || undefined"
            :initial-niche="prefilledNiche"
            :is-loading="isStarting"
            @account-change="handleAccountChange"
            @submit="handleSubmit"
          />

          <p
            v-if="checklistBlocked"
            role="status"
            class="home-blocked-hint"
          >
            <AppIcon name="AlertTriangle" size="sm" variant="peach" class="mt-0.5 shrink-0" aria-hidden="true" />
            <span>{{ t('home.checklistBlockedHint') }}</span>
          </p>
        </section>
      </div>

      <aside class="home-rail" :aria-label="t('home.railLabel')">
        <!-- Quick access -->
        <section class="studio-card home-rail-card" aria-labelledby="home-shortcuts-title">
          <div class="mb-4 flex items-start gap-3">
            <span class="home-rail-icon" aria-hidden="true">
              <AppIcon name="Sparkles" size="sm" variant="pink" />
            </span>
            <div class="min-w-0">
              <h2 id="home-shortcuts-title" class="home-rail-title">{{ t('home.shortcutTitle') }}</h2>
              <p class="mt-1 text-xs leading-5 text-[color:var(--studio-muted)]">{{ t('home.shortcutDescription') }}</p>
            </div>
          </div>
          <div class="space-y-2">
            <button type="button" class="home-quick-link group" @click="goToDashboard" :disabled="isStarting">
              <span class="home-quick-icon"><AppIcon name="BarChart3" size="sm" variant="cyan" aria-hidden="true" /></span>
              <span class="min-w-0 flex-1 truncate">{{ t('home.viewDashboard') }}</span>
              <AppIcon name="ArrowRight" size="sm" variant="muted" class="transition-transform duration-200 group-hover:translate-x-0.5" aria-hidden="true" />
            </button>
            <button type="button" class="home-quick-link group" @click="goToHistory" :disabled="isStarting">
              <span class="home-quick-icon"><AppIcon name="History" size="sm" variant="cyan" aria-hidden="true" /></span>
              <span class="min-w-0 flex-1 truncate">{{ t('home.history') }}</span>
              <AppIcon name="ArrowRight" size="sm" variant="muted" class="transition-transform duration-200 group-hover:translate-x-0.5" aria-hidden="true" />
            </button>
          </div>
        </section>

        <LearningRecommendationsPanel
          :account-id="formConfig.accountId"
          @apply-topic="applyRecommendedTopic"
        />

        <PreLaunchChecklist ref="checklistRef" />
      </aside>
    </div>

    <!-- Confirmation Modal -->
    <ConfirmStartModal
      :is-open="showConfirm"
      :account-id="formConfig.accountId"
      :account-name="selectedAccountName"
      :phase="formConfig.phase"
      :dry-run="formConfig.dryRun"
      :auto-publish="formConfig.autoPublish"
      :niche="formConfig.niche"
      :workflow-mode="confirmWorkflowMode"
      :brief-text="formConfig.briefText"
      :is-loading="isStarting"
      @confirm="confirmStart"
      @cancel="showConfirm = false"
    />
  </div>
</template>

<style scoped>
.home-studio {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
  width: 100%;
  max-width: 95rem;
  margin-inline: auto;
}

.home-hero {
  isolation: isolate;
  padding: 0;
}

.home-hero-grid {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(var(--studio-ink-rgb), 0.04) 1px, transparent 1px),
    linear-gradient(90deg, rgba(var(--studio-ink-rgb), 0.04) 1px, transparent 1px);
  background-size: 46px 46px;
  -webkit-mask-image: linear-gradient(105deg, rgba(0, 0, 0, 0.9), transparent 70%);
  mask-image: linear-gradient(105deg, rgba(0, 0, 0, 0.9), transparent 70%);
  pointer-events: none;
}

.home-hero-glow {
  position: absolute;
  right: -8rem;
  top: -12rem;
  width: 34rem;
  height: 34rem;
  border-radius: 999px;
  background: radial-gradient(circle, rgba(var(--studio-accent-rgb), 0.24) 0%, rgba(var(--studio-accent-rgb), 0.09) 38%, transparent 70%);
  pointer-events: none;
  animation: home-glow-drift 20s ease-in-out infinite;
  will-change: transform, opacity;
}

.home-hero-glow-gold {
  left: -10rem;
  right: auto;
  top: -10rem;
  width: 32rem;
  height: 32rem;
  background: radial-gradient(circle, rgba(var(--studio-gold-rgb), 0.21), rgba(var(--studio-gold-rgb), 0.06) 44%, transparent 72%);
  animation: home-glow-gold 24s ease-in-out infinite;
}

.home-hero-glow-pine {
  right: -8rem;
  bottom: -17rem;
  top: auto;
  width: 36rem;
  height: 36rem;
  background: radial-gradient(circle, rgba(var(--studio-pine-rgb), 0.21), rgba(var(--studio-pine-rgb), 0.06) 44%, transparent 72%);
  animation: home-glow-pine 26s ease-in-out infinite;
}

.home-hero-glow-plum {
  left: 26%;
  bottom: -23rem;
  right: auto;
  top: auto;
  width: 34rem;
  height: 34rem;
  background: radial-gradient(circle, rgba(var(--studio-plum-rgb), 0.19), rgba(var(--studio-plum-rgb), 0.055) 44%, transparent 72%);
  animation: home-glow-plum 29s ease-in-out infinite;
}

.home-hero .pointer-glow-layer {
  position: absolute;
  left: 50%;
  top: 50%;
  z-index: 0;
  width: 34rem;
  height: 34rem;
  margin: -17rem 0 0 -17rem;
  border-radius: 50%;
  pointer-events: none;
  background: radial-gradient(
    circle,
    rgba(var(--studio-ink-rgb), 0.12),
    rgba(var(--studio-accent-rgb), 0.09) 28%,
    rgba(var(--studio-gold-rgb), 0.06) 44%,
    rgba(var(--studio-pine-rgb), 0.05) 58%,
    transparent 72%
  );
  opacity: 0;
  transform: translate3d(var(--pgx, 0px), var(--pgy, 0px), 0);
  transition: opacity 0.45s ease;
}

.home-hero.pointer-glow-active .pointer-glow-layer {
  opacity: 1;
  will-change: transform;
}

.home-enter {
  animation: home-enter-rise 0.76s cubic-bezier(0.16, 1, 0.3, 1) both;
  animation-delay: var(--home-delay, 0ms);
}

@keyframes home-glow-drift {
  0%, 100% {
    opacity: 0.8;
    transform: translate3d(0, 0, 0) scale(1);
  }
  50% {
    opacity: 0.95;
    transform: translate3d(-1.4%, 1.6%, 0) scale(1.03);
  }
}

@keyframes home-glow-gold {
  0%, 100% { opacity: 0.56; transform: translate3d(0, 0, 0) scale(1); }
  50% { opacity: 0.88; transform: translate3d(1.3rem, 1rem, 0) scale(1.03); }
}

@keyframes home-glow-pine {
  0%, 100% { opacity: 0.54; transform: translate3d(0, 0, 0) scale(1); }
  48% { opacity: 0.88; transform: translate3d(-1.2rem, -1rem, 0) scale(1.035); }
}

@keyframes home-glow-plum {
  0%, 100% { opacity: 0.5; transform: translate3d(0, 0, 0) scale(1); }
  52% { opacity: 0.86; transform: translate3d(1.1rem, -0.9rem, 0) scale(1.03); }
}

@keyframes home-enter-rise {
  from {
    opacity: 0;
    transform: translate3d(0, 16px, 0);
  }
  to {
    opacity: 1;
    transform: translate3d(0, 0, 0);
  }
}

.home-hero-body {
  position: relative;
  display: grid;
  gap: 2rem;
  padding: clamp(1.5rem, 3.4vw, 3rem);
}

.home-hero-eyebrow {
  color: var(--studio-accent-strong);
}

.home-hero-title {
  margin-top: 1.05rem;
  color: var(--studio-stage-ink);
  font-size: clamp(2.15rem, 4.8vw, 4.15rem);
  letter-spacing: -0.045em;
  line-height: 1.08;
}

.home-hero-subtitle {
  margin-top: 1rem;
  max-width: 38rem;
  color: var(--studio-stage-muted);
  font-size: 0.95rem;
  line-height: 1.8;
}

.home-context {
  align-self: end;
  border: 1px solid var(--studio-stage-line);
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.06);
  padding: 1rem 1.05rem;
}

.home-context-icon {
  display: inline-flex;
  width: 2.45rem;
  height: 2.45rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  background: rgba(var(--studio-accent-rgb), 0.2);
  color: #fff;
}

.home-context-label {
  color: var(--studio-stage-muted);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.12em;
  line-height: 1.4;
}

.home-context-name {
  margin-top: 0.15rem;
  color: var(--studio-stage-ink);
  font-family: var(--studio-font-display);
  font-size: 1.05rem;
  font-weight: 700;
  line-height: 1.4;
}

.home-context-niche {
  color: var(--studio-stage-muted);
  font-size: 11px;
  line-height: 1.5;
}

.home-context-ready {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 0.35rem;
  padding: 0.25rem 0.55rem;
  border: 1px solid var(--studio-stage-line);
  border-radius: 999px;
  color: var(--studio-pine-ink);
  font-size: 10px;
  font-weight: 600;
}

.home-context-ready > span:first-child {
  position: relative;
}

.home-context-ready > span:first-child::after {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: inherit;
  background: rgba(var(--studio-pine-rgb), 0.55);
  animation: home-ready-ring 2.6s cubic-bezier(0.22, 1, 0.36, 1) infinite;
  pointer-events: none;
}

@keyframes home-ready-ring {
  0% {
    opacity: 0.65;
    transform: scale(1);
  }
  75%, 100% {
    opacity: 0;
    transform: scale(2.9);
  }
}

.home-hero.motion-paused .home-hero-glow,
.home-hero.motion-paused .home-context-ready > span:first-child::after {
  animation-play-state: paused;
}

.home-hero-steps {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem 2.25rem;
  margin: 0;
  padding: 1rem clamp(1.5rem, 3.4vw, 3rem) 1.15rem;
  border-top: 1px solid var(--studio-stage-line);
  list-style: none;
}

.home-hero-step {
  display: inline-flex;
  align-items: center;
  gap: 0.6rem;
  color: var(--studio-stage-muted);
  font-size: 0.72rem;
  font-weight: 600;
  letter-spacing: 0.04em;
}

.home-hero-step-num {
  color: var(--studio-accent-strong);
  font-family: var(--studio-font-display);
  font-size: 0.85rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.home-hero-step-line {
  width: 1.5rem;
  height: 1px;
  background: var(--studio-stage-line);
}

.home-topic-banner {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.75rem 1rem;
}

.home-topic-icon {
  display: inline-flex;
  width: 2.4rem;
  height: 2.4rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  background: var(--studio-accent-soft);
  color: var(--studio-accent);
}

.home-topic-text {
  margin-top: 0.15rem;
  color: var(--studio-ink);
  font-size: 0.86rem;
  font-weight: 650;
}

.home-layout {
  display: grid;
  gap: 1.25rem;
  align-items: start;
}

.home-main,
.home-rail {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 1.25rem;
}

.home-start-panel {
  padding: clamp(1.15rem, 2.4vw, 2rem);
  scroll-margin-top: 1rem;
}

.home-panel-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
  margin-bottom: 1.5rem;
  padding-bottom: 1.25rem;
  border-bottom: 1px solid var(--studio-line);
}

.home-panel-desc {
  margin-top: 0.4rem;
  color: var(--studio-muted);
  font-size: 0.8rem;
  line-height: 1.65;
}

.home-panel-seal {
  display: inline-flex;
  width: 2.75rem;
  height: 2.75rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 14px;
  background: var(--studio-accent-fill);
  color: var(--studio-on-fill);
  box-shadow: 0 16px 30px -18px rgba(var(--studio-accent-rgb), 0.55);
}

.home-blocked-hint {
  display: flex;
  align-items: flex-start;
  gap: 0.45rem;
  margin-top: 1rem;
  border: 1px solid rgba(var(--studio-gold-rgb), 0.22);
  border-radius: 12px;
  background: var(--studio-gold-soft);
  padding: 0.65rem 0.8rem;
  color: var(--studio-gold-ink);
  font-size: 0.76rem;
  line-height: 1.55;
}

.home-rail-card {
  padding: 1.15rem;
}

.home-rail-icon {
  display: inline-flex;
  width: 2.25rem;
  height: 2.25rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 11px;
  background: var(--studio-accent-soft);
}

.home-rail-title {
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: 1.05rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  line-height: 1.3;
}

.home-quick-link {
  display: flex;
  min-height: 3.25rem;
  width: 100%;
  align-items: center;
  gap: 0.7rem;
  border: 1px solid var(--studio-line);
  border-radius: 13px;
  background: var(--studio-surface-soft);
  padding: 0.45rem 0.75rem;
  color: var(--studio-ink-soft);
  font-size: 0.79rem;
  font-weight: 600;
  text-align: left;
  transition: border-color 0.2s ease, background-color 0.2s ease, transform 0.2s ease;
}

.home-quick-link:hover {
  transform: translateX(2px);
  border-color: var(--studio-line-strong);
  background: var(--studio-surface);
  color: var(--studio-ink);
}

.home-quick-link:disabled {
  opacity: 0.55;
}

.home-quick-icon {
  display: inline-flex;
  width: 2rem;
  height: 2rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: var(--studio-pine-soft);
}

@media (min-width: 1280px) {
  .home-layout {
    grid-template-columns: minmax(0, 1fr) 22rem;
  }

  .home-rail {
    position: sticky;
    top: 0.25rem;
  }
}

@media (min-width: 1024px) {
  .home-hero-body {
    grid-template-columns: minmax(0, 1.5fr) minmax(20rem, 0.7fr);
    align-items: end;
  }
}

@media (max-width: 640px) {
  .home-hero-glow {
    animation: none;
    opacity: 0.78;
    will-change: auto;
  }

  .home-hero-step-line {
    display: none;
  }

  .home-hero-steps {
    gap: 0.7rem 1.3rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  .home-quick-link:hover {
    transform: none;
  }

  .home-hero-glow,
  .home-context-ready > span:first-child::after,
  .home-enter {
    animation: none !important;
  }

  .home-enter {
    opacity: 1 !important;
    transform: none !important;
  }

  .home-context-ready > span:first-child::after {
    opacity: 0 !important;
  }
}

/* Light theme: the cover becomes a clean neutral sheet with subtle accents. */
html:not(.dark) .home-hero {
  --studio-stage-ink: var(--studio-ink);
  --studio-stage-muted: var(--studio-muted);
  --studio-stage-line: var(--studio-line);
  border-color: var(--studio-line);
  background:
    radial-gradient(32rem 26rem at 96% -12%, rgba(var(--studio-accent-rgb), 0.1), transparent 70%),
    radial-gradient(28rem 24rem at 2% 108%, rgba(var(--studio-pine-rgb), 0.08), transparent 70%),
    linear-gradient(135deg, var(--studio-surface) 0%, var(--studio-surface-soft) 100%);
  color: var(--studio-ink);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.88), 0 28px 52px -38px rgba(var(--studio-shadow-rgb), 0.22);
}

html:not(.dark) .home-hero-grid {
  background-image:
    linear-gradient(rgba(var(--studio-ink-rgb), 0.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(var(--studio-ink-rgb), 0.05) 1px, transparent 1px);
}

html:not(.dark) .home-hero-glow {
  background: radial-gradient(circle, rgba(var(--studio-accent-rgb), 0.14) 0%, rgba(var(--studio-accent-rgb), 0.05) 38%, transparent 70%);
}

html:not(.dark) .home-hero-glow-gold {
  background: radial-gradient(circle, rgba(var(--studio-gold-rgb), 0.14), rgba(var(--studio-gold-rgb), 0.04) 44%, transparent 72%);
}

html:not(.dark) .home-hero-glow-pine {
  background: radial-gradient(circle, rgba(var(--studio-pine-rgb), 0.14), rgba(var(--studio-pine-rgb), 0.04) 44%, transparent 72%);
}

html:not(.dark) .home-hero-glow-plum {
  background: radial-gradient(circle, rgba(var(--studio-plum-rgb), 0.13), rgba(var(--studio-plum-rgb), 0.04) 44%, transparent 72%);
}

html:not(.dark) .home-hero-eyebrow {
  color: var(--studio-accent-ink);
}

html:not(.dark) .home-hero-subtitle {
  color: var(--studio-ink-soft);
}

html:not(.dark) .home-context {
  border-color: var(--studio-line);
  background: rgba(var(--studio-surface-rgb), 0.84);
  box-shadow: 0 16px 30px -24px rgba(var(--studio-shadow-rgb), 0.18);
}

html:not(.dark) .home-context-icon {
  background: var(--studio-accent-soft);
  color: var(--studio-accent-ink);
}

html:not(.dark) .home-context-icon :deep(svg) {
  color: var(--studio-accent-ink) !important;
}

html:not(.dark) .home-context-label,
html:not(.dark) .home-context-niche {
  color: var(--studio-muted);
}

html:not(.dark) .home-context-name {
  color: var(--studio-ink);
}

html:not(.dark) .home-context-ready {
  border-color: rgba(var(--studio-pine-rgb), 0.2);
  background: rgba(var(--studio-surface-rgb), 0.7);
  color: var(--studio-pine-ink);
}

html:not(.dark) .home-context-ready > span:first-child::after {
  background: rgba(var(--studio-pine-rgb), 0.34);
}

html:not(.dark) .home-hero .pointer-glow-layer {
  background: radial-gradient(
    circle,
    rgba(var(--studio-accent-rgb), 0.18),
    rgba(var(--studio-gold-rgb), 0.14) 28%,
    rgba(var(--studio-pine-rgb), 0.11) 45%,
    rgba(var(--studio-plum-rgb), 0.08) 60%,
    transparent 74%
  );
}

html:not(.dark) .home-hero-step-num {
  color: var(--studio-accent);
}
</style>
