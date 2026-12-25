<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { MatrixCollisionReport } from '@/types'

const props = defineProps<{
  report?: MatrixCollisionReport
}>()

const { t } = useI18n()

const visible = computed(
  () => props.report?.checked === true && (props.report.findings?.length ?? 0) > 0,
)

function pct(value: number): string {
  return `${Math.round((value || 0) * 100)}%`
}

function hours(value?: number | null): string {
  return value === undefined || value === null ? '' : `${value.toFixed(1)}h`
}
</script>

<template>
  <details
    v-if="visible"
    class="rounded-lg border border-orange-200/80 bg-orange-50/60 p-3 text-xs dark:border-orange-500/30 dark:bg-orange-950/30"
    data-test="review-matrix-collision"
    role="note"
  >
    <summary class="cursor-pointer font-semibold text-orange-800 dark:text-orange-200">
      {{ t('review.matrixCollision.title') }} · {{ report?.findings?.length || 0 }}
      <span v-if="report?.blocked">· {{ t('review.matrixCollision.blocked') }}</span>
    </summary>
    <p class="mt-1.5 text-[11px] text-orange-700/80 dark:text-orange-300/70">
      {{ t('review.matrixCollision.hint') }}
    </p>
    <ul class="mt-1 space-y-1.5 text-[11px] text-orange-800 dark:text-orange-200">
      <li
        v-for="finding in report?.findings || []"
        :key="`${finding.other_account_id}:${finding.other_note_id}`"
      >
        <div>
          <span class="font-medium">{{ finding.other_account_id }}</span> / {{ finding.other_note_id }} ·
          {{ t('review.matrixCollision.similarity') }} {{ pct(finding.similarity) }}
          <span v-if="hours(finding.hours_apart)">· {{ hours(finding.hours_apart) }}</span>
        </div>
        <div class="text-[10px] text-orange-700/80 dark:text-orange-300/80">
          {{ t('review.matrixCollision.reasons') }}：{{ finding.reasons.join(', ') }}
        </div>
        <div class="text-[10px] text-orange-700/80 dark:text-orange-300/80">
          {{ t('review.matrixCollision.actions') }}：{{ finding.actions.join(', ') }}
        </div>
      </li>
    </ul>
  </details>
</template>
