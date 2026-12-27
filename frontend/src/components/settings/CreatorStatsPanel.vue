<script setup lang="ts">
import { ref, watch, computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  SELECTABLE_NICHES,
  resolveAccountNiche,
  type Account,
  type NicheResolution,
} from '@/api/accounts'
import { getNicheCompliance, type NicheComplianceTier } from '@/api/system'
import * as analyticsApi from '@/api/analytics'
import type {
  CreatorAccountStats,
  CreatorNoteStats,
  CreatorAggregatePoint,
  CreatorAudienceAnalysis,
  CreatorSuggestion,
  CreatorStatsSyncResult,
  CreatorNotesPayload,
} from '@/api/analytics'
import { useAccountsStore } from '@/stores/accounts'
import { useToastStore } from '@/stores/toast'
import { localizeNiche, nicheTranslationKey } from '@/utils/niche'
import AppIcon from '@/components/AppIcon.vue'
import NeonButton from '@/components/NeonButton.vue'

const props = defineProps<{
  accountId: string
  /** Optional display name; falls back to id */
  accountName?: string
  /** Compact layout for Analytics page */
  compact?: boolean
}>()

const emit = defineEmits<{
  updated: []
}>()

const { t } = useI18n()
const accountsStore = useAccountsStore()
const toast = useToastStore()

const isSyncing = ref(false)
const isResolvingNiche = ref(false)
const isLoadingStats = ref(false)

const period = ref('30d')
const analyze = ref(true)
const syncError = ref('')

const manualNiche = ref('')
const nicheCompliance = ref<NicheComplianceTier | null>(null)
let nicheComplianceToken = 0
const lastSync = ref<CreatorStatsSyncResult | null>(null)

watch(manualNiche, async (next) => {
  const value = (next || '').trim()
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
    nicheCompliance.value = null
  }
}, { immediate: true })
const accountStats = ref<CreatorAccountStats | null>(null)
const notes = ref<CreatorNoteStats[]>([])
const notesTotal = ref(0)
const notesDataAsOf = ref<string | null>(null)
const suggestions = ref<CreatorSuggestion[]>([])
const audience = ref<CreatorAudienceAnalysis | null>(null)
const suggestionMode = ref<'trend' | 'brief' | 'free'>('trend')
const nicheResult = ref<NicheResolution | null>(null)

const account = computed<Account | undefined>(() =>
  accountsStore.accounts.find(a => a.id === props.accountId)
    ?? (accountsStore.activeAccount?.id === props.accountId
      ? accountsStore.activeAccount
      : undefined)
)

const boundNiche = computed(() => {
  if (nicheResult.value?.niche) return nicheResult.value.niche
  return account.value?.niche || ''
})
// A known taxonomy value is already represented (and translated) by the
// select above; only reveal the free-text box for custom values or when the
// select is cleared. This also keeps canonical Chinese IDs out of the English
// input display.
const hasKnownNiche = computed(() => Boolean(nicheTranslationKey(manualNiche.value)))

const boundSource = computed(() => {
  if (nicheResult.value?.source) return nicheResult.value.source
  return account.value?.niche_source || ''
})

const sourceLabel = computed(() => {
  const s = boundSource.value
  if (!s) return t('creatorStats.sourceNone')
  const key = `creatorStats.source.${s}` as const
  const translated = t(key)
  return translated === key ? s : translated
})

const hasCreatorProfile = computed(() => {
  const profile = accountStats.value
  return Boolean(
    profile && (
      profile.creator_user_id
      || profile.creator_name
      || profile.red_id
      || profile.avatar_url
      || profile.bio
      || profile.creator_role
      || profile.zone
    )
  )
})

const profileDisplayName = computed(() =>
  accountStats.value?.creator_name || props.accountName || props.accountId
)

const profileInitial = computed(() => profileDisplayName.value.trim().slice(0, 1) || '?')

/**
 * Creator Center profile data is authoritative for the display name after a
 * real import. Keep the shared account store in sync immediately, including
 * when the page was opened before the import completed and still holds an
 * older account name.
 */
function syncImportedDisplayName(profile: CreatorAccountStats | null) {
  const importedName = profile?.creator_name?.trim()
  if (!importedName || !props.accountId) return
  accountsStore.syncImportedAccountName(props.accountId, importedName)
}

// Keep manual niche field in sync when account store loads/refreshes
watch(
  () => [props.accountId, account.value?.niche, account.value?.niche_source] as const,
  ([id, niche]) => {
    if (!id) return
    if (!nicheResult.value && niche) {
      manualNiche.value = niche
    }
  },
  { immediate: true }
)

watch(
  () => props.accountId,
  async (id, prev) => {
    if (!id) return
    if (id !== prev) {
      lastSync.value = null
      syncError.value = ''
      nicheResult.value = null
      notesTotal.value = 0
      audience.value = null
      manualNiche.value = account.value?.niche || ''
    }
    await loadImported()
  },
  { immediate: true }
)

onMounted(async () => {
  if (!accountsStore.accounts.length) {
    try {
      await accountsStore.fetchAccounts()
    } catch {
      /* ignore — panel still works with bare accountId */
    }
  }
})

async function loadImported() {
  if (!props.accountId) return
  isLoadingStats.value = true
  try {
    let reader: typeof analyticsApi.getCreatorNotes | undefined
    try { reader = analyticsApi.getCreatorNotes } catch { reader = undefined }
    const notesPromise: Promise<CreatorNotesPayload> = typeof reader === 'function'
      ? reader(props.accountId, { limit: 50, sort: 'published_at_desc' }, { suppressToast: true }).catch(() => analyticsApi.getCreatorStats(props.accountId, 50).then((legacy) => ({
        account_id: props.accountId,
        items: legacy.notes || [],
        total: legacy.total ?? legacy.notes?.length ?? 0,
        limit: legacy.limit ?? 50,
        next_cursor: null,
        data_as_of: legacy.data_as_of ?? legacy.fetched_at ?? null,
      })))
      : analyticsApi.getCreatorStats(props.accountId, 50).then((legacy) => ({
        account_id: props.accountId,
        items: legacy.notes || [],
        total: legacy.total ?? legacy.notes?.length ?? 0,
        limit: legacy.limit ?? 50,
        next_cursor: null,
        data_as_of: legacy.data_as_of ?? legacy.fetched_at ?? null,
      }))
    const [stats, tips, notePage] = await Promise.all([
      // Profile + account aggregates remain on the bounded overview endpoint.
      analyticsApi.getCreatorStats(props.accountId, 1),
      analyticsApi.getCreatorSuggestions(props.accountId, suggestionMode.value),
      notesPromise,
    ])
    accountStats.value = stats.account
    syncImportedDisplayName(accountStats.value)
    notes.value = notePage.items || []
    notesTotal.value = notePage.total ?? notes.value.length
    notesDataAsOf.value = notePage.data_as_of ?? null
    audience.value = stats.audience_analysis || null
    suggestions.value = tips.suggestions || []
  } catch {
    // No imported data yet is fine
    accountStats.value = null
    notes.value = []
    notesTotal.value = 0
    notesDataAsOf.value = null
    audience.value = null
    suggestions.value = []
  } finally {
    isLoadingStats.value = false
  }
}

function applySuggestionsFromSync(result: CreatorStatsSyncResult) {
  const modeMap = result.suggestions
  if (!modeMap || typeof modeMap !== 'object') return
  const items = modeMap[suggestionMode.value]
  if (Array.isArray(items) && items.length) {
    suggestions.value = items
  }
}

async function runSync() {
  if (!props.accountId) return
  isSyncing.value = true
  syncError.value = ''
  try {
    const result = await analyticsApi.syncCreatorStats({
      account_id: props.accountId,
      period: period.value,
      analyze: analyze.value,
    })
    lastSync.value = result
    if (result.ok === false || (result.error && !result.import_ok && !result.account_synced)) {
      if (result.error_code === 'AUTH_EXPIRED') {
        syncError.value = result.error || t('creatorStats.syncAuthExpired')
        toast.error(t('creatorStats.syncAuthExpired'))
      } else if (result.error_code === 'BROWSER_UNAVAILABLE') {
        syncError.value = result.error || t('creatorStats.syncBrowserUnavailable')
        toast.error(t('creatorStats.syncBrowserUnavailable'))
      } else {
        syncError.value = result.error || t('creatorStats.syncFailed')
        toast.error(syncError.value)
      }
    } else {
      toast.success(
        t('creatorStats.syncSuccess', {
          imported: result.notes_imported ?? 0,
          updated: result.notes_updated ?? 0,
          deleted: result.notes_deleted ?? 0,
          total:
            (result.notes_imported ?? 0)
            + (result.notes_updated ?? 0)
            + (result.notes_deleted ?? 0),
        })
      )
      if (result.niche_resolution?.niche) {
        nicheResult.value = result.niche_resolution
        manualNiche.value = result.niche_resolution.niche
      }
      applySuggestionsFromSync(result)
      // Partial analysis failure still means import worked
      if (result.error && String(result.error).startsWith('import succeeded')) {
        toast.warning(result.error)
      }
    }
    await loadImported()
    await accountsStore.fetchAccounts()
    emit('updated')
  } catch (e: any) {
    syncError.value = e?.message || t('creatorStats.syncFailed')
    toast.error(syncError.value)
  } finally {
    isSyncing.value = false
  }
}

async function autoBindNiche() {
  if (!props.accountId) return
  isResolvingNiche.value = true
  try {
    const res = await resolveAccountNiche(props.accountId, {
      manual_niche: '',
      persist: true,
    })
    nicheResult.value = res
    if (res.cold_start || !res.niche) {
      toast.warning(t('creatorStats.nicheColdStart'))
    } else {
      manualNiche.value = res.niche
      toast.success(
        t('creatorStats.nicheBound', {
          niche: localizeNiche(res.niche, t),
          source: res.source,
        })
      )
    }
    await accountsStore.fetchAccounts()
    emit('updated')
  } catch (e: any) {
    toast.error(e?.message || t('creatorStats.nicheFailed'))
  } finally {
    isResolvingNiche.value = false
  }
}

async function applyManualNiche() {
  if (!props.accountId) return
  const niche = manualNiche.value.trim()
  if (!niche) {
    toast.error(t('creatorStats.nicheRequired'))
    return
  }
  isResolvingNiche.value = true
  try {
    const res = await resolveAccountNiche(props.accountId, {
      manual_niche: niche,
      persist: true,
    })
    nicheResult.value = res
    toast.success(
      t('creatorStats.nicheBound', {
        niche: localizeNiche(res.niche, t),
        source: res.source,
      })
    )
    await accountsStore.fetchAccounts()
    emit('updated')
  } catch (e: any) {
    toast.error(e?.message || t('creatorStats.nicheFailed'))
  } finally {
    isResolvingNiche.value = false
  }
}

async function changeSuggestionMode(mode: 'trend' | 'brief' | 'free') {
  suggestionMode.value = mode
  try {
    const tips = await analyticsApi.getCreatorSuggestions(props.accountId, mode)
    suggestions.value = tips.suggestions || []
  } catch {
    suggestions.value = []
  }
}

function formatRate(rate: number | undefined): string {
  if (rate == null || Number.isNaN(rate)) return '—'
  // Backend may store 0–1 or already percent-ish; treat >1 as already %
  const pct = rate > 1 ? rate : rate * 100
  return `${pct.toFixed(1)}%`
}

function formatNum(n: number | undefined): string {
  if (n == null) return '0'
  return n.toLocaleString()
}

function pointLabel(point: CreatorAggregatePoint): string {
  return String(point.title || point.name || point.label || point.text || point.start_point || '未命名')
}

function pointValue(point: CreatorAggregatePoint): string {
  const value = point.value ?? point.count
  if (value == null) return '—'
  const numeric = Number(value)
  return Number.isFinite(numeric) ? formatNum(numeric) : String(value)
}

// Audience-profile values are audience shares (0–1), not counts: render them
// as percentages so "0.78" reads as "78%". Larger values pass through as-is.
function pointShare(point: CreatorAggregatePoint): string {
  const value = point.value ?? point.count
  const numeric = Number(value)
  if (value != null && Number.isFinite(numeric) && numeric > 0 && numeric <= 1) {
    return `${Math.round(numeric * 100)}%`
  }
  return pointValue(point)
}
</script>

<template>
  <div
    class="dark-explicit rounded-xl border border-slate-200/50 bg-white/90 backdrop-blur-sm p-4 space-y-4 dark:bg-slate-900/90 dark:border-slate-700/55"
    :class="compact ? 'space-y-3' : ''"
  >
    <!-- Header -->
    <div class="flex items-start justify-between gap-3">
      <div class="min-w-0">
        <div class="flex items-center gap-2">
          <div class="w-7 h-7 rounded-lg bg-gradient-to-br from-violet-400 to-fuchsia-400 flex items-center justify-center shrink-0">
            <AppIcon name="Database" size="xs" variant="white" />
          </div>
          <h3 class="text-sm font-semibold text-slate-800">
            {{ t('creatorStats.title') }}
          </h3>
        </div>
        <p class="text-[11px] text-slate-400 mt-1 leading-relaxed">
          {{ t('creatorStats.subtitle') }}
          <!-- Compact mode sits under the Analytics page header, which
               already names the account. -->
          <span v-if="(accountName || accountId) && !compact" class="text-slate-500">
            · {{ accountName || accountId }}
          </span>
        </p>
      </div>
      <button
        type="button"
        class="dark-explicit p-1.5 rounded-lg hover:bg-slate-100 text-slate-400 hover:text-slate-600 transition-colors dark:hover:bg-slate-800 dark:hover:text-slate-200"
        :title="t('creatorStats.refresh')"
        :disabled="isLoadingStats"
        @click="loadImported"
      >
        <AppIcon name="RefreshCw" size="xs" variant="cyan" :animate="isLoadingStats" />
      </button>
    </div>

    <!-- Niche bind -->
    <div class="dark-explicit rounded-lg border border-slate-100 bg-slate-50/60 p-3 space-y-2.5 dark:border-slate-700/50 dark:bg-slate-800/60">
      <div class="flex items-center justify-between gap-2">
        <div class="text-xs font-semibold text-slate-500 uppercase tracking-wider">
          {{ t('creatorStats.nicheSection') }}
        </div>
        <div v-if="boundNiche" class="flex items-center gap-1.5">
          <span class="text-[11px] px-2 py-0.5 rounded-full bg-violet-100 text-violet-700 font-medium">
            {{ localizeNiche(boundNiche, t) }}
          </span>
          <span class="text-[10px] text-slate-400">{{ sourceLabel }}</span>
        </div>
        <span v-else class="text-[11px] text-amber-600">{{ t('creatorStats.nicheUnbound') }}</span>
      </div>
      <p class="text-[11px] text-slate-400 leading-relaxed">
        {{ t('creatorStats.nicheHint') }}
      </p>
      <div class="flex flex-wrap items-center gap-2">
        <select
          v-model="manualNiche"
          class="dark-explicit px-2.5 py-1.5 text-sm rounded-lg border border-slate-200 bg-white focus:border-violet-400 focus:ring-2 focus:ring-violet-400/20 outline-none min-w-[7rem] dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"
        >
          <option value="">{{ t('creatorStats.nichePlaceholder') }}</option>
          <option v-for="n in SELECTABLE_NICHES" :key="n" :value="n">{{ localizeNiche(n, t) }}</option>
        </select>
        <input
          v-if="!hasKnownNiche"
          v-model="manualNiche"
          type="text"
          :placeholder="t('creatorStats.nicheCustomPlaceholder')"
          class="dark-explicit px-2.5 py-1.5 text-sm rounded-lg border border-slate-200 bg-white focus:border-violet-400 focus:ring-2 focus:ring-violet-400/20 outline-none flex-1 min-w-[6rem] dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"
        />
        <NeonButton
          variant="purple"
          size="sm"
          :loading="isResolvingNiche"
          :disabled="isResolvingNiche"
          @click="applyManualNiche"
        >
          <AppIcon name="Check" size="xs" variant="white" />
          <span class="ml-1">{{ t('creatorStats.bindManual') }}</span>
        </NeonButton>
        <NeonButton
          variant="ghost"
          size="sm"
          :loading="isResolvingNiche"
          :disabled="isResolvingNiche"
          @click="autoBindNiche"
        >
          <AppIcon name="Sparkles" size="xs" variant="purple" />
          <span class="ml-1">{{ t('creatorStats.bindAuto') }}</span>
        </NeonButton>
      </div>
      <div
        v-if="nicheCompliance?.is_high_risk"
        role="status"
        class="rounded-lg border border-amber-200/80 bg-amber-50/90 px-3 py-2 text-[11px] leading-5 text-amber-800 dark:border-amber-500/30 dark:bg-amber-950/40 dark:text-amber-200 dark-explicit"
      >
        <p class="font-semibold">{{ t('home.form.nicheHighRiskTitle') }}</p>
        <p class="mt-0.5">{{ t('home.form.nicheHighRiskLexicon') }}</p>
        <p v-if="nicheCompliance.qualification_hint" class="mt-0.5">
          {{ nicheCompliance.qualification_hint }}
        </p>
      </div>
    </div>

    <!-- Import / sync -->
    <div class="dark-explicit rounded-lg border border-slate-100 bg-slate-50/60 p-3 space-y-2.5 dark:border-slate-700/50 dark:bg-slate-800/60">
      <div class="text-xs font-semibold text-slate-500 uppercase tracking-wider">
        {{ t('creatorStats.importSection') }}
      </div>
      <p class="text-[11px] text-slate-400 leading-relaxed">
        {{ t('creatorStats.importHint') }}
      </p>
      <p class="text-[11px] text-violet-600 leading-relaxed">
        {{ t('creatorStats.browserPrerequisite') }}
      </p>

      <div class="flex flex-wrap items-center gap-3">
        <label class="flex items-center gap-2 text-sm text-slate-600 cursor-pointer select-none">
          <input
            v-model="analyze"
            type="checkbox"
            class="rounded border-slate-300 text-violet-500 focus:ring-violet-400"
          />
          <span>{{ t('creatorStats.analyze') }}</span>
        </label>
        <!-- AN-10: this selector controls Creator Center data only (7d/30d/90d),
             independent of the page-level period. Label it so the two ranges
             are not mistaken for the same control. -->
        <label class="dark-explicit flex items-center gap-1.5 text-[11px] font-medium text-slate-500 dark:text-slate-400">
          <span>{{ t('creatorStats.period.creatorCenterLabel') }}</span>
          <select
            v-model="period"
            class="dark-explicit px-2 py-1 text-xs rounded-lg border border-slate-200 bg-white outline-none dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200"
            :aria-label="t('creatorStats.period.creatorCenterLabel')"
          >
            <option value="7d">{{ t('creatorStats.period.last7Days') }}</option>
            <option value="30d">{{ t('creatorStats.period.last30Days') }}</option>
            <option value="90d">{{ t('creatorStats.period.last90Days') }}</option>
          </select>
        </label>
      </div>

      <div class="flex items-center gap-2">
        <NeonButton
          variant="pink"
          size="sm"
          :loading="isSyncing"
          :disabled="isSyncing"
          @click="runSync"
        >
          <AppIcon name="Upload" size="xs" variant="white" />
          <span class="ml-1">{{ t('creatorStats.syncBrowser') }}</span>
        </NeonButton>
        <span v-if="lastSync && !syncError" class="text-[11px] text-slate-400">
          {{ t('creatorStats.lastSync', {
            source: lastSync.source,
            imported: lastSync.notes_imported ?? 0,
            updated: lastSync.notes_updated ?? 0,
            deleted: lastSync.notes_deleted ?? 0,
          }) }}
        </span>
      </div>
      <p v-if="syncError || lastSync?.error" class="text-[11px] text-rose-500">
        {{ syncError || lastSync?.error }}
      </p>
    </div>

    <!-- Imported overview -->
    <div v-if="accountStats || notes.length" class="space-y-2">
      <div class="text-xs font-semibold text-slate-500 uppercase tracking-wider">
        {{ t('creatorStats.importedSection') }}
      </div>
      <!-- In compact mode (Analytics page) the per-note list and its
           data-as-of/loaded line are omitted: the page's main table renders
           the same canonical notes with sorting, export and drill-down. -->
      <div v-if="notesDataAsOf && !compact" class="text-[11px] text-slate-400" role="status">
        {{ t('evaluation.dataAsOf') }} {{ notesDataAsOf }} · {{ t('creatorStats.notesLoaded', { loaded: notes.length, total: notesTotal }) }}
      </div>
      <div
        v-if="accountStats && hasCreatorProfile"
        class="dark-explicit rounded-lg border border-slate-100 bg-slate-50/70 p-3 dark:border-slate-700/50 dark:bg-slate-800/60"
      >
        <div class="text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-2">
          {{ t('creatorStats.profile.title') }}
        </div>
        <div class="flex items-start gap-3">
          <img
            v-if="accountStats.avatar_url"
            :src="accountStats.avatar_url"
            :alt="t('creatorStats.profile.avatarAlt', { name: profileDisplayName })"
            class="dark-explicit h-11 w-11 shrink-0 rounded-full object-cover border border-slate-200 bg-white dark:border-slate-600 dark:bg-slate-800"
          />
          <div
            v-else
            class="h-11 w-11 shrink-0 rounded-full bg-violet-100 text-violet-700 flex items-center justify-center text-sm font-semibold"
          >
            {{ profileInitial }}
          </div>
          <div class="min-w-0 flex-1">
            <div class="text-sm font-semibold text-slate-700 truncate">{{ profileDisplayName }}</div>
            <div class="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-500">
              <span v-if="accountStats.red_id">
                {{ t('creatorStats.profile.redId') }}: {{ accountStats.red_id }}
              </span>
              <span v-if="accountStats.creator_user_id">
                {{ t('creatorStats.profile.userId') }}: {{ accountStats.creator_user_id }}
              </span>
            </div>
            <p v-if="accountStats.bio" class="mt-1 text-[11px] text-slate-500 leading-relaxed line-clamp-2">
              {{ accountStats.bio }}
            </p>
          </div>
        </div>
        <div
          v-if="accountStats.creator_role || accountStats.zone"
          class="mt-2 flex flex-wrap gap-1.5 text-[10px]"
        >
          <span
            v-if="accountStats.creator_role"
            class="rounded-full bg-violet-100 px-2 py-0.5 text-violet-700"
          >
            {{ t('creatorStats.profile.role') }}: {{ accountStats.creator_role }}
          </span>
          <span
            v-if="accountStats.zone"
            class="dark-explicit rounded-full bg-slate-100 px-2 py-0.5 text-slate-600 dark:bg-slate-800 dark:text-slate-300"
          >
            {{ t('creatorStats.profile.zone') }}: {{ accountStats.zone }}
          </span>
        </div>
      </div>
      <!-- Compact mode also omits the account totals grid: the Analytics page
           already surfaces fans (metric card), note count (table total) and
           period views/likes (metric cards), so these cells repeated them. -->
      <div v-if="accountStats && !compact" class="grid grid-cols-2 sm:grid-cols-4 gap-2">
        <div class="dark-explicit rounded-lg bg-slate-50 border border-slate-100 p-2 text-center dark:bg-slate-800/70 dark:border-slate-700/50">
          <div class="text-[10px] text-slate-400">{{ t('creatorStats.metrics.notes') }}</div>
          <div class="text-sm font-semibold text-slate-700">
            {{ formatNum(notesTotal || accountStats.note_count || notes.length) }}
          </div>
        </div>
        <div class="dark-explicit rounded-lg bg-slate-50 border border-slate-100 p-2 text-center dark:bg-slate-800/70 dark:border-slate-700/50">
          <div class="text-[10px] text-slate-400">{{ t('creatorStats.metrics.views') }}</div>
          <div class="text-sm font-semibold text-slate-700">{{ formatNum(accountStats.views) }}</div>
        </div>
        <div class="dark-explicit rounded-lg bg-slate-50 border border-slate-100 p-2 text-center dark:bg-slate-800/70 dark:border-slate-700/50">
          <div class="text-[10px] text-slate-400">{{ t('creatorStats.metrics.likes') }}</div>
          <div class="text-sm font-semibold text-slate-700">{{ formatNum(accountStats.likes) }}</div>
        </div>
        <div class="dark-explicit rounded-lg bg-slate-50 border border-slate-100 p-2 text-center dark:bg-slate-800/70 dark:border-slate-700/50">
          <div class="text-[10px] text-slate-400">{{ t('creatorStats.metrics.fans') }}</div>
          <div class="text-sm font-semibold text-slate-700">{{ formatNum(accountStats.fans) }}</div>
        </div>
      </div>

      <!-- Audience enrichment is aggregate Creator Center data; an empty
           dimension means the signed endpoint was unavailable, not zero. -->
      <div v-if="audience" class="grid gap-2 lg:grid-cols-3">
        <div class="dark-explicit rounded-lg border border-slate-100 bg-white p-3 dark:bg-slate-900/80 dark:border-slate-700/50">
          <div class="flex items-center justify-between gap-2">
            <div class="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
              {{ t('creatorStats.audience.sources') }}
            </div>
            <span v-if="!audience.coverage.sources" class="text-[10px] text-slate-400">
              {{ t('creatorStats.audience.unavailable') }}
            </span>
          </div>
          <div v-if="audience.source_distribution.length" class="mt-2 space-y-1.5">
            <div v-for="item in audience.source_distribution.slice(0, 5)" :key="pointLabel(item)" class="flex items-center justify-between gap-2 text-[11px]">
              <span class="truncate text-slate-600">{{ pointLabel(item) }}</span>
              <span class="shrink-0 font-medium text-violet-700">{{ pointValue(item) }}</span>
            </div>
          </div>
        </div>
        <div class="dark-explicit rounded-lg border border-slate-100 bg-white p-3 dark:bg-slate-900/80 dark:border-slate-700/50">
          <div class="flex items-center justify-between gap-2">
            <div class="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
              {{ t('creatorStats.audience.periods') }}
            </div>
            <span v-if="!audience.coverage.periods" class="text-[10px] text-slate-400">
              {{ t('creatorStats.audience.unavailable') }}
            </span>
          </div>
          <div v-if="audience.peak_view_periods.length" class="mt-2 space-y-1.5">
            <div v-for="item in audience.peak_view_periods.slice(0, 5)" :key="`${item.start_point}-${item.end_point}`" class="flex items-center justify-between gap-2 text-[11px]">
              <span class="truncate text-slate-600">{{ item.start_point || item.end_point || pointLabel(item) }}</span>
              <span class="shrink-0 font-medium text-cyan-700">{{ pointValue(item) }}</span>
            </div>
          </div>
        </div>
        <div class="dark-explicit rounded-lg border border-slate-100 bg-white p-3 dark:bg-slate-900/80 dark:border-slate-700/50">
          <div class="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
            {{ t('creatorStats.audience.profile') }}
          </div>
          <div v-if="audience.audience_profile.length" class="mt-2 flex flex-wrap gap-1.5">
            <span v-for="item in audience.audience_profile.slice(0, 8)" :key="pointLabel(item)" class="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] text-amber-700">
              {{ pointLabel(item) }}<span v-if="item.value != null || item.count != null"> · {{ pointShare(item) }}</span>
            </span>
          </div>
          <p v-else class="mt-2 text-[11px] leading-relaxed text-slate-400">
            {{ t('creatorStats.audience.profileHint') }}
          </p>
        </div>
      </div>

      <div v-if="audience?.insights?.length" class="rounded-lg bg-violet-50/70 border border-violet-100 px-3 py-2">
        <div class="text-[10px] font-semibold text-violet-700 uppercase tracking-wider">{{ t('creatorStats.audience.analysis') }}</div>
        <ul class="mt-1 space-y-0.5 text-[11px] text-violet-800">
          <li v-for="line in audience.insights.slice(0, 3)" :key="line">{{ line }}</li>
        </ul>
      </div>

      <div v-if="notes.length && !compact" class="overflow-x-auto rounded-lg border border-slate-100">
        <table class="w-full text-xs">
          <thead class="dark-explicit bg-slate-50 text-slate-500 dark:bg-slate-800/80 dark:text-slate-400">
            <tr>
              <th class="text-left px-2 py-1.5 font-medium">{{ t('creatorStats.table.title') }}</th>
              <th class="text-right px-2 py-1.5 font-medium">{{ t('creatorStats.table.views') }}</th>
              <th class="text-right px-2 py-1.5 font-medium">{{ t('creatorStats.table.likes') }}</th>
              <th class="text-right px-2 py-1.5 font-medium">{{ t('creatorStats.table.comments') }}</th>
              <th class="text-right px-2 py-1.5 font-medium">{{ t('creatorStats.table.sources') }}</th>
              <th class="text-right px-2 py-1.5 font-medium">{{ t('creatorStats.table.rate') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="n in notes.slice(0, compact ? 8 : 20)"
              :key="n.note_id"
              class="border-t border-slate-50 hover:bg-slate-50/80 dark:border-slate-800 dark:hover:bg-slate-800/50"
            >
              <td class="px-2 py-1.5 text-slate-700 max-w-[14rem] truncate" :title="n.title">
                {{ n.title || n.note_id }}
              </td>
              <td class="px-2 py-1.5 text-right text-slate-600">{{ formatNum(n.views) }}</td>
              <td class="px-2 py-1.5 text-right text-slate-600">{{ formatNum(n.likes) }}</td>
              <td class="px-2 py-1.5 text-right text-slate-600">{{ formatNum(n.comments) }}</td>
              <td class="px-2 py-1.5 text-right text-slate-600">{{ n.view_sources?.length || '—' }}</td>
              <td class="px-2 py-1.5 text-right text-slate-600">{{ formatRate(n.engagement_rate) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-else-if="!isLoadingStats" class="text-center py-4 text-xs text-slate-400">
      {{ t('creatorStats.noImported') }}
    </div>

    <!-- Suggestions -->
    <div v-if="suggestions.length" class="space-y-2">
      <div class="flex items-center justify-between gap-2">
        <div class="text-xs font-semibold text-slate-500 uppercase tracking-wider">
          {{ t('creatorStats.suggestionsSection') }}
        </div>
        <div class="flex items-center gap-1">
          <button
            v-for="m in (['trend', 'brief', 'free'] as const)"
            :key="m"
            type="button"
            class="text-[10px] px-2 py-0.5 rounded-full transition-colors"
            :class="suggestionMode === m
              ? 'bg-violet-100 text-violet-700 font-medium'
              : 'dark-explicit text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 dark:hover:text-slate-200'"
            @click="changeSuggestionMode(m)"
          >
            {{ t(`creatorStats.mode.${m}`) }}
          </button>
        </div>
      </div>
      <ul class="space-y-1.5">
        <li
          v-for="(s, i) in suggestions.slice(0, compact ? 3 : 6)"
          :key="`${s.category}-${i}`"
          class="dark-explicit rounded-lg border border-slate-100 bg-white px-3 py-2 dark:bg-slate-900/80 dark:border-slate-700/50"
        >
          <div class="flex items-center gap-1.5">
            <span class="dark-explicit text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400">{{ s.category }}</span>
            <span class="text-xs font-medium text-slate-700 truncate">{{ s.title }}</span>
          </div>
          <p class="text-[11px] text-slate-500 mt-1 leading-relaxed">{{ s.advice }}</p>
        </li>
      </ul>
    </div>
  </div>
</template>
