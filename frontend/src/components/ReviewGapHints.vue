<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import type { GapHints } from '@/types'

const props = defineProps<{
  hints?: GapHints
}>()

const { t, te } = useI18n()

const visible = computed(
  () => props.hints?.checked === true && (props.hints.gaps?.length ?? 0) > 0,
)

function reasonLabel(reason: string): string {
  const key = `review.gapHints.reasons.${reason}`
  return te(key) ? t(key) : reason
}

function severityLabel(severity: string): string {
  const key = `review.gapHints.severity.${severity}`
  return te(key) ? t(key) : severity
}
</script>

<template>
  <div
    v-if="visible"
    class="dark-explicit rounded-lg border border-amber-200/80 bg-amber-50/60 p-3 md:p-4 dark:border-amber-500/30 dark:bg-amber-950/30"
    data-test="review-gap-hints"
    role="note"
  >
    <div class="flex items-start gap-2">
      <AppIcon name="AlertTriangle" size="sm" variant="peach" aria-hidden="true" />
      <div class="min-w-0 flex-1">
        <p class="text-xs font-semibold text-amber-800 dark:text-amber-200">
          {{ t('review.gapHints.title') }}
        </p>
        <p class="mt-0.5 text-[11px] leading-5 text-amber-700/90 dark:text-amber-200/80">
          {{ t('review.gapHints.hint') }}
        </p>
        <ul class="mt-2 space-y-1.5">
          <li
            v-for="gap in hints!.gaps"
            :key="`${gap.reason}:${gap.span}`"
            class="flex items-start gap-2 text-[11px] leading-5"
            :data-gap-reason="gap.reason"
          >
            <span
              class="mt-0.5 inline-flex shrink-0 rounded px-1.5 py-0.5 text-[9px] font-bold"
              :class="gap.severity === 'high'
                ? 'bg-rose-100 text-rose-700 dark:bg-rose-400/15 dark:text-rose-200'
                : 'bg-amber-100 text-amber-700 dark:bg-amber-400/15 dark:text-amber-200'"
            >
              {{ severityLabel(gap.severity) }}
            </span>
            <span class="min-w-0 flex-1 text-slate-700 dark:text-slate-200">
              <span class="font-medium">{{ gap.span }}</span>
              <span class="text-slate-500 dark:text-slate-400"> · {{ reasonLabel(gap.reason) }}</span>
            </span>
          </li>
        </ul>
      </div>
    </div>
  </div>
</template>
