<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import TrendChart from '@/components/charts/TrendChart.vue'
import { getEvaluationTrend } from '@/api/evaluation'
import { getCreatorQuality, type CreatorQualityReport } from '@/api/analytics'
import type { Account } from '@/api/accounts'
import type { EvaluationTrendResponse } from '@/types/evaluation'
import { SCORE_THRESHOLDS, scoreTier as scoreTierOf, DIMENSION_LABEL_KEYS } from '@/constants/evaluation'
import { formatShortDate } from '@/utils/format'


/**
 * EvaluationOverview — fused headline band for the quality hub.
 * One strip answering both "how is the account doing historically"
 * (deterministic creator-quality report) and "how are recent pieces scoring"
 * (RQGM workflow trend + evaluated count). Account selection lives here.
 */
const props = withDefaults(defineProps<{
  accountId: string
  accounts: Account[]
  activeAccountId?: string | null
  accountsLoading?: boolean
  evaluatedTotal?: number
  /** Parent page owns multi-account chips (EvaluationView). */
  hideAccountSelector?: boolean
}>(), {
  activeAccountId: null,
  accountsLoading: false,
  evaluatedTotal: 0,
  hideAccountSelector: false,
})

const emit = defineEmits<{
  'update:accountId': [value: string]
  refreshAccounts: []
}>()

const { t, locale } = useI18n()
const isAllAccounts = computed(() => false)

// ── 账户综合分（确定性历史报告，与下方诊断区块同源）──
const report = ref<CreatorQualityReport | null>(null)
const reportLoading = ref(false)
let reportRequest = 0

watch(
  () => [props.accountId, locale.value] as const,
  ([accountId, reportLocale]) => {
    void loadReport(accountId, reportLocale)
  },
  { immediate: true },
)

async function loadReport(accountId: string, reportLocale: string) {
  const request = ++reportRequest
  report.value = null
  if (!accountId) {
    reportLoading.value = false
    return
  }
  reportLoading.value = true
  try {
    const result = await getCreatorQuality(accountId, reportLocale)
    if (request === reportRequest) report.value = result
  } catch {
    // The diagnosis panel below owns the full error state; the band stays quiet.
  } finally {
    if (request === reportRequest) reportLoading.value = false
  }
}

const scoreText = computed(() => {
  const score = report.value?.overall_score
  return score == null ? '—' : `${Math.round(score)}`
})

function translateEnum(group: 'grade' | 'confidence', value: string | undefined): string {
  if (!value) return '—'
  const key = `creatorQuality.${group}.${value}`
  const translated = t(key)
  return translated === key ? value : translated
}

// ── RQGM 评估趋势（单篇视角）──
const trend = ref<EvaluationTrendResponse | null>(null)
const trendLoading = ref(false)
// EV-02: distinguish trend fetch failure from genuine no-data.
const trendError = ref<string | null>(null)

const trendData = computed(() =>
  (trend.value?.points || [])
    .filter((p) => p.overall_score != null && !p.degraded && !['degraded', 'failed', 'running', 'unavailable'].includes(p.status || 'ready'))
    .map((p) => ({
      date: formatShortDate(p.created_at, locale.value),
      value: p.overall_score as number,
    })),
)

const hasTrend = computed(() => trendData.value.length > 0)

async function loadTrend(accountId = props.accountId) {
  const request = ++trendRequest
  trendLoading.value = true
  trendError.value = null
  trend.value = null
  if (!accountId) {
    trendLoading.value = false
    return
  }
  try {
    const response = await getEvaluationTrend(
      accountId,
      100,
      { suppressToast: true },
    )
    if (request === trendRequest && accountId === props.accountId) trend.value = response
  } catch (e: any) {
    if (request === trendRequest) trendError.value = e?.message ?? 'error'
  } finally {
    if (request === trendRequest) trendLoading.value = false
  }
}

function retryTrend() {
  void loadTrend(props.accountId)
}

let trendRequest = 0
watch(
  () => [props.accountId, locale.value] as const,
  ([accountId]) => { void loadTrend(accountId) },
  { immediate: true },
)

function scoreTierClass(score: number | null | undefined): string {
  const thresholds = trend.value?.pass_threshold != null && trend.value?.warn_threshold != null
    ? { pass: trend.value.pass_threshold, warn: trend.value.warn_threshold }
    : SCORE_THRESHOLDS
  switch (scoreTierOf(score, thresholds)) {
    case 'pass': return 'score-pass'
    case 'warn': return 'score-warn'
    case 'fail': return 'score-fail'
    default: return ''
  }
}

// Dimension chips must speak the UI language — the API returns raw keys like
// "copywriting"; the detail view translates via the same shared map.
function dimLabel(dim: string): string {
  return t(DIMENSION_LABEL_KEYS[dim] ?? 'evaluation.dim.unknown', { dim })
}

// Backend timestamps arrive as raw ISO; render them like every other
// data-as-of on the page, falling back to the raw string when unparseable.
function formatDataAsOf(value: string | null | undefined): string {
  if (!value) return ''
  const formatted = formatShortDate(value, locale.value)
  return formatted === '—' ? value : formatted
}
</script>

<template>
  <section class="eval-overview" :aria-label="t('evaluation.overview.title')">
    <div class="ov-blob ov-blob-a" aria-hidden="true" />
    <div class="ov-blob ov-blob-b" aria-hidden="true" />

    <div class="relative">
      <!-- The band's own eyebrow/title duplicated the PageHeader directly
           above (same scope, same message); the strip now opens with the
           account selector. aria-label on the section keeps the landmark. -->
      <div class="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-end">
        <div
          v-if="accounts.length && !hideAccountSelector"
          class="flex w-full flex-col gap-2 sm:flex-row lg:w-auto"
        >
          <label class="min-w-0 flex-1 lg:w-64">
            <span class="dark-explicit mb-1.5 block text-xs font-semibold text-slate-500 dark:text-slate-400">
              {{ t('creatorQuality.page.accountLabel') }}
            </span>
            <span class="relative block">
              <select
                :value="accountId"
                class="studio-field eval-account-select"
                :aria-label="t('creatorQuality.page.accountLabel')"
                @change="emit('update:accountId', ($event.target as HTMLSelectElement).value)"
              >

                <option v-for="account in accounts" :key="account.id" :value="account.id">
                  {{ account.name }}{{ account.is_active ? ` (${t('settings.active')})` : '' }}
                </option>
              </select>
              <AppIcon name="ChevronDown" size="sm" variant="muted" class="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2" />
            </span>
          </label>
          <button
            type="button"
            class="studio-btn studio-btn-line studio-btn-sm sm:self-end"
            :disabled="accountsLoading"
            :aria-label="t('creatorQuality.page.refreshAccounts')"
            :title="t('creatorQuality.page.refreshAccounts')"
            @click="emit('refreshAccounts')"
          >
            <AppIcon name="RefreshCw" size="xs" variant="muted" :animate="accountsLoading" />
            <span>{{ t('creatorQuality.page.refresh') }}</span>
          </button>
        </div>
        <div v-else-if="accounts.length && hideAccountSelector" class="flex w-full justify-end lg:w-auto">
          <button
            type="button"
            class="studio-btn studio-btn-line studio-btn-sm"
            :disabled="accountsLoading"
            :aria-label="t('creatorQuality.page.refreshAccounts')"
            :title="t('creatorQuality.page.refreshAccounts')"
            @click="emit('refreshAccounts')"
          >
            <AppIcon name="RefreshCw" size="xs" variant="muted" :animate="accountsLoading" />
            <span>{{ t('creatorQuality.page.refresh') }}</span>
          </button>
        </div>
      </div>

      <div class="mt-5 grid gap-3 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.45fr)_minmax(0,0.7fr)]">
        <!-- 账户综合分（历史视角） -->
        <div class="ov-card">
          <p class="ov-label">{{ t('evaluation.performanceScoreLabel') }}</p>
          <p v-if="!accountId || isAllAccounts" class="ov-hint">
            {{ isAllAccounts ? t('evaluation.overview.allAccountsHint') : t('evaluation.overview.noAccount') }}
          </p>
          <div v-else-if="reportLoading" class="eval-skeleton mt-2 h-10 w-24 animate-pulse" aria-busy="true" />
          <template v-else>
            <div class="mt-1 flex items-end gap-2">
              <span class="ov-score-value">{{ scoreText }}</span>
              <span v-if="report?.grade" class="ov-grade">{{ translateEnum('grade', report.grade) }}</span>
            </div>
            <p class="ov-sub">
              {{ t('creatorQuality.confidenceLabel') }}：{{ translateEnum('confidence', report?.confidence) }}
            </p>
          </template>
        </div>

        <!-- RQGM 评估趋势（单篇视角） -->
        <div class="ov-card">
          <p class="ov-label">{{ t('evaluation.rqgmTrendLabel') }}</p>
          <!-- Fixed 110px skeleton (the TrendChart below renders at height 110)
               so the card doesn't jump when the trend arrives. -->
          <div v-if="trendLoading" class="eval-skeleton mt-2 p-3" aria-busy="true">
            <div class="h-[110px] animate-pulse rounded-lg" />
          </div>
          <template v-else-if="hasTrend">
            <TrendChart :data="trendData" :height="110" />
            <div
              v-if="trend?.dim_averages && Object.keys(trend.dim_averages).length"
              class="dim-averages"
            >
              <span class="dim-avg-label">{{ t('evaluation.trend.dimAverages') }}</span>
              <span
                v-for="(v, k) in trend.dim_averages"
                :key="k"
                class="dim-avg-chip"
                :class="scoreTierClass(v)"
              >
                {{ dimLabel(String(k)) }}: {{ v.toFixed(1) }}
              </span>
            </div>
          </template>
          <div v-else-if="trendError" class="trend-error">
            <span>{{ t('evaluation.trend.failed') }}</span>
            <button type="button" class="retry-btn min-h-9" @click="retryTrend">{{ t('evaluation.trend.retry') }}</button>
          </div>
          <p v-else class="ov-hint">{{ t('evaluation.trend.empty') }}</p>
          <p v-if="trend?.data_as_of" class="ov-meta">{{ t('evaluation.dataAsOf') }} {{ formatDataAsOf(trend.data_as_of) }}</p>
        </div>

        <!-- 融合 KPI -->
        <div class="ov-card ov-kpis">
          <div>
            <p class="ov-label">{{ t('evaluation.overview.evaluated') }}</p>
            <p class="ov-kpi-value">{{ evaluatedTotal }}</p>
          </div>
          <div>
            <p class="ov-label">{{ t('evaluation.overview.samples') }}</p>
            <p class="ov-kpi-value">{{ accountId && !isAllAccounts ? (report?.notes_analyzed ?? '—') : '—' }}</p>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.eval-overview {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  border: 1px solid var(--studio-line);
  border-radius: 24px;
  background: var(--studio-surface);
  padding: 1.1rem;
  box-shadow: var(--studio-shadow-sm);
}

.eval-overview::before {
  content: '';
  position: absolute;
  right: -5rem;
  top: -8rem;
  z-index: -1;
  width: 24rem;
  height: 24rem;
  border-radius: 50%;
  background: radial-gradient(circle, var(--studio-accent-soft), transparent 68%);
  pointer-events: none;
}

@media (min-width: 768px) {
  .eval-overview {
    padding: 1.5rem;
  }
}

.ov-blob {
  display: none;
}

.eval-account-select {
  min-height: 2.75rem;
  appearance: none;
  padding: 0.55rem 2.5rem 0.55rem 0.85rem;
  font-size: 0.8rem;
}

.eval-overview .studio-btn {
  min-height: 2.75rem;
}

.ov-card {
  border: 1px solid var(--studio-line);
  border-radius: 16px;
  background: var(--studio-surface-soft);
  padding: 0.95rem 1.05rem;
}

.ov-label {
  color: var(--studio-muted);
  font-size: 0.7rem;
  font-weight: 650;
  letter-spacing: 0.07em;
  line-height: 1.5;
}

.ov-hint {
  margin-top: 0.55rem;
  color: var(--studio-muted);
  font-size: 0.8rem;
  line-height: 1.65;
}

.ov-score-value {
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: 2.4rem;
  font-weight: 700;
  letter-spacing: -0.035em;
  line-height: 1;
}

.ov-grade {
  margin-bottom: 0.2rem;
  border: 1px solid rgba(var(--studio-accent-rgb), 0.18);
  border-radius: 999px;
  background: var(--studio-accent-soft);
  padding: 0.2rem 0.6rem;
  color: var(--studio-accent-ink);
  font-size: 0.7rem;
  font-weight: 650;
}

.ov-sub,
.ov-meta {
  margin-top: 0.55rem;
  color: var(--studio-muted);
  font-size: 0.72rem;
  line-height: 1.55;
}

.ov-kpis {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 0.75rem;
}

.ov-kpi-value {
  margin-top: 0.15rem;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: 1.75rem;
  font-weight: 700;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}

.eval-skeleton {
  border: 1px solid var(--studio-line);
  border-radius: 12px;
  background: var(--studio-surface-soft);
}

.eval-skeleton > div {
  background: var(--studio-surface-strong);
}

/* Nested compact trend chart: the overview card already owns the surface. */
.eval-overview :deep(.chart-card) {
  padding: 0.35rem 0 0;
  border: 0;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
  content-visibility: visible;
}

.eval-overview :deep(.chart-title) {
  display: none;
}

.trend-error {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.5rem;
  padding: 1rem 0 0.5rem;
  color: var(--studio-accent-ink);
  font-size: 0.8rem;
}

.retry-btn {
  min-height: 2.75rem;
  border: 0;
  border-radius: 999px;
  background: var(--studio-accent-fill);
  padding: 0.25rem 1rem;
  color: var(--studio-on-fill);
  font-size: 0.75rem;
  font-weight: 650;
  cursor: pointer;
}

.retry-btn:hover {
  background: var(--studio-accent-fill-hover);
}

.dim-averages {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
  margin-top: 0.6rem;
}

.dim-avg-label {
  color: var(--studio-muted);
  font-size: 0.72rem;
}

.dim-avg-chip {
  border: 1px solid var(--studio-line);
  border-radius: 999px;
  background: var(--studio-surface);
  padding: 0.2rem 0.55rem;
  color: var(--studio-ink-soft);
  font-size: 0.68rem;
  font-weight: 600;
}

.dim-avg-chip.score-pass {
  border-color: rgba(var(--studio-pine-rgb), 0.2);
  background: var(--studio-pine-soft);
  color: var(--studio-pine-ink);
}

.dim-avg-chip.score-warn {
  border-color: rgba(var(--studio-gold-rgb), 0.22);
  background: var(--studio-gold-soft);
  color: var(--studio-gold-ink);
}

.dim-avg-chip.score-fail {
  border-color: rgba(var(--studio-accent-rgb), 0.2);
  background: var(--studio-accent-soft);
  color: var(--studio-accent-ink);
}
</style>
