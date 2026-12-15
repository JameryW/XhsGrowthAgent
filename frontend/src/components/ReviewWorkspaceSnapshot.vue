<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { WorkspaceSnapshot } from '@/types'

const props = defineProps<{
  snapshot?: WorkspaceSnapshot
}>()

const { t } = useI18n()

const visible = computed(() => Boolean(props.snapshot?.state?.trim()))
</script>

<template>
  <details
    v-if="visible"
    class="rounded-lg border border-slate-200/80 bg-slate-50/60 p-3 text-xs dark:border-slate-600/40 dark:bg-slate-900/30"
    data-test="review-workspace-snapshot"
    role="note"
  >
    <summary class="cursor-pointer font-semibold text-slate-700 dark:text-slate-200">
      {{ t('review.workspaceSnapshot.title') }}
    </summary>
    <p class="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400">
      {{ t('review.workspaceSnapshot.hint') }}
    </p>
    <p class="mt-1 text-[11px] text-slate-600 dark:text-slate-300">
      {{ t('review.workspaceSnapshot.constraints') }} {{ snapshot!.counts.constraints }} ·
      {{ t('review.workspaceSnapshot.todos') }} {{ snapshot!.counts.todos }} ·
      {{ t('review.workspaceSnapshot.messages') }} {{ snapshot!.counts.messages }}
      <template v-if="snapshot!.counts.truncated">（{{ t('review.workspaceSnapshot.truncated') }}）</template>
    </p>
    <pre class="mt-2 whitespace-pre-wrap break-words text-[11px] leading-5 text-slate-700 dark:text-slate-200">{{ snapshot!.state }}</pre>
  </details>
</template>
