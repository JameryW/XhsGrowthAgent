<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { useThemeStore } from '@/stores/theme'

const { t } = useI18n()
const themeStore = useThemeStore()

// Tri-state cycle light → dark → system: label/icon reflect the current mode.
const modeIcons = { light: 'Sun', dark: 'Moon', system: 'Monitor' } as const

const label = computed(() => t(`theme.${themeStore.mode}`))
const iconName = computed(() => modeIcons[themeStore.mode])

onMounted(() => themeStore.init())
</script>

<template>
  <button
    type="button"
    class="theme-toggle inline-flex min-h-11 min-w-11 items-center justify-center rounded-full px-3"
    :aria-label="label"
    :title="label"
    @click="themeStore.toggle"
  >
    <AppIcon :name="iconName" size="sm" variant="pink" aria-hidden="true" />
    <span class="sr-only">{{ label }}</span>
  </button>
</template>

<style scoped>
.theme-toggle {
  border: 1px solid var(--studio-line);
  background: var(--studio-surface);
  color: var(--studio-ink-soft);
  box-shadow: var(--studio-shadow-sm);
  transition: transform 0.2s ease, border-color 0.2s ease, background-color 0.2s ease;
}

.theme-toggle:hover {
  transform: translateY(-1px);
  border-color: var(--studio-line-strong);
  background: var(--studio-surface-raised);
}

@media (prefers-reduced-motion: reduce) {
  .theme-toggle:hover {
    transform: none;
  }
}
</style>
