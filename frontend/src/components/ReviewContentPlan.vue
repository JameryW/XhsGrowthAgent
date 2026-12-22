<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ContentPlan } from '@/types'

const props = defineProps<{
  plan?: ContentPlan
}>()

const { t } = useI18n()

const visible = computed(() => Boolean(props.plan?.selected_topic))
</script>

<template>
  <div
    v-if="visible"
    class="rounded-lg border border-slate-200/80 bg-slate-50/60 p-3 text-xs dark:border-slate-600/40 dark:bg-slate-900/30"
    data-test="review-content-plan"
    role="note"
  >
    <div class="mb-1.5 font-semibold text-slate-700 dark:text-slate-200">
      {{ t('review.contentPlan.title') }}
    </div>
    <dl class="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[11px] text-slate-600 dark:text-slate-300">
      <dt class="font-medium text-slate-500 dark:text-slate-400">{{ t('review.contentPlan.topic') }}</dt>
      <dd>{{ plan?.selected_topic }}</dd>
      <dt class="font-medium text-slate-500 dark:text-slate-400">{{ t('review.contentPlan.angle') }}</dt>
      <dd>{{ plan?.content_angle }}</dd>
      <dt class="font-medium text-slate-500 dark:text-slate-400">{{ t('review.contentPlan.audience') }}</dt>
      <dd>{{ plan?.target_audience }}</dd>
      <template v-if="plan?.suggested_timing">
        <dt class="font-medium text-slate-500 dark:text-slate-400">{{ t('review.contentPlan.timing') }}</dt>
        <dd>{{ plan.suggested_timing }}</dd>
      </template>
      <template v-if="plan?.hashtags?.length">
        <dt class="font-medium text-slate-500 dark:text-slate-400">{{ t('review.contentPlan.hashtags') }}</dt>
        <dd>{{ plan.hashtags.join(' ') }}</dd>
      </template>
    </dl>
    <div v-if="plan?.key_points?.length" class="mt-1.5">
      <div class="text-[11px] font-medium text-slate-500 dark:text-slate-400">
        {{ t('review.contentPlan.keyPoints') }}
      </div>
      <ul class="mt-0.5 list-disc space-y-0.5 pl-4 text-[11px] text-slate-600 dark:text-slate-300">
        <li v-for="(point, index) in plan.key_points" :key="index">{{ point }}</li>
      </ul>
    </div>
  </div>
</template>
