<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { useToastStore } from '@/stores'
import {
  createScorecardSnapshot,
  generatePeriodicReview,
  getAdaptiveHarnessGate,
  getGrowthScorecard,
  getPersonalGrowthEvalGate,
  listPeriodicReviews,
  type AdaptiveHarnessGate,
  type DimensionScore,
  type GrowthScorecard,
  type PeriodicReview,
  type PersonalGrowthEvalGate,
} from '@/api/growth'

const { t } = useI18n()
const toastStore = useToastStore()

const periodDays = ref<7 | 30>(7)
const scorecard = ref<GrowthScorecard | null>(null)
const reviews = ref<PeriodicReview[]>([])
const evalGate = ref<PersonalGrowthEvalGate | null>(null)
const adaptiveGate = ref<AdaptiveHarnessGate | null>(null)
const isLoading = ref(false)
const isGenerating = ref(false)
const isSnapshotting = ref(false)

const dimensionList = computed(() => {
  if (!scorecard.value) return []
  return Object.values(scorecard.value.dimensions)
})

const latestReview = computed(() => reviews.value[0] || null)

function syncedMetricsChip(dim: DimensionScore): string | null {
  if (dim.key !== 'cross_channel_reach') return null
  const metrics = dim.metrics || {}
  if (Number(metrics.metrics_with_data || 0) <= 0) return null
  return t('growth.syncedMetricsChip', {
    impressions: Number(metrics.synced_impressions || 0),
    engagements: Number(metrics.synced_engagements || 0),
  })
}

async function loadAll() {
  isLoading.value = true
  try {
    const [scRes, revRes, gateRes, adaptiveRes] = await Promise.allSettled([
      getGrowthScorecard(periodDays.value),
      listPeriodicReviews(5),
      getPersonalGrowthEvalGate(),
      getAdaptiveHarnessGate(),
    ])
    scorecard.value = scRes.status === 'fulfilled' ? scRes.value : null
    reviews.value = revRes.status === 'fulfilled' ? revRes.value : []
    evalGate.value = gateRes.status === 'fulfilled' ? gateRes.value : null
    adaptiveGate.value = adaptiveRes.status === 'fulfilled' ? adaptiveRes.value : null
  } finally {
    isLoading.value = false
  }
}

async function switchPeriod(days: 7 | 30) {
  periodDays.value = days
  await loadAll()
}

async function handleSnapshot() {
  isSnapshotting.value = true
  try {
    await createScorecardSnapshot(periodDays.value)
    toastStore.success(t('growth.snapshotSaved'))
  } finally {
    isSnapshotting.value = false
  }
}

async function handleGenerateReview() {
  isGenerating.value = true
  try {
    const rev = await generatePeriodicReview(periodDays.value)
    reviews.value = [rev, ...reviews.value]
    toastStore.success(t('growth.reviewGenerated'))
  } finally {
    isGenerating.value = false
  }
}

onMounted(() => {
  void loadAll()
})
</script>

<template>
  <section class="studio-card p-5 space-y-5">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="space-y-1">
        <div class="flex items-center gap-2">
          <AppIcon name="TrendingUp" size="sm" variant="cyan" />
          <h2 class="text-base font-semibold text-[var(--studio-ink)]">{{ t('growth.title') }}</h2>
          <span
            v-if="scorecard"
            class="studio-chip"
            :class="scorecard.composite_score !== null ? 'studio-chip-pine' : 'studio-chip-gold'"
          >
            {{
              scorecard.composite_score !== null
                ? t('growth.compositeLabel', { score: scorecard.composite_score.toFixed(1) })
                : t('growth.noDataYet')
            }}
          </span>
        </div>
        <p class="text-xs text-[var(--studio-muted)]">{{ t('growth.subtitle') }}</p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          class="studio-btn studio-btn-sm"
          :class="periodDays === 7 ? 'studio-btn-primary' : 'studio-btn-line'"
          @click="switchPeriod(7)"
        >
          7d
        </button>
        <button
          type="button"
          class="studio-btn studio-btn-sm"
          :class="periodDays === 30 ? 'studio-btn-primary' : 'studio-btn-line'"
          @click="switchPeriod(30)"
        >
          30d
        </button>
        <button
          type="button"
          class="studio-btn studio-btn-line studio-btn-sm"
          :disabled="isSnapshotting"
          @click="handleSnapshot"
        >
          <AppIcon name="Save" size="xs" variant="muted" />
          <span>{{ t('growth.saveSnapshotBtn') }}</span>
        </button>
        <button
          type="button"
          class="studio-btn studio-btn-pine studio-btn-sm"
          :disabled="isGenerating"
          @click="handleGenerateReview"
        >
          <AppIcon name="Sparkles" size="xs" variant="white" />
          <span>{{ t('growth.generateReviewBtn') }}</span>
        </button>
      </div>
    </div>

    <div v-if="isLoading && !scorecard" class="py-4 text-center text-xs text-[var(--studio-muted)]">
      {{ t('growth.loading') }}
    </div>

    <div v-else-if="dimensionList.length" class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <div v-for="dim in dimensionList" :key="dim.key" class="studio-card-soft p-4 space-y-2">
        <div class="flex items-center justify-between gap-2 text-xs">
          <span class="font-semibold text-[var(--studio-ink)]">{{ t(`growth.dimensions.${dim.key}`) }}</span>
          <span class="studio-chip">{{ Math.round(dim.weight * 100) }}%</span>
        </div>
        <div v-if="dim.has_data && dim.value !== null" class="space-y-1">
          <div class="text-2xl font-bold text-[var(--studio-ink)]">{{ dim.value.toFixed(1) }}</div>
          <div class="text-[11px] text-[var(--studio-muted)]">
            {{ t('growth.samplesCount', { count: dim.sample_count }) }}
          </div>
          <div v-if="syncedMetricsChip(dim)" class="text-[11px] text-[var(--studio-muted)]">
            {{ syncedMetricsChip(dim) }}
          </div>
        </div>
        <div v-else class="space-y-1">
          <div class="text-lg font-semibold text-[var(--studio-muted)]">—</div>
          <div class="text-[11px] text-[var(--studio-muted)]">{{ dim.empty_reason || t('growth.noDataYet') }}</div>
        </div>
      </div>
    </div>

    <!-- Offline 4-Gate Eval Strip -->
    <div v-if="evalGate" class="studio-card-soft p-4 space-y-2">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <span class="text-xs font-semibold text-[var(--studio-ink)]">{{ t('growth.evalGateTitle') }}</span>
        <span class="studio-chip" :class="evalGate.adaptive_harness_eligible ? 'studio-chip-pine' : 'studio-chip-plum'">
          {{ evalGate.adaptive_harness_eligible ? t('growth.harnessEligible') : t('growth.harnessBlocked') }}
        </span>
      </div>
      <div class="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <div
          v-for="(gate, name) in evalGate.gates"
          :key="name"
          class="rounded-xl border border-[var(--studio-line)] bg-[var(--studio-surface)] px-3 py-2 text-xs"
        >
          <div class="flex items-center justify-between gap-2">
            <span class="font-mono text-[var(--studio-ink-soft)]">{{ name }}</span>
            <span class="studio-chip" :class="gate.passed ? 'studio-chip-pine' : 'studio-chip-plum'">
              {{ gate.passed ? 'PASS' : 'FAIL' }}
            </span>
          </div>
          <div class="mt-1 text-[var(--studio-muted)]">
            {{ gate.score.toFixed(2) }} / ≥ {{ gate.threshold.toFixed(2) }}
          </div>
        </div>
      </div>
      <div
        v-if="adaptiveGate"
        class="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--studio-line)] bg-[var(--studio-surface)] px-3 py-2 text-xs"
      >
        <span class="text-[var(--studio-ink-soft)]">{{ t('growth.adaptiveGateLabel') }}</span>
        <span class="studio-chip" :class="adaptiveGate.allowed ? 'studio-chip-pine' : 'studio-chip-plum'">
          {{ t(`growth.adaptiveStatus.${adaptiveGate.status}`) }}
        </span>
      </div>
    </div>

    <!-- Latest Periodic Review -->
    <div v-if="latestReview" class="studio-card-soft p-4 space-y-2">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h3 class="text-xs font-semibold text-[var(--studio-ink)]">{{ t('growth.latestReviewTitle') }}</h3>
        <span class="text-[11px] text-[var(--studio-muted)]">{{ latestReview.created_at }}</span>
      </div>
      <pre class="max-h-56 overflow-auto whitespace-pre-wrap rounded-xl border border-[var(--studio-line)] bg-[var(--studio-surface)] p-3 text-xs text-[var(--studio-ink-soft)]">{{ latestReview.markdown_brief }}</pre>
      <div v-if="latestReview.next_cycle_topics.length" class="flex flex-wrap gap-1.5">
        <span v-for="topic in latestReview.next_cycle_topics" :key="topic" class="studio-chip studio-chip-accent">
          {{ topic }}
        </span>
      </div>
    </div>
  </section>
</template>
