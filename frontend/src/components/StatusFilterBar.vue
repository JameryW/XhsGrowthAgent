<script setup lang="ts">
/**
 * Horizontal status filter chips (History list, etc.).
 * Mobile: single-row scroll; desktop: wrap.
 */
import AppIcon from '@/components/AppIcon.vue'

export type StatusFilterOption = {
  value: string
  label: string
  count: number
}

defineProps<{
  label: string
  options: StatusFilterOption[]
  modelValue: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()
</script>

<template>
  <div
    class="status-filter"
    role="group"
    :aria-label="label"
  >
    <span class="status-filter-label">{{ label }}</span>
    <div class="status-filter-scroll">
      <button
        v-for="opt in options"
        :key="String(opt.value)"
        type="button"
        class="status-filter-chip"
        :class="modelValue === opt.value ? 'status-filter-chip-active' : ''"
        :aria-pressed="modelValue === opt.value"
        @click="emit('update:modelValue', opt.value)"
      >
        <AppIcon v-if="modelValue === opt.value" name="Check" size="xs" variant="white" aria-hidden="true" />
        {{ opt.label }}
        <span class="status-filter-count studio-num">{{ opt.count }}</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.status-filter {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.status-filter-label {
  flex: none;
  color: var(--studio-muted);
  font-size: 0.68rem;
  font-weight: 650;
  letter-spacing: 0.08em;
  line-height: 1.5;
  text-transform: uppercase;
}

.status-filter-scroll {
  display: flex;
  min-width: 0;
  flex: 1;
  gap: 0.45rem;
  overflow-x: auto;
  padding-bottom: 0.2rem;
  -ms-overflow-style: none;
  scrollbar-width: none;
}

.status-filter-scroll::-webkit-scrollbar {
  display: none;
}

.status-filter-chip {
  display: inline-flex;
  min-height: 2.75rem;
  flex: none;
  align-items: center;
  gap: 0.3rem;
  border: 1px solid var(--studio-line);
  border-radius: 999px;
  background: var(--studio-surface);
  padding: 0.3rem 0.85rem;
  color: var(--studio-muted);
  font-size: 0.72rem;
  font-weight: 600;
  line-height: 1.4;
  transition: border-color 0.2s ease, background-color 0.2s ease, color 0.2s ease;
}

.status-filter-chip:hover {
  border-color: var(--studio-line-strong);
  color: var(--studio-ink);
}

.status-filter-chip-active,
.status-filter-chip-active:hover {
  border-color: var(--studio-ink);
  background: var(--studio-ink);
  color: var(--studio-canvas);
}

.status-filter-chip-active :deep(svg) {
  color: currentColor !important;
}

.status-filter-chip:focus-visible {
  outline: 2px solid var(--studio-accent);
  outline-offset: 2px;
}

.status-filter-count {
  opacity: 0.62;
}

html.dark .status-filter-chip-active,
html.dark .status-filter-chip-active:hover {
  border-color: rgba(var(--studio-pine-rgb), 0.56);
  background: var(--studio-pine-soft);
  color: var(--studio-pine-ink);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.07);
}

html.dark .status-filter-chip-active .status-filter-count {
  opacity: 0.82;
}

html:not(.dark) .status-filter-chip-active,
html:not(.dark) .status-filter-chip-active:hover {
  border-color: rgba(var(--studio-pine-rgb), 0.28);
  background: var(--studio-pine-soft);
  color: var(--studio-pine-ink);
}

@media (min-width: 640px) {
  .status-filter {
    flex-direction: row;
    align-items: center;
    gap: 0.85rem;
  }

  .status-filter-scroll {
    flex-wrap: wrap;
    overflow: visible;
    padding-bottom: 0;
  }
}
</style>
