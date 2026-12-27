<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'

const { t } = useI18n()

interface Props {
  icon: string // lucide icon name
  label: string
  status: 'completed' | 'running' | 'pending' | 'error'
  focused?: boolean
  tabindex?: number
  clickable?: boolean
  selected?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  focused: false,
  tabindex: -1,
  clickable: false,
  selected: false,
})

const emit = defineEmits<{
  click: []
}>()

const clickableClass = computed(() => (props.clickable ? 'cursor-pointer' : ''))

const iconVariantValue = computed(() => {
  if (props.status === 'completed') return 'cyan' as const
  if (props.status === 'pending') return 'muted' as const
  return 'white' as const
})

const badgeText = computed(() => {
  if (props.status === 'completed') return t('workflowNode.completed')
  if (props.status === 'error') return t('workflowNode.error')
  return t('workflowNode.running')
})
</script>

<template>
  <div
    class="workflow-node group relative text-center outline-none"
    :class="[clickableClass, props.focused && 'workflow-node-focused', props.selected && 'workflow-node-selected']"
    :tabindex="props.tabindex"
    :aria-label="($attrs['aria-label'] as string | undefined)"
    :aria-describedby="($attrs['aria-describedby'] as string | undefined)"
    @click="props.clickable && emit('click')"
  >
    <div class="node-shape" :class="`node-shape-${props.status}`">
      <AppIcon
        :name="props.status === 'running' ? 'Loader2' : props.icon"
        size="lg"
        :variant="iconVariantValue"
        :animate="props.status === 'running'"
        :aria-label="props.label"
      />
    </div>

    <div class="node-label" :class="`node-label-${props.status}`">
      {{ props.label }}
    </div>

    <div v-if="props.status !== 'pending'" class="node-badge" :class="`node-badge-${props.status}`">
      <AppIcon
        :name="props.status === 'completed' ? 'Check' : props.status === 'error' ? 'AlertTriangle' : 'Clock'"
        size="xs"
        :variant="props.status === 'completed' ? 'cyan' : props.status === 'error' ? 'pink' : 'peach'"
        :animate="props.status === 'running'"
        aria-hidden="true"
      />
      <span>{{ badgeText }}</span>
    </div>
  </div>
</template>

<style scoped>
.workflow-node {
  min-width: 0;
}

.workflow-node:focus-visible .node-shape {
  outline: 2px solid var(--studio-accent);
  outline-offset: 3px;
}

.node-shape {
  display: flex;
  width: 2.6rem;
  height: 2.6rem;
  align-items: center;
  justify-content: center;
  margin-inline: auto;
  border: 1px solid var(--studio-line);
  border-radius: 14px;
  background: var(--studio-surface-soft);
  color: var(--studio-muted);
  transition: transform 0.25s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.25s ease, background-color 0.25s ease;
}

.node-shape-completed {
  border-color: rgba(var(--studio-pine-rgb), 0.22);
  background: var(--studio-pine-soft);
  box-shadow: 0 10px 20px -16px rgba(var(--studio-pine-rgb), 0.55);
}

.node-shape-running {
  position: relative;
  border-color: transparent;
  background: var(--studio-accent);
  box-shadow: 0 14px 26px -14px rgba(var(--studio-accent-rgb), 0.72), 0 0 0 4px var(--studio-accent-soft);
}

.node-shape-running::after {
  content: '';
  position: absolute;
  inset: -1px;
  border: 1px solid var(--studio-accent);
  border-radius: inherit;
  opacity: 0;
  animation: node-running-ring 2.2s cubic-bezier(0.22, 1, 0.36, 1) infinite;
  pointer-events: none;
}

@keyframes node-running-ring {
  0% {
    opacity: 0.5;
    transform: scale(1);
  }
  72%, 100% {
    opacity: 0;
    transform: scale(1.52);
  }
}

.node-shape-pending {
  background: var(--studio-surface-soft);
}

.node-shape-error {
  border-color: transparent;
  background: var(--studio-accent-strong);
  box-shadow: 0 14px 26px -14px rgba(var(--studio-ocean-rgb), 0.65);
}

.workflow-node-focus .node-shape {
  box-shadow: 0 0 0 3px var(--studio-accent-soft);
}

.workflow-node-selected .node-shape {
  outline: 2px solid var(--studio-gold);
  outline-offset: 2px;
}

.node-label {
  margin-top: 0.55rem;
  color: var(--studio-muted);
  font-size: 0.72rem;
  font-weight: 600;
  line-height: 1.4;
  transition: color 0.2s ease;
}

.node-label-completed {
  color: var(--studio-ink);
}

.node-label-running {
  color: var(--studio-accent-ink);
  font-weight: 700;
}

.node-label-error {
  color: var(--studio-accent-ink);
  font-weight: 700;
}

.node-badge {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.25rem;
  margin-top: 0.25rem;
  font-size: 10px;
  font-weight: 600;
  line-height: 1.4;
}

.node-badge-completed {
  color: var(--studio-pine-ink);
}

.node-badge-running {
  color: var(--studio-gold-ink);
}

.node-badge-error {
  color: var(--studio-accent-ink);
}

@media (prefers-reduced-motion: reduce) {
  .node-shape-running::after {
    animation: none;
    opacity: 0;
  }
}

@media (min-width: 768px) {
  .node-shape {
    width: 3.5rem;
    height: 3.5rem;
    border-radius: 17px;
  }

  .node-label {
    margin-top: 0.7rem;
    font-size: 0.8rem;
  }

  .node-badge {
    margin-top: 0.35rem;
    font-size: 0.7rem;
  }
}

@media (hover: hover) {
  .workflow-node:hover .node-shape {
    transform: translateY(-2px);
  }
}

@media (prefers-reduced-motion: reduce) {
  .node-shape {
    transition: none;
  }

  .workflow-node:hover .node-shape {
    transform: none;
  }
}
</style>
