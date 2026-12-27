<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'

const { t } = useI18n()

interface Props {
  icon: string // lucide icon name
  title: string
  value: string | number
  subtitle?: string
  variant?: 'pink' | 'cyan' | 'purple' | 'peach'
  // AN-07: period-over-period delta label, e.g. "↑ 12% vs 前 7 天". Empty
  // string hides it; "—" signals insufficient prior-period samples.
  delta?: string
}

const props = withDefaults(defineProps<Props>(), {
  variant: 'pink',
  delta: '',
})

const iconVariant = computed(() => {
  const map = { pink: 'pink', cyan: 'cyan', purple: 'purple', peach: 'peach' } as const
  return map[props.variant]
})
</script>

<template>
  <div
    class="metric-card metric-card-surface studio-card studio-card-hover"
    :class="`metric-tone-${props.variant}`"
    role="region"
    :aria-label="t('metricCard.ariaLabel', { title })"
  >
    <div class="metric-top">
      <p class="metric-title">{{ props.title }}</p>
      <span class="metric-icon" aria-hidden="true">
        <AppIcon :name="props.icon" size="sm" :variant="iconVariant" />
      </span>
    </div>

    <!-- AN-15: value is plain text inside the labelled region; no aria-live so
         refreshes don't re-announce every metric on the dashboard. -->
    <div class="metric-value studio-num">{{ props.value }}</div>

    <div v-if="props.delta" class="metric-delta">{{ props.delta }}</div>
    <div v-if="props.subtitle" class="metric-subtitle">
      <AppIcon name="TrendingUp" size="xs" :variant="iconVariant" aria-hidden="true" />
      <span>{{ props.subtitle }}</span>
    </div>
  </div>
</template>

<style scoped>
.metric-card {
  --metric-tone: var(--studio-accent);
  --metric-tone-soft: var(--studio-accent-soft);
  display: flex;
  min-width: 0;
  flex-direction: column;
  overflow: hidden;
  border-radius: 19px;
  padding: 1.05rem 1.1rem 1.15rem;
}

.metric-tone-cyan {
  --metric-tone: var(--studio-pine);
  --metric-tone-soft: var(--studio-pine-soft);
}

.metric-tone-purple {
  --metric-tone: var(--studio-plum);
  --metric-tone-soft: var(--studio-plum-soft);
}

.metric-tone-peach {
  --metric-tone: var(--studio-gold);
  --metric-tone-soft: var(--studio-gold-soft);
}

.metric-card::before {
  content: '';
  position: absolute;
  left: 0;
  top: 1.35rem;
  bottom: 1.35rem;
  width: 2px;
  border-radius: 0 999px 999px 0;
  background: var(--metric-tone);
  opacity: 0.72;
}

.metric-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.65rem;
}

.metric-title {
  color: var(--studio-muted);
  font-size: 0.7rem;
  font-weight: 650;
  letter-spacing: 0.07em;
  line-height: 1.55;
}

.metric-icon {
  display: inline-flex;
  width: 2.05rem;
  height: 2.05rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: var(--metric-tone-soft);
}

.metric-value {
  margin-top: 0.7rem;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: clamp(1.65rem, 2.3vw, 2.15rem);
  font-weight: 700;
  letter-spacing: -0.035em;
  line-height: 1.15;
  overflow-wrap: anywhere;
}

.metric-delta {
  margin-top: 0.5rem;
  color: var(--studio-muted);
  font-size: 0.68rem;
  font-weight: 500;
  line-height: 1.55;
}

.metric-subtitle {
  display: inline-flex;
  align-self: flex-start;
  align-items: center;
  gap: 0.3rem;
  margin-top: 0.5rem;
  border-radius: 999px;
  background: var(--metric-tone-soft);
  padding: 0.18rem 0.5rem;
  color: var(--studio-ink-soft);
  font-size: 0.66rem;
  font-weight: 600;
  line-height: 1.5;
}

@media (min-width: 768px) {
  .metric-card {
    padding: 1.3rem 1.35rem 1.35rem;
  }

  .metric-title {
    font-size: 0.74rem;
  }

  .metric-value {
    margin-top: 0.9rem;
  }
}
</style>
