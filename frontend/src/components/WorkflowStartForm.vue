<script setup lang="ts">
import { ref, watch, computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import NeonButton from '@/components/NeonButton.vue'
import BriefFileUpload from '@/components/BriefFileUpload.vue'
import { useWorkflowStore } from '@/stores/workflow'
import { useAccountsStore } from '@/stores/accounts'
import { prefetchAgentTuiChunk, prewarmAgentSession } from '@/api/agent'
import { getNicheCompliance, type NicheComplianceTier } from '@/api/system'
import type { WorkflowPhase } from '@/types/workflow'
import { localizeNiche } from '@/utils/niche'
import { vSpotlight } from '@/directives/spotlight'

const { t } = useI18n()
const router = useRouter()
const workflowStore = useWorkflowStore()
const accountsStore = useAccountsStore()

export type WorkflowMode = 'trend' | 'brief' | 'free'

export interface WorkflowConfig {
  accountId: string
  phase: WorkflowPhase
  dryRun: boolean
  autoPublish: boolean
  /** Trend/brief input. Free Creation uses the explicit `goal` field below. */
  topic?: string
  /** Natural-language hand-off for the Free Creation workspace. */
  goal?: string
  niche: string
  workflowMode: WorkflowMode
  briefText?: string
}

const props = defineProps<{
  initialTopic?: string
  /** Explicit route-level niche (for example, from an Analytics recommendation). */
  initialNiche?: string
  isLoading?: boolean
}>()

const emit = defineEmits<{
  submit: []
  accountChange: [accountId: string]
}>()

const workflowMode = ref<WorkflowMode>('trend')
const accountId = ref('')
const phase = ref<WorkflowPhase>('scouting')
const dryRun = ref(false)
const autoPublish = ref(false)
const showAdvancedOptions = ref(false)
const topic = ref(props.initialTopic || '')
const freeGoal = ref(props.initialTopic || '')
const niche = ref('母婴')
const hasManualNiche = ref(false)
const briefText = ref('')
const briefPdfText = ref<string | null>(null)
const hasPdfUpload = computed(() => !!briefPdfText.value)

const pendingPdfFile = ref<File | null>(null)
const pendingPdfName = computed(() => pendingPdfFile.value?.name ?? null)

const selectedAccount = computed(() =>
  accountsStore.accounts.find((account) => account.id === accountId.value)
)
const boundNiche = computed(() => selectedAccount.value?.niche?.trim() || '')
const explicitNiche = computed(() => props.initialNiche?.trim() || '')
const isUsingBoundNiche = computed(() =>
  !hasManualNiche.value
  && !explicitNiche.value
  && Boolean(boundNiche.value)
  && niche.value === boundNiche.value
)

function applyNicheDefault() {
  // A manual click is always intentional. Route-level recommendations are the
  // next priority; otherwise use the selected account's durable niche.
  if (hasManualNiche.value) return
  niche.value = explicitNiche.value || boundNiche.value || '母婴'
}

function selectNiche(value: string) {
  niche.value = value
  hasManualNiche.value = true
}

function applyTopic(next: string) {
  const cleaned = (next || '').trim()
  if (!cleaned) return
  if (workflowMode.value === 'free') {
    freeGoal.value = cleaned
  } else {
    topic.value = cleaned
  }
}

/** P2-2: high-risk niche → stricter lexicon + qualification reminder. */
const nicheCompliance = ref<NicheComplianceTier | null>(null)
let nicheComplianceToken = 0

async function refreshNicheCompliance(nextNiche: string) {
  const value = (nextNiche || '').trim()
  if (!value) {
    nicheCompliance.value = null
    return
  }
  const token = ++nicheComplianceToken
  try {
    const tier = await getNicheCompliance(value)
    if (token !== nicheComplianceToken) return
    nicheCompliance.value = tier
  } catch {
    if (token !== nicheComplianceToken) return
    // Fail open for UI notice only — backend still enforces high-risk gates.
    nicheCompliance.value = null
  }
}

watch(niche, (next) => { void refreshNicheCompliance(next) }, { immediate: true })

// Load accounts and auto-select the active one. A failed or empty account
// list surfaces a localized error/empty state with a Settings entry — never a
// 'default' pseudo-account (spec: multi-account "Do not").
const accountsLoaded = ref(false)
const accountsFetchFailed = ref(false)
const accountsLoadFailed = computed(() =>
  accountsLoaded.value && (accountsFetchFailed.value || Boolean(accountsStore.error))
)
const hasNoAccounts = computed(() =>
  accountsLoaded.value && !accountsLoadFailed.value && accountsStore.accountOptions.length === 0
)

async function loadAccounts(options?: { force?: boolean }) {
  accountsFetchFailed.value = false
  try {
    // fetchAccounts records failures in accountsStore.error instead of throwing.
    await accountsStore.fetchAccounts(options)
  } catch {
    accountsFetchFailed.value = true
  } finally {
    accountsLoaded.value = true
  }
  if (accountsLoadFailed.value) return
  // Auto-select active account
  if (accountsStore.activeAccountId) {
    accountId.value = accountsStore.activeAccountId
  } else if (accountsStore.accountOptions.length > 0) {
    accountId.value = accountsStore.accountOptions[0].id
  }
  applyNicheDefault()
}

function retryLoadAccounts() {
  void loadAccounts({ force: true })
}

function goToAccountSettings() {
  router.push('/settings?tab=xhs-accounts')
}

onMounted(() => {
  // TUI is warmed only when the user actually selects Free Creation (watch
  // below); eager loads here competed with the initial paint for ~500KB.
  void loadAccounts()
})

// Follow the global active account when it changes while this form is alive.
watch(() => accountsStore.activeAccountId, (nextId, prevId) => {
  if (!nextId || !prevId || nextId === prevId) return
  accountId.value = nextId
  applyNicheDefault()
})

// Analytics and replay links can resolve after the child form has mounted.
// Hydrate both mode-specific inputs only while they are still empty, so a
// user's in-form edits always win over a late route update.
watch(() => props.initialTopic, (nextTopic, previousTopic) => {
  const next = nextTopic?.trim() || ''
  const previous = previousTopic?.trim() || ''
  if (!next) return
  if (!topic.value || topic.value === previous) topic.value = next
  if (!freeGoal.value || freeGoal.value === previous) freeGoal.value = next
})

async function onBriefPdfUpload(file: File) {
  // Extract text immediately for preview — no thread ID needed
  await workflowStore.extractBriefPdf(file)
  // Also queue the file for upload to the workflow after it starts
  pendingPdfFile.value = file
}

async function uploadPendingPdf(threadId: string) {
  const file = pendingPdfFile.value
  if (!file) return
  pendingPdfFile.value = null
  await workflowStore.uploadBriefPdf(threadId, file)
}

function onBriefPdfConfirm(text: string) {
  briefPdfText.value = text
  briefText.value = '' // Clear text input when PDF confirmed
}

function onBriefPdfClear() {
  briefPdfText.value = null
  pendingPdfFile.value = null
  workflowStore.clearBriefUpload()
}

// When switching to brief mode, auto-set phase to scouting (brief starts from orchestrator)
// When switching to trend mode, keep current phase
// Free mode: prewarm omp so /tui connect is faster after submit.
watch(workflowMode, (mode) => {
  if (mode === 'brief') {
    phase.value = 'scouting'
  }
  if (mode === 'free') {
    prefetchAgentTuiChunk()
    void prewarmAgentSession('free').catch(() => {
      // Best-effort; TUI will start omp on WebSocket connect if prewarm fails.
    })
  }
})

watch(accountId, (nextAccountId) => {
  applyNicheDefault()
  emit('accountChange', nextAccountId)
})

watch(boundNiche, () => {
  applyNicheDefault()
})

watch(explicitNiche, (next, previous) => {
  // A new route recommendation starts a fresh default-selection context. A
  // manual choice made afterwards still takes precedence while the user stays
  // on this page.
  if (next && next !== previous) hasManualNiche.value = false
  applyNicheDefault()
}, { immediate: true })

const niches = [
  { value: '母婴', key: 'baby', icon: 'Baby', color: 'rose' },
  { value: '美妆', key: 'beauty', icon: 'Sparkles', color: 'pink' },
  { value: '穿搭', key: 'fashion', icon: 'Shirt', color: 'violet' },
  { value: '美食', key: 'food', icon: 'UtensilsCrossed', color: 'amber' },
  { value: '家居', key: 'homeDecor', icon: 'Home', color: 'teal' },
  { value: '健身', key: 'fitness', icon: 'Dumbbell', color: 'cyan' },
  { value: '旅行', key: 'travel', icon: 'Plane', color: 'sky' },
  { value: '数码', key: 'tech', icon: 'Smartphone', color: 'indigo' },
  { value: '宠物', key: 'pets', icon: 'PawPrint', color: 'orange' },
  { value: '知识', key: 'knowledge', icon: 'BookOpen', color: 'emerald' },
  // P2-2 high-risk verticals — selecting these surfaces stricter lexicon notice.
  { value: '医疗', key: 'medical', icon: 'FlaskConical', color: 'rose' },
  { value: '医美', key: 'aesthetic', icon: 'Sparkles', color: 'pink' },
  { value: '金融', key: 'finance', icon: 'DollarSign', color: 'amber' },
  { value: '投资', key: 'invest', icon: 'TrendingUp', color: 'orange' },
]

const availableNiches = computed(() => {
  if (!niche.value || niches.some((item) => item.value === niche.value)) return niches
  // A manually bound niche may be outside the built-in taxonomy. Keep it
  // visible and selected instead of silently replacing it with a preset.
  return [...niches, { value: niche.value, key: 'custom', icon: 'Compass', color: 'violet' }]
})

const phases: { value: WorkflowPhase; key: string; icon: string }[] = [
  { value: 'scouting', key: 'scouting', icon: 'Compass' },
  { value: 'planning', key: 'planning', icon: 'Lightbulb' },
  { value: 'creating', key: 'creating', icon: 'Pencil' },
  { value: 'reviewing', key: 'reviewing', icon: 'ClipboardList' },
]

// Array-driven mode selector (extensible for future modes)
const modes: { value: WorkflowMode; icon: string; labelKey: string }[] = [
  { value: 'trend', icon: 'Compass', labelKey: 'home.trendMode' },
  { value: 'brief', icon: 'FileText', labelKey: 'home.briefMode' },
  { value: 'free', icon: 'Terminal', labelKey: 'home.freeMode' },
]

const freePromptExamples = [
  { key: 'writeNote', icon: 'Pencil' },
  { key: 'findTopics', icon: 'Lightbulb' },
  { key: 'improveDraft', icon: 'Wand2' },
] as const

const freeCreationSteps = [
  { key: 'describe', icon: 'MessageSquare' },
  { key: 'create', icon: 'Pencil' },
  { key: 'evaluate', icon: 'CheckCircle' },
  { key: 'publish', icon: 'Send' },
] as const

const modeDescriptionKeys: Record<WorkflowMode, string> = {
  trend: 'home.modeDescriptions.trend',
  brief: 'home.modeDescriptions.brief',
  free: 'home.modeDescriptions.free',
}

const selectedModeLabel = computed(() => {
  const mode = modes.find((item) => item.value === workflowMode.value)
  return mode ? t(mode.labelKey) : ''
})

// Submit button label: free mode → enterFree, else startWorkflow
const submitLabel = computed(() =>
  workflowMode.value === 'free'
    ? t('home.form.enterFree')
    : t('home.startWorkflow')
)

function getConfig(): WorkflowConfig {
  // When PDF is uploaded, don't pass preview text as briefText — it's truncated.
  // The workflow starts without brief_text (triggers "waiting for upload" path),
  // then the full PDF is uploaded via /brief/upload which writes the complete text.
  const effectiveBriefText = hasPdfUpload.value
    ? undefined
    : (briefText.value.trim() || undefined)
  return {
    accountId: accountId.value.trim(),
    phase: phase.value,
    dryRun: dryRun.value,
    autoPublish: autoPublish.value,
    topic: workflowMode.value === 'free' ? undefined : (topic.value.trim() || undefined),
    goal: workflowMode.value === 'free' ? (freeGoal.value.trim() || undefined) : undefined,
    niche: niche.value,
    workflowMode: workflowMode.value,
    briefText: workflowMode.value === 'brief' ? effectiveBriefText : undefined,
  }
}

function useFreePrompt(promptKey: (typeof freePromptExamples)[number]['key']) {
  freeGoal.value = t(`home.form.freePromptExamples.${promptKey}`)
}

defineExpose({ getConfig, uploadPendingPdf, pendingPdfFile, applyTopic })
</script>

<template>
  <div class="start-form">
    <!-- Compact orientation cue -->
    <div class="start-steps" role="list" :aria-label="t('home.formIntro')">
      <div
        v-for="(step, index) in [t('home.stepConfigure'), t('home.stepReview'), t('home.stepCreate')]"
        :key="step"
        class="start-step"
        :class="index === 0 ? 'start-step-active' : ''"
        role="listitem"
      >
        <span class="start-step-num">{{ index + 1 }}</span>
        <span class="start-step-label">{{ step }}</span>
        <span v-if="index < 2" class="start-step-line" aria-hidden="true" />
      </div>
    </div>

    <!-- Creation mode -->
    <div class="form-field">
      <span class="field-label">
        <AppIcon name="Workflow" size="sm" variant="pink" aria-hidden="true" />
        {{ t('home.form.workflowMode') }}
      </span>
      <div class="mode-grid" role="radiogroup" :aria-label="t('home.form.workflowMode')">
        <button
          v-for="m in modes"
          v-spotlight
          :key="m.value"
          type="button"
          role="radio"
          @click="workflowMode = m.value"
          :aria-checked="workflowMode === m.value"
          :aria-label="`${t(m.labelKey)}: ${t(modeDescriptionKeys[m.value])}`"
          :class="[
            'mode-card min-h-[112px]',
            workflowMode === m.value ? 'mode-card-active' : '',
          ]"
        >
          <span v-if="m.value === 'trend'" class="mode-recommended">{{ t('home.modeRecommended') }}</span>
          <span class="mode-icon" aria-hidden="true">
            <AppIcon :name="m.icon" size="md" :variant="workflowMode === m.value ? 'pink' : 'muted'" />
          </span>
          <span class="mode-title">{{ t(m.labelKey) }}</span>
          <span class="mode-desc">{{ t(modeDescriptionKeys[m.value]) }}</span>
          <span v-if="workflowMode === m.value" class="mode-selected">
            <AppIcon name="Check" size="xs" variant="pink" aria-hidden="true" />
            {{ t('home.selectedMode', { mode: selectedModeLabel }) }}
          </span>
        </button>
      </div>
    </div>

    <!-- Free creation hand-off -->
    <div v-if="workflowMode === 'free'" class="free-panel">
      <div class="flex items-start gap-3">
        <span class="free-panel-icon" aria-hidden="true">
          <AppIcon name="MessageSquare" size="sm" variant="white" />
        </span>
        <div class="min-w-0">
          <label for="start-free-goal" class="free-title">{{ t('home.form.freeGoalLabel') }}</label>
          <p class="field-help mt-1">{{ t('home.form.freeGoalHelp') }}</p>
        </div>
      </div>

      <textarea
        id="start-free-goal"
        v-model="freeGoal"
        rows="4"
        maxlength="2000"
        class="studio-field free-textarea"
        :placeholder="t('home.form.freeGoalPlaceholder')"
        aria-describedby="start-free-goal-help"
      />
      <div class="-mt-1 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[color:var(--studio-muted)]">
        <p id="start-free-goal-help">{{ t('home.form.freeGoalCarryHint') }}</p>
        <span class="studio-num shrink-0" aria-live="polite">{{ freeGoal.length }}/2000</span>
      </div>

      <div class="free-context">
        <div class="flex min-w-0 items-center gap-2">
          <AppIcon name="UserCheck" size="xs" variant="cyan" aria-hidden="true" />
          <span class="shrink-0 text-[11px] text-[color:var(--studio-muted)]">{{ t('home.currentContext') }}</span>
          <span class="truncate text-xs font-semibold text-[color:var(--studio-ink)]">{{ selectedAccount?.name || t('home.accountPending') }}</span>
        </div>
        <span v-if="selectedAccount" class="studio-chip studio-chip-pine">
          {{ t('home.accountNiche', { niche: localizeNiche(selectedAccount.niche || niche, t) }) }}
        </span>
        <span v-else class="studio-chip studio-chip-gold">{{ t('home.noAccountSelected') }}</span>
      </div>

      <div>
        <p class="field-label mb-2.5">{{ t('home.form.freePromptExamplesTitle') }}</p>
        <div class="flex flex-wrap gap-2">
          <button
            v-for="example in freePromptExamples"
            :key="example.key"
            type="button"
            class="prompt-chip"
            @click="useFreePrompt(example.key)"
          >
            <AppIcon :name="example.icon" size="xs" variant="purple" aria-hidden="true" />
            {{ t(`home.form.freePromptExamples.labels.${example.key}`) }}
          </button>
        </div>
      </div>

      <div class="border-t border-[color:var(--studio-line)] pt-3">
        <p class="field-label mb-2.5">{{ t('home.form.freePathTitle') }}</p>
        <div class="free-path" role="list" :aria-label="t('home.form.freePathTitle')">
          <div v-for="(step, index) in freeCreationSteps" :key="step.key" class="free-path-step" role="listitem">
            <span class="free-path-num">
              <AppIcon :name="step.icon" size="xs" variant="purple" aria-hidden="true" />
            </span>
            <span class="min-w-0 truncate text-[11px] font-semibold text-[color:var(--studio-ink-soft)]">{{ t(`home.form.freePath.${step.key}`) }}</span>
            <span v-if="index < freeCreationSteps.length - 1" class="hidden h-px min-w-2 flex-1 bg-[color:var(--studio-line)] sm:block" aria-hidden="true" />
          </div>
        </div>
      </div>
    </div>

    <!-- Account -->
    <div class="form-field">
      <label for="start-account" class="field-label">
        <AppIcon name="Lock" size="sm" variant="cyan" aria-hidden="true" />
        {{ t('home.form.accountId') }}
      </label>

      <div v-if="accountsLoadFailed" role="alert" class="account-alert">
        <AppIcon name="WifiOff" size="sm" variant="pink" class="mt-0.5 shrink-0" aria-hidden="true" />
        <div class="min-w-0 flex-1">
          <p class="text-xs font-medium">{{ t('home.form.accountsUnavailable') }}</p>
          <div class="mt-2 flex flex-wrap gap-2">
            <button type="button" class="prompt-chip" @click="retryLoadAccounts">
              <AppIcon name="RefreshCw" size="xs" variant="pink" aria-hidden="true" />
              {{ t('common.retry') }}
            </button>
            <button type="button" class="prompt-chip" @click="goToAccountSettings">
              <AppIcon name="Settings" size="xs" variant="cyan" aria-hidden="true" />
              {{ t('home.form.manageAccounts') }}
            </button>
          </div>
        </div>
      </div>

      <div v-else-if="hasNoAccounts" class="account-alert account-alert-neutral">
        <AppIcon name="Info" size="sm" variant="cyan" class="mt-0.5 shrink-0" aria-hidden="true" />
        <div class="min-w-0 flex-1">
          <p class="text-xs font-medium">{{ t('home.form.noAccounts') }}</p>
          <button type="button" class="prompt-chip mt-2" @click="goToAccountSettings">
            <AppIcon name="Settings" size="xs" variant="cyan" aria-hidden="true" />
            {{ t('home.form.manageAccounts') }}
          </button>
        </div>
      </div>

      <template v-else>
        <div class="relative">
          <select
            id="start-account"
            v-model="accountId"
            class="studio-field account-select"
            :aria-busy="!accountsLoaded"
          >
            <option value="" disabled>{{ t('home.form.accountIdPlaceholder') }}</option>
            <option v-for="acc in accountsStore.accountOptions" :key="acc.id" :value="acc.id">
              {{ acc.name }}{{ acc.isActive ? ` (${t('settings.active')})` : '' }}
            </option>
          </select>
          <span class="pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2" aria-hidden="true">
            <AppIcon name="ChevronDown" size="sm" variant="muted" />
          </span>
        </div>
        <p class="field-help">{{ t('home.form.accountIdHelp') }}</p>
      </template>
    </div>

    <!-- Topic (trend) -->
    <div v-if="workflowMode === 'trend'" class="form-field">
      <label for="start-topic" class="field-label">
        <AppIcon name="Sparkles" size="sm" variant="purple" aria-hidden="true" />
        {{ t('home.form.topic') }}
        <span class="optional-tag">{{ t('common.optional') }}</span>
      </label>
      <input
        id="start-topic"
        v-model="topic"
        type="text"
        class="studio-field"
        :placeholder="t('home.form.topicPlaceholder')"
      />
      <p class="field-help">{{ t('home.form.topicHelp') }}</p>
    </div>

    <!-- Brief (brief) -->
    <div v-if="workflowMode === 'brief'" class="form-field">
      <div class="brief-upload-shell">
        <BriefFileUpload
          :is-uploading="workflowStore.isBriefUploading"
          :uploaded-text="workflowStore.briefUploadedText"
          :source-type="workflowStore.briefSourceType"
          :thread-id="workflowStore.currentThreadId || ''"
          :pending-file-name="pendingPdfName"
          @upload="onBriefPdfUpload"
          @confirm="onBriefPdfConfirm"
          @clear="onBriefPdfClear"
        />
      </div>

      <div class="form-divider">
        <span class="h-px flex-1 bg-[color:var(--studio-line)]" />
        <span class="text-[11px] font-medium text-[color:var(--studio-muted)]">{{ t('brief.orText') }}</span>
        <span class="h-px flex-1 bg-[color:var(--studio-line)]" />
      </div>

      <label for="start-brief-text" class="field-label">
        <AppIcon name="FileText" size="sm" variant="pink" aria-hidden="true" />
        {{ t('home.form.briefText') }}
      </label>
      <textarea
        id="start-brief-text"
        v-model="briefText"
        rows="6"
        :disabled="hasPdfUpload"
        class="studio-field resize-y"
        :placeholder="hasPdfUpload ? t('brief.textDisabledByPdf') : t('home.form.briefTextPlaceholder')"
      />
      <p class="field-help">{{ t('home.form.briefTextHelp') }}</p>
    </div>

    <div v-if="workflowMode !== 'free'" class="form-divider">
      <span class="h-px flex-1 bg-[color:var(--studio-line)]" />
    </div>

    <!-- Niche -->
    <div v-if="workflowMode !== 'free'" class="form-field">
      <span class="field-label">
        <AppIcon name="Compass" size="sm" variant="pink" aria-hidden="true" />
        {{ t('home.form.niche') }}
      </span>
      <div class="niche-grid">
        <button
          v-for="n in availableNiches"
          :key="n.value"
          type="button"
          :class="['niche-chip', niche === n.value ? 'niche-chip-active' : '']"
          :aria-pressed="niche === n.value"
          @click="selectNiche(n.value)"
        >
          <AppIcon :name="n.icon" size="sm" :variant="niche === n.value ? 'pink' : 'muted'" aria-hidden="true" />
          <span class="whitespace-nowrap text-xs font-semibold">
            {{ n.key === 'custom' ? n.value : t(`home.form.niches.${n.key}`) }}
          </span>
          <AppIcon v-if="niche === n.value" name="Check" size="xs" variant="pink" aria-hidden="true" />
        </button>
      </div>
      <p v-if="isUsingBoundNiche" class="field-help text-[color:var(--studio-pine-ink)]">
        {{ t('home.form.nicheBound', { niche: localizeNiche(niche, t) }) }}
      </p>
      <p v-else class="field-help">{{ t('home.form.nicheHelp') }}</p>
      <div v-if="nicheCompliance?.is_high_risk" role="status" class="risk-notice">
        <p class="font-semibold">{{ t('home.form.nicheHighRiskTitle') }}</p>
        <p class="mt-1">{{ t('home.form.nicheHighRiskLexicon') }}</p>
        <p v-if="nicheCompliance.qualification_hint" class="mt-1">{{ nicheCompliance.qualification_hint }}</p>
      </div>
    </div>

    <!-- Advanced options -->
    <button
      v-if="workflowMode !== 'free'"
      type="button"
      class="advanced-toggle"
      :aria-expanded="showAdvancedOptions"
      @click="showAdvancedOptions = !showAdvancedOptions"
    >
      <span class="inline-flex items-center gap-2">
        <AppIcon name="Settings2" size="sm" variant="muted" aria-hidden="true" />
        {{ showAdvancedOptions ? t('home.form.advancedOptionsHide') : t('home.form.advancedOptions') }}
      </span>
      <AppIcon :name="showAdvancedOptions ? 'ChevronUp' : 'ChevronDown'" size="sm" variant="muted" aria-hidden="true" />
    </button>

    <!-- Starting phase (trend, advanced) -->
    <div v-if="workflowMode === 'trend' && showAdvancedOptions" class="advanced-panel">
      <span class="field-label">
        <AppIcon name="GitBranch" size="sm" variant="purple" aria-hidden="true" />
        {{ t('home.form.startPhase') }}
      </span>
      <div class="phase-grid">
        <button
          v-for="(p, idx) in phases"
          :key="p.value"
          type="button"
          :class="['phase-card', phase === p.value ? 'phase-card-active' : '']"
          :aria-pressed="phase === p.value"
          @click="phase = p.value"
        >
          <span class="phase-num">{{ idx + 1 }}</span>
          <span class="text-[11px] font-semibold leading-tight">{{ t(`home.form.phases.${p.key}.label`) }}</span>
        </button>
      </div>
    </div>

    <!-- Run options (advanced) -->
    <div v-if="workflowMode !== 'free' && showAdvancedOptions" class="advanced-panel">
      <span class="field-label">
        <AppIcon name="Settings" size="sm" variant="muted" aria-hidden="true" />
        {{ t('home.form.options') }}
      </span>
      <div class="options-grid">
        <div class="option-card">
          <div class="flex min-w-0 items-center gap-2.5">
            <span class="option-icon"><AppIcon name="FlaskConical" size="sm" variant="cyan" aria-hidden="true" /></span>
            <span class="truncate text-xs font-semibold text-[color:var(--studio-ink)]">{{ t('home.form.dryRun') }}</span>
          </div>
          <button
            type="button"
            class="switch-button"
            role="switch"
            :aria-checked="dryRun"
            :aria-label="t('home.form.dryRun')"
            @click="dryRun = !dryRun"
          >
            <span :class="['switch-track', dryRun ? 'switch-track-on' : '']">
              <span :class="['switch-thumb', dryRun ? 'translate-x-4' : 'translate-x-0']" />
            </span>
          </button>
        </div>
        <div class="option-card">
          <div class="flex min-w-0 items-center gap-2.5">
            <span class="option-icon option-icon-gold"><AppIcon name="Upload" size="sm" variant="peach" aria-hidden="true" /></span>
            <span class="truncate text-xs font-semibold text-[color:var(--studio-ink)]">{{ t('home.form.autoPublish') }}</span>
          </div>
          <button
            type="button"
            class="switch-button"
            role="switch"
            :aria-checked="autoPublish"
            :aria-label="t('home.form.autoPublish')"
            @click="autoPublish = !autoPublish"
          >
            <span :class="['switch-track', autoPublish ? 'switch-track-on' : '']">
              <span :class="['switch-thumb', autoPublish ? 'translate-x-4' : 'translate-x-0']" />
            </span>
          </button>
        </div>
      </div>
    </div>

    <!-- Primary submit -->
    <div class="form-submit">
      <NeonButton
        variant="pink"
        size="md"
        class="start-submit group/btn w-full"
        :loading="props.isLoading"
        :aria-label="submitLabel"
        @click="emit('submit')"
      >
        <span class="inline-flex items-center gap-2">
          <AppIcon :name="workflowMode === 'free' ? 'Terminal' : 'Rocket'" size="sm" variant="white" aria-hidden="true" />
          <span class="font-semibold">{{ submitLabel }}</span>
          <AppIcon name="ArrowRight" size="sm" variant="white" class="ml-2 transition-transform duration-200 group-hover/btn:translate-x-0.5" aria-hidden="true" />
        </span>
      </NeonButton>
    </div>
  </div>
</template>

<style scoped>
.start-form {
  display: flex;
  flex-direction: column;
  gap: 1.65rem;
}

.start-steps {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  border: 1px solid var(--studio-line);
  border-radius: 14px;
  background: var(--studio-surface-soft);
  padding: 0.65rem 0.85rem;
}

.start-step {
  display: flex;
  min-width: 0;
  flex: 1;
  align-items: center;
  gap: 0.5rem;
  color: var(--studio-muted);
  font-size: 0.7rem;
  font-weight: 600;
}

.start-step-num {
  display: inline-flex;
  width: 1.45rem;
  height: 1.45rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--studio-line-strong);
  border-radius: 999px;
  background: var(--studio-surface);
  color: var(--studio-muted);
  font-family: var(--studio-font-display);
  font-size: 0.7rem;
  font-weight: 700;
}

.start-step-active {
  color: var(--studio-ink);
}

.start-step-active .start-step-num {
  border-color: var(--studio-accent-fill);
  background: var(--studio-accent-fill);
  color: var(--studio-on-fill);
}

.start-step-label {
  white-space: nowrap;
}

.start-step-line {
  height: 1px;
  min-width: 0.75rem;
  flex: 1;
  background: var(--studio-line);
}

.form-field {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 0.55rem;
}

.field-label {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  margin: 0;
  color: var(--studio-ink-soft);
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.09em;
  line-height: 1.5;
  text-transform: uppercase;
}

.field-help {
  margin: 0;
  color: var(--studio-muted);
  font-size: 0.72rem;
  line-height: 1.65;
}

.optional-tag {
  margin-left: 0.1rem;
  border: 1px solid var(--studio-line);
  border-radius: 999px;
  background: var(--studio-surface-soft);
  padding: 0.05rem 0.5rem;
  color: var(--studio-muted);
  font-size: 10px;
  font-weight: 500;
  letter-spacing: 0;
  text-transform: none;
}

.mode-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0.65rem;
}

.mode-card {
  position: relative;
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.35rem;
  border: 1px solid var(--studio-line);
  border-radius: 16px;
  background: var(--studio-surface-soft);
  padding: 0.95rem 0.9rem;
  color: var(--studio-ink-soft);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.26s ease, background-color 0.26s ease, transform 0.3s cubic-bezier(0.16, 1, 0.3, 1);
}

.mode-card::after {
  content: '';
  position: absolute;
  inset: -1px;
  border-radius: inherit;
  box-shadow: var(--studio-shadow-md);
  opacity: 0;
  transition: opacity 0.3s ease;
  pointer-events: none;
}

.mode-card:hover {
  transform: translateY(-3px);
  border-color: var(--studio-line-strong);
  background: var(--studio-surface);
}

.mode-card:hover::after {
  opacity: 1;
}

.mode-card-active,
.mode-card-active:hover {
  border-color: var(--studio-accent);
  background: linear-gradient(150deg, var(--studio-accent-soft), var(--studio-surface) 80%);
  box-shadow: 0 14px 28px -22px rgba(var(--studio-accent-rgb), 0.6);
}

.mode-recommended {
  position: absolute;
  right: 0.55rem;
  top: 0.55rem;
  border: 1px solid rgba(var(--studio-accent-rgb), 0.2);
  border-radius: 999px;
  background: var(--studio-accent-soft);
  padding: 0.1rem 0.4rem;
  color: var(--studio-accent-ink);
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.05em;
  line-height: 1.4;
}

.mode-icon {
  display: inline-flex;
  width: 2.15rem;
  height: 2.15rem;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--studio-line);
  border-radius: 11px;
  background: var(--studio-surface);
  transition: transform 0.32s cubic-bezier(0.16, 1, 0.3, 1), background-color 0.24s ease, border-color 0.24s ease;
}

.mode-card:hover .mode-icon {
  transform: translateY(-1px) rotate(-3deg) scale(1.03);
}

.mode-card-active .mode-icon {
  border-color: rgba(var(--studio-accent-rgb), 0.22);
  background: var(--studio-surface);
}

.mode-title {
  margin-top: 0.2rem;
  color: var(--studio-ink);
  font-size: 0.82rem;
  font-weight: 700;
  line-height: 1.4;
}

.mode-desc {
  color: var(--studio-muted);
  font-size: 10.5px;
  line-height: 1.6;
}

.mode-selected {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  margin-top: auto;
  padding-top: 0.2rem;
  color: var(--studio-accent-ink);
  font-size: 10px;
  font-weight: 650;
  line-height: 1.4;
}

.free-panel {
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
  border: 1px solid var(--studio-line);
  border-radius: 18px;
  background: var(--studio-surface-soft);
  padding: 1rem;
}

.free-panel-icon {
  display: inline-flex;
  width: 2.2rem;
  height: 2.2rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 11px;
  background: var(--studio-plum-fill);
  color: var(--studio-on-fill);
}

.free-title {
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: 1rem;
  font-weight: 700;
  line-height: 1.35;
}

.free-textarea {
  min-height: 8rem;
  resize: vertical;
}

.free-context {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem 0.75rem;
  border: 1px solid var(--studio-line);
  border-radius: 12px;
  background: var(--studio-surface);
  padding: 0.55rem 0.7rem;
}

.prompt-chip {
  display: inline-flex;
  min-height: 2.75rem;
  align-items: center;
  gap: 0.4rem;
  border: 1px solid var(--studio-line);
  border-radius: 999px;
  background: var(--studio-surface);
  padding: 0.4rem 0.8rem;
  color: var(--studio-ink-soft);
  font-size: 0.72rem;
  font-weight: 600;
  line-height: 1.4;
  text-align: left;
  transition: border-color 0.2s ease, color 0.2s ease, background-color 0.2s ease;
}

.prompt-chip:hover {
  border-color: var(--studio-line-strong);
  background: var(--studio-surface-raised);
  color: var(--studio-ink);
}

.free-path {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.65rem 0.5rem;
}

.free-path-step {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 0.45rem;
}

.free-path-num {
  display: inline-flex;
  width: 1.75rem;
  height: 1.75rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--studio-line);
  border-radius: 999px;
  background: var(--studio-surface);
}

.account-select {
  padding-right: 2.6rem;
  appearance: none;
}

.account-alert {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
  border: 1px solid rgba(var(--studio-accent-rgb), 0.22);
  border-radius: 14px;
  background: var(--studio-accent-soft);
  padding: 0.8rem;
  color: var(--studio-accent-ink);
}

.account-alert-neutral {
  border-color: var(--studio-line);
  background: var(--studio-surface-soft);
  color: var(--studio-ink-soft);
}

.brief-upload-shell {
  border-radius: 14px;
  background: var(--studio-surface-soft);
  padding: 0.15rem;
}

.form-divider {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.niche-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.niche-chip {
  display: inline-flex;
  min-height: 2.75rem;
  align-items: center;
  gap: 0.4rem;
  border: 1px solid var(--studio-line);
  border-radius: 999px;
  background: var(--studio-surface);
  padding: 0.35rem 0.7rem;
  color: var(--studio-muted);
  transition: border-color 0.2s ease, background-color 0.2s ease, color 0.2s ease, transform 0.2s ease;
}

.niche-chip:hover {
  transform: translateY(-1px);
  border-color: var(--studio-line-strong);
  color: var(--studio-ink);
}

.niche-chip-active,
.niche-chip-active:hover {
  border-color: rgba(var(--studio-accent-rgb), 0.35);
  background: var(--studio-accent-soft);
  color: var(--studio-accent-ink);
}

.risk-notice {
  border: 1px solid rgba(var(--studio-gold-rgb), 0.25);
  border-radius: 12px;
  background: var(--studio-gold-soft);
  padding: 0.65rem 0.75rem;
  color: var(--studio-gold-ink);
  font-size: 0.72rem;
  line-height: 1.65;
}

.advanced-toggle {
  display: flex;
  min-height: 2.85rem;
  width: 100%;
  align-items: center;
  justify-content: space-between;
  border: 1px dashed var(--studio-line-strong);
  border-radius: 13px;
  background: transparent;
  padding: 0.4rem 0.85rem;
  color: var(--studio-ink-soft);
  font-size: 0.78rem;
  font-weight: 600;
  text-align: left;
  transition: border-color 0.2s ease, background-color 0.2s ease;
}

.advanced-toggle:hover {
  border-color: var(--studio-accent);
  background: var(--studio-surface-soft);
}

.advanced-panel {
  display: flex;
  flex-direction: column;
  gap: 0.7rem;
  border: 1px solid var(--studio-line);
  border-radius: 16px;
  background: var(--studio-surface-soft);
  padding: 0.95rem;
}

.phase-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.5rem;
}

.phase-card {
  display: flex;
  min-height: 2.85rem;
  align-items: center;
  gap: 0.5rem;
  border: 1px solid var(--studio-line);
  border-radius: 11px;
  background: var(--studio-surface);
  padding: 0.45rem 0.6rem;
  color: var(--studio-muted);
  text-align: left;
}

.phase-card-active {
  border-color: var(--studio-accent);
  background: var(--studio-accent-soft);
  color: var(--studio-accent-ink);
}

.phase-num {
  display: inline-flex;
  width: 1.4rem;
  height: 1.4rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--studio-line);
  border-radius: 999px;
  background: var(--studio-surface-soft);
  font-family: var(--studio-font-display);
  font-size: 0.68rem;
  font-weight: 700;
}

.options-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0.55rem;
}

.option-card {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: 0.6rem;
  border: 1px solid var(--studio-line);
  border-radius: 12px;
  background: var(--studio-surface);
  padding: 0.6rem 0.7rem;
}

.option-icon {
  display: inline-flex;
  width: 2rem;
  height: 2rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: var(--studio-pine-soft);
}

.option-icon-gold {
  background: var(--studio-gold-soft);
}

.switch-button {
  display: inline-flex;
  min-width: 2.75rem;
  min-height: 2.75rem;
  flex: none;
  align-items: center;
  justify-content: center;
}

.switch-track {
  position: relative;
  display: block;
  width: 2.55rem;
  height: 1.45rem;
  border-radius: 999px;
  background: var(--studio-line-strong);
  transition: background-color 0.2s ease;
}

.switch-track-on {
  background: var(--studio-accent-fill);
}

.switch-thumb {
  position: absolute;
  left: 0.15rem;
  top: 0.15rem;
  width: 1.15rem;
  height: 1.15rem;
  border-radius: 999px;
  background: #ffffff;
  box-shadow: 0 2px 5px rgba(var(--studio-shadow-rgb), 0.28);
  transition: transform 0.2s ease;
}

.form-submit {
  padding-top: 0.2rem;
}

.start-submit {
  min-height: 3.15rem;
  font-size: 0.88rem;
}

@media (min-width: 560px) {
  .mode-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .options-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (min-width: 640px) {
  .free-path {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }

  .phase-grid {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

@media (prefers-reduced-motion: reduce) {
  .mode-card,
  .niche-chip,
  .switch-track,
  .switch-thumb {
    transition: none;
  }

  .mode-card:hover,
  .niche-chip:hover {
    transform: none;
  }

  .mode-card::after {
    display: none;
  }

  .mode-card:hover .mode-icon {
    transform: none;
  }
}
</style>
