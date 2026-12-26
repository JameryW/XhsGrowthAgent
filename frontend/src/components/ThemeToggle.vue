<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { useThemeStore } from '@/stores/theme'

const { t } = useI18n()
const themeStore = useThemeStore()
const props = withDefaults(defineProps<{
  /** Home routes offer only dark/light and never cycle through system. */
  binary?: boolean
}>(), {
  binary: false,
})

// Tri-state cycle light → dark → system: label/icon reflect the current mode.
const modeIcons = { light: 'Sun', dark: 'Moon', system: 'Monitor' } as const

const label = computed(() => props.binary
  ? t(themeStore.isDark ? 'theme.dark' : 'theme.light')
  : t(`theme.${themeStore.mode}`))
const iconName = computed(() => props.binary
  ? (themeStore.isDark ? 'Moon' : 'Sun')
  : modeIcons[themeStore.mode])

function handleToggle() {
  if (props.binary) {
    themeStore.setMode(themeStore.isDark ? 'light' : 'dark')
    return
  }
  themeStore.toggle()
}

onMounted(() => themeStore.init())
</script>

<template>
  <button
    type="button"
    class="theme-toggle inline-flex min-h-11 min-w-11 items-center justify-center rounded-full px-3"
    :aria-label="label"
    :title="label"
    @click="handleToggle"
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
