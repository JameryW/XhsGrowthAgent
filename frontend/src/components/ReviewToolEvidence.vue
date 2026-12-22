<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ToolEvidenceEntry } from '@/types'

const props = defineProps<{
  evidence?: Record<string, ToolEvidenceEntry>
}>()

const { t } = useI18n()
const entries = computed(() => Object.entries(props.evidence || {}))
const visible = computed(() => entries.value.length > 0)
</script>

<template>
  <details
    v-if="visible"
    class="rounded-lg border border-teal-200/80 bg-teal-50/60 p-3 text-xs dark:border-teal-500/30 dark:bg-teal-950/30"
    data-test="review-tool-evidence"
    role="note"
  >
    <summary class="cursor-pointer font-semibold text-teal-800 dark:text-teal-200">
      {{ t('review.toolEvidence.title') }} · {{ entries.length }}
    </summary>
    <p class="mt-1.5 text-[11px] text-teal-700/80 dark:text-teal-300/70">
      {{ t('review.toolEvidence.hint') }}
    </p>
    <ul class="mt-1 space-y-1 text-[11px] text-teal-800 dark:text-teal-200">
      <li v-for="[key, entry] in entries" :key="key">
        <div class="font-medium">{{ key }}</div>
        <div class="text-[10px] text-teal-700/80 dark:text-teal-300/80">
          {{ entry.status }} · {{ entry.delivered_count }}/{{ entry.total_exact_or_lower_bound }} ·
          {{ entry.is_complete ? t('review.toolEvidence.complete') : t('review.toolEvidence.incomplete') }}
          <span v-if="entry.reason"> — {{ entry.reason }}</span>
        </div>
      </li>
    </ul>
  </details>
</template>
