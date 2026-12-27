<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref, computed, watch, type WatchStopHandle } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import NeonButton from '@/components/NeonButton.vue'
import AppIcon from '@/components/AppIcon.vue'
import PageHeader from '@/components/PageHeader.vue'
import ConfirmModal from '@/components/ConfirmModal.vue'
import CelebrationEffect from '@/components/CelebrationEffect.vue'
import WorkflowCardBody from '@/components/WorkflowCardBody.vue'
import ReviewConflictingClaims from '@/components/ReviewConflictingClaims.vue'
import ReviewContentPlan from '@/components/ReviewContentPlan.vue'
import ReviewGapHints from '@/components/ReviewGapHints.vue'
import ReviewIntentBranch from '@/components/ReviewIntentBranch.vue'
import ReviewLongArticle from '@/components/ReviewLongArticle.vue'
import ReviewMatrixCollision from '@/components/ReviewMatrixCollision.vue'
import ReviewMemoryFacts from '@/components/ReviewMemoryFacts.vue'
import ReviewMemoryInterventions from '@/components/ReviewMemoryInterventions.vue'
import ReviewSurfacePrint from '@/components/ReviewSurfacePrint.vue'
import ReviewToolEvidence from '@/components/ReviewToolEvidence.vue'
import ReviewVersionHistory from '@/components/ReviewVersionHistory.vue'
import ReviewWorkspaceSnapshot from '@/components/ReviewWorkspaceSnapshot.vue'
import AccountScopeBar from '@/components/AccountScopeBar.vue'
import AccountViewNotice from '@/components/AccountViewNotice.vue'
import MultiChannelStudioPanel from '@/components/MultiChannelStudioPanel.vue'
import EvaluationRadar from '@/components/charts/EvaluationRadar.vue'
import { ReviewSkeleton } from '@/components/skeletons'
import { useReviewStore, useToastStore, useAccountsStore } from '@/stores'
import { listWorkflows, getWorkflowStatus, uploadImages, resumeWorkflow } from '@/api/workflow'
import { updateCopy } from '@/api/review'
import { guardFailure } from '@/api/reviewGuard'
import { getEvaluationResult } from '@/api/evaluation'
import type { ContentStatus } from '@/types'
import type { WorkflowListItem, WorkflowStateResponse } from '@/types/workflow'
import type { EvaluationResult } from '@/types/evaluation'
import { SCORE_THRESHOLDS, scoreTier, type ScoreThresholds, DIMENSION_LABEL_KEYS } from '@/constants/evaluation'
import {
  HISTORY_ACCOUNT_TOTALS_KEY,
  REVIEW_VIEW_ACCOUNT_KEY,
  accountQuery,
  readSessionString,
  readSessionTotals,
  writeSessionString,
} from '@/utils/accountViewSession'
import { accountIdFromThreadId } from '@/utils/threadAccount'
import { useCrossAccountHintsStore } from '@/stores/crossAccountHints'
import { navigateToStart, prefetchStartWorkspace } from '@/utils/routePrefetch'
import { useFocusTrap } from '@/composables/useFocusTrap'

const { t, locale } = useI18n()
const route = useRoute()
const router = useRouter()
const reviewStore = useReviewStore()
const toastStore = useToastStore()
const accountsStore = useAccountsStore()

// ── Queue state ──
const reviewMode = ref<'workflow' | 'studio'>('workflow')
const destroyed = ref(false)
const workflows = ref<WorkflowListItem[]>([])
const workflowDetails = ref<Map<string, WorkflowStateResponse>>(new Map())
const loadingDetailIds = ref<Set<string>>(new Set())
const failedDetailIds = ref<Set<string>>(new Set())
const listLoaded = ref(false)
const error = ref<string | null>(null)
const expandedThreadId = ref<string | null>(null)

/**
 * Local review-queue account view (may differ from workspace active account).
 * Mirrors History's multi-account browse so pending reviews on a non-active
 * account are not invisible.
 */

function readStoredReviewAccount(): string | null {
  return readSessionString(REVIEW_VIEW_ACCOUNT_KEY)
}

function persistReviewAccount(accountId: string | null) {
  writeSessionString(REVIEW_VIEW_ACCOUNT_KEY, accountId)
}

const crossAccountHints = useCrossAccountHintsStore()
const reviewAccountId = ref<string | null>(null)
const reviewAwaitingTotals = computed(() => crossAccountHints.reviewAwaitingTotals)
const isPromotingWorkspace = ref(false)
/** Soft auto-browse when preferred account has no pending reviews (once/mount). */
let didAutoBrowseReviewEmpty = false
let suppressReviewQueryWatch = false
const autoBrowseNotice = ref<{ fromName: string; toName: string; count: number } | null>(null)
const hasMultipleAccounts = computed(() => accountsStore.accounts.length > 1)
const reviewAccountName = computed(() => {
  const id = reviewAccountId.value
  return accountsStore.accounts.find(a => a.id === id)?.name?.trim()
    || accountsStore.activeAccount?.name?.trim()
    || t('nav.accountSelect')
})
const isReviewingNonWorkspace = computed(
  () =>
    !!reviewAccountId.value
    && !!accountsStore.activeAccountId
    && reviewAccountId.value !== accountsStore.activeAccountId,
)
const reviewAccountChips = computed(() => {
  const chips = accountsStore.accounts.map(acc => ({
    id: acc.id,
    name: acc.name,
    total: reviewAwaitingTotals.value[acc.id] as number | undefined,
    isViewing: acc.id === reviewAccountId.value,
    isWorkspace: acc.id === accountsStore.activeAccountId,
  }))
  return chips.sort((a, b) => {
    if (a.isWorkspace !== b.isWorkspace) return a.isWorkspace ? -1 : 1
    const ta = typeof a.total === 'number' ? a.total : -1
    const tb = typeof b.total === 'number' ? b.total : -1
    if (ta !== tb) return tb - ta
    return a.name.localeCompare(b.name, locale.value)
  })
})
const reviewSiblingHints = computed(() =>
  reviewAccountChips.value
    .filter(c => !c.isViewing && typeof c.total === 'number' && c.total > 0)
    .map(c => ({ id: c.id, name: c.name, total: c.total as number }))
    .sort((a, b) => b.total - a.total),
)

/** History totals: session seed + optional bulk refresh when queue is empty. */
const historyAccountTotals = ref<Record<string, number>>(
  readSessionTotals(HISTORY_ACCOUNT_TOTALS_KEY),
)

const historySiblingHints = computed(() => {
  if (!hasMultipleAccounts.value) return [] as { id: string; name: string; total: number }[]
  const totals = historyAccountTotals.value
  const viewId = reviewAccountId.value
  const loc = locale.value || 'zh-CN'
  return accountsStore.accounts
    .filter(a => a.id !== viewId)
    .map(a => ({
      id: a.id,
      name: a.name,
      total: totals[a.id] ?? 0,
    }))
    .filter(h => h.total > 0)
    .sort((a, b) => b.total - a.total || a.name.localeCompare(b.name, loc))
})

function openHistoryForAccount(accountId: string) {
  void router.push({
    name: 'history',
    query: accountQuery(accountId, { omitIfEquals: accountsStore.activeAccountId }),
  })
}

async function refreshHistoryTotalsIfNeeded() {
  if (!hasMultipleAccounts.value) return
  // Skip network when session already has sibling counts.
  const known = Object.keys(historyAccountTotals.value).length
  if (known >= accountsStore.accounts.length) return
  try {
    const { getWorkflowAccountTotals } = await import('@/api/workflow')
    const res = await getWorkflowAccountTotals(undefined, { suppressToast: true })
    if (res?.totals && typeof res.totals === 'object') {
      historyAccountTotals.value = { ...res.totals }
    }
  } catch {
    // Session seed is enough for offline-ish empty states.
  }
}

const reviewPrefetchTimers = new Map<string, ReturnType<typeof setTimeout>>()

// Detail lazy-load pump (same pattern as Showcase)
const pendingDetailIds = new Set<string>()
let activeDetailLoads = 0
let detailPumpTimer: number | null = null
const DETAIL_CONCURRENCY = 3

function queueDetail(threadId: string) {
  if (workflowDetails.value.has(threadId) || loadingDetailIds.value.has(threadId)) return
  // A fresh attempt clears any earlier failure marker for this thread.
  failedDetailIds.value.delete(threadId)
  pendingDetailIds.add(threadId)
  loadingDetailIds.value.add(threadId)
  scheduleDetailPump()
}

function scheduleDetailPump() {
  if (detailPumpTimer !== null || destroyed.value) return
  detailPumpTimer = window.setTimeout(() => {
    detailPumpTimer = null
    if (!destroyed.value) pumpDetailQueue()
  }, 24)
}

function pumpDetailQueue() {
  while (activeDetailLoads < DETAIL_CONCURRENCY && pendingDetailIds.size > 0) {
    const tid = pendingDetailIds.values().next().value as string
    pendingDetailIds.delete(tid)
    activeDetailLoads += 1
    getWorkflowStatus(tid, { suppressToast: true })
      .then((state) => { if (!destroyed.value) workflowDetails.value.set(tid, state) })
      .catch(() => { if (!destroyed.value) failedDetailIds.value.add(tid) })
      .finally(() => {
        loadingDetailIds.value.delete(tid)
        activeDetailLoads -= 1
        if (!destroyed.value && pendingDetailIds.size > 0) scheduleDetailPump()
      })
  }
}

/** Manual retry for a card whose detail fetch failed (collapsed inline row). */
function retryDetail(threadId: string) {
  queueDetail(threadId)
}

// Also lazy-load review content when expanded
function loadReviewIfExpanded(tid: string) {
  if (!reviewStore.pendingReviews.has(tid) && !reviewStore.isQueueItemLoading(tid)) {
    reviewStore.fetchQueueReview(tid)
  }
  // Initialize edit fields from loaded copy content (deferred to next tick
  // to allow fetchQueueReview to populate the store first)
  if (!cardEditInitialized.value.has(tid)) {
    // Try immediately; if copy not loaded yet, the watch below will catch it
    initEditFields(tid)
  }
  // Load evaluation result for this thread
  loadEvaluation(tid)
}

function loadVisibleDetails() {
  // Always load the expanded one first
  if (expandedThreadId.value) {
    queueDetail(expandedThreadId.value)
    loadReviewIfExpanded(expandedThreadId.value)
  }
  for (const wf of workflows.value) {
    queueDetail(wf.thread_id)
  }
}

function workflowItemFromState(state: WorkflowStateResponse): WorkflowListItem {
  const source = state as WorkflowStateResponse & Partial<WorkflowListItem>
  const now = new Date().toISOString()
  return {
    thread_id: state.thread_id,
    account_id: source.account_id || '',
    phase: state.phase || 'reviewing',
    // Preserve real status (e.g. paused + evaluator_fail_closed deep-link).
    // Forcing awaiting_review hid fail-closed CTAs behind review_gate actions.
    status: state.status || 'awaiting_review',
    dry_run: source.dry_run ?? false,
    auto_publish: source.auto_publish ?? false,
    progress_percent: state.progress_percent ?? 0,
    workflow_mode: state.workflow_mode || 'trend',
    label: state.label || state.thread_id.slice(-8),
    created_at: state.created_at || now,
    updated_at: state.updated_at || state.created_at || now,
    error: state.error ?? null,
  }
}

function fallbackWorkflowItem(threadId: string): WorkflowListItem {
  const now = new Date().toISOString()
  return {
    thread_id: threadId,
    account_id: '',
    phase: 'reviewing',
    status: 'awaiting_review',
    dry_run: false,
    auto_publish: false,
    progress_percent: 80,
    workflow_mode: 'trend',
    label: threadId.slice(-8),
    created_at: now,
    updated_at: now,
    error: null,
  }
}

function upsertWorkflow(item: WorkflowListItem) {
  workflows.value = [
    item,
    ...workflows.value.filter(w => w.thread_id !== item.thread_id),
  ]
}

async function ensureWorkflowInQueue(threadId: string) {
  if (workflows.value.some(w => w.thread_id === threadId)) {
    queueDetail(threadId)
    return
  }

  let state = workflowDetails.value.get(threadId)
  try {
    if (!state) {
      state = await getWorkflowStatus(threadId, { suppressToast: true })
      if (destroyed.value) return
      workflowDetails.value.set(threadId, state)
    }
  } catch {
    // The websocket event is enough to show the queue card; details remain lazy.
  }

  if (destroyed.value) return
  upsertWorkflow(state ? workflowItemFromState(state) : fallbackWorkflowItem(threadId))
  listLoaded.value = true
  queueDetail(threadId)
}

async function ensureReviewAccountsLoaded() {
  if (accountsStore.accounts.length > 0 && accountsStore.activeAccount) return
  await accountsStore.fetchAccounts()
}

async function loadReviewAwaitingTotals() {
  await crossAccountHints.refreshReviewAwaitingTotals(true)
}

function queryReviewAccountId(): string | null {
  const raw = route.query.account
  if (typeof raw === 'string' && raw.trim()) return raw.trim()
  if (Array.isArray(raw) && typeof raw[0] === 'string' && raw[0].trim()) return raw[0].trim()
  return null
}

function syncReviewAccountQuery(accountId: string | null) {
  const current = queryReviewAccountId()
  if ((accountId || null) === (current || null)) return
  const nextQuery: Record<string, string | string[]> = {
    ...(route.query as Record<string, string | string[]>),
  }
  if (accountId) nextQuery.account = accountId
  else delete nextQuery.account
  suppressReviewQueryWatch = true
  void router.replace({ query: nextQuery }).finally(() => {
    suppressReviewQueryWatch = false
  })
}

function resolveInitialReviewAccount(): string | null {
  const fromQuery = queryReviewAccountId()
  if (fromQuery && accountsStore.accounts.some(a => a.id === fromQuery)) return fromQuery
  // Deep-linked /review/:threadId owns a specific account — prefer that over
  // session/workspace so the queue matches the thread being opened.
  const routeThread = route.params.threadId
  if (typeof routeThread === 'string' && routeThread) {
    const fromThread = accountIdFromThreadId(routeThread)
    if (fromThread && accountsStore.accounts.some(a => a.id === fromThread)) return fromThread
  }
  const stored = readStoredReviewAccount()
  if (stored && accountsStore.accounts.some(a => a.id === stored)) return stored
  return accountsStore.activeAccountId
}

/**
 * When the preferred account has no pending reviews but a sibling does,
 * jump the local view once (does not flip workspace).
 */
async function maybeAutoBrowseReviewEmpty(accountId: string | null, listCount: number): Promise<boolean> {
  if (didAutoBrowseReviewEmpty || listCount > 0 || !hasMultipleAccounts.value || !accountId) {
    return false
  }
  // Respect intentional deep-link to this empty account (query or thread route).
  if (queryReviewAccountId() === accountId) return false
  if (typeof route.params.threadId === 'string' && route.params.threadId) return false
  await loadReviewAwaitingTotals()
  if (destroyed.value) return false
  const best = reviewSiblingHints.value[0]
  if (!best || best.id === accountId) return false

  didAutoBrowseReviewEmpty = true
  const fromName =
    accountsStore.accounts.find(a => a.id === accountId)?.name?.trim()
    || t('nav.accountSelect')
  autoBrowseNotice.value = {
    fromName,
    toName: best.name,
    count: best.total,
  }
  selectReviewAccount(best.id)
  return true
}

// ── Fetch review queue ──
async function fetchReviewQueue() {
  error.value = null
  try {
    await ensureReviewAccountsLoaded()
    if (!reviewAccountId.value) {
      reviewAccountId.value = resolveInitialReviewAccount()
      if (reviewAccountId.value) {
        persistReviewAccount(reviewAccountId.value)
        syncReviewAccountQuery(reviewAccountId.value)
      }
    }
    const accountId = reviewAccountId.value
    const result = await listWorkflows(
      {
        status: 'awaiting_review',
        limit: 50,
        ...(accountId ? { account_id: accountId } : {}),
      },
      { suppressToast: true },
    )
    if (destroyed.value) return
    workflows.value = result.workflows
    if (accountId) {
      crossAccountHints.setReviewAwaitingTotals({
        ...crossAccountHints.reviewAwaitingTotals,
        [accountId]: result.total ?? result.workflows.length,
      })
    }
    listLoaded.value = true
    if ((result.total ?? result.workflows.length) === 0 && hasMultipleAccounts.value) {
      void refreshHistoryTotalsIfNeeded()
    }
    for (const threadId of reviewStore.pendingReviews.keys()) {
      void ensureWorkflowInQueue(threadId)
    }
    await loadReviewAwaitingTotals()
    if (destroyed.value) return
    if (await maybeAutoBrowseReviewEmpty(accountId, result.workflows.length)) {
      return
    }
    // Prefetch the next hottest sibling so the first manual switch is snappy.
    const nextHot = reviewSiblingHints.value[0]
    if (nextHot) scheduleReviewPrefetch(nextHot.id)
  } catch (e: any) {
    if (!destroyed.value) error.value = e.message
  }
}

function selectReviewAccount(accountId: string) {
  if (!accountId || accountId === reviewAccountId.value) return
  if (!accountsStore.accounts.some(a => a.id === accountId)) return
  reviewAccountId.value = accountId
  persistReviewAccount(accountId)
  syncReviewAccountQuery(accountId)
  listLoaded.value = false
  workflows.value = []
  expandedThreadId.value = null
  void fetchReviewQueue()
}

async function promoteReviewAccountToWorkspace() {
  const accountId = reviewAccountId.value
  if (!accountId || accountId === accountsStore.activeAccountId || isPromotingWorkspace.value) return
  isPromotingWorkspace.value = true
  try {
    await accountsStore.setActiveAccount(accountId)
    toastStore.success(
      t('review.workspaceSwitched'),
      t('review.workspaceSwitchedDetail', { name: reviewAccountName.value }),
    )
  } catch (e: any) {
    toastStore.error(t('review.switchAccountFailed'), e?.message)
  } finally {
    isPromotingWorkspace.value = false
  }
}

/** Debounced warm of another account's awaiting_review queue (chip hover). */
function scheduleReviewPrefetch(accountId: string) {
  if (!accountId || accountId === reviewAccountId.value) return
  if (!accountsStore.accounts.some(a => a.id === accountId)) return
  const existing = reviewPrefetchTimers.get(accountId)
  if (existing) clearTimeout(existing)
  reviewPrefetchTimers.set(
    accountId,
    setTimeout(() => {
      reviewPrefetchTimers.delete(accountId)
      void listWorkflows(
        { status: 'awaiting_review', limit: 50, account_id: accountId },
        { suppressToast: true },
      )
        .then((res) => {
          if (destroyed.value) return
          crossAccountHints.setReviewAwaitingTotals({
            ...crossAccountHints.reviewAwaitingTotals,
            [accountId]: res.total ?? res.workflows.length,
          })
        })
        .catch(() => {})
    }, 140),
  )
}

function dismissReviewAutoBrowseNotice() {
  autoBrowseNotice.value = null
}

function backToWorkspaceReview() {
  autoBrowseNotice.value = null
  const id = accountsStore.activeAccountId
  if (id) selectReviewAccount(id)
}

// Reload when the workspace account changes only if we were viewing that workspace
// account (intentional browse of another account is preserved).
watch(() => accountsStore.activeAccountId, (nextId, prevId) => {
  if (!prevId || !nextId || nextId === prevId) return
  if (reviewAccountId.value && reviewAccountId.value !== prevId) return
  reviewAccountId.value = nextId
  persistReviewAccount(nextId)
  syncReviewAccountQuery(nextId)
  void fetchReviewQueue()
})

// Browser back/forward or shared ?account= links on the review route.
watch(
  () => queryReviewAccountId(),
  (next) => {
    if (suppressReviewQueryWatch) return
    if (!next || next === reviewAccountId.value) return
    if (accountsStore.accounts.length && !accountsStore.accounts.some(a => a.id === next)) return
    reviewAccountId.value = next
    persistReviewAccount(next)
    listLoaded.value = false
    workflows.value = []
    expandedThreadId.value = null
    void fetchReviewQueue()
  },
)

onMounted(async () => {
  const threadId = typeof route.params.threadId === 'string' ? route.params.threadId : null
  if (threadId) expandedThreadId.value = threadId
  await fetchReviewQueue()
  if (!threadId || destroyed.value) return
  if (!workflows.value.some((wf) => wf.thread_id === threadId)) {
    await ensureWorkflowInQueue(threadId)
  }
  // Prefer authoritative status.account_id when thread-id parse was missing
  // or mismatched the initial scope.
  if (destroyed.value) return
  const detail = workflowDetails.value.get(threadId)
  const owner = detail?.account_id
  if (
    owner
    && owner !== reviewAccountId.value
    && accountsStore.accounts.some(a => a.id === owner)
  ) {
    reviewAccountId.value = owner
    persistReviewAccount(owner)
    syncReviewAccountQuery(owner)
    listLoaded.value = false
    workflows.value = []
    await fetchReviewQueue()
    if (destroyed.value) return
    expandedThreadId.value = threadId
    if (!workflows.value.some((wf) => wf.thread_id === threadId)) {
      await ensureWorkflowInQueue(threadId)
    }
  } else {
    expandedThreadId.value = threadId
  }
})
onUnmounted(() => {
  destroyed.value = true
  if (detailPumpTimer !== null) window.clearTimeout(detailPumpTimer)
  for (const t of reviewPrefetchTimers.values()) clearTimeout(t)
  reviewPrefetchTimers.clear()
  for (const stop of watchStops) stop()
})

const watchStops: WatchStopHandle[] = []
watchStops.push(
  watch([workflows, expandedThreadId], () => { if (!destroyed.value) loadVisibleDetails() }, { immediate: true })
)
watchStops.push(
  watch(
    () => Array.from(reviewStore.pendingReviews.keys()),
    (threadIds) => {
      if (destroyed.value) return
      for (const threadId of threadIds) {
        void ensureWorkflowInQueue(threadId)
        // Initialize edit fields when review content arrives
        if (expandedThreadId.value === threadId) {
          initEditFields(threadId)
        }
      }
    },
    { immediate: true }
  )
)

// ── Per-card review state ──
// We keep per-thread review form state to avoid cross-card conflicts
const cardComments = ref(new Map<string, string>())
const cardRevisionReason = ref(new Map<string, string>())
const cardRejectReason = ref(new Map<string, string>())
const cardTitleIssue = ref(new Map<string, string>())
const cardBodyIssue = ref(new Map<string, string>())
const cardTagsIssue = ref(new Map<string, string>())
const cardVisualIssue = ref(new Map<string, string>())
const cardShowStructured = ref(new Map<string, boolean>())

function getMC(tid: string): string { return cardComments.value.get(tid) ?? '' }
function getMRR(tid: string): string { return cardRevisionReason.value.get(tid) ?? '' }
function getMRJR(tid: string): string { return cardRejectReason.value.get(tid) ?? '' }
function getMTI(tid: string): string { return cardTitleIssue.value.get(tid) ?? '' }
function getMBI(tid: string): string { return cardBodyIssue.value.get(tid) ?? '' }
function getMTGI(tid: string): string { return cardTagsIssue.value.get(tid) ?? '' }
function getMVI(tid: string): string { return cardVisualIssue.value.get(tid) ?? '' }
function getMSS(tid: string): boolean { return cardShowStructured.value.get(tid) ?? false }

function setMC(tid: string, v: string) { cardComments.value.set(tid, v); cardComments.value = new Map(cardComments.value) }
function setMRR(tid: string, v: string) { cardRevisionReason.value.set(tid, v); cardRevisionReason.value = new Map(cardRevisionReason.value) }
function setMRJR(tid: string, v: string) { cardRejectReason.value.set(tid, v); cardRejectReason.value = new Map(cardRejectReason.value) }
function setMTI(tid: string, v: string) { cardTitleIssue.value.set(tid, v); cardTitleIssue.value = new Map(cardTitleIssue.value) }
function setMBI(tid: string, v: string) { cardBodyIssue.value.set(tid, v); cardBodyIssue.value = new Map(cardBodyIssue.value) }
function setMTGI(tid: string, v: string) { cardTagsIssue.value.set(tid, v); cardTagsIssue.value = new Map(cardTagsIssue.value) }
function setMVI(tid: string, v: string) { cardVisualIssue.value.set(tid, v); cardVisualIssue.value = new Map(cardVisualIssue.value) }
function setMSS(tid: string, v: boolean) { cardShowStructured.value.set(tid, v); cardShowStructured.value = new Map(cardShowStructured.value) }

// ── Per-card copy editing state ──
// Editable fields initialized from reviewStore copy_content when expanded.
const cardEditTitle = ref(new Map<string, string>())
const cardEditBody = ref(new Map<string, string>())
const cardEditTags = ref(new Map<string, string>())
const cardEditInitialized = ref(new Set<string>())
const cardSavingCopy = ref(new Set<string>())
const cardRegenerating = ref(new Set<string>())

// ── Per-card evaluation result state ──
const cardEvaluation = ref(new Map<string, EvaluationResult | null>())
const cardEvaluationThresholds = ref(new Map<string, ScoreThresholds>())
const cardEvaluationLoading = ref(new Set<string>())

function getET(tid: string): string { return cardEditTitle.value.get(tid) ?? '' }
function getEB(tid: string): string { return cardEditBody.value.get(tid) ?? '' }
function getETG(tid: string): string { return cardEditTags.value.get(tid) ?? '' }

function setET(tid: string, v: string) { cardEditTitle.value.set(tid, v); cardEditTitle.value = new Map(cardEditTitle.value) }
function setEB(tid: string, v: string) { cardEditBody.value.set(tid, v); cardEditBody.value = new Map(cardEditBody.value) }
function setETG(tid: string, v: string) { cardEditTags.value.set(tid, v); cardEditTags.value = new Map(cardEditTags.value) }

function initEditFields(tid: string) {
  if (cardEditInitialized.value.has(tid)) return
  const copy = reviewStore.getQueueCopyContent(tid)
  if (!copy) return
  cardEditTitle.value.set(tid, copy.selected_title || '')
  cardEditBody.value.set(tid, copy.body_text || '')
  cardEditTags.value.set(tid, (copy.hashtags || []).join(', '))
  cardEditTitle.value = new Map(cardEditTitle.value)
  cardEditBody.value = new Map(cardEditBody.value)
  cardEditTags.value = new Map(cardEditTags.value)
  cardEditInitialized.value.add(tid)
}

// Parse comma-separated tags string into string[]
function parseTags(tagsStr: string): string[] {
  return tagsStr
    .split(',')
    .map(t => t.trim())
    .filter(t => t.length > 0)
}

// ── Evaluation helpers ──
async function loadEvaluation(tid: string) {
  if (cardEvaluation.value.has(tid) || cardEvaluationLoading.value.has(tid)) return
  cardEvaluationLoading.value.add(tid)
  try {
    const resp = await getEvaluationResult(tid, { suppressToast: true })
    cardEvaluation.value.set(tid, resp.has_evaluation ? resp.evaluation_result : null)
    cardEvaluation.value = new Map(cardEvaluation.value)
    cardEvaluationThresholds.value.set(tid, resp.thresholds ?? SCORE_THRESHOLDS)
    cardEvaluationThresholds.value = new Map(cardEvaluationThresholds.value)
  } catch {
    // Silently skip — evaluation may not exist yet
    cardEvaluation.value.set(tid, null)
    cardEvaluation.value = new Map(cardEvaluation.value)
    cardEvaluationThresholds.value.set(tid, SCORE_THRESHOLDS)
    cardEvaluationThresholds.value = new Map(cardEvaluationThresholds.value)
  } finally {
    cardEvaluationLoading.value.delete(tid)
  }
}

function getEvaluation(tid: string): EvaluationResult | null {
  return cardEvaluation.value.get(tid) ?? null
}



function getEvaluationThresholds(tid: string): ScoreThresholds {
  return cardEvaluationThresholds.value.get(tid) ?? SCORE_THRESHOLDS
}

// Decision badge color tier (Tailwind classes — dark variants included)
const DECISION_KEYS: Record<string, string> = {
  approved: 'review.evaluation.decision.approved',
  needs_revision: 'review.evaluation.decision.needs_revision',
  rejected: 'review.evaluation.decision.rejected',
}

function decisionClass(d: string | null | undefined): string {
  if (d === 'approved') return 'dark-explicit bg-green-100 text-green-700 dark:bg-green-950/60 dark:text-green-300'
  if (d === 'needs_revision') return 'dark-explicit bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300'
  return 'dark-explicit bg-red-100 text-red-700 dark:bg-red-950/60 dark:text-red-300'
}

function riskSignalClass(level: string | undefined): string {
  if (level === 'green') return 'bg-green-100 text-green-700 dark:bg-green-950/60 dark:text-green-300'
  if (level === 'amber') return 'bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300'
  return 'bg-red-100 text-red-700 dark:bg-red-950/60 dark:text-red-300'
}

/** P0-W5: RQGM/eligibility fail-closed pause — human decide via /resume. */
function isEvaluatorFailClosed(tid: string): boolean {
  const detail = workflowDetails.value.get(tid)
  return detail?.status === 'paused' && detail?.pause_reason === 'evaluator_fail_closed'
}

/** review_gate approve/revise/reject — hide while paused or fail-closed. */
function showReviewGateActions(tid: string): boolean {
  if (isEvaluatorFailClosed(tid)) return false
  const detail = workflowDetails.value.get(tid)
  if (detail?.status === 'paused') return false
  const item = workflows.value.find(w => w.thread_id === tid)
  if (item?.status === 'paused') return false
  return true
}

const failClosedPending = ref<Set<string>>(new Set())

async function decideEvaluatorFailClosed(tid: string, decision: 'approve' | 'revise') {
  if (failClosedPending.value.has(tid)) return
  failClosedPending.value = new Set(failClosedPending.value).add(tid)
  try {
    const result = await resumeWorkflow(tid, undefined, decision)
    toastStore.success(
      (result as { message?: string }).message
        || t(decision === 'approve'
          ? 'dashboard.actionButtons.evaluatorGateApprove'
          : 'dashboard.actionButtons.evaluatorGateRevise'),
    )
    // Drop from queue — thread is no longer awaiting human fail-closed decision.
    workflows.value = workflows.value.filter(w => w.thread_id !== tid)
    workflowDetails.value.delete(tid)
    if (expandedThreadId.value === tid) expandedThreadId.value = null
  } catch (e: any) {
    toastStore.error(t('review.submitFailedTitle'), e?.message || String(e))
  } finally {
    const next = new Set(failClosedPending.value)
    next.delete(tid)
    failClosedPending.value = next
  }
}

function scoreClass(s: number | null | undefined, thresholds: ScoreThresholds = SCORE_THRESHOLDS): string {
  const tier = scoreTier(s, thresholds)
  if (tier === 'pass') return 'dark-explicit text-green-600 dark:text-green-400'
  if (tier === 'warn') return 'dark-explicit text-amber-600 dark:text-amber-400'
  if (tier === 'fail') return 'dark-explicit text-red-600 dark:text-red-400'
  return 'text-slate-400'
}

// Dimension i18n label keys (mirror EvaluationView)
function dimLabel(dim: string): string {
  return t(DIMENSION_LABEL_KEYS[dim] ?? 'evaluation.dim.unknown', { dim })
}

// ── Save copy & re-evaluate ──
async function handleSaveCopy(tid: string) {
  cardSavingCopy.value.add(tid)
  try {
    const parsedTags = parseTags(getETG(tid))
    const resp = await updateCopy(tid, {
      title: getET(tid) || undefined,
      body_text: getEB(tid) || undefined,
      // Mirror title/body semantics: empty = "don't touch" (undefined),
      // so the backend skips the field instead of clearing existing hashtags.
      hashtags: parsedTags.length > 0 ? parsedTags : undefined,
    })
    // Update evaluation display from response
    const ev = (resp.evaluation_result && Object.keys(resp.evaluation_result).length > 0)
      ? resp.evaluation_result as EvaluationResult
      : null
    cardEvaluation.value.set(tid, ev)
    cardEvaluation.value = new Map(cardEvaluation.value)

    // Refresh workflow detail to reflect updated copy_content in state
    try {
      const state = await getWorkflowStatus(tid)
      if (!destroyed.value) workflowDetails.value.set(tid, state)
    } catch { /* non-critical */ }

    if (resp.warning) {
      toastStore.warning(t('review.editCopy.saveSuccess'), resp.warning)
    } else {
      toastStore.success(t('review.editCopy.saveSuccess'), '')
    }
  } catch (e: any) {
    toastStore.error(t('review.editCopy.saveFailed'), e.message)
  } finally {
    cardSavingCopy.value.delete(tid)
  }
}

// ── Regenerate from current copy ──
// Submits a needs_revision decision with the current edited copy as the
// revision hint, causing the copywriter to regenerate using it as reference.
async function handleRegenerate(tid: string) {
  cardRegenerating.value.add(tid)
  try {
    const hintParts: string[] = []
    if (getET(tid)) hintParts.push(`${t('review.titlePrefix')}: ${getET(tid)}`)
    if (getEB(tid)) hintParts.push(`${t('review.bodyPrefix')}: ${getEB(tid).slice(0, 200)}`)
    const tags = parseTags(getETG(tid))
    if (tags.length) hintParts.push(`${t('review.tagsPrefix')}: ${tags.join(', ')}`)
    const feedback = hintParts.length
      ? `${t('review.editCopy.regenerateHint')} ${hintParts.join('; ')}`
      : t('review.editCopy.regenerateHint')

    await reviewStore.submitQueueDecision(tid, 'needs_revision', feedback)
    toastStore.info(t('review.editCopy.regenerateSuccess'), '')

    // Remove from queue and collapse (workflow resumes to copywriter)
    workflows.value = workflows.value.filter(w => w.thread_id !== tid)
    if (expandedThreadId.value === tid) expandedThreadId.value = null
    // Clear edit state
    cardEditInitialized.value.delete(tid)
    cardEvaluation.value.delete(tid)
    cardEvaluation.value = new Map(cardEvaluation.value)
    cardEvaluationThresholds.value.delete(tid)
    cardEvaluationThresholds.value = new Map(cardEvaluationThresholds.value)
  } catch (e: any) {
    toastStore.error(t('review.editCopy.regenerateFailed'), e.message)
  } finally {
    cardRegenerating.value.delete(tid)
  }
}

// ── Confirmation modal (global — one at a time) ──
const showConfirmModal = ref(false)
const pendingDecision = ref<ContentStatus | null>(null)
const pendingDecisionThreadId = ref<string | null>(null)
const confirmModalTitle = ref('')
const confirmModalMessage = ref('')
const confirmModalAction = ref('')
const confirmModalVariant = ref<'danger' | 'warning' | 'info'>('warning')

// Publish confirmation
const showPublishConfirm = ref(false)
// ponytail: null = explicitly unset, forced choice before publish allowed.
// Resets to null every time the modal opens so each approval is a conscious decision.
type PublishMode = 'dry' | 'live' | null
const publishMode = ref<PublishMode>(null)
const publishAccountId = ref<string | null>(null)
/** P0-5: commercial / brief runs require explicit disclosure checkbox. */
const disclosureConfirmed = ref(false)
/** P1-4: AI-generated content declaration — default ON. */
const aiContentDeclared = ref(true)
const pendingPublishIsCommercial = computed(() => {
  const tid = pendingDecisionThreadId.value
  if (!tid) return false
  const wf = workflows.value.find(w => w.thread_id === tid)
  const detail = workflowDetails.value.get(tid)
  const mode = String(detail?.workflow_mode || wf?.workflow_mode || '').toLowerCase()
  return mode === 'brief' || detail?.is_commercial === true
})
// Celebration effect
const showCelebration = ref(false)

// Publish modal a11y: focus first control on open, restore focus on close.
const publishModalRef = ref<HTMLElement | null>(null)
const publishModalTrap = useFocusTrap()
watch(showPublishConfirm, async (open) => {
  if (open) {
    await nextTick()
    publishModalTrap.activate(publishModalRef.value)
  } else {
    publishModalTrap.deactivate()
  }
})

/** Spinner bound to the in-flight decision for this card (not the whole queue). */
function isDecisionPending(tid: string, decision: ContentStatus): boolean {
  return (
    pendingDecisionThreadId.value === tid
    && pendingDecision.value === decision
    && reviewStore.isQueueItemSubmitting(tid)
  )
}

// ── Image upload state ──
const imageUploadMap = ref<Map<string, string[]>>(new Map())  // thread_id -> preview URLs
const imageUploading = ref<Map<string, boolean>>(new Map())

async function handleImageUpload(threadId: string, event: Event) {
  const input = event.target as HTMLInputElement
  if (!input.files?.length) return
  const files = Array.from(input.files).slice(0, 9)
  if (!files.length) return

  imageUploading.value.set(threadId, true)
  imageUploading.value = new Map(imageUploading.value)

  try {
    // Show local previews immediately
    const previews = files.map(f => URL.createObjectURL(f))
    const existing = imageUploadMap.value.get(threadId) || []
    imageUploadMap.value.set(threadId, [...existing, ...previews])
    imageUploadMap.value = new Map(imageUploadMap.value)

    const result = await uploadImages(threadId, files)
    if (destroyed.value) return
    toastStore.success(t('common.success'), `${result.count} ${t('review.imagesUploaded')}`)

    // Refresh workflow detail to get updated visual_plan
    try {
      const state = await getWorkflowStatus(threadId)
      workflowDetails.value.set(threadId, state)
    } catch { /* non-critical */ }
  } catch (e: any) {
    toastStore.error(e.message || t('common.error'))
    // Remove failed previews
    imageUploadMap.value.delete(threadId)
    imageUploadMap.value = new Map(imageUploadMap.value)
  } finally {
    imageUploading.value.delete(threadId)
    imageUploading.value = new Map(imageUploading.value)
    input.value = ''  // reset for re-upload
  }
}

function removeImage(threadId: string, index: number) {
  const paths = imageUploadMap.value.get(threadId)
  if (paths) {
    URL.revokeObjectURL(paths[index])
    paths.splice(index, 1)
    imageUploadMap.value = new Map(imageUploadMap.value)
  }
}

function getUploadedImages(threadId: string): string[] {
  return imageUploadMap.value.get(threadId) || []
}

function getServerImageCount(threadId: string): number {
  const detail = workflowDetails.value.get(threadId)
  return (detail as any)?.visual_plan?.image_paths?.length || 0
}

// ── Helpers ──
const isEmpty = computed(() => listLoaded.value && workflows.value.length === 0)

function formatDate(iso: string) {
  if (!iso) return '—'
  const d = new Date(iso)
  return d.toLocaleString(locale.value || undefined, { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

// Localized workflow-mode badge (mirrors History.vue modeLabel)
const modeLabel = (mode: string) => mode === 'brief' ? t('home.briefMode') : t('home.trendMode')

function goDashboard() {
  router.push({
    name: 'dashboard',
    query: accountQuery(reviewAccountId.value, {
      omitIfEquals: accountsStore.activeAccountId,
    }),
  })
}
function goHome() { navigateToStart(router) }
function warmStart() { void prefetchStartWorkspace({ deep: false, data: true }) }

function toggleExpand(tid: string) {
  if (expandedThreadId.value === tid) {
    expandedThreadId.value = null
  } else {
    expandedThreadId.value = tid
    queueDetail(tid)
    loadReviewIfExpanded(tid)
  }
}

// ── Build feedback for a specific thread ──
function buildFeedback(tid: string, decision: ContentStatus): string {
  const parts: string[] = []
  const comment = getMC(tid)
  if (comment) parts.push(comment)

  if (decision === 'needs_revision' || decision === 'rejected') {
    const structured: string[] = []
    if (getMTI(tid)) structured.push(`${t('review.titlePrefix')}: ${getMTI(tid)}`)
    if (getMBI(tid)) structured.push(`${t('review.bodyPrefix')}: ${getMBI(tid)}`)
    if (getMTGI(tid)) structured.push(`${t('review.tagsPrefix')}: ${getMTGI(tid)}`)
    if (getMVI(tid)) structured.push(`${t('review.visualPrefix')}: ${getMVI(tid)}`)
    if (structured.length) parts.push(`${t('review.structuredPrefix')} ${structured.join('; ')}`)
  }

  if (decision === 'rejected') {
    const rr = getMRJR(tid)
    if (rr) parts.push(`${t('review.rejectPrefix')} ${rr}`)
  }
  if (decision === 'needs_revision') {
    const vrr = getMRR(tid)
    if (vrr) parts.push(`${t('review.revisionPrefix')} ${vrr}`)
  }

  return parts.join('\n')
}

function validateDecision(tid: string, decision: ContentStatus): string | null {
  if (decision === 'rejected' && !getMRJR(tid).trim()) {
    return t('review.rejectReason')
  }
  if (decision === 'needs_revision' && !getMRR(tid).trim()) {
    return t('review.revisionReason')
  }
  return null
}

// ── Decision flow ──
const requestDecision = async (tid: string, decision: ContentStatus) => {
  const validationError = validateDecision(tid, decision)
  if (validationError) {
    toastStore.warning(t('review.submitFailedTitle'), validationError)
    return
  }

  pendingDecisionThreadId.value = tid
  pendingDecision.value = decision

  if (decision === 'rejected') {
    confirmModalTitle.value = t('review.confirmReject.title')
    confirmModalMessage.value = t('review.confirmReject.message')
    confirmModalAction.value = t('review.confirmReject.action')
    confirmModalVariant.value = 'danger'
    showConfirmModal.value = true
  } else if (decision === 'approved') {
    // Load accounts for the publish-account picker; default to the account
    // currently being reviewed (may differ from workspace active).
    await accountsStore.fetchAccounts().catch(() => {})
    publishAccountId.value =
      reviewAccountId.value || accountsStore.activeAccountId
    // Force explicit mode choice: reset to unset each time the modal opens.
    publishMode.value = null
    disclosureConfirmed.value = false
    aiContentDeclared.value = true
    showPublishConfirm.value = true
  } else {
    executeDecision(tid, decision)
  }
}

const executeDecision = async (tid: string, decision: ContentStatus) => {
  showConfirmModal.value = false
  showPublishConfirm.value = false

  const feedback = buildFeedback(tid, decision)
  const publishOpts = decision === 'approved'
    ? {
        dry_run: publishMode.value === 'dry',
        // Live confirm in this modal is the human publish authorisation —
        // stamp auto_publish so publish_gate does not interrupt again without
        // a Settings/Dashboard resume UI for awaiting_publish.
        auto_publish: publishMode.value === 'live',
        account_id: publishAccountId.value,
        ai_content_declared: aiContentDeclared.value === true,
        ...(pendingPublishIsCommercial.value
          ? { disclosure_confirmed: disclosureConfirmed.value === true }
          : {}),
      }
    : undefined

  try {
    const result = await reviewStore.submitQueueDecision(tid, decision, feedback, undefined, publishOpts)
    const nextPhase = result?.next_phase || decision

    if (decision === 'approved') {
      if (result?.publish_skipped) {
        toastStore.warning(
          t('review.decisionApproved'),
          `${t('review.publishSkipped')}: ${result?.skip_reason || t('review.publishSkippedReason')}`
        )
      } else {
        const mode = publishMode.value === 'dry' ? t('review.dryRunMode') : t('review.liveMode')
        toastStore.success(
          t('review.decisionApproved'),
          `${t('review.decisionLabel')}: ${decision} · ${mode} → ${nextPhase}`
        )
      }
    } else if (decision === 'rejected') {
      toastStore.warning(t('review.decisionRejected'), `${t('review.decisionLabel')}: ${decision} → ${nextPhase}`)
    } else {
      toastStore.info(t('review.decisionRevision'), `${t('review.decisionLabel')}: ${decision} → ${nextPhase}`)
    }

    // Remove from queue and collapse
    workflows.value = workflows.value.filter(w => w.thread_id !== tid)
    if (expandedThreadId.value === tid) expandedThreadId.value = null

    if (nextPhase === 'completed') showCelebration.value = true
  } catch (e: any) {
    const failure = guardFailure(e)
    if (!failure) {
      toastStore.error(t('review.submitFailedTitle'), e.message)
    } else {
      const recovery = reviewStore.guardRecovery
      const mine = recovery?.threadId === tid
      const gone = failure.kind === 'stale_etag' && mine && recovery?.stillPending === false
      const unknown = mine && recovery?.stillPending === null
      if (gone) {
        // Another client already decided this review — drop the row instead of
        // offering a retry that cannot succeed.
        workflows.value = workflows.value.filter(w => w.thread_id !== tid)
        if (expandedThreadId.value === tid) expandedThreadId.value = null
        toastStore.warning(t('review.guardStaleTitle'), t('review.guardStaleResolved'))
      } else if (failure.kind === 'stale_etag' && unknown) {
        // The refresh failed, so the page still shows stale content: say so
        // instead of claiming it was reloaded.
        toastStore.warning(t('review.guardStaleTitle'), t('review.guardStaleUnrefreshed'))
      } else if (failure.kind === 'stale_etag') {
        toastStore.warning(t('review.guardStaleTitle'), t('review.guardStaleRefreshed'))
      } else {
        toastStore.warning(t('review.guardAccountTitle'), t('review.guardAccountMismatch'))
      }
    }
  } finally {
    pendingDecision.value = null
    pendingDecisionThreadId.value = null
  }
}

const confirmPublish = () => {
  showPublishConfirm.value = false
  if (pendingDecisionThreadId.value && pendingDecision.value) {
    executeDecision(pendingDecisionThreadId.value, pendingDecision.value)
  }
}

const handleConfirm = () => {
  if (pendingDecisionThreadId.value && pendingDecision.value) {
    executeDecision(pendingDecisionThreadId.value, pendingDecision.value)
  }
}

const handleCancelConfirm = () => {
  showConfirmModal.value = false
  pendingDecision.value = null
  pendingDecisionThreadId.value = null
  toastStore.info(t('review.cancelSuccess'), t('review.cancelMessage'))
}

// Version diff comparison state (reserved for future inline diff in expanded cards)
// const compareMode = ref(false)
// const selectedForCompare = ref<string[]>([])
// function toggleCompareVersion(versionId: string) { ... }
// function diffField(left: string, right: string): boolean { ... }
</script>

<template>
  <div class="app-page-content space-y-4 md:space-y-6">
  <PageHeader
    :title="t('review.title')"
    :description="t('review.subtitle')"
    icon="Clock"
    tone="peach"
  >
    <template #meta>
      <span>{{ t('review.scopedTo', { name: reviewAccountName }) }}</span>
      <span v-if="workflows.length" class="dark-explicit text-slate-300 dark:text-slate-600" aria-hidden="true">·</span>
      <span v-if="workflows.length">{{ t('review.pendingCount', { count: workflows.length }) }}</span>
    </template>
    <template #actions>
      <NeonButton variant="ghost" size="sm" class="min-h-11" @click="fetchReviewQueue" :aria-label="t('common.retry')">
        <AppIcon name="RefreshCw" size="sm" variant="cyan" />
        <span class="hidden sm:inline">{{ t('common.retry') }}</span>
      </NeonButton>
    </template>
  </PageHeader>

  <div class="flex flex-wrap items-center gap-2" role="tablist">
    <button
      type="button"
      role="tab"
      :aria-selected="reviewMode === 'workflow'"
      class="studio-btn studio-btn-sm"
      :class="reviewMode === 'workflow' ? 'studio-btn-primary' : 'studio-btn-line'"
      @click="reviewMode = 'workflow'"
    >
      <AppIcon name="CheckCircle" size="xs" :variant="reviewMode === 'workflow' ? 'white' : 'muted'" />
      <span>{{ t('review.modeWorkflow') }}</span>
    </button>
    <button
      type="button"
      role="tab"
      :aria-selected="reviewMode === 'studio'"
      class="studio-btn studio-btn-sm"
      :class="reviewMode === 'studio' ? 'studio-btn-primary' : 'studio-btn-line'"
      @click="reviewMode = 'studio'"
    >
      <AppIcon name="Globe" size="xs" :variant="reviewMode === 'studio' ? 'white' : 'muted'" />
      <span>{{ t('review.modeStudio') }}</span>
    </button>
  </div>

  <MultiChannelStudioPanel
    v-if="reviewMode === 'studio'"
    :account-id="reviewAccountId || accountsStore.activeAccountId || ''"
  />

  <template v-else>
  <AccountScopeBar
    v-if="hasMultipleAccounts"
    :chips="reviewAccountChips"
    :label="t('review.accountFilter')"
    tone="amber"
    id-prefix="review-account-chip"
    :workspace-badge-label="t('history.workspaceBadge')"
    :title-for-workspace="t('history.chipTitleWorkspace')"
    :title-for-browse="t('history.chipTitleBrowse')"
    :announce-template="t('history.announceViewing')"
    @select="selectReviewAccount"
    @prefetch="scheduleReviewPrefetch"
  />

  <AccountViewNotice
    v-if="autoBrowseNotice"
    variant="auto"
    :message="t('review.autoBrowseNotice', {
      from: autoBrowseNotice.fromName,
      to: autoBrowseNotice.toName,
      count: autoBrowseNotice.count,
    })"
  >
    <template #actions>
      <NeonButton variant="ghost" size="sm" class="min-h-11" @click="backToWorkspaceReview">
        {{ t('review.backToWorkspaceQueue', { name: autoBrowseNotice.fromName }) }}
      </NeonButton>
      <NeonButton variant="ghost" size="sm" class="min-h-11" @click="dismissReviewAutoBrowseNotice">
        {{ t('common.close') }}
      </NeonButton>
    </template>
  </AccountViewNotice>

  <AccountViewNotice
    v-if="isReviewingNonWorkspace"
    variant="viewOnly"
    :message="t('review.viewOnlyBanner', {
      view: reviewAccountName,
      workspace: accountsStore.activeAccount?.name || t('nav.accountSelect'),
    })"
  >
    <template #actions>
      <NeonButton variant="ghost" size="sm" class="min-h-11" @click="backToWorkspaceReview">
        {{ t('review.backToWorkspaceQueue', {
          name: accountsStore.activeAccount?.name || t('nav.accountSelect'),
        }) }}
      </NeonButton>
      <NeonButton
        variant="cyan"
        size="sm"
        class="min-h-11"
        :loading="isPromotingWorkspace"
        @click="promoteReviewAccountToWorkspace"
      >
        {{ t('review.useAsWorkspace', { name: reviewAccountName }) }}
      </NeonButton>
    </template>
  </AccountViewNotice>

  <ReviewSkeleton v-if="!listLoaded" />

  <!-- Empty State -->
  <div v-else-if="isEmpty" class="flex items-center justify-center min-h-[60vh]">
    <div class="rounded-xl md:rounded-2xl p-6 md:p-10 max-w-md w-full liquid-glass text-center">
      <div class="w-14 h-14 rounded-2xl flex items-center justify-center mx-auto mb-4 bg-amber-50">
        <AppIcon name="Inbox" size="xl" variant="peach" />
      </div>
      <h2 class="text-lg md:text-xl font-semibold text-slate-700 mb-2">{{ t('review.emptyState.title') }}</h2>
      <p class="text-xs md:text-sm text-slate-500 mb-4">
        {{ t('review.emptyState.noWorkflowForAccount', { name: reviewAccountName }) }}
      </p>
      <div
        v-if="reviewSiblingHints.length"
        class="dark-explicit mx-auto mb-5 max-w-sm rounded-xl border border-amber-100 bg-amber-50/70 p-3 text-left dark:border-amber-500/25 dark:bg-amber-950/30"
        data-testid="review-empty-siblings"
      >
        <p class="dark-explicit mb-2 text-xs font-semibold text-amber-800 dark:text-amber-100">
          {{ t('review.emptyOtherAccounts') }}
        </p>
        <div class="flex flex-col gap-2">
          <NeonButton
            v-for="hint in reviewSiblingHints"
            :key="hint.id"
            variant="cyan"
            size="sm"
            class="min-h-11 w-full justify-between"
            @click="selectReviewAccount(hint.id)"
          >
            <span class="truncate">{{ hint.name }}</span>
            <span class="ml-2 shrink-0 text-[10px] opacity-80">{{ hint.total }}</span>
          </NeonButton>
        </div>
      </div>
      <div
        v-if="historySiblingHints.length"
        class="dark-explicit mx-auto mb-5 max-w-sm rounded-xl border border-violet-100 bg-violet-50/70 p-3 text-left dark:border-violet-500/25 dark:bg-violet-950/30"
        data-testid="review-empty-history-siblings"
      >
        <p class="dark-explicit mb-2 text-xs font-semibold text-violet-700 dark:text-violet-200">
          {{ t('review.emptyHistoryOtherAccounts') }}
        </p>
        <div class="flex flex-col gap-2">
          <NeonButton
            v-for="hint in historySiblingHints"
            :key="`hist-${hint.id}`"
            variant="ghost"
            size="sm"
            class="min-h-11 w-full justify-between"
            @click="openHistoryForAccount(hint.id)"
          >
            <span class="truncate">{{ hint.name }}</span>
            <span class="ml-2 shrink-0 text-[10px] opacity-80">
              {{ t('history.siblingCount', { count: hint.total }) }}
            </span>
          </NeonButton>
        </div>
      </div>
      <div class="flex gap-3 justify-center">
        <NeonButton variant="pink" size="sm" @click="goDashboard">
          {{ t('review.emptyState.goDashboard') }}
        </NeonButton>
        <NeonButton
          variant="ghost"
          size="sm"
          @mouseenter="warmStart"
          @focus="warmStart"
          @click="goHome"
        >
          {{ t('review.emptyState.goHome') }}
        </NeonButton>
      </div>
    </div>
  </div>

  <!-- Review Queue -->
  <div v-else class="space-y-3 md:space-y-4">
    <!-- Error -->
    <div v-if="error" class="rounded-xl p-4 liquid-glass-rose text-center">
      <p class="text-sm text-rose-700 font-medium">{{ error }}</p>
      <button type="button" @click="fetchReviewQueue" class="mt-2 min-h-11 px-4 py-1.5 rounded-lg bg-rose-600 text-white text-xs font-medium hover:bg-rose-700 transition-colors">{{ t('common.retry') }}</button>
    </div>

    <!-- Card list -->
    <TransitionGroup name="review-card" tag="div" class="space-y-3">
      <div
        v-for="wf in workflows"
        :key="wf.thread_id"
        class="rounded-xl liquid-glass overflow-hidden transition-shadow hover:shadow-md"
        :class="expandedThreadId === wf.thread_id ? 'ring-1 ring-amber-200/60' : ''"
      >
        <!-- Card header: click to expand/collapse -->
        <div
          class="px-4 md:px-5 py-3 flex min-h-11 items-center justify-between cursor-pointer liquid-glass-inset border-b border-white/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-400/30 focus-visible:ring-offset-2 focus-visible:ring-offset-white dark:focus-visible:ring-offset-slate-900"
          @click="toggleExpand(wf.thread_id)"
          role="button"
          tabindex="0"
          :aria-expanded="expandedThreadId === wf.thread_id"
          :aria-controls="`review-panel-${wf.thread_id}`"
          @keydown.enter.prevent="toggleExpand(wf.thread_id)"
          @keydown.space.prevent="toggleExpand(wf.thread_id)"
        >
          <div class="flex items-center gap-2 min-w-0 flex-1">
            <span class="w-2.5 h-2.5 rounded-full bg-amber-500 shrink-0" aria-hidden="true" />
            <span class="text-sm font-semibold text-slate-800 truncate">{{ wf.label || t('review.emptyState.phaseReviewing') }}</span>
            <span class="text-[10px] px-1.5 py-0.5 rounded-full bg-amber-50 text-amber-600 shrink-0">{{ t('review.emptyState.phaseReviewing') }}</span>
            <span v-if="wf.workflow_mode" class="text-[10px] px-1.5 py-0.5 rounded-full bg-violet-50 text-violet-600 shrink-0">{{ modeLabel(wf.workflow_mode) }}</span>
          </div>
          <div class="flex items-center gap-2 shrink-0 ml-2">
            <span class="text-[10px] text-slate-400">{{ formatDate(wf.updated_at || wf.created_at) }}</span>
            <AppIcon
              :name="expandedThreadId === wf.thread_id ? 'ChevronUp' : 'ChevronDown'"
              size="sm"
              variant="cyan"
            />
          </div>
        </div>

        <!-- Collapsed: workflow body summary (clickable to expand) -->
        <div v-if="expandedThreadId !== wf.thread_id" class="relative min-h-[40px]">
          <WorkflowCardBody
            v-if="workflowDetails.has(wf.thread_id)"
            :detail="workflowDetails.get(wf.thread_id)"
          />
          <div v-else-if="loadingDetailIds.has(wf.thread_id)" class="px-4 py-3 space-y-2">
            <div class="dark-explicit h-3 w-3/4 rounded bg-slate-100 animate-pulse dark:bg-slate-700" />
            <div class="dark-explicit h-3 w-1/2 rounded bg-slate-100 animate-pulse dark:bg-slate-700" />
          </div>
          <div v-else-if="failedDetailIds.has(wf.thread_id)" class="flex items-center justify-between gap-2 px-4 py-2 md:px-5">
            <span class="text-xs text-slate-400">{{ t('review.detailLoadFailed') }}</span>
            <button
              type="button"
              class="min-h-11 px-3 text-xs font-medium text-rose-500 hover:text-rose-600 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-400/30 focus-visible:ring-offset-2 focus-visible:ring-offset-white dark:focus-visible:ring-offset-slate-900 rounded-lg"
              @click="retryDetail(wf.thread_id)"
            >
              {{ t('common.retry') }}
            </button>
          </div>
        </div>

        <!-- Expanded: full review panel -->
        <div v-else :id="`review-panel-${wf.thread_id}`" class="border-t border-white/5">
          <!-- Review content loading -->
          <div v-if="reviewStore.isQueueItemLoading(wf.thread_id) && !reviewStore.pendingReviews.has(wf.thread_id)" class="px-4 py-4 space-y-2">
            <div class="dark-explicit h-3 w-3/4 rounded bg-slate-100 animate-pulse dark:bg-slate-700" />
            <div class="dark-explicit h-3 w-full rounded bg-slate-100 animate-pulse dark:bg-slate-700" />
            <div class="dark-explicit h-3 w-2/3 rounded bg-slate-100 animate-pulse dark:bg-slate-700" />
          </div>

          <!-- Review content loaded -->
          <template v-else-if="reviewStore.pendingReviews.has(wf.thread_id)">
            <div class="p-4 md:p-5 space-y-3 md:space-y-4">
              <!-- Content preview: copy + visual side by side -->
              <div class="grid grid-cols-1 lg:grid-cols-2 gap-3 md:gap-4">
                <!-- Copy content editor (editable while awaiting_review) -->
                <div class="rounded-lg p-3 md:p-4 liquid-glass-inset">
                  <div class="flex items-center gap-2 mb-2 md:mb-3">
                    <div class="w-6 h-6 md:w-7 md:h-7 rounded-md bg-gradient-to-br from-violet-400 to-violet-500 flex items-center justify-center">
                      <AppIcon name="Pencil" size="sm" variant="white" />
                    </div>
                    <span class="text-xs font-semibold text-slate-800">{{ t('review.copyContent') }}</span>
                    <span class="text-[10px] text-violet-400 ml-auto">{{ t('review.editCopy.title') }}</span>
                  </div>
                  <div class="space-y-2">
                    <!-- Title input -->
                    <div>
                      <label class="text-[10px] text-slate-500 font-medium block mb-0.5">{{ t('review.editCopy.titleLabel') }}</label>
                      <input
                        :value="getET(wf.thread_id)"
                        @input="setET(wf.thread_id, ($event.target as HTMLInputElement).value)"
                        :placeholder="t('review.editCopy.titlePlaceholder')"
                        class="dark-explicit w-full px-2.5 py-1.5 rounded-md border border-[color:var(--studio-line-strong)] bg-[color:var(--studio-surface)] text-[color:var(--studio-ink)] font-bold text-sm focus:outline-none focus:border-[color:var(--studio-accent)] focus:ring-1 focus:ring-[color:var(--studio-accent-soft)] transition-all"
                      />
                    </div>
                    <!-- Body textarea -->
                    <div>
                      <label class="text-[10px] text-slate-500 font-medium block mb-0.5">{{ t('review.editCopy.bodyLabel') }}</label>
                      <textarea
                        :value="getEB(wf.thread_id)"
                        @input="setEB(wf.thread_id, ($event.target as HTMLTextAreaElement).value)"
                        :placeholder="t('review.editCopy.bodyPlaceholder')"
                        rows="6"
                        class="dark-explicit w-full px-2.5 py-1.5 rounded-md border border-[color:var(--studio-line-strong)] bg-[color:var(--studio-surface)] text-[color:var(--studio-ink-soft)] text-xs leading-relaxed resize-y focus:outline-none focus:border-[color:var(--studio-accent)] focus:ring-1 focus:ring-[color:var(--studio-accent-soft)] transition-all"
                      />
                    </div>
                    <!-- Tags input -->
                    <div>
                      <label class="text-[10px] text-slate-500 font-medium block mb-0.5">{{ t('review.editCopy.tagsLabel') }}</label>
                      <input
                        :value="getETG(wf.thread_id)"
                        @input="setETG(wf.thread_id, ($event.target as HTMLInputElement).value)"
                        :placeholder="t('review.editCopy.tagsPlaceholder')"
                        class="dark-explicit w-full px-2.5 py-1.5 rounded-md border border-[color:var(--studio-line-strong)] bg-[color:var(--studio-surface)] text-[color:var(--studio-ink-soft)] text-xs focus:outline-none focus:border-[color:var(--studio-accent)] focus:ring-1 focus:ring-[color:var(--studio-accent-soft)] transition-all"
                      />
                      <p class="text-[9px] text-slate-400 mt-0.5">{{ t('review.editCopy.tagsHint') }}</p>
                    </div>
                  </div>
                  <!-- Edit action buttons -->
                  <div class="flex gap-2 mt-2.5">
                    <NeonButton
                      variant="cyan"
                      size="sm"
                      :loading="cardSavingCopy.has(wf.thread_id)"
                      :disabled="cardRegenerating.has(wf.thread_id) || reviewStore.isQueueItemSubmitting(wf.thread_id)"
                      @click="handleSaveCopy(wf.thread_id)"
                    >
                      <span class="inline-flex items-center gap-1.5">
                        <AppIcon name="Save" size="sm" variant="white" />
                        <span class="font-semibold text-xs">{{ t('review.editCopy.saveAndReevaluate') }}</span>
                      </span>
                    </NeonButton>
                    <NeonButton
                      variant="purple"
                      size="sm"
                      :loading="cardRegenerating.has(wf.thread_id)"
                      :disabled="cardSavingCopy.has(wf.thread_id) || reviewStore.isQueueItemSubmitting(wf.thread_id)"
                      @click="handleRegenerate(wf.thread_id)"
                    >
                      <span class="inline-flex items-center gap-1.5">
                        <AppIcon name="RefreshCw" size="sm" variant="white" />
                        <span class="font-semibold text-xs">{{ t('review.editCopy.regenerate') }}</span>
                      </span>
                    </NeonButton>
                  </div>
                </div>

                <!-- Visual plan preview -->
                <div class="rounded-lg p-3 md:p-4 liquid-glass-inset">
                  <div class="flex items-center gap-2 mb-2 md:mb-3">
                    <div class="w-6 h-6 md:w-7 md:h-7 rounded-md bg-gradient-to-br from-teal-400 to-teal-500 flex items-center justify-center">
                      <AppIcon name="Palette" size="sm" variant="white" />
                    </div>
                    <span class="text-xs font-semibold text-slate-800">{{ t('review.visualPlan') }}</span>
                  </div>
                  <div class="dark-explicit rounded-md p-2.5 md:p-3 bg-[color:var(--studio-surface)] border-l-2 border-[color:var(--studio-pine)]">
                    <div v-if="reviewStore.getQueueVisualPlan(wf.thread_id)?.layout_style" class="text-[color:var(--studio-pine-ink)] font-bold text-sm mb-1">
                      {{ reviewStore.getQueueVisualPlan(wf.thread_id)!.layout_style }}
                    </div>
                    <div v-if="reviewStore.getQueueVisualPlan(wf.thread_id)?.cover_prompt" class="text-slate-600 text-xs leading-relaxed line-clamp-4">
                      {{ reviewStore.getQueueVisualPlan(wf.thread_id)!.cover_prompt }}
                    </div>
                    <div v-if="reviewStore.getQueueVisualPlan(wf.thread_id)?.color_palette?.length" class="flex gap-1 mt-2">
                      <div v-for="color in reviewStore.getQueueVisualPlan(wf.thread_id)!.color_palette!.slice(0, 5)" :key="color" class="w-4 h-4 rounded-md border border-slate-200" :style="{ background: color }" :title="color" />
                    </div>
                    <div v-if="!reviewStore.getQueueVisualPlan(wf.thread_id)?.layout_style && !reviewStore.getQueueVisualPlan(wf.thread_id)?.cover_prompt" class="text-xs text-slate-400 italic">
                      {{ t('common.loadingState') }}
                    </div>
                  </div>
                </div>

                <!-- Image upload (before publish) -->
                <div class="rounded-lg p-3 md:p-4 liquid-glass-inset">
                  <div class="flex items-center gap-2 mb-2 md:mb-3">
                    <div class="w-6 h-6 md:w-7 md:h-7 rounded-md bg-gradient-to-br from-amber-400 to-orange-400 flex items-center justify-center">
                      <AppIcon name="Image" size="sm" variant="white" />
                    </div>
                    <span class="text-xs font-semibold text-slate-800">{{ t('review.imageUpload') }}</span>
                    <span v-if="getServerImageCount(wf.thread_id) > 0" class="text-[10px] text-emerald-500 font-medium ml-auto">
                      {{ getServerImageCount(wf.thread_id) }} {{ t('review.imagesSaved') }}
                    </span>
                  </div>
                  <!-- Preview grid -->
                  <div v-if="getUploadedImages(wf.thread_id).length > 0" class="grid grid-cols-3 gap-2 mb-2">
                    <div v-for="(url, idx) in getUploadedImages(wf.thread_id)" :key="idx"
                      class="dark-explicit relative aspect-square rounded-md overflow-hidden border border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-800/80"
                    >
                      <img :src="url" class="w-full h-full object-cover" alt="" />
                      <button @click="removeImage(wf.thread_id, idx)"
                        type="button"
                        :aria-label="t('review.removeImage', { n: idx + 1 })"
                        class="group absolute top-0 right-0 flex h-11 w-11 items-start justify-end p-1 focus:outline-none"
                      >
                        <span class="flex h-4 w-4 items-center justify-center rounded-full bg-rose-500 text-[8px] leading-none text-white shadow transition-colors group-hover:bg-rose-600 group-focus-visible:bg-rose-600 group-focus-visible:ring-2 group-focus-visible:ring-rose-300">×</span>
                      </button>
                    </div>
                  </div>
                  <!-- Upload trigger -->
                  <label v-if="getUploadedImages(wf.thread_id).length < 9"
                    class="flex items-center justify-center gap-1.5 py-2 min-h-11 rounded-md border border-dashed border-slate-300 hover:border-amber-400 hover:bg-amber-50/30 transition-colors cursor-pointer text-xs text-slate-400 hover:text-amber-600 has-[:focus-visible]:border-amber-400 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-amber-300/50"
                    :class="imageUploading.get(wf.thread_id) ? 'opacity-50 pointer-events-none' : ''"
                  >
                    <AppIcon name="Upload" size="sm" variant="cyan" />
                    <span>{{ imageUploading.get(wf.thread_id) ? t('common.loadingState') : t('review.addImages') }}</span>
                    <input type="file" accept="image/jpeg,image/png,image/webp" multiple class="sr-only" :disabled="imageUploading.get(wf.thread_id)"
                      @change="handleImageUpload(wf.thread_id, $event)" />
                  </label>
                </div>
              </div>

              <!-- Ledger #101: read-only gap hints next to the copy preview -->
              <ReviewGapHints :hints="reviewStore.pendingReviews.get(wf.thread_id)?.gap_hints" />
              <ReviewSurfacePrint :report="reviewStore.pendingReviews.get(wf.thread_id)?.surface_print" />
              <ReviewLongArticle :plan="reviewStore.pendingReviews.get(wf.thread_id)?.long_article_plan" />
              <ReviewWorkspaceSnapshot :snapshot="reviewStore.pendingReviews.get(wf.thread_id)?.workspace_snapshot" />
              <ReviewToolEvidence :evidence="reviewStore.pendingReviews.get(wf.thread_id)?.tool_evidence" />
              <ReviewMatrixCollision :report="reviewStore.pendingReviews.get(wf.thread_id)?.matrix_collision" />
              <ReviewMemoryFacts :account-id="reviewStore.pendingReviews.get(wf.thread_id)?.account_id || undefined" />
              <ReviewIntentBranch :branch="reviewStore.pendingReviews.get(wf.thread_id)?.content_plan?.intent_branch" />
              <ReviewContentPlan :plan="reviewStore.pendingReviews.get(wf.thread_id)?.content_plan" />

              <!-- Ledger #92: read-only memory conflict warnings -->
              <ReviewMemoryInterventions
                :state="reviewStore.pendingReviews.get(wf.thread_id)?.memory_interventions"
              />

              <!-- Ledger #105: cross-source conflicts preserved for the human -->
              <ReviewConflictingClaims
                :claims="reviewStore.pendingReviews.get(wf.thread_id)?.conflicting_claims"
              />

              <!-- Evaluation result (embedded from EvaluationView components) -->
              <div class="rounded-lg p-3 md:p-4 liquid-glass-inset">
                <div class="flex items-center gap-2 mb-2 md:mb-3">
                  <div class="w-6 h-6 md:w-7 md:h-7 rounded-md bg-gradient-to-br from-rose-400 to-pink-500 flex items-center justify-center">
                    <AppIcon name="BarChart3" size="sm" variant="white" />
                  </div>
                  <span class="text-xs font-semibold text-slate-800">{{ t('review.evaluation.sectionTitle') }}</span>
                  <span class="text-[10px] text-slate-400 ml-auto">{{ t('review.evaluation.sectionHint') }}</span>
                </div>

                <!-- Loading state -->
                <div v-if="cardEvaluationLoading.has(wf.thread_id) && !getEvaluation(wf.thread_id)" class="py-4 text-center">
                  <AppIcon name="Loader2" size="sm" variant="cyan" class="spin inline-block" />
                  <span class="text-xs text-slate-400 ml-1.5">{{ t('review.evaluation.loading') }}</span>
                </div>

                <!-- Empty state -->
                <div v-else-if="!getEvaluation(wf.thread_id)" class="py-4 text-center">
                  <AppIcon name="HelpCircle" size="lg" variant="cyan" class="inline-block mb-1" />
                  <p class="text-xs text-slate-400">{{ t('review.evaluation.empty') }}</p>
                </div>

                <!-- Evaluation result display -->
                <template v-else>
                  <div class="space-y-3">
                    <!-- Phase-3 risk signal strip -->
                    <div
                      v-if="getEvaluation(wf.thread_id)!.risk_signals?.signals?.length"
                      class="dark-explicit rounded-md p-2.5 bg-slate-50/70 border border-slate-200 dark:bg-slate-900/60 dark:border-slate-700"
                    >
                      <div class="flex items-center gap-1.5 mb-1.5">
                        <AppIcon name="AlertTriangle" size="xs" variant="peach" />
                        <span class="text-[10px] font-semibold text-slate-700 dark:text-slate-200">{{ t('review.evaluation.riskTitle') }}</span>
                        <span
                          class="ml-auto text-[9px] px-1.5 py-0.5 rounded font-semibold"
                          :class="riskSignalClass(getEvaluation(wf.thread_id)!.risk_signals?.overall)"
                        >
                          {{ getEvaluation(wf.thread_id)!.risk_signals?.blocking ? t('review.evaluation.riskBlocking') : t('review.evaluation.riskClear') }}
                        </span>
                      </div>
                      <div class="flex flex-wrap gap-1.5">
                        <span
                          v-for="signal in getEvaluation(wf.thread_id)!.risk_signals?.signals || []"
                          :key="signal.code"
                          class="text-[10px] px-1.5 py-0.5 rounded font-medium"
                          :class="riskSignalClass(signal.level)"
                          :title="signal.detail || signal.label"
                        >
                          {{ signal.label }}
                        </span>
                      </div>
                    </div>

                    <!-- Overview + radar -->
                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <!-- Overall score + advisory decision -->
                      <div class="dark-explicit rounded-md p-3 bg-white/60 border-l-2 border-rose-400 flex flex-col gap-2 dark:bg-slate-900/70">
                        <div class="flex items-baseline gap-1.5 flex-wrap">
                          <span class="text-[10px] text-slate-500">{{ t('review.evaluation.overall') }}</span>
                          <span class="text-2xl font-extrabold leading-none" :class="scoreClass(getEvaluation(wf.thread_id)!.overall_score, getEvaluationThresholds(wf.thread_id))">
                            {{ getEvaluation(wf.thread_id)!.overall_score?.toFixed(1) }}
                          </span>
                          <span class="dark-explicit text-[9px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 font-medium dark:bg-slate-800 dark:text-slate-400">{{ t('review.evaluation.forReference') }}</span>
                        </div>
                        <div
                          class="inline-flex self-start px-2 py-0.5 rounded-full text-[10px] font-semibold"
                          :class="decisionClass(getEvaluation(wf.thread_id)!.decision)"
                        >
                          {{ t(DECISION_KEYS[getEvaluation(wf.thread_id)!.decision ?? ''] ?? 'review.evaluation.decision.unknown') }}
                        </div>
                        <p v-if="getEvaluation(wf.thread_id)!.summary" class="text-[10px] text-slate-500 leading-relaxed">
                          {{ getEvaluation(wf.thread_id)!.summary }}
                        </p>
                      </div>
                      <!-- Radar chart -->
                      <div class="dark-explicit rounded-md p-2 bg-white/40 dark:bg-slate-900/55">
                        <EvaluationRadar :dimensions="getEvaluation(wf.thread_id)!.dimensions || []" :height="220" />
                      </div>
                    </div>

                    <!-- Bias warning -->
                    <div v-if="getEvaluation(wf.thread_id)!.bias_warning" class="rounded-md p-2.5 bg-amber-50/60 border border-amber-200">
                      <div class="flex items-center gap-1.5 mb-1">
                        <AppIcon name="AlertTriangle" size="xs" variant="peach" />
                        <span class="text-[10px] font-semibold text-amber-700">{{ t('review.evaluation.biasTitle') }}</span>
                      </div>
                      <p class="text-[10px] text-amber-700 leading-relaxed">{{ getEvaluation(wf.thread_id)!.bias_warning }}</p>
                    </div>

                    <!-- P0-4 lexicon highlight terms (deterministic pre-LLM scan) -->
                    <div
                      v-if="getEvaluation(wf.thread_id)?.lexicon_scan?.highlight_terms?.length"
                      class="rounded-md p-2.5 bg-rose-50/70 border border-rose-200"
                    >
                      <div class="text-[10px] font-semibold text-rose-700 mb-1.5">{{ t('review.evaluation.lexiconTitle') }}</div>
                      <div class="flex flex-wrap gap-1">
                        <span
                          v-for="term in getEvaluation(wf.thread_id)!.lexicon_scan!.highlight_terms!"
                          :key="term"
                          class="text-[10px] px-1.5 py-0.5 rounded bg-rose-100 text-rose-700 font-medium"
                        >{{ term }}</span>
                      </div>
                    </div>

                    <!-- Dimension details -->
                    <div class="dark-explicit rounded-md p-2.5 bg-white/40 dark:bg-slate-900/55">
                      <div class="text-[10px] font-semibold text-slate-700 mb-1.5">{{ t('review.evaluation.dimensionsTitle') }}</div>
                      <div v-for="d in getEvaluation(wf.thread_id)!.dimensions || []" :key="d.dimension" class="py-1.5 border-b border-slate-100 last:border-0">
                        <div class="flex items-center justify-between gap-2">
                          <span class="text-[11px] font-semibold text-slate-600 inline-flex items-center gap-1">
                            {{ dimLabel(d.dimension) }}
                            <span v-if="d.is_blocking" class="text-[8px] px-1 py-0.5 rounded bg-rose-100 text-rose-600 font-bold">{{ t('review.evaluation.blocking') }}</span>
                          </span>
                          <span class="text-xs font-bold" :class="scoreClass(d.score, getEvaluationThresholds(wf.thread_id))">{{ d.score?.toFixed(1) }}</span>
                        </div>
                        <p v-if="d.rationale" class="text-[10px] text-slate-500 mt-0.5 leading-relaxed">{{ d.rationale }}</p>
                        <ul v-if="d.issues?.length" class="mt-0.5 pl-3 space-y-0.5">
                          <li v-for="(issue, i) in d.issues" :key="i" class="text-[10px] text-slate-500">{{ issue }}</li>
                        </ul>
                      </div>
                    </div>

                    <!-- Revision hints -->
                    <div v-if="getEvaluation(wf.thread_id)!.revision_hints?.length" class="dark-explicit rounded-md p-2.5 bg-amber-50/70 border border-amber-200/80 dark:border-amber-400/25 dark:bg-amber-950/30">
                      <div class="dark-explicit text-[10px] font-semibold text-amber-800 dark:text-amber-200 mb-1">{{ t('review.evaluation.hintsTitle') }}</div>
                      <ul class="pl-3 space-y-0.5">
                        <li v-for="(h, i) in getEvaluation(wf.thread_id)!.revision_hints" :key="i" class="dark-explicit text-[10px] text-amber-900/80 dark:text-amber-100/80 leading-relaxed">{{ h }}</li>
                      </ul>
                    </div>
                  </div>
                </template>
              </div>

              <!-- Version history -->
              <ReviewVersionHistory
                :versions="reviewStore.getQueueVersionHistory(wf.thread_id)"
                :current="reviewStore.pendingReviews.get(wf.thread_id)?.copy_content"
              />

              <!-- Feedback input -->
              <div class="rounded-lg p-3 liquid-glass-inset">
                <div class="flex items-center gap-1.5 mb-1.5">
                  <AppIcon name="MessageSquare" size="sm" variant="purple" />
                  <span class="text-[10px] text-violet-600 uppercase tracking-wide font-medium">{{ t('review.feedbackLabel') }}</span>
                </div>
                <textarea
                  :value="getMC(wf.thread_id)"
                  @input="setMC(wf.thread_id, ($event.target as HTMLTextAreaElement).value)"
                  :aria-label="t('review.feedbackAriaLabel')"
                  class="dark-explicit w-full bg-white rounded-md p-2.5 border border-slate-200 text-slate-700 text-xs resize-none focus:outline-none focus:border-violet-300 focus:ring-1 focus:ring-violet-200 placeholder:text-slate-400 transition-all dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200 dark:placeholder:text-slate-500"
                  rows="2"
                  :placeholder="t('review.feedbackPlaceholder')"
                />
              </div>

              <!-- Structured feedback toggle -->
              <div>
                <button
                  class="flex items-center gap-1.5 text-[10px] text-slate-500 hover:text-slate-600 transition-colors"
                  @click="setMSS(wf.thread_id, !getMSS(wf.thread_id))"
                >
                  <AppIcon name="List" size="xs" variant="cyan" />
                  {{ t('review.structuredFeedback') }}
                  <AppIcon :name="getMSS(wf.thread_id) ? 'ChevronUp' : 'ChevronDown'" size="xs" variant="cyan" />
                </button>

                <div v-if="getMSS(wf.thread_id)" class="mt-2 space-y-2">
                  <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <input
                      :value="getMRR(wf.thread_id)"
                      @input="setMRR(wf.thread_id, ($event.target as HTMLInputElement).value)"
                      :placeholder="t('review.revisionReason')"
                      class="dark-explicit px-2.5 py-1.5 rounded-md border border-slate-200 bg-white text-xs text-slate-700 focus:outline-none focus:border-violet-300 transition-all dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"
                    />
                    <input
                      :value="getMRJR(wf.thread_id)"
                      @input="setMRJR(wf.thread_id, ($event.target as HTMLInputElement).value)"
                      :placeholder="t('review.rejectReason')"
                      class="dark-explicit px-2.5 py-1.5 rounded-md border border-slate-200 bg-white text-xs text-slate-700 focus:outline-none focus:border-violet-300 transition-all dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"
                    />
                    <input
                      :value="getMTI(wf.thread_id)"
                      @input="setMTI(wf.thread_id, ($event.target as HTMLInputElement).value)"
                      :placeholder="t('review.titleIssue')"
                      class="dark-explicit px-2.5 py-1.5 rounded-md border border-slate-200 bg-white text-xs text-slate-700 focus:outline-none focus:border-violet-300 transition-all dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"
                    />
                    <input
                      :value="getMBI(wf.thread_id)"
                      @input="setMBI(wf.thread_id, ($event.target as HTMLInputElement).value)"
                      :placeholder="t('review.bodyIssue')"
                      class="dark-explicit px-2.5 py-1.5 rounded-md border border-slate-200 bg-white text-xs text-slate-700 focus:outline-none focus:border-violet-300 transition-all dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"
                    />
                    <input
                      :value="getMTGI(wf.thread_id)"
                      @input="setMTGI(wf.thread_id, ($event.target as HTMLInputElement).value)"
                      :placeholder="t('review.tagsIssue')"
                      class="dark-explicit px-2.5 py-1.5 rounded-md border border-slate-200 bg-white text-xs text-slate-700 focus:outline-none focus:border-violet-300 transition-all dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"
                    />
                    <input
                      :value="getMVI(wf.thread_id)"
                      @input="setMVI(wf.thread_id, ($event.target as HTMLInputElement).value)"
                      :placeholder="t('review.visualIssue')"
                      class="dark-explicit px-2.5 py-1.5 rounded-md border border-slate-200 bg-white text-xs text-slate-700 focus:outline-none focus:border-violet-300 transition-all dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"
                    />
                  </div>
                </div>
              </div>

              <!-- Action buttons (offset above the fixed mobile tab bar) -->
              <div class="dark-explicit sticky bottom-[calc(4.5rem+env(safe-area-inset-bottom,0px))] md:bottom-0 z-sticky -mx-1 flex flex-wrap gap-2 border-t border-slate-200/70 bg-white/90 px-1 py-3 pt-3 backdrop-blur-sm dark:bg-slate-950/90 dark:border-slate-700/60">
                <!-- Fail-closed: align Dashboard human-decision CTAs (not review_gate). -->
                <template v-if="isEvaluatorFailClosed(wf.thread_id)">
                  <p class="w-full text-[10px] text-amber-700 dark:text-amber-300 self-center">
                    {{ t('dashboard.actionButtons.evaluatorGateHint') }}
                  </p>
                  <NeonButton
                    variant="cyan"
                    size="sm"
                    :loading="failClosedPending.has(wf.thread_id)"
                    :disabled="failClosedPending.has(wf.thread_id)"
                    :title="t('dashboard.actionButtons.evaluatorGateApproveDesc')"
                    :aria-label="t('dashboard.actionButtons.evaluatorGateApprove')"
                    @click="decideEvaluatorFailClosed(wf.thread_id, 'approve')"
                  >
                    <span class="inline-flex items-center gap-1.5">
                      <AppIcon name="CheckCircle" size="sm" variant="white" />
                      <span class="font-semibold text-xs">{{ t('dashboard.actionButtons.evaluatorGateApprove') }}</span>
                    </span>
                  </NeonButton>
                  <NeonButton
                    variant="purple"
                    size="sm"
                    :loading="failClosedPending.has(wf.thread_id)"
                    :disabled="failClosedPending.has(wf.thread_id)"
                    :title="t('dashboard.actionButtons.evaluatorGateReviseDesc')"
                    :aria-label="t('dashboard.actionButtons.evaluatorGateRevise')"
                    @click="decideEvaluatorFailClosed(wf.thread_id, 'revise')"
                  >
                    <span class="inline-flex items-center gap-1.5">
                      <AppIcon name="Edit3" size="sm" variant="white" />
                      <span class="font-semibold text-xs">{{ t('dashboard.actionButtons.evaluatorGateRevise') }}</span>
                    </span>
                  </NeonButton>
                </template>
                <NeonButton
                  v-if="showReviewGateActions(wf.thread_id)"
                  variant="cyan"
                  size="sm"
                  :loading="isDecisionPending(wf.thread_id, 'approved')"
                  :disabled="reviewStore.isLoading || reviewStore.isQueueItemSubmitting(wf.thread_id)"
                  @click="requestDecision(wf.thread_id, 'approved')"
                >
                  <span class="inline-flex items-center gap-1.5">
                    <AppIcon name="CheckCircle" size="sm" variant="white" />
                    <span class="font-semibold text-xs">{{ t('review.approve') }}</span>
                  </span>
                </NeonButton>

                <NeonButton
                  v-if="showReviewGateActions(wf.thread_id)"
                  variant="purple"
                  size="sm"
                  :loading="isDecisionPending(wf.thread_id, 'needs_revision')"
                  :disabled="reviewStore.isLoading || reviewStore.isQueueItemSubmitting(wf.thread_id)"
                  @click="setMSS(wf.thread_id, true); requestDecision(wf.thread_id, 'needs_revision')"
                >
                  <span class="inline-flex items-center gap-1.5">
                    <AppIcon name="Edit3" size="sm" variant="white" />
                    <span class="font-semibold text-xs">{{ t('review.revise') }}</span>
                  </span>
                </NeonButton>

                <NeonButton
                  v-if="showReviewGateActions(wf.thread_id)"
                  variant="ghost"
                  size="sm"
                  class="border border-[rgba(var(--studio-plum-rgb),0.32)] !text-[color:var(--studio-plum-ink)] hover:bg-[color:var(--studio-plum-soft)]"
                  :loading="isDecisionPending(wf.thread_id, 'rejected')"
                  :disabled="reviewStore.isLoading || reviewStore.isQueueItemSubmitting(wf.thread_id)"
                  @click="setMSS(wf.thread_id, true); requestDecision(wf.thread_id, 'rejected')"
                >
                  <span class="inline-flex items-center gap-1.5">
                    <AppIcon name="XCircle" size="sm" variant="purple" />
                    <span class="font-semibold text-xs">{{ t('review.reject') }}</span>
                  </span>
                </NeonButton>
              </div>
            </div>
          </template>

          <!-- Fail-closed past review_gate: no pending review payload, still need human CTAs. -->
          <div
            v-else-if="isEvaluatorFailClosed(wf.thread_id)"
            class="p-4 md:p-5 space-y-3"
          >
            <p
              v-if="getEvaluation(wf.thread_id)"
              class="text-[10px] text-slate-500"
            >
              {{ t('review.evaluation.sectionHint') }}
            </p>
            <div
              v-if="getEvaluation(wf.thread_id)"
              class="dark-explicit rounded-md p-3 bg-white/60 border-l-2 border-rose-400 flex flex-col gap-2 dark:bg-slate-900/70"
            >
              <div class="flex items-baseline gap-1.5 flex-wrap">
                <span class="text-[10px] text-slate-500">{{ t('review.evaluation.overall') }}</span>
                <span
                  class="text-2xl font-extrabold leading-none"
                  :class="scoreClass(getEvaluation(wf.thread_id)!.overall_score, getEvaluationThresholds(wf.thread_id))"
                >
                  {{ getEvaluation(wf.thread_id)!.overall_score == null ? '—' : getEvaluation(wf.thread_id)!.overall_score?.toFixed(1) }}
                </span>
                <span class="dark-explicit text-[9px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 font-medium dark:bg-slate-800 dark:text-slate-400">{{ t('review.evaluation.forReference') }}</span>
              </div>
              <div
                class="inline-flex self-start px-2 py-0.5 rounded-full text-[10px] font-semibold"
                :class="decisionClass(getEvaluation(wf.thread_id)!.decision)"
              >
                {{ t(DECISION_KEYS[getEvaluation(wf.thread_id)!.decision ?? ''] ?? 'review.evaluation.decision.unknown') }}
              </div>
            </div>
            <div class="dark-explicit sticky bottom-[calc(4.5rem+env(safe-area-inset-bottom,0px))] md:bottom-0 z-sticky -mx-1 flex flex-wrap gap-2 border-t border-slate-200/70 bg-white/90 px-1 py-3 pt-3 backdrop-blur-sm dark:bg-slate-950/90 dark:border-slate-700/60">
              <p class="w-full text-[10px] text-amber-700 dark:text-amber-300 self-center">
                {{ t('dashboard.actionButtons.evaluatorGateHint') }}
              </p>
              <NeonButton
                variant="cyan"
                size="sm"
                :loading="failClosedPending.has(wf.thread_id)"
                :disabled="failClosedPending.has(wf.thread_id)"
                :title="t('dashboard.actionButtons.evaluatorGateApproveDesc')"
                :aria-label="t('dashboard.actionButtons.evaluatorGateApprove')"
                @click="decideEvaluatorFailClosed(wf.thread_id, 'approve')"
              >
                <span class="inline-flex items-center gap-1.5">
                  <AppIcon name="CheckCircle" size="sm" variant="white" />
                  <span class="font-semibold text-xs">{{ t('dashboard.actionButtons.evaluatorGateApprove') }}</span>
                </span>
              </NeonButton>
              <NeonButton
                variant="purple"
                size="sm"
                :loading="failClosedPending.has(wf.thread_id)"
                :disabled="failClosedPending.has(wf.thread_id)"
                :title="t('dashboard.actionButtons.evaluatorGateReviseDesc')"
                :aria-label="t('dashboard.actionButtons.evaluatorGateRevise')"
                @click="decideEvaluatorFailClosed(wf.thread_id, 'revise')"
              >
                <span class="inline-flex items-center gap-1.5">
                  <AppIcon name="Edit3" size="sm" variant="white" />
                  <span class="font-semibold text-xs">{{ t('dashboard.actionButtons.evaluatorGateRevise') }}</span>
                </span>
              </NeonButton>
            </div>
          </div>

          <!-- No review content available (workflow moved out of review) -->
          <div v-else class="px-4 py-3 text-xs text-slate-400 text-center">
            {{ t('review.emptyState.notReached') }}
          </div>
        </div>
      </div>
    </TransitionGroup>
  </div>

  <!-- Confirmation Modal -->
  <ConfirmModal
    :is-open="showConfirmModal"
    :title="confirmModalTitle"
    :message="confirmModalMessage"
    :confirm-action="confirmModalAction"
    :variant="confirmModalVariant"
    @confirm="handleConfirm"
    @cancel="handleCancelConfirm"
  />

  <!-- Publish Confirmation Modal -->
  <Teleport to="body">
    <Transition name="modal">
      <div
        v-if="showPublishConfirm"
        class="fixed inset-0 z-modal flex items-center justify-center p-4"
        role="dialog"
        aria-modal="true"
        aria-labelledby="review-publish-title"
        @keydown.esc="showPublishConfirm = false"
      >
        <div class="absolute inset-0 bg-black/40 backdrop-blur-sm" @click="showPublishConfirm = false" />
        <div ref="publishModalRef" class="relative liquid-glass-elevated rounded-xl md:rounded-2xl max-w-md w-full overflow-hidden">
          <div class="p-4 md:p-5 border-b border-slate-100">
            <div class="flex items-center gap-2 md:gap-3">
              <div class="w-8 h-8 md:w-10 md:h-10 rounded-lg md:rounded-xl bg-gradient-to-br from-emerald-400 to-teal-400 flex items-center justify-center">
                <AppIcon name="CheckCircle" size="md" variant="white" />
              </div>
              <div>
                <h3 id="review-publish-title" class="text-base md:text-lg font-semibold text-slate-800">{{ t('review.publishConfirm.title') }}</h3>
                <p class="text-xs text-slate-400">{{ t('review.publishConfirm.subtitle') }}</p>
              </div>
            </div>
          </div>

          <div class="p-4 md:p-5 space-y-3 md:space-y-4">
            <div class="flex items-center justify-between py-2">
              <span class="text-xs md:text-sm text-slate-500">{{ t('review.publishConfirm.target') }}</span>
              <span class="text-xs font-mono text-slate-400">{{ (pendingDecisionThreadId || '').slice(-8) }}</span>
            </div>

            <div class="py-2 px-3 rounded-lg liquid-glass-inset">
              <div class="flex items-center gap-1.5 mb-1.5">
                <AppIcon name="User" size="sm" variant="pink" />
                <span class="text-xs md:text-sm text-slate-700">{{ t('review.publishConfirm.account') }}</span>
              </div>
              <select
                v-model="publishAccountId"
                class="dark-explicit w-full px-2 py-1.5 text-sm rounded-lg border border-slate-200 bg-white focus:border-[color:var(--studio-accent)] outline-none dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"
              >
                <option v-for="acc in accountsStore.accounts" :key="acc.id" :value="acc.id">
                  {{ acc.name }}{{ acc.is_active ? ` · ${t('review.publishConfirm.activeSuffix')}` : '' }}
                </option>
              </select>
            </div>

            <div class="py-2 px-3 rounded-lg liquid-glass-inset">
              <div class="flex items-center gap-1.5 mb-2">
                <AppIcon name="Upload" size="sm" variant="pink" />
                <span class="text-xs md:text-sm text-slate-700">{{ t('review.publishConfirm.modeLabel') }}</span>
                <span class="text-[10px] text-[color:var(--studio-accent)]">{{ t('review.publishConfirm.modeRequired') }}</span>
              </div>
              <div class="grid grid-cols-2 gap-2 md:gap-3">
                <button
                  type="button"
                  @click="publishMode = 'dry'"
                  :aria-pressed="publishMode === 'dry'"
                  :class="['p-3 rounded-lg dark-explicit border text-left transition-all duration-200', publishMode === 'dry' ? 'border-teal-400 bg-teal-50 ring-1 ring-teal-300 dark:bg-teal-950/40 dark:ring-teal-500/40' : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-700 dark:bg-slate-900/80 dark:hover:border-slate-600']"
                >
                  <div class="flex items-center gap-1.5 mb-1">
                    <AppIcon name="FlaskConical" size="sm" variant="cyan" />
                    <span class="text-xs md:text-sm font-medium text-slate-700">{{ t('review.publishConfirm.dryCardTitle') }}</span>
                    <AppIcon v-if="publishMode === 'dry'" name="CheckCircle" size="sm" variant="cyan" class="ml-auto" aria-hidden="true" />
                  </div>
                  <p class="text-[10px] text-slate-400">{{ t('review.publishConfirm.dryCardDesc') }}</p>
                </button>
                <button
                  type="button"
                  @click="publishMode = 'live'"
                  :aria-pressed="publishMode === 'live'"
                  :class="['p-3 rounded-lg dark-explicit border text-left transition-all duration-200', publishMode === 'live' ? 'border-[rgba(var(--studio-accent-rgb),0.45)] bg-[color:var(--studio-accent-soft)] ring-1 ring-[rgba(var(--studio-accent-rgb),0.3)]' : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-700 dark:bg-slate-900/80 dark:hover:border-slate-600']"
                >
                  <div class="flex items-center gap-1.5 mb-1">
                    <AppIcon name="Send" size="sm" variant="pink" />
                    <span class="text-xs md:text-sm font-medium text-slate-700">{{ t('review.publishConfirm.liveCardTitle') }}</span>
                    <AppIcon v-if="publishMode === 'live'" name="CheckCircle" size="sm" variant="pink" class="ml-auto" aria-hidden="true" />
                  </div>
                  <p class="text-[10px] text-slate-400">{{ t('review.publishConfirm.liveCardDesc') }}</p>
                </button>
              </div>
            </div>

            <div v-if="publishMode === 'live'" class="p-3 rounded-lg liquid-glass-amber liquid-glass-hover">
              <div class="flex items-start gap-2">
                <AppIcon name="AlertTriangle" size="sm" variant="peach" />
                <p class="text-xs text-amber-700">{{ t('review.publishConfirm.liveWarning') }}</p>
              </div>
            </div>

            <label
              class="flex items-start gap-2 p-3 rounded-lg liquid-glass-inset cursor-pointer"
            >
              <input
                v-model="aiContentDeclared"
                type="checkbox"
                class="mt-0.5 rounded border-slate-300 text-[color:var(--studio-accent)] focus:ring-[rgba(var(--studio-accent-rgb),0.35)]"
              />
              <span class="text-xs text-slate-700 leading-relaxed">
                {{ t('review.publishConfirm.aiContentLabel') }}
              </span>
            </label>

            <label
              v-if="pendingPublishIsCommercial"
              class="flex items-start gap-2 p-3 rounded-lg liquid-glass-inset cursor-pointer"
            >
              <input
                v-model="disclosureConfirmed"
                type="checkbox"
                class="mt-0.5 rounded border-slate-300 text-[color:var(--studio-accent)] focus:ring-[rgba(var(--studio-accent-rgb),0.35)]"
              />
              <span class="text-xs text-slate-700 leading-relaxed">
                {{ t('review.publishConfirm.disclosureLabel') }}
              </span>
            </label>

          </div>

          <div class="p-4 md:p-5 border-t border-slate-100 flex gap-2 md:gap-3">
            <NeonButton variant="ghost" class="flex-1" @click="showPublishConfirm = false" :disabled="reviewStore.isLoading">
              {{ t('common.cancel') }}
            </NeonButton>
            <NeonButton
              variant="pink"
              class="flex-1"
              @click="confirmPublish"
              :loading="reviewStore.isLoading"
              :disabled="publishMode === null || (pendingPublishIsCommercial && !disclosureConfirmed)"
            >
              <span class="inline-flex items-center gap-2">
                <AppIcon name="Send" size="sm" variant="white" />
                {{ t('review.publishConfirm.confirm') }}
              </span>
            </NeonButton>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>

  <!-- Celebration Effect -->
  <div class="relative">
    <CelebrationEffect :is-active="showCelebration" type="confetti" :duration="3000" />
  </div>
  </template>
  </div>
</template>

<style scoped>
/* Card list leave/reorder transition (decision removes a card from the queue).
   The prefers-reduced-motion fallback is owned by the global block in main.css. */
.review-card-leave-active {
  transition: opacity 0.25s ease-in, transform 0.25s ease-in;
}
.review-card-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}
.review-card-move {
  transition: transform 0.3s ease;
}

/* Spinner for loading icons */
.spin { animation: review-spin 1s linear infinite; }
@keyframes review-spin { to { transform: rotate(360deg); } }
</style>
