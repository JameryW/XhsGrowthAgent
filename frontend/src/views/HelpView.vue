<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import NeonButton from '@/components/NeonButton.vue'
import PageHeader from '@/components/PageHeader.vue'
import { useShortcutsStore, useToastStore } from '@/stores'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const shortcutsStore = useShortcutsStore()
const toastStore = useToastStore()

const activeSection = computed(() => route.query.section === 'feedback' ? 'feedback' : 'faq')
const feedback = ref('')

const faqItems = [1, 2, 3, 4].map((id) => ({
  question: `help.faqItems.${id}.question`,
  answer: `help.faqItems.${id}.answer`,
}))

function selectSection(section: 'faq' | 'feedback') {
  // Preserve unrelated query params; only the section key changes.
  const query = { ...route.query }
  if (section === 'faq') delete query.section
  else query.section = section
  void router.replace({ query })
}

function openShortcuts() {
  shortcutsStore.showShortcutsPanel()
}

async function copyFeedbackTemplate() {
  const value = feedback.value.trim()
  if (!value) {
    toastStore.warning(t('help.feedbackRequired'))
    return
  }
  const template = `${t('help.feedbackTemplateTitle')}\n\n${value}`
  try {
    await navigator.clipboard.writeText(template)
    toastStore.success(t('help.feedbackCopied'))
  } catch {
    toastStore.error(t('help.feedbackCopyFailed'))
  }
}
</script>

<template>
  <div class="app-page-content space-y-4 md:space-y-6">
    <PageHeader
      :title="t('help.pageTitle')"
      :description="t('help.pageDesc')"
      :eyebrow="t('nav.sections.workspace')"
      icon="HelpCircle"
      tone="cyan"
      title-id="help-title"
    >
      <template #actions>
        <NeonButton variant="ghost" size="sm" class="min-h-11" :aria-label="t('common.close')" @click="router.push('/dashboard')">
          <AppIcon name="X" size="sm" variant="cyan" aria-hidden="true" />
          <span class="hidden sm:inline">{{ t('common.close') }}</span>
        </NeonButton>
      </template>
    </PageHeader>

    <div class="help-tabs" role="group" aria-labelledby="help-title">
        <button
          class="help-tab"
          :class="activeSection === 'faq' ? 'help-tab-active' : ''"
          :aria-pressed="activeSection === 'faq'"
          @click="selectSection('faq')"
        >{{ t('help.faq') }}</button>
        <button
          class="help-tab"
          :class="activeSection === 'feedback' ? 'help-tab-active' : ''"
          :aria-pressed="activeSection === 'feedback'"
          @click="selectSection('feedback')"
        >{{ t('help.feedback') }}</button>
    </div>

    <section v-if="activeSection === 'faq'" class="space-y-3" aria-labelledby="faq-title">
      <div class="flex items-center justify-between px-1">
        <!-- Kept for the section landmark only; the active tab already says
             "常见问题" visibly. -->
        <h2 id="faq-title" class="sr-only">{{ t('help.faqTitle') }}</h2>
        <button class="help-shortcuts" @click="openShortcuts">
          <AppIcon name="Keyboard" size="sm" variant="purple" aria-hidden="true" />
          {{ t('help.openShortcuts') }}
        </button>
      </div>
      <details v-for="item in faqItems" :key="item.question" class="help-faq studio-card group">
        <summary class="cursor-pointer list-none pr-2 text-sm font-semibold text-[color:var(--studio-ink)]">
          <span class="flex items-center justify-between gap-3">
            {{ t(item.question) }}
            <AppIcon name="ChevronDown" size="sm" variant="cyan" class="transition-transform group-open:rotate-180" aria-hidden="true" />
          </span>
        </summary>
        <p class="mt-3 border-t border-[color:var(--studio-line)] pt-3 text-sm leading-7 text-[color:var(--studio-muted)]">{{ t(item.answer) }}</p>
      </details>
    </section>

    <section v-else class="studio-card p-5 md:p-7" aria-labelledby="feedback-title">
      <h2 id="feedback-title" class="studio-section-title">{{ t('help.feedbackTitle') }}</h2>
      <p class="mt-1 text-sm text-[color:var(--studio-muted)]">{{ t('help.feedbackDesc') }}</p>
      <textarea
        v-model="feedback"
        rows="6"
        class="studio-field mt-4 resize-y"
        :placeholder="t('help.feedbackPlaceholder')"
        :aria-label="t('help.feedbackLabel')"
      />
      <div class="mt-4 flex flex-wrap items-center justify-between gap-3">
        <span class="text-xs text-[color:var(--studio-muted)]">{{ t('help.feedbackHint') }}</span>
        <NeonButton variant="cyan" size="sm" @click="copyFeedbackTemplate">
          <AppIcon name="Copy" size="sm" variant="white" aria-hidden="true" />
          {{ t('help.copyFeedback') }}
        </NeonButton>
      </div>
    </section>
  </div>
</template>

<style scoped>
.help-tabs {
  display: flex;
  gap: 0.25rem;
  overflow-x: auto;
  border: 1px solid var(--studio-line);
  border-radius: 16px;
  background: var(--studio-surface);
  padding: 0.3rem;
  box-shadow: var(--studio-shadow-sm);
}

.help-tab {
  min-height: 2.75rem;
  flex: none;
  border-radius: 11px;
  padding: 0.4rem 1.1rem;
  color: var(--studio-muted);
  font-size: 0.82rem;
  font-weight: 650;
  line-height: 1.4;
  transition: background-color 0.2s ease, color 0.2s ease;
}

.help-tab:hover {
  color: var(--studio-ink);
}

.help-tab-active,
.help-tab-active:hover {
  background: var(--studio-ink);
  color: var(--studio-canvas);
}

.help-shortcuts {
  display: inline-flex;
  min-height: 2.75rem;
  align-items: center;
  gap: 0.45rem;
  border-radius: 999px;
  padding: 0.35rem 0.85rem;
  color: var(--studio-ink-soft);
  font-size: 0.78rem;
  font-weight: 600;
  line-height: 1.4;
  transition: background-color 0.2s ease, color 0.2s ease;
}

.help-shortcuts:hover {
  background: var(--studio-surface-soft);
  color: var(--studio-ink);
}

.help-faq {
  border-radius: 16px;
  padding: 1rem 1.1rem;
}

.help-faq summary::-webkit-details-marker {
  display: none;
}
</style>
