<script setup lang="ts">
/**
 * Multi-account local view switcher shared by History and Review.
 * Selects a *view* account only — does not flip the workspace active account.
 */
import { nextTick, ref, watch } from 'vue'
import { useReducedMotion } from '@/composables/useReducedMotion'

export type AccountScopeChip = {
  id: string
  name: string
  total?: number
  isViewing: boolean
  isWorkspace: boolean
}

const props = withDefaults(
  defineProps<{
    chips: AccountScopeChip[]
    /** Accessible group label, e.g. "查看账号" */
    label: string
    tone?: 'violet' | 'amber'
    disabled?: boolean
    idPrefix?: string
    workspaceBadgeLabel: string
    /** Full title strings already interpolated with the chip name, or templates with {name}. */
    titleForWorkspace?: string
    titleForBrowse?: string
    /** Spoken when the viewing account changes (screen readers). */
    announceTemplate?: string
  }>(),
  {
    tone: 'violet',
    disabled: false,
    idPrefix: 'account-chip',
    titleForWorkspace: '',
    titleForBrowse: '',
    announceTemplate: '',
  },
)

const emit = defineEmits<{
  select: [accountId: string]
  prefetch: [accountId: string]
}>()

const liveMessage = ref('')
const { prefersReduced } = useReducedMotion()

function chipTitle(chip: AccountScopeChip): string {
  const tpl = chip.isWorkspace ? props.titleForWorkspace : props.titleForBrowse
  if (tpl) return tpl.replace(/\{name\}/g, chip.name)
  return chip.name
}

function onKeydown(event: KeyboardEvent, index: number) {
  const chips = props.chips
  if (!chips.length) return
  let next = index
  if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
    next = (index + 1) % chips.length
  } else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
    next = (index - 1 + chips.length) % chips.length
  } else if (event.key === 'Home') {
    next = 0
  } else if (event.key === 'End') {
    next = chips.length - 1
  } else if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    emit('select', chips[index].id)
    return
  } else {
    return
  }
  event.preventDefault()
  document.getElementById(`${props.idPrefix}-${chips[next].id}`)?.focus()
}

watch(
  () => props.chips.find(c => c.isViewing)?.id,
  async (id, prev) => {
    const chip = props.chips.find(c => c.id === id)
    if (chip?.name && id !== prev && props.announceTemplate) {
      liveMessage.value = props.announceTemplate.replace(/\{name\}/g, chip.name)
    }
    // Keep the active chip visible inside the horizontal scroller on mobile.
    if (!id || id === prev) return
    await nextTick()
    document.getElementById(`${props.idPrefix}-${id}`)?.scrollIntoView({
      behavior: prefersReduced.value ? 'auto' : 'smooth',
      block: 'nearest',
      inline: 'center',
    })
  },
)
</script>

<template>
  <div v-if="chips.length > 1" class="space-y-1">
    <div class="account-scope" role="group" :aria-label="label">
      <span class="account-scope-label">{{ label }}</span>
      <!-- Mobile: single-row horizontal scroll; desktop: wrap. -->
      <div class="account-scope-scroll">
        <button
          v-for="(acc, index) in chips"
          :id="`${idPrefix}-${acc.id}`"
          :key="acc.id"
          type="button"
          class="account-chip"
          :class="[
            acc.isViewing ? 'account-chip-active' : '',
            acc.isViewing && tone === 'amber' ? 'account-chip-amber' : '',
          ]"
          :disabled="disabled"
          :aria-pressed="acc.isViewing"
          :aria-current="acc.isViewing ? 'true' : undefined"
          tabindex="0"
          :title="chipTitle(acc)"
          @click="emit('select', acc.id)"
          @mouseenter="emit('prefetch', acc.id)"
          @focus="emit('prefetch', acc.id)"
          @keydown="onKeydown($event, index)"
        >
          <span class="max-w-[10rem] truncate">{{ acc.name }}</span>
          <span
            v-if="typeof acc.total === 'number'"
            class="account-chip-count"
            :class="acc.isViewing ? 'account-chip-count-active' : acc.total > 0 ? '' : 'opacity-55'"
          >
            {{ acc.total }}
          </span>
          <span v-if="acc.isWorkspace" class="account-workspace-badge">
            {{ workspaceBadgeLabel }}
          </span>
        </button>
      </div>
    </div>
    <p class="sr-only" aria-live="polite" aria-atomic="true">{{ liveMessage }}</p>
  </div>
</template>

<style scoped>
.account-scope {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.account-scope-label {
  flex: none;
  color: var(--studio-muted);
  font-size: 0.68rem;
  font-weight: 650;
  letter-spacing: 0.08em;
  line-height: 1.5;
  text-transform: uppercase;
}

.account-scope-scroll {
  display: flex;
  min-width: 0;
  flex: 1;
  gap: 0.5rem;
  overflow-x: auto;
  padding-bottom: 0.2rem;
  -ms-overflow-style: none;
  scrollbar-width: none;
}

.account-scope-scroll::-webkit-scrollbar {
  display: none;
}

.account-chip {
  display: inline-flex;
  min-height: 2.75rem;
  flex: none;
  align-items: center;
  gap: 0.4rem;
  border: 1px solid var(--studio-line);
  border-radius: 999px;
  background: var(--studio-surface);
  padding: 0.35rem 0.8rem;
  color: var(--studio-muted);
  font-size: 0.76rem;
  font-weight: 600;
  line-height: 1.4;
  transition: border-color 0.2s ease, background-color 0.2s ease, color 0.2s ease;
}

.account-chip:hover:not(:disabled) {
  border-color: var(--studio-line-strong);
  color: var(--studio-ink);
}

.account-chip:disabled {
  opacity: 0.6;
}

.account-chip-active {
  border-color: var(--studio-ink);
  background: var(--studio-ink);
  color: var(--studio-canvas);
}

.account-chip-active:hover:not(:disabled) {
  color: var(--studio-canvas);
}

.account-chip-amber {
  border-color: var(--studio-gold);
  background: var(--studio-gold-soft);
  color: var(--studio-gold-ink);
}

.account-chip-amber:hover:not(:disabled) {
  color: var(--studio-gold-ink);
}

.account-chip:focus-visible {
  outline: 2px solid var(--studio-accent);
  outline-offset: 2px;
}

.account-chip-count {
  border-radius: 999px;
  background: var(--studio-surface-soft);
  padding: 0.1rem 0.42rem;
  color: var(--studio-ink-soft);
  font-size: 10px;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
  line-height: 1.5;
}

.account-chip-count-active {
  background: rgba(var(--studio-surface-rgb), 0.16);
  color: inherit;
}

.account-workspace-badge {
  border-radius: 999px;
  background: var(--studio-pine-soft);
  padding: 0.1rem 0.45rem;
  color: var(--studio-pine-ink);
  font-size: 10px;
  font-weight: 650;
  line-height: 1.5;
}

.account-chip-active .account-workspace-badge {
  background: rgba(var(--studio-ink-rgb), 0.12);
  color: inherit;
}

html.dark .account-chip-active:not(.account-chip-amber) .account-workspace-badge {
  background: var(--studio-pine-soft);
  color: var(--studio-pine-ink);
}

html.dark .account-chip-active.account-chip-amber .account-workspace-badge {
  background: var(--studio-pine-soft);
  color: var(--studio-pine-ink);
}

/* Midnight-indigo selection: a coral-lit chip replaces the stark white pill. */
html.dark .account-chip-active:not(.account-chip-amber) {
  border-color: rgba(var(--studio-accent-rgb), 0.56);
  background: var(--studio-accent-soft);
  color: var(--studio-accent-ink);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08);
}

html.dark .account-chip-active:not(.account-chip-amber):hover:not(:disabled) {
  color: var(--studio-accent-ink);
}

html.dark .account-chip-active:not(.account-chip-amber) .account-chip-count {
  background: rgba(var(--studio-shadow-rgb), 0.28);
  color: var(--studio-accent-ink);
}

html:not(.dark) .account-chip-active:not(.account-chip-amber) {
  border-color: rgba(var(--studio-accent-rgb), 0.32);
  background: var(--studio-accent-soft);
  color: var(--studio-accent-ink);
}

html:not(.dark) .account-chip-active:not(.account-chip-amber):hover:not(:disabled) {
  color: var(--studio-accent-ink);
}

html:not(.dark) .account-chip-active:not(.account-chip-amber) .account-chip-count {
  background: rgba(var(--studio-surface-rgb), 0.72);
  color: var(--studio-accent-ink);
}

html:not(.dark) .account-chip-active:not(.account-chip-amber) .account-workspace-badge {
  background: var(--studio-pine-soft);
  color: var(--studio-pine-ink);
}

@media (min-width: 640px) {
  .account-scope {
    flex-direction: row;
    align-items: center;
    gap: 0.85rem;
  }

  .account-scope-scroll {
    flex-wrap: wrap;
    overflow: visible;
    padding-bottom: 0;
  }
}
</style>
