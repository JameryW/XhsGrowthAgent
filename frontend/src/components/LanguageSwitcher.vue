<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { useLanguageStore } from '@/stores/language'

const props = withDefaults(defineProps<{
  /** A single toggle button for tight public headers and the TUI status bar. */
  compact?: boolean
  /** Surface palette when the switcher sits on the dark sidebar or TUI. */
  tone?: 'default' | 'sidebar' | 'onDark'
}>(), {
  compact: false,
  tone: 'default',
})

const languageStore = useLanguageStore()
const { t } = useI18n()
const isEnglish = computed(() => languageStore.currentLocale === 'en')
const switchLabel = computed(() => t(isEnglish.value ? 'language.switchToChinese' : 'language.switchToEnglish'))

function toggleLanguage() {
  void languageStore.setLanguage(isEnglish.value ? 'zh-CN' : 'en')
}
</script>

<template>
  <button
    v-if="props.compact"
    type="button"
    class="language-compact"
    :class="`language-switcher--${props.tone}`"
    :aria-label="switchLabel"
    :title="switchLabel"
    data-testid="language-switch-compact"
    @click.stop="toggleLanguage"
  >
    <AppIcon name="Globe" size="xs" variant="white" aria-hidden="true" />
    <span>{{ isEnglish ? '中' : 'EN' }}</span>
  </button>
  <div
    v-else
    class="language-switcher"
    :class="`language-switcher--${props.tone}`"
    role="group"
    :aria-label="t('language.label')"
  >
    <button
      type="button"
      class="lang-option"
      :aria-pressed="!isEnglish"
      :aria-label="t('language.zh')"
      :title="t('language.zh')"
      data-testid="language-switch-zh"
      @click.stop="languageStore.setLanguage('zh-CN')"
    >中</button>
    <button
      type="button"
      class="lang-option"
      :aria-pressed="isEnglish"
      :aria-label="t('language.en')"
      :title="t('language.en')"
      data-testid="language-switch-en"
      @click.stop="languageStore.setLanguage('en')"
    >EN</button>
  </div>
</template>

<style scoped>
.language-switcher,
.language-compact {
  border: 1px solid var(--studio-line);
  background: var(--studio-surface);
  color: var(--studio-muted);
  box-shadow: var(--studio-shadow-sm);
  transition: border-color 0.2s ease, background-color 0.2s ease, color 0.2s ease;
}

.language-switcher {
  display: inline-flex;
  min-height: 2.75rem;
  align-items: center;
  gap: 2px;
  border-radius: 999px;
  padding: 3px;
}

.lang-option {
  min-width: 2.05rem;
  min-height: 2.1rem;
  border-radius: 999px;
  padding: 0 0.5rem;
  color: inherit;
  font-family: var(--studio-font-sans);
  font-size: 11px;
  font-weight: 700;
  line-height: 1;
  transition: color 0.2s ease, background-color 0.2s ease, box-shadow 0.2s ease;
}

.lang-option:hover {
  color: var(--studio-ink);
  background: var(--studio-surface-soft);
}

.lang-option[aria-pressed="true"] {
  color: var(--studio-pine-ink);
  background: var(--studio-pine-soft);
  box-shadow: inset 0 0 0 1px rgba(var(--studio-pine-rgb), 0.16);
}

.lang-option:focus-visible,
.language-compact:focus-visible {
  outline: 2px solid var(--studio-accent);
  outline-offset: 2px;
}

.language-compact {
  display: inline-flex;
  min-width: 2.75rem;
  min-height: 2.75rem;
  align-items: center;
  justify-content: center;
  gap: 0.22rem;
  border-radius: 999px;
  padding: 0 0.45rem;
  color: var(--studio-ink-soft);
  font-family: var(--studio-font-sans);
  font-size: 11px;
  font-weight: 700;
  line-height: 1;
}

.language-compact:hover {
  color: var(--studio-ink);
  border-color: var(--studio-line-strong);
}

.language-compact :deep(svg) {
  color: currentColor;
}

/* Dark editorial sidebar (light and dark page themes both use dark chrome). */
.language-switcher--sidebar {
  border-color: var(--studio-sidebar-line);
  background: var(--studio-sidebar-raised);
  color: var(--studio-sidebar-muted);
  box-shadow: none;
}

.language-switcher--sidebar .lang-option:hover {
  color: var(--studio-sidebar-ink);
  background: rgba(var(--studio-ink-rgb), 0.07);
}

html:not(.dark) .language-switcher--sidebar .lang-option:hover {
  background: rgba(var(--studio-ink-rgb), 0.06);
}

.language-switcher--sidebar .lang-option[aria-pressed="true"] {
  color: var(--studio-pine-ink);
  background: rgba(var(--studio-pine-rgb), 0.18);
  box-shadow: inset 0 0 0 1px rgba(var(--studio-pine-rgb), 0.28);
}

/* Fixed dark terminal surface — independent from the page theme. */
.language-compact.language-switcher--onDark {
  border-color: rgba(198,224,239, 0.2);
  background: rgba(122, 162, 247, 0.1);
  color: #c0caf5;
  box-shadow: none;
}

.language-compact.language-switcher--onDark:hover {
  border-color: rgba(122, 162, 247, 0.5);
  background: rgba(122, 162, 247, 0.2);
  color: #e0e6ff;
}

.language-compact.language-switcher--onDark :deep(svg) {
  color: #7aa2f7;
}

@media (prefers-reduced-motion: reduce) {
  .lang-option,
  .language-compact {
    transition: none;
  }
}
</style>
