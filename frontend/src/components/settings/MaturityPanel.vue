<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { getMaturity, type MaturityReport } from '@/api/system'

const { t, te } = useI18n()

const loading = ref(true)
const loadError = ref(false)
const report = ref<MaturityReport | null>(null)

async function load(): Promise<void> {
  loading.value = true
  loadError.value = false
  try {
    report.value = await getMaturity()
  } catch {
    loadError.value = true
    report.value = null
  } finally {
    loading.value = false
  }
}

onMounted(load)

function layerLabel(layer: string): string {
  const key = `settings.maturity.layers.${layer}`
  return te(key) ? t(key) : layer
}

const visibleGaps = computed(() => (report.value?.scheme_gaps ?? []).slice(0, 12))
const hiddenGapCount = computed(() =>
  Math.max(0, (report.value?.scheme_gaps?.length ?? 0) - visibleGaps.value.length),
)
</script>

<template>
  <section class="space-y-4" aria-labelledby="maturity-title">
    <div class="rounded-xl border border-slate-200/70 bg-white/90 p-4 shadow-sm md:p-5 dark:border-slate-700/55 dark:bg-slate-900/80 dark-explicit">
      <div class="mb-4 flex items-start gap-3">
        <div class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-100 dark:bg-slate-800 dark-explicit">
          <AppIcon name="TrendingUp" size="sm" variant="pink" aria-hidden="true" />
        </div>
        <div class="min-w-0 flex-1">
          <h2 id="maturity-title" class="text-sm font-semibold text-slate-800">
            {{ t('settings.maturity.title') }}
          </h2>
          <p class="mt-1 text-xs leading-5 text-slate-500">
            {{ t('settings.maturity.subtitle') }}
          </p>
        </div>
        <span class="inline-flex shrink-0 rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-500 dark:bg-slate-800 dark:text-slate-300 dark-explicit">
          {{ t('settings.maturity.readOnly') }}
        </span>
      </div>

      <div v-if="loading" class="py-8 text-center text-xs text-slate-400">
        {{ t('settings.maturity.loading') }}
      </div>
      <div v-else-if="loadError" class="py-8 text-center text-xs text-rose-600">
        <p>{{ t('settings.maturity.loadFailed') }}</p>
        <button
          type="button"
          class="mt-2 rounded-md border border-slate-300 px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-300 dark:hover:bg-slate-800"
          @click="load"
        >
          {{ t('settings.maturity.retry') }}
        </button>
      </div>
      <div v-else-if="report" class="space-y-4" data-test="maturity-report">
        <div class="flex flex-wrap items-center gap-2 text-xs">
          <span class="rounded-md bg-rose-50 px-2 py-1 font-semibold text-rose-700 dark:bg-rose-950/40 dark:text-rose-200 dark-explicit">
            {{ t('settings.maturity.landedSummary', { landed: report.landed_count, planned: report.planned_count }) }}
          </span>
          <span class="rounded-md bg-slate-100 px-2 py-1 font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300 dark-explicit">
            {{ t('settings.maturity.overallRatio', { ratio: Math.round(report.scorecard.overall_ratio * 100) }) }}
          </span>
          <span class="text-slate-400">{{ report.generated_at }}</span>
        </div>

        <div class="space-y-2" data-test="maturity-layers">
          <div
            v-for="layer in report.scorecard.layers"
            :key="layer.layer"
            class="rounded-lg border border-slate-200/80 px-3 py-2 dark:border-slate-700/60 dark-explicit"
            :data-layer="layer.layer"
          >
            <div class="flex items-center justify-between gap-2 text-xs">
              <span class="font-medium text-slate-700 dark:text-slate-200">{{ layerLabel(layer.layer) }}</span>
              <span class="text-slate-500">{{ layer.landed.length }} / {{ layer.total }}</span>
            </div>
            <div class="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
              <div
                class="h-full rounded-full bg-gradient-to-r from-rose-400 to-pink-400"
                :style="{ width: `${Math.round(layer.ratio * 100)}%` }"
              />
            </div>
          </div>
        </div>

        <div
          class="rounded-lg border border-amber-200/80 bg-amber-50/60 px-3 py-2 text-[11px] leading-5 text-amber-800 dark:border-amber-500/30 dark:bg-amber-950/30 dark:text-amber-200 dark-explicit"
          role="note"
          data-test="maturity-gates-note"
        >
          <template v-if="report.measured_gates?.length">
            <p>
              {{ t('settings.maturity.gatesMeasuredSummary', {
                measured: report.measured_gates.length,
                total: report.gates_total,
              }) }}
            </p>
            <ul class="mt-1 space-y-0.5" data-test="maturity-measured-gates">
              <li
                v-for="gate in report.measured_gates"
                :key="`${gate.layer}:${gate.metric}`"
                :data-metric="gate.metric"
                :data-passed="gate.passed"
              >
                {{ gate.metric }} · {{ gate.value }}
                <span class="font-semibold">
                  {{ gate.passed ? t('settings.maturity.gatePassed') : t('settings.maturity.gateFailed') }}
                </span>
              </li>
            </ul>
            <p class="mt-1">{{ t('settings.maturity.gatesRemainingUnmeasured') }}</p>
          </template>
          <template v-else>
            {{ t('settings.maturity.gatesUnmeasured') }}
          </template>
        </div>

        <div data-test="maturity-landed">
          <h3 class="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-300">
            {{ t('settings.maturity.landedSeams') }}
          </h3>
          <ul class="mt-2 space-y-1">
            <li
              v-for="seam in report.landed"
              :key="`${seam.layer}:${seam.scheme}`"
              class="flex items-center justify-between gap-2 text-[11px]"
              :data-scheme="seam.scheme"
            >
              <span class="font-medium text-slate-700 dark:text-slate-200">{{ seam.scheme }}</span>
              <code class="truncate text-[10px] text-slate-400">{{ seam.module }}</code>
            </li>
          </ul>
        </div>

        <div data-test="maturity-gaps">
          <h3 class="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-300">
            {{ t('settings.maturity.gaps') }}
          </h3>
          <p v-if="visibleGaps.length === 0" class="mt-1 text-xs text-slate-400">
            {{ t('settings.maturity.noGaps') }}
          </p>
          <div v-else class="mt-2 flex flex-wrap gap-1">
            <span
              v-for="gap in visibleGaps"
              :key="gap"
              class="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600 dark:bg-slate-800 dark:text-slate-300 dark-explicit"
            >
              {{ gap }}
            </span>
            <span v-if="hiddenGapCount > 0" class="text-[10px] text-slate-400">
              {{ t('settings.maturity.moreGaps', { count: hiddenGapCount }) }}
            </span>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
