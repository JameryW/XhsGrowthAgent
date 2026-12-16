<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps<{
  branch?: string
}>()

const { t, te } = useI18n()

const visible = computed(() => Boolean(props.branch) && props.branch !== 'general')

const label = computed(() => {
  const key = `review.intentBranch.branches.${props.branch}`
  return te(key) ? t(key) : String(props.branch)
})
</script>

<template>
  <span
    v-if="visible"
    class="inline-flex items-center rounded-full border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700 dark:border-indigo-500/30 dark:bg-indigo-950/30 dark:text-indigo-200"
    data-test="review-intent-branch"
    role="note"
    :title="t('review.intentBranch.hint')"
  >
    {{ t('review.intentBranch.title') }}：{{ label }}
  </span>
</template>
