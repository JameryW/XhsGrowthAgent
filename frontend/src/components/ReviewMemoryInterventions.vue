<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { MemoryInterventions } from '@/types'

const props = defineProps<{
  state?: MemoryInterventions
}>()

const { t } = useI18n()

const visible = computed(() => (props.state?.interventions?.length ?? 0) > 0)
</script>

<template>
  <div
    v-if="visible"
    class="rounded-lg border border-rose-200 bg-rose-50/70 p-3 text-xs dark:border-rose-800 dark:bg-rose-950/30"
    data-test="review-memory-interventions"
    role="note"
  >
    <div class="mb-1.5 font-semibold text-rose-700 dark:text-rose-300">
      {{ t('review.memoryInterventions.title') }}
    </div>
    <ul class="space-y-1 text-rose-700 dark:text-rose-200">
      <li
        v-for="item in state?.interventions || []"
        :key="`${item.fact_id}-${item.matched}`"
      >
        <span class="font-medium">{{ t('review.memoryInterventions.matched') }}：{{ item.matched }}</span>
        <span class="text-rose-600/80 dark:text-rose-300/80"> · {{ item.fact }}</span>
      </li>
    </ul>
    <p class="mt-1.5 text-[11px] text-rose-600/80 dark:text-rose-300/70">
      {{ t('review.memoryInterventions.hint') }}
    </p>
  </div>
</template>
