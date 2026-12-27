<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import type { PublicResult } from '@/types/publicShowcase'

const props = defineProps<{
  result: PublicResult
  compact?: boolean
}>()

const { t, locale } = useI18n()

function formatNumber(value?: number): string {
  if (value === undefined || value === null) return '—'
  return new Intl.NumberFormat(locale.value || undefined, { notation: 'compact', maximumFractionDigits: 1 }).format(value)
}

function formatPercent(value?: number): string {
  if (value === undefined || value === null) return '—'
  return `${(value * 100).toFixed(1)}%`
}

function hasResult(): boolean {
  return Object.keys(props.result).length > 0
}
</script>

<template>
  <section class="public-result" :class="compact ? 'public-result-compact' : ''" :aria-label="t('replay.publicResultLabel')">
    <div v-if="!hasResult()" class="pr-empty">
      {{ t('replay.publicNoResult') }}
    </div>

    <template v-else>
      <div v-if="result.error_category" class="pr-alert" role="status">
        {{ t(`replay.publicErrorCategory.${result.error_category}`) }}
      </div>

      <header v-if="result.title || result.topic" class="pr-head">
        <p v-if="result.topic" class="pr-topic">{{ result.topic }}</p>
        <h2 v-if="result.title" class="pr-title">{{ result.title }}</h2>
      </header>

      <p v-if="result.summary" class="pr-summary">{{ result.summary }}</p>

      <div v-if="result.key_points?.length" class="pr-points-card">
        <h3 class="pr-section-title">{{ t('replay.publicKeyPoints') }}</h3>
        <ul class="pr-points">
          <li v-for="point in result.key_points" :key="point">
            <AppIcon name="Check" size="xs" variant="cyan" class="mt-0.5 shrink-0" aria-hidden="true" />
            <span>{{ point }}</span>
          </li>
        </ul>
      </div>

      <div v-if="result.hashtags?.length" class="pr-tags">
        <span v-for="tag in result.hashtags" :key="tag" class="pr-tag">#{{ tag.replace(/^#/, '') }}</span>
      </div>

      <div v-if="result.visual" class="pr-card pr-visual">
        <div v-if="result.visual.layout">
          <p class="pr-label">{{ t('replay.publicLayout') }}</p>
          <p class="pr-value">{{ result.visual.layout }}</p>
        </div>
        <div v-if="result.visual.image_count !== undefined">
          <p class="pr-label">{{ t('replay.publicImageCount') }}</p>
          <p class="pr-value">{{ result.visual.image_count }}</p>
        </div>
        <div v-if="result.visual.palette?.length" class="col-span-2 flex flex-wrap items-center gap-2">
          <span class="pr-label">{{ t('replay.publicPalette') }}</span>
          <span
            v-for="color in result.visual.palette"
            :key="color"
            class="pr-swatch"
            :style="{ backgroundColor: color }"
            :title="color"
          />
        </div>
      </div>

      <div v-if="result.publish" class="pr-publish">
        <span class="pr-publish-status">{{ t(`replay.publicPublishStatus.${result.publish.status || 'draft'}`) }}</span>
        <a
          v-if="result.publish.post_url"
          :href="result.publish.post_url"
          target="_blank"
          rel="noopener"
          class="pr-link"
        >
          <AppIcon name="ExternalLink" size="xs" aria-hidden="true" />
          {{ t('replay.viewPost') }}
        </a>
      </div>

      <div v-if="result.metrics" class="pr-metrics">
        <div v-if="result.metrics.views !== undefined" class="pr-metric">
          <p class="pr-label">{{ t('replay.views') }}</p>
          <p class="pr-metric-value">{{ formatNumber(result.metrics.views) }}</p>
        </div>
        <div v-if="result.metrics.likes !== undefined" class="pr-metric">
          <p class="pr-label">{{ t('replay.likes') }}</p>
          <p class="pr-metric-value">{{ formatNumber(result.metrics.likes) }}</p>
        </div>
        <div v-if="result.metrics.engagement_rate !== undefined" class="pr-metric">
          <p class="pr-label">{{ t('replay.engagement') }}</p>
          <p class="pr-metric-value">{{ formatPercent(result.metrics.engagement_rate) }}</p>
        </div>
      </div>

      <details v-if="result.prediction" class="pr-card pr-details">
        <summary>{{ t('replay.publicPrediction') }}</summary>
        <div class="pr-prediction-grid">
          <span v-if="result.prediction.estimated_reach !== undefined">{{ t('replay.estReach') }}：{{ formatNumber(result.prediction.estimated_reach) }}</span>
          <span v-if="result.prediction.viral_probability !== undefined">{{ t('replay.viralProb') }}：{{ formatPercent(result.prediction.viral_probability) }}</span>
          <span v-if="result.prediction.confidence !== undefined">{{ t('replay.confidence') }}：{{ formatPercent(result.prediction.confidence) }}</span>
          <span v-if="result.prediction.pmf_score !== undefined">{{ t('replay.pmfScore') }}：{{ result.prediction.pmf_score }}</span>
        </div>
      </details>
    </template>
  </section>
</template>

<style scoped>
.public-result {
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
  color: var(--studio-ink);
}

.pr-empty {
  border: 1px dashed var(--studio-line-strong);
  border-radius: 16px;
  background: var(--studio-surface-soft);
  padding: 1.5rem;
  color: var(--studio-muted);
  font-size: 0.82rem;
  line-height: 1.7;
  text-align: center;
}

.pr-alert {
  border: 1px solid rgba(var(--studio-gold-rgb), 0.24);
  border-radius: 12px;
  background: var(--studio-gold-soft);
  padding: 0.7rem 0.8rem;
  color: var(--studio-gold-ink);
  font-size: 0.8rem;
  line-height: 1.65;
}

.pr-head {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
}

.pr-topic {
  margin: 0;
  color: var(--studio-pine-ink);
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.12em;
  line-height: 1.5;
  text-transform: uppercase;
}

.pr-title {
  margin: 0;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: clamp(1.25rem, 2vw, 1.55rem);
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.4;
  text-wrap: balance;
}

.public-result-compact .pr-title {
  font-size: 1.15rem;
}

.pr-summary {
  margin: 0;
  color: var(--studio-ink-soft);
  font-size: 0.84rem;
  line-height: 1.85;
}

.pr-card {
  border: 1px solid var(--studio-line);
  border-radius: 15px;
  background: var(--studio-surface-soft);
  padding: 0.85rem;
}

.pr-points-card {
  border-left: 2px solid var(--studio-pine);
  border-radius: 0 13px 13px 0;
  background: var(--studio-surface-soft);
  padding: 0.8rem 0.9rem;
}

.pr-section-title {
  margin: 0;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: 0.92rem;
  font-weight: 700;
  line-height: 1.4;
}

.pr-points {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
  margin: 0.55rem 0 0;
  padding: 0;
  color: var(--studio-ink-soft);
  font-size: 0.8rem;
  line-height: 1.65;
  list-style: none;
}

.pr-points li {
  display: flex;
  gap: 0.45rem;
}

.pr-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
}

.pr-tag {
  display: inline-flex;
  align-items: center;
  border: 1px solid rgba(var(--studio-pine-rgb), 0.2);
  border-radius: 999px;
  background: var(--studio-pine-soft);
  padding: 0.2rem 0.6rem;
  color: var(--studio-pine-ink);
  font-size: 0.72rem;
  font-weight: 600;
  line-height: 1.5;
}

.pr-visual {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.8rem;
}

.pr-label {
  margin: 0;
  color: var(--studio-muted);
  font-size: 0.68rem;
  font-weight: 600;
  letter-spacing: 0.04em;
  line-height: 1.55;
}

.pr-value {
  margin: 0.2rem 0 0;
  color: var(--studio-ink);
  font-size: 0.82rem;
  font-weight: 600;
  line-height: 1.6;
}

.pr-swatch {
  width: 1.2rem;
  height: 1.2rem;
  border: 1px solid var(--studio-surface);
  border-radius: 999px;
  box-shadow: 0 0 0 1px var(--studio-line);
}

.pr-publish {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
  border: 1px solid rgba(var(--studio-pine-rgb), 0.2);
  border-radius: 13px;
  background: var(--studio-pine-soft);
  padding: 0.55rem 0.75rem;
}

.pr-publish-status {
  color: var(--studio-pine-ink);
  font-size: 0.8rem;
  font-weight: 650;
}

.pr-link {
  display: inline-flex;
  min-height: 2.75rem;
  align-items: center;
  gap: 0.35rem;
  border-radius: 999px;
  padding: 0 0.6rem;
  color: var(--studio-pine-ink);
  font-size: 0.76rem;
  font-weight: 600;
  line-height: 1.4;
}

.pr-link:hover {
  background: rgba(var(--studio-pine-rgb), 0.1);
}

.pr-metrics {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.6rem;
}

.pr-metric {
  border: 1px solid var(--studio-line);
  border-radius: 13px;
  background: var(--studio-surface-soft);
  padding: 0.65rem 0.75rem;
}

.pr-metric-value {
  margin: 0.2rem 0 0;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: 1.25rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}

.pr-details summary {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  color: var(--studio-ink-soft);
  font-size: 0.8rem;
  font-weight: 650;
  line-height: 1.5;
  cursor: pointer;
  list-style: none;
}

.pr-details summary::-webkit-details-marker {
  display: none;
}

.pr-details summary::before {
  content: '＋';
  color: var(--studio-accent);
  font-weight: 700;
}

.pr-details[open] summary::before {
  content: '−';
}

.pr-prediction-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.55rem 0.8rem;
  margin-top: 0.75rem;
  color: var(--studio-ink-soft);
  font-size: 0.78rem;
  line-height: 1.65;
}

@media (min-width: 640px) {
  .pr-metrics {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
</style>
