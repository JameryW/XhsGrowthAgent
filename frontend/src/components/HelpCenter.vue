<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'

const { t } = useI18n()

interface Props {
  faqUrl?: string
  shortcutsUrl?: string
  feedbackEmail?: string
}

withDefaults(defineProps<Props>(), {
  faqUrl: '/help',
  shortcutsUrl: '/help?section=shortcuts',
  feedbackEmail: '',
})

const emit = defineEmits<{
  (e: 'open-faq'): void
  (e: 'open-shortcuts'): void
  (e: 'send-feedback'): void
}>()

// Dropdown state
const isOpen = ref(false)

// Toggle dropdown
const toggleDropdown = () => {
  isOpen.value = !isOpen.value
}

// Close dropdown
const closeDropdown = () => {
  isOpen.value = false
}

// Handle menu item clicks
const handleOpenFaq = () => {
  emit('open-faq')
  closeDropdown()
}

const handleOpenShortcuts = () => {
  emit('open-shortcuts')
  closeDropdown()
}

const handleSendFeedback = () => {
  emit('send-feedback')
  closeDropdown()
}

// Handle keyboard navigation
const handleKeyDown = (e: KeyboardEvent) => {
  if (e.key === 'Escape') {
    closeDropdown()
  }
}

// Close dropdown on outside click
const handleClickOutside = (e: MouseEvent) => {
  const target = e.target as HTMLElement
  if (!target.closest('.help-center-container')) {
    closeDropdown()
  }
}

onMounted(() => {
  document.addEventListener('click', handleClickOutside)
  document.addEventListener('keydown', handleKeyDown)
})

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutside)
  document.removeEventListener('keydown', handleKeyDown)
})
</script>

<template>
  <div class="help-center-container relative">
    <!-- Help button -->
    <button
      class="help-trigger"
      :aria-expanded="isOpen"
      aria-haspopup="true"
      :aria-label="t('help.center')"
      @click="toggleDropdown"
    >
      <AppIcon name="HelpCircle" size="md" variant="pink" />
    </button>

    <!-- Dropdown menu -->
    <Transition name="dropdown">
      <div
        v-if="isOpen"
        class="help-menu"
        role="menu"
        :aria-label="t('help.menu')"
      >
        <!-- FAQ link -->
        <button
          class="help-menu-item"
          role="menuitem"
          @click="handleOpenFaq"
        >
          <AppIcon name="BookOpen" size="sm" variant="cyan" />
          <span>{{ t('help.faq') }}</span>
        </button>

        <!-- Shortcuts link -->
        <button
          class="help-menu-item"
          role="menuitem"
          @click="handleOpenShortcuts"
        >
          <AppIcon name="Keyboard" size="sm" variant="purple" />
          <span>{{ t('help.shortcuts') }}</span>
        </button>

        <!-- Divider -->
        <div class="help-divider border-t" />

        <!-- Feedback link -->
        <button
          class="help-menu-item"
          role="menuitem"
          @click="handleSendFeedback"
        >
          <AppIcon name="MessageCircle" size="sm" variant="peach" />
          <span>{{ t('help.feedback') }}</span>
        </button>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.help-trigger {
  display: inline-flex;
  width: 2.75rem;
  height: 2.75rem;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--studio-line);
  border-radius: 12px;
  background: var(--studio-surface-soft);
  transition: border-color 0.2s ease, background-color 0.2s ease;
}

.help-trigger:hover {
  border-color: var(--studio-line-strong);
  background: var(--studio-surface);
}

.help-menu {
  position: absolute;
  right: 0;
  z-index: 40;
  margin-top: 0.5rem;
  width: 12rem;
  border: 1px solid var(--studio-line);
  border-radius: 15px;
  background: var(--studio-surface);
  padding: 0.4rem;
  box-shadow: var(--studio-shadow-md);
}

.help-menu-item {
  display: flex;
  min-height: 2.75rem;
  width: 100%;
  align-items: center;
  gap: 0.55rem;
  border-radius: 10px;
  padding: 0.45rem 0.65rem;
  color: var(--studio-ink-soft);
  font-size: 0.8rem;
  font-weight: 550;
  text-align: left;
  transition: background-color 0.2s ease, color 0.2s ease;
}

.help-menu-item:hover {
  background: var(--studio-surface-soft);
  color: var(--studio-ink);
}

.help-divider {
  height: 1px;
  margin: 0.3rem 0.4rem;
  border-top: 0;
  background: var(--studio-line);
}

.dropdown-enter-active {
  transition: all 0.2s ease-out;
}

.dropdown-leave-active {
  transition: all 0.15s ease-in;
}

.dropdown-enter-from {
  opacity: 0;
  transform: translateY(-8px);
}

.dropdown-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>
