<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import type { LongArticlePlan } from '@/types'

const props = defineProps<{
  plan?: LongArticlePlan
}>()

const { t } = useI18n()

const visible = computed(() => props.plan?.checked === true && Boolean(props.plan.mode))
</script>

<template>
  <div
    v-if="visible"
    class="rounded-lg border border-violet-200/80 bg-violet-50/60 p-3 text-xs dark:border-violet-500/30 dark:bg-violet-950/30"
    data-test="review-long-article"
    role="note"
  >
    <div class="mb-1.5 flex items-center gap-2 font-semibold text-violet-800 dark:text-violet-200">
      <AppIcon name="FileText" size="sm" aria-hidden="true" />
      <span>{{ t('review.longArticle.title') }}</span>
    </div>
    <p class="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-violet-700 dark:text-violet-200/90">
      <span>{{ t('review.longArticle.mode') }}：{{ plan?.mode }}</span>
      <span v-if="plan?.total_chars !== undefined">{{ t('review.longArticle.chars') }}：{{ plan.total_chars }}</span>
      <span v-if="plan?.render_pages !== undefined">{{ t('review.longArticle.pages') }}：{{ plan.render_pages }}</span>
      <span v-if="plan?.poi">{{ t('review.longArticle.poi') }}：{{ plan.poi }}</span>
    </p>
    <div v-if="plan?.sections?.length" class="mt-1.5">
      <div class="text-[11px] font-medium text-violet-700 dark:text-violet-200/90">
        {{ t('review.longArticle.sections') }}
      </div>
      <ol class="mt-0.5 list-decimal space-y-0.5 pl-4 text-[11px] text-violet-700/90 dark:text-violet-200/80">
        <li v-for="(section, index) in plan.sections" :key="index">{{ section }}</li>
      </ol>
    </div>
    <p class="mt-1.5 text-[11px] text-violet-600/80 dark:text-violet-300/70">
      {{ t('review.longArticle.hint') }}
    </p>
  </div>
</template>
