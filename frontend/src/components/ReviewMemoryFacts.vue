<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { getMemoryFacts } from '@/api/memory'
import { getWorkflowArtifact } from '@/api/workflow'
import type { MemoryFact, MemoryFactsResponse } from '@/types'

const props = defineProps<{
  accountId?: string
}>()

const { t } = useI18n()
const data = ref<MemoryFactsResponse | null>(null)
const expandedFact = ref<string | null>(null)
const artifactBody = ref('')
const artifactLoading = ref(false)
const artifactError = ref('')

function formatArtifact(body: unknown): string {
  if (typeof body === 'string') return body
  try {
    return JSON.stringify(body, null, 2)
  } catch {
    return String(body)
  }
}

async function toggleArtifact(fact: MemoryFact): Promise<void> {
  const artifactRef = fact.raw_artifact_ref
  const threadId = fact.raw_artifact_thread_id
  if (!artifactRef || !threadId) return
  if (expandedFact.value === fact.fact_id) {
    expandedFact.value = null
    artifactLoading.value = false
    return
  }
  const targetId = fact.fact_id
  expandedFact.value = targetId
  artifactBody.value = ''
  artifactError.value = ''
  artifactLoading.value = true
  try {
    const response = await getWorkflowArtifact(threadId, artifactRef)
    if (expandedFact.value !== targetId) return
    artifactBody.value = formatArtifact(response.body)
  } catch {
    if (expandedFact.value === targetId) {
      artifactError.value = t('review.memoryFacts.artifactError')
    }
  } finally {
    if (expandedFact.value === targetId) artifactLoading.value = false
  }
}

watch(
  () => props.accountId,
  async (accountId) => {
    if (!accountId) {
      data.value = null
      return
    }
    try {
      data.value = await getMemoryFacts(accountId, true)
    } catch {
      data.value = null
    }
  },
  { immediate: true },
)

const visible = computed(
  () => (data.value?.facts?.length ?? 0) > 0 || (data.value?.reasoning?.masked?.length ?? 0) > 0,
)

const maskedFacts = computed(() => {
  const masked = new Set(data.value?.reasoning?.masked || [])
  return (data.value?.history || []).filter((fact) => masked.has(fact.fact_id))
})
</script>

<template>
  <details
    v-if="visible"
    class="dark-explicit rounded-lg border border-emerald-200/80 bg-emerald-50/60 p-3 text-xs dark:border-emerald-500/30 dark:bg-emerald-950/30"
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
      <li v-for="fact in data?.facts || []" :key="fact.fact_id">
        <div class="flex items-start gap-2">
          <div class="flex-1">
            <div>{{ fact.text }}</div>
            <div
              v-if="fact.source || fact.evidence_count"
              class="mt-0.5 text-[10px] text-emerald-600/70 dark:text-emerald-300/60"
            >
              <span v-if="fact.source">{{ t('review.memoryFacts.source') }} {{ fact.source }}</span>
              <span v-if="fact.evidence_count">
                {{ fact.source ? ' · ' : '' }}{{ t('review.memoryFacts.evidence') }} {{ fact.evidence_count }}
              </span>
            </div>
          </div>
          <button
            v-if="fact.raw_artifact_ref && fact.raw_artifact_thread_id"
            type="button"
            class="shrink-0 rounded border border-emerald-300 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700 hover:bg-emerald-100 dark:border-emerald-600 dark:text-emerald-200 dark:hover:bg-emerald-900/40"
            data-test="view-fact-artifact"
            @click="toggleArtifact(fact)"
          >
            {{ t('review.memoryFacts.viewArtifact') }}
          </button>
        </div>
        <div v-if="expandedFact === fact.fact_id" class="mt-1">
          <span v-if="artifactLoading" class="text-[11px] text-emerald-600/80 dark:text-emerald-300/70">
            {{ t('review.memoryFacts.artifactLoading') }}
          </span>
          <span v-else-if="artifactError" class="text-[11px] text-rose-600 dark:text-rose-300">
            {{ artifactError }}
          </span>
          <pre v-else class="max-h-48 overflow-auto whitespace-pre-wrap break-words rounded bg-emerald-100/70 p-2 text-[10px] leading-4 text-emerald-900 dark:bg-emerald-900/30 dark:text-emerald-100">{{ artifactBody }}</pre>
        </div>
      </li>
    </ul>
    <div v-if="maskedFacts.length" class="mt-1.5">
      <div class="text-[11px] font-medium text-emerald-700/80 dark:text-emerald-300/70">
        {{ t('review.memoryFacts.maskedFacts') }}
      </div>
      <ul class="mt-0.5 list-disc space-y-0.5 pl-4 text-[11px] text-emerald-700/70 line-through dark:text-emerald-200/60">
        <li v-for="fact in maskedFacts" :key="fact.fact_id">{{ fact.text }}</li>
      </ul>
    </div>
  </details>
</template>
