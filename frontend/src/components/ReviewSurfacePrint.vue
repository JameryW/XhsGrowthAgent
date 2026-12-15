<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import type { SurfacePrintReport } from '@/types'

const props = defineProps<{
  report?: SurfacePrintReport
}>()

const { t } = useI18n()

const visible = computed(
  () => props.report?.checked === true && (props.report.issues?.length ?? 0) > 0,
)
</script>

<template>
  <div
    v-if="visible"
    class="rounded-lg border border-sky-200/80 bg-sky-50/60 p-3 text-xs dark:border-sky-500/30 dark:bg-sky-950/30"
    data-test="review-surface-print"
    role="note"
  >
    <div class="mb-1.5 flex items-center gap-2 font-semibold text-sky-800 dark:text-sky-200">
      <AppIcon name="ScanText" size="sm" aria-hidden="true" />
      <span>{{ t('review.surfacePrint.title') }}</span>
      <span v-if="report?.fingerprint !== undefined" class="ml-auto text-[10px] font-normal text-sky-600/80 dark:text-sky-300/70">
        {{ t('review.surfacePrint.fingerprint') }} {{ report.fingerprint }}
      </span>
    </div>
    <ul class="space-y-1 text-sky-800 dark:text-sky-200">
      <li v-for="issue in report?.issues || []" :key="`${issue.kind}-${issue.message}`">
        {{ issue.message }}
      </li>
    </ul>
    <p class="mt-1.5 text-[11px] text-sky-600/80 dark:text-sky-300/70">
      {{ t('review.surfacePrint.hint') }}
    </p>
  </div>
</template>
