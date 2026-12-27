<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import {
  getSafetyGates,
  type SafetyGateStatus,
  type SafetyGatesResponse,
} from '@/api/system'

const { t, te, locale } = useI18n()

const loading = ref(true)
const loadError = ref(false)
const snapshot = ref<SafetyGatesResponse | null>(null)

const CATEGORY_ORDER = [
  'publish',
  'content',
  'dm',
  'memory',
  'runtime',
  'quality',
  'security',
  'governance',
] as const

async function load(): Promise<void> {
  loading.value = true
  loadError.value = false
  try {
    snapshot.value = await getSafetyGates()
  } catch {
    loadError.value = true
    snapshot.value = null
  } finally {
    loading.value = false
  }
}

onMounted(load)

function gateLabel(gate: SafetyGateStatus): string {
  const key = `settings.safetyGates.gates.${gate.key}`
  return te(key) ? t(key) : gate.env
}

function categoryLabel(category: string): string {
  const key = `settings.safetyGates.categories.${category}`
  return te(key) ? t(key) : category
}

function gateDescription(gate: SafetyGateStatus): string {
  const key = `settings.safetyGates.descriptions.${gate.key}`
  if (te(key)) return t(key)
  // New backend gates may only ship a Chinese description initially. Never
  // leak it into the English UI; fall back to their localized/env label.
  return locale.value === 'en' && /[\u3400-\u9fff]/.test(gate.description || '')
    ? gateLabel(gate)
    : gate.description
}

function reasonLabel(reason: string): string {
  const key = `settings.safetyGates.reasons.${reason}`
  return te(key) ? t(key) : reason
}

const groupedGates = computed(() =>
  CATEGORY_ORDER.map((category) => ({
    category,
    gates: (snapshot.value?.gates ?? []).filter((gate) => gate.category === category),
  })).filter((group) => group.gates.length > 0),
)

const refusalRows = computed(() =>
  Object.entries(snapshot.value?.recent_refusals?.counts ?? {}).sort(
    (left, right) => right[1] - left[1],
  ),
)
</script>

<template>
  <section class="space-y-4" aria-labelledby="safety-gates-title">
    <div class="rounded-xl border border-slate-200/70 bg-white/90 p-4 shadow-sm md:p-5 dark:border-slate-700/55 dark:bg-slate-900/80 dark-explicit">
      <div class="mb-4 flex items-start gap-3">
        <div class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-100 dark:bg-slate-800 dark-explicit">
          <AppIcon name="Lock" size="sm" variant="pink" aria-hidden="true" />
        </div>
        <div class="min-w-0 flex-1">
          <h2 id="safety-gates-title" class="text-sm font-semibold text-slate-800">
            {{ t('settings.safetyGates.title') }}
          </h2>
          <p class="mt-1 text-xs leading-5 text-slate-500">
            {{ t('settings.safetyGates.subtitle') }}
          </p>
        </div>
        <span class="inline-flex shrink-0 rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-500 dark:bg-slate-800 dark:text-slate-300 dark-explicit">
          {{ t('settings.safetyGates.readOnly') }}
        </span>
      </div>

      <div v-if="loading" class="py-8 text-center text-xs text-slate-400">
        {{ t('settings.safetyGates.loading') }}
      </div>
      <div v-else-if="loadError" class="py-8 text-center text-xs text-rose-600">
        <p>{{ t('settings.safetyGates.loadFailed') }}</p>
        <button
          type="button"
          class="mt-2 rounded-md border border-slate-300 px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-300 dark:hover:bg-slate-800"
          @click="load"
        >
          {{ t('settings.safetyGates.retry') }}
        </button>
      </div>
      <div v-else-if="snapshot" class="space-y-4">
        <div class="flex flex-wrap items-center gap-2 text-xs" data-test="safety-gates-summary">
          <span class="rounded-md bg-rose-50 px-2 py-1 font-semibold text-rose-700 dark:bg-rose-950/40 dark:text-rose-200 dark-explicit">
            {{ t('settings.safetyGates.enabledSummary', { enabled: snapshot.enabled, total: snapshot.total }) }}
          </span>
          <span class="text-slate-400">
            {{ t('settings.safetyGates.generatedAt', { at: snapshot.generated_at }) }}
          </span>
        </div>

        <div
          v-for="group in groupedGates"
          :key="group.category"
          class="rounded-lg border border-slate-200/80 dark:border-slate-700/60 dark-explicit"
          :aria-labelledby="`safety-gates-${group.category}`"
        >
          <h3
            :id="`safety-gates-${group.category}`"
            class="border-b border-slate-100 px-3 py-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:border-slate-700/60 dark:text-slate-300"
          >
            {{ categoryLabel(group.category) }}
          </h3>
          <ul class="divide-y divide-slate-100 dark:divide-slate-800">
            <li
              v-for="gate in group.gates"
              :key="gate.key"
              class="flex items-start gap-3 px-3 py-2.5"
              :data-gate="gate.key"
              :data-enabled="gate.enabled ? 'true' : 'false'"
            >
              <div class="min-w-0 flex-1">
                <p class="text-xs font-medium text-slate-700 dark:text-slate-200">
                  {{ gateLabel(gate) }}
                  <code class="ml-2 text-[10px] font-normal text-slate-400">{{ gate.env }}</code>
                </p>
                <p class="mt-0.5 text-[11px] leading-5 text-slate-500">
                  {{ gateDescription(gate) }}
                </p>
              </div>
              <span
                class="inline-flex shrink-0 rounded-md px-2 py-0.5 text-[10px] font-bold dark-explicit"
                :class="gate.enabled
                  ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-400/15 dark:text-emerald-200'
                  : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'"
              >
                {{ gate.enabled ? t('settings.safetyGates.statusOn') : t('settings.safetyGates.statusOff') }}
              </span>
            </li>
          </ul>
        </div>

        <div
          class="rounded-lg border border-slate-200/80 bg-slate-50/60 px-3 py-3 dark:border-slate-700/60 dark:bg-slate-800/40 dark-explicit"
          data-test="safety-gates-refusals"
        >
          <h3 class="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-300">
            {{ t('settings.safetyGates.recentRefusals', { hours: snapshot.recent_refusals.window_hours }) }}
          </h3>
          <p v-if="snapshot.recent_refusals.total === 0" class="mt-2 text-xs text-slate-400">
            {{ t('settings.safetyGates.noRefusals') }}
          </p>
          <ul v-else class="mt-2 space-y-1">
            <li
              v-for="[reason, count] in refusalRows"
              :key="reason"
              class="flex items-center justify-between gap-3 text-xs"
            >
              <span class="text-slate-600 dark:text-slate-300">{{ reasonLabel(reason) }}</span>
              <span class="font-semibold text-slate-700 dark:text-slate-200">{{ count }}</span>
            </li>
          </ul>
        </div>
      </div>
    </div>
  </section>
</template>
