<script setup lang="ts">
import { computed, useSlots } from 'vue'
import AppIcon from '@/components/AppIcon.vue'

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
  pink: '#de463d',
  cyan: '#1f8876',
  purple: '#7d6492',
  peach: '#b9812e',
  slate: '#5b5148',
}

const tone = computed(() => toneColors[props.tone])
</script>

<template>
  <header
    class="studio-page-header"
    :aria-labelledby="titleId"
  >
    <div class="studio-header-main">
      <span class="studio-header-mark" :style="{ '--page-tone': tone }" aria-hidden="true">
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
