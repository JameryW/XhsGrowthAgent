<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { getMemoryFacts } from '@/api/memory'
import type { MemoryFactsResponse } from '@/types'

const props = defineProps<{
  accountId?: string
}>()

const { t } = useI18n()
const data = ref<MemoryFactsResponse | null>(null)

watch(
  () => props.accountId,
  async (accountId) => {
    if (!accountId) {
      data.value = null
      return
    }
    try {
      data.value = await getMemoryFacts(accountId)
    } catch {
      data.value = null
    }
  },
  { immediate: true },
)

const visible = computed(
  () => (data.value?.facts?.length ?? 0) > 0 || (data.value?.reasoning?.masked?.length ?? 0) > 0,
)
</script>

<template>
  <details
    v-if="visible"
    class="rounded-lg border border-emerald-200/80 bg-emerald-50/60 p-3 text-xs dark:border-emerald-500/30 dark:bg-emerald-950/30"
    data-test="review-memory-facts"
    role="note"
  >
    <summary class="cursor-pointer font-semibold text-emerald-800 dark:text-emerald-200">
      {{ t('review.memoryFacts.title') }}
    </summary>
    <p class="mt-1.5 text-[11px] text-emerald-700/80 dark:text-emerald-300/70">
      {{ t('review.memoryFacts.hint') }}
    </p>
    <p class="mt-1 text-[11px] text-emerald-700 dark:text-emerald-200">
      {{ t('review.memoryFacts.facts') }} {{ data?.fact_count ?? 0 }} ·
      {{ t('review.memoryFacts.masked') }} {{ data?.reasoning?.masked?.length ?? 0 }}
    </p>
    <ul class="mt-1 list-disc space-y-0.5 pl-4 text-[11px] text-emerald-700 dark:text-emerald-200">
      <li v-for="fact in data?.facts || []" :key="fact.fact_id">{{ fact.text }}</li>
    </ul>
  </details>
</template>
