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
    class="review-plan-card"
    data-test="review-content-plan"
    role="note"
  >
    <div class="review-plan-title">
      {{ t('review.contentPlan.title') }}
    </div>
    <dl class="review-plan-grid">
      <dt>{{ t('review.contentPlan.topic') }}</dt>
      <dd>{{ plan?.selected_topic }}</dd>
      <dt>{{ t('review.contentPlan.angle') }}</dt>
      <dd>{{ plan?.content_angle }}</dd>
      <dt>{{ t('review.contentPlan.audience') }}</dt>
      <dd>{{ plan?.target_audience }}</dd>
      <template v-if="plan?.suggested_timing">
        <dt>{{ t('review.contentPlan.timing') }}</dt>
        <dd>{{ plan.suggested_timing }}</dd>
      </template>
      <template v-if="plan?.hashtags?.length">
        <dt>{{ t('review.contentPlan.hashtags') }}</dt>
        <dd>{{ plan.hashtags.join(' ') }}</dd>
      </template>
    </dl>
    <div v-if="plan?.key_points?.length" class="review-plan-points">
      <div class="review-plan-points-label">
        {{ t('review.contentPlan.keyPoints') }}
      </div>
      <ul>
        <li v-for="(point, index) in plan.key_points" :key="index">{{ point }}</li>
      </ul>
    </div>
  </div>
</template>

<style scoped>
.review-plan-card {
  border: 1px solid var(--studio-line);
  border-radius: 16px;
  background: var(--studio-surface-soft);
  padding: 0.85rem 1rem;
  color: var(--studio-ink-soft);
}

.review-plan-title {
  margin-bottom: 0.45rem;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: 0.86rem;
  font-weight: 700;
  line-height: 1.4;
}

.review-plan-grid {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 0.28rem 0.85rem;
  margin: 0;
  font-size: 0.7rem;
  line-height: 1.65;
}

.review-plan-grid dt {
  color: var(--studio-muted);
  font-weight: 600;
}

.review-plan-grid dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.review-plan-points {
  margin-top: 0.5rem;
}

.review-plan-points-label {
  color: var(--studio-muted);
  font-size: 0.7rem;
  font-weight: 600;
}

.review-plan-points ul {
  margin: 0.15rem 0 0;
  padding-left: 1rem;
  font-size: 0.7rem;
  line-height: 1.7;
  list-style: disc;
}
</style>
