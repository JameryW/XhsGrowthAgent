<script setup lang="ts">
import { computed, useSlots } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import { vMotionPause } from '@/directives/motionPause'

type HeaderTone = 'pink' | 'cyan' | 'purple' | 'peach' | 'slate'

interface Props {
  title: string
  description?: string
  eyebrow?: string
  icon?: string
  tone?: HeaderTone
  titleId?: string
}

const props = withDefaults(defineProps<Props>(), {
  description: '',
  eyebrow: '',
  icon: 'Sparkles',
  tone: 'pink',
  titleId: 'page-title',
})

const slots = useSlots()

// The mark keeps one editorial accent per section instead of a four-colour
// gradient tile. Colour still comes from the semantic `tone` prop.
const toneColors: Record<HeaderTone, string> = {
  pink: 'var(--studio-accent)',
  cyan: 'var(--studio-pine)',
  purple: 'var(--studio-plum)',
  peach: 'var(--studio-gold)',
  slate: 'var(--studio-ink-soft)',
}

const toneSoftColors: Record<HeaderTone, string> = {
  pink: 'rgba(var(--studio-accent-rgb), 0.16)',
  cyan: 'rgba(var(--studio-pine-rgb), 0.15)',
  purple: 'rgba(var(--studio-plum-rgb), 0.16)',
  peach: 'rgba(var(--studio-gold-rgb), 0.16)',
  slate: 'rgba(var(--studio-ink-rgb), 0.1)',
}

const toneFillColors: Record<HeaderTone, string> = {
  pink: 'var(--studio-accent-fill)',
  cyan: 'var(--studio-pine-fill)',
  purple: 'var(--studio-plum-fill)',
  peach: 'var(--studio-gold-fill)',
  slate: '#334155',
}

const tone = computed(() => toneColors[props.tone])
const toneSoft = computed(() => toneSoftColors[props.tone])
const toneFill = computed(() => toneFillColors[props.tone])
</script>

<template>
  <header
    v-motion-pause
    class="studio-page-header"
    :style="{ '--page-tone': tone, '--page-tone-soft': toneSoft, '--page-tone-fill': toneFill }"
    :aria-labelledby="titleId"
  >
    <div class="studio-header-main">
      <span class="studio-header-mark" aria-hidden="true">
        <AppIcon :name="icon" size="md" variant="white" />
      </span>
      <div class="studio-header-copy">
        <p v-if="eyebrow" class="studio-eyebrow studio-eyebrow-plain">{{ eyebrow }}</p>
        <h1 :id="titleId" class="studio-header-title">{{ title }}</h1>
        <p v-if="description" class="studio-header-desc">{{ description }}</p>
        <div v-if="slots.meta" class="studio-header-meta">
          <slot name="meta" />
        </div>
      </div>
    </div>
    <div v-if="slots.actions" class="studio-header-actions">
      <slot name="actions" />
    </div>
  </header>
</template>
