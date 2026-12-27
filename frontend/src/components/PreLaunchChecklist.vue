<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import NeonButton from '@/components/NeonButton.vue'
import { getSystemHealth, type HealthCheck } from '@/api/system'

const { t } = useI18n()

interface ChecklistItem {
  id: string
  label: string
  description: string
  status: 'ok' | 'warning' | 'error' | 'disabled'
  required: boolean
  impact: string
  fixGuide?: string
}

const health = ref<HealthCheck | null>(null)
const isLoading = ref(false)
const error = ref<string | null>(null)

async function fetchHealth(options?: { fresh?: boolean }) {
  isLoading.value = true
  error.value = null
  try {
    health.value = await getSystemHealth(options)
  } catch (e: any) {
    error.value = e.message
  } finally {
    isLoading.value = false
  }
}

// Defer health probe so the start form paints first; still uses client+server caches.
onMounted(() => {
  const run = () => { void fetchHealth() }
  const ric = (window as Window & { requestIdleCallback?: typeof requestIdleCallback }).requestIdleCallback
  if (typeof ric === 'function') {
    ric(run, { timeout: 400 })
  } else {
    setTimeout(run, 0)
  }
})

// Build checklist items from health data
const checklistItems = computed<ChecklistItem[]>(() => {
  if (!health.value) return []

  const items: ChecklistItem[] = []

  // LLM Providers (Required)
  const llmStatus = health.value.checks.llm_providers
  items.push({
    id: 'llm',
    label: t('checklist.llm.label'),
    description: t('checklist.llm.description'),
    status: llmStatus.status as ChecklistItem['status'],
    required: true,
    impact: t('checklist.llm.impact'),
    fixGuide: llmStatus.status !== 'ok' ? t('checklist.llm.fixGuide') : undefined,
  })

  // Ripple CAS (Optional)
  const rippleStatus = health.value.checks.ripple_cas
  if (rippleStatus.status !== 'disabled') {
    items.push({
      id: 'ripple',
      label: t('checklist.ripple.label'),
      description: t('checklist.ripple.description'),
      status: rippleStatus.status as ChecklistItem['status'],
      required: false,
      impact: t('checklist.ripple.impact'),
      fixGuide: rippleStatus.status !== 'ok' ? t('checklist.ripple.fixGuide') : undefined,
    })
  }

  // Database (Optional - shows storage mode)
  const dbStatus = health.value.checks.database
  items.push({
    id: 'database',
    label: t('checklist.database.label'),
    description: t('checklist.database.description'),
    status: dbStatus.status as ChecklistItem['status'],
    required: false,
    impact: dbStatus.mode === 'memory'
      ? t('checklist.database.impactMemory')
      : t('checklist.database.impactPersistent'),
  })

  return items
})

// Overall readiness
const readiness = computed(() => {
  const items = checklistItems.value
  if (items.length === 0) return { status: 'loading', canStart: false, canPublish: false }

  const requiredOk = items.filter(i => i.required).every(i => i.status === 'ok')

  return {
    status: requiredOk ? 'full' : 'blocked',
    canStart: requiredOk,
    canPublish: requiredOk,
  }
})

// Status styling
const statusIcon = (status: string) => {
  switch (status) {
    case 'ok': return 'CheckCircle'
    case 'warning': return 'AlertTriangle'
    case 'error': return 'XCircle'
    case 'disabled': return 'Minus'
    default: return 'Circle'
  }
}

const statusColor = (status: string) => {
  switch (status) {
    case 'ok': return 'text-emerald-500'
    case 'warning': return 'text-amber-500'
    case 'error': return 'text-rose-500'
    case 'disabled': return 'text-slate-400'
    default: return 'text-slate-400'
  }
}

const statusBg = (status: string) => {
  switch (status) {
    case 'ok': return 'bg-emerald-50 border-emerald-100'
    case 'warning': return 'bg-amber-50 border-amber-100'
    case 'error': return 'bg-rose-50 border-rose-100'
    case 'disabled': return 'bg-slate-50 border-slate-100 dark:bg-slate-800/70 dark:border-slate-700/50 dark-explicit'
    default: return 'bg-slate-50 border-slate-100 dark:bg-slate-800/70 dark:border-slate-700/50 dark-explicit'
  }
}

// Expose readiness for parent
defineExpose({ readiness })
</script>

<template>
  <div class="studio-card checklist-card overflow-hidden">
    <div class="checklist-head">
      <div class="flex min-w-0 items-center gap-2.5">
        <span class="checklist-icon" aria-hidden="true">
          <AppIcon name="ClipboardCheck" size="sm" variant="cyan" />
        </span>
        <div class="min-w-0">
          <h3 class="checklist-title">{{ t('checklist.title') }}</h3>
          <p class="checklist-subtitle">{{ t('checklist.subtitle') }}</p>
        </div>
      </div>

      <div v-if="!isLoading" class="flex shrink-0 items-center gap-2">
        <span v-if="readiness.status === 'full'" class="studio-chip studio-chip-pine">
          {{ t('checklist.readyFull') }}
        </span>
        <span v-else-if="readiness.status === 'blocked'" class="studio-chip studio-chip-accent">
          {{ t('checklist.blocked') }}
        </span>
      </div>
    </div>

    <!-- Loading -->
    <div v-if="isLoading" class="space-y-2.5 p-4" aria-busy="true">
      <div v-for="i in 3" :key="i" class="h-11 animate-pulse rounded-xl bg-[color:var(--studio-surface-soft)]" />
    </div>

    <!-- Error -->
    <div v-else-if="error" class="p-4">
      <div class="rounded-xl border border-[rgba(var(--studio-accent-rgb),0.22)] bg-[color:var(--studio-accent-soft)] p-3">
        <div class="mb-1 flex items-center gap-2">
          <AppIcon name="WifiOff" size="sm" variant="pink" aria-hidden="true" />
          <span class="text-sm font-medium text-[color:var(--studio-accent-ink)]">{{ t('checklist.apiError') }}</span>
        </div>
        <p class="text-xs leading-5 text-[color:var(--studio-accent-ink)]">{{ error }}</p>
        <NeonButton variant="ghost" size="sm" class="mt-2" @click="fetchHealth({ fresh: true })">
          <AppIcon name="RefreshCw" size="sm" variant="pink" aria-hidden="true" />
          <span>{{ t('common.retry') }}</span>
        </NeonButton>
      </div>
    </div>

    <!-- Checklist items -->
    <div v-else class="divide-y divide-[color:var(--studio-line)]">
      <div v-for="item in checklistItems" :key="item.id" class="checklist-item">
        <div class="flex items-start gap-2.5">
          <span class="checklist-status" :class="statusColor(item.status)">
            <AppIcon :name="statusIcon(item.status)" size="sm" aria-hidden="true" />
          </span>
          <div class="min-w-0 flex-1">
            <div class="mb-0.5 flex flex-wrap items-center gap-1.5">
              <span class="truncate text-xs font-semibold text-[color:var(--studio-ink)]">{{ item.label }}</span>
              <span v-if="item.required" class="studio-chip studio-chip-accent !min-h-0 !px-1.5 !py-0.5 !text-[10px]">
                {{ t('checklist.required') }}
              </span>
              <span v-else class="studio-chip !min-h-0 !px-1.5 !py-0.5 !text-[10px]">
                {{ t('checklist.optional') }}
              </span>
            </div>
            <p class="text-[10.5px] leading-4 text-[color:var(--studio-muted)]">{{ item.impact }}</p>
            <div v-if="item.fixGuide && item.status !== 'ok'" class="mt-2 rounded-lg border p-2 text-[10.5px] leading-4" :class="statusBg(item.status)">
              <div class="flex items-start gap-1.5">
                <AppIcon name="Lightbulb" size="sm" variant="peach" class="mt-0.5 shrink-0" aria-hidden="true" />
                <span class="text-[color:var(--studio-ink-soft)]">{{ item.fixGuide }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div v-if="!isLoading && !error" class="checklist-foot">
      <button type="button" class="checklist-refresh" @click="fetchHealth({ fresh: true })">
        <AppIcon name="RefreshCw" size="sm" variant="muted" aria-hidden="true" />
        {{ t('checklist.refresh') }}
      </button>
      <span class="studio-num text-[11px] text-[color:var(--studio-muted)]">
        {{ checklistItems.filter(i => i.status === 'ok').length }}/{{ checklistItems.length }} · {{ t('checklist.ready') }}
      </span>
    </div>
  </div>
</template>

<style scoped>
.checklist-card {
  overflow: hidden;
}

.checklist-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  border-bottom: 1px solid var(--studio-line);
  padding: 0.85rem 1rem;
}

.checklist-icon {
  display: inline-flex;
  width: 2rem;
  height: 2rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: var(--studio-pine-soft);
}

.checklist-title {
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: 0.95rem;
  font-weight: 700;
  line-height: 1.35;
}

.checklist-subtitle {
  margin-top: 0.15rem;
  color: var(--studio-muted);
  font-size: 10.5px;
  line-height: 1.5;
}

.checklist-item {
  padding: 0.75rem 1rem;
}

.checklist-status {
  display: inline-flex;
  margin-top: 0.05rem;
  flex: none;
}

.checklist-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  border-top: 1px solid var(--studio-line);
  background: var(--studio-surface-soft);
  padding: 0.4rem 0.75rem 0.4rem 1rem;
}

.checklist-refresh {
  display: inline-flex;
  min-height: 2.75rem;
  align-items: center;
  gap: 0.35rem;
  color: var(--studio-muted);
  font-size: 0.72rem;
  font-weight: 600;
  transition: color 0.2s ease;
}

.checklist-refresh:hover {
  color: var(--studio-ink);
}
</style>
