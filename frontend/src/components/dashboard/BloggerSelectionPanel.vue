<script setup lang="ts">
import { ref, computed } from 'vue'
import { useI18n } from 'vue-i18n'
import NeonButton from '@/components/NeonButton.vue'
import AppIcon from '@/components/AppIcon.vue'
import { useWorkflowStore } from '@/stores'
import { selectBlogger } from '@/api/workflow'
import type { BloggerCalibration, BloggerProfile } from '@/types/workflow'

const { t } = useI18n()
const workflowStore = useWorkflowStore()

// Per-action loading: clicking one candidate must not spin every Select
// button or block Skip with a shared flag.
const loadingUserId = ref<string | null>(null)
const isSkipping = ref(false)
const isBusy = computed(() => loadingUserId.value !== null || isSkipping.value)
const error = ref('')

const candidates = computed<BloggerProfile[]>(() =>
  workflowStore.bloggerCandidates
)

const activeThreadId = computed(() =>
  workflowStore.activeThreadId
)

const calibration = computed<BloggerCalibration | undefined>(
  () => workflowStore.effectiveState?.blogger_calibration,
)

function pct(value?: number): string {
  return value === undefined ? '—' : `${(value * 100).toFixed(1)}%`
}

function formatNumber(n: number | undefined): string {
  if (!n) return '0'
  if (n >= 10000) return `${(n / 10000).toFixed(1)}${t('blogger.wan')}`
  if (n >= 1000) return `${(n / 1000).toFixed(1)}${t('blogger.qian')}`
  return n.toString()
}

async function handleSelect(candidate: BloggerProfile) {
  if (!activeThreadId.value) return
  loadingUserId.value = candidate.user_id
  error.value = ''
  try {
    await selectBlogger(activeThreadId.value, {
      user_id: candidate.user_id,
      nickname: candidate.nickname,
    })
    await workflowStore.refreshStatus()
    if (workflowStore.isRunning) workflowStore.startPolling()
  } catch (e: any) {
    error.value = e?.message || t('blogger.selectError')
  } finally {
    loadingUserId.value = null
  }
}

async function handleSkip() {
  if (!activeThreadId.value) return
  isSkipping.value = true
  error.value = ''
  try {
    await selectBlogger(activeThreadId.value, { skip: true })
    await workflowStore.refreshStatus()
    if (workflowStore.isRunning) workflowStore.startPolling()
  } catch (e: any) {
    error.value = e?.message || t('blogger.selectError')
  } finally {
    isSkipping.value = false
  }
}
</script>

<template>
  <div class="blogger-selection-panel space-y-3">
    <div class="flex items-center gap-2 mb-2">
      <AppIcon name="Users" class="w-5 h-5 text-violet-500" />
      <h3 class="text-sm font-semibold text-slate-700">{{ t('blogger.selectTitle') }}</h3>
    </div>

    <div v-if="error" class="p-2 rounded-lg bg-red-50 border border-red-200 text-red-600 text-xs">
      {{ error }}
    </div>

    <div
      v-if="calibration?.checked"
      class="rounded-lg border border-amber-200 bg-amber-50/70 p-2.5 text-[11px] leading-5 text-amber-800 dark:border-amber-500/30 dark:bg-amber-950/30 dark:text-amber-200"
      data-test="blogger-calibration"
      role="note"
    >
      <div class="font-semibold">{{ t('blogger.calibration.title') }}</div>
      <p v-if="calibration.calibrated">
        {{
          t('blogger.calibration.calibrated', {
            samples: calibration.sample_count ?? 0,
            p25: pct(calibration.engagement_rate_p25),
            p50: pct(calibration.engagement_rate_p50),
            p75: pct(calibration.engagement_rate_p75),
          })
        }}
      </p>
      <p v-else>
        {{ t('blogger.calibration.insufficient', { samples: calibration.sample_count ?? 0 }) }}
      </p>
    </div>

    <div v-if="candidates.length === 0" class="p-3 rounded-lg bg-slate-50 text-slate-400 text-sm text-center dark-explicit dark:bg-slate-800/70 dark:text-slate-400">
      {{ t('blogger.noCandidates') }}
    </div>

    <div v-else class="space-y-2">
      <div
        v-for="candidate in candidates"
        :key="candidate.user_id"
        class="p-3 rounded-lg bg-white border border-slate-200 hover:border-violet-300 hover:shadow-sm transition-all dark-explicit dark:bg-slate-900/85 dark:border-slate-700/55 dark:hover:border-violet-400/40"
      >
        <div class="flex items-start gap-3">
          <!-- Avatar -->
          <div class="w-10 h-10 rounded-full bg-slate-100 flex-shrink-0 overflow-hidden dark-explicit dark:bg-slate-800">
            <img
              v-if="candidate.avatar_url"
              :src="candidate.avatar_url"
              :alt="candidate.nickname"
              class="w-full h-full object-cover"
            />
            <div v-else class="w-full h-full flex items-center justify-center text-slate-400 text-xs font-bold">
              {{ candidate.nickname?.charAt(0) || '?' }}
            </div>
          </div>

          <!-- Info -->
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <span class="text-sm font-medium text-slate-800 truncate">{{ candidate.nickname }}</span>
              <span
                v-if="candidate.synthetic"
                class="inline-flex items-center rounded bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-700 dark:bg-amber-900/30 dark:text-amber-200"
              >{{ t('blogger.synthetic') }}</span>
              <span
                v-if="candidate.calibration === 'mock_calibrated'"
                class="inline-flex items-center rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-200"
              >{{ t('blogger.mockCalibrated') }}</span>
              <span
                v-else-if="candidate.calibration === 'mock_uncalibrated'"
                class="inline-flex items-center rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300"
              >{{ t('blogger.mockUncalibrated') }}</span>
            </div>
            <div class="flex items-center gap-3 mt-1 text-xs text-slate-500">
              <span v-if="candidate.follower_count">{{ t('blogger.followers') }}: {{ formatNumber(candidate.follower_count) }}</span>
              <span v-if="candidate.note_count">{{ t('blogger.notes') }}: {{ candidate.note_count }}</span>
            </div>
            <div class="flex items-center gap-2 mt-1">
              <span class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-medium bg-violet-50 text-violet-600">
                <AppIcon name="Flame" class="w-3 h-3" />
                {{ formatNumber(candidate.total_engagement) }}
              </span>
              <span v-if="candidate.top_note_title" class="text-xs text-slate-400 truncate">
                {{ t('blogger.topNote') }}: {{ candidate.top_note_title }}
              </span>
            </div>
          </div>

          <!-- Select button -->
          <NeonButton
            size="sm"
            variant="cyan"
            :loading="loadingUserId === candidate.user_id"
            :disabled="isBusy && loadingUserId !== candidate.user_id"
            @click="handleSelect(candidate)"
          >
            {{ t('blogger.select') }}
          </NeonButton>
        </div>
      </div>
    </div>

    <!-- Skip button (44px touch target) -->
    <div class="flex justify-center pt-1">
      <button
        type="button"
        class="inline-flex items-center justify-center gap-1.5 min-h-11 min-w-[44px] px-4 text-xs text-slate-400 hover:text-slate-600 transition-colors disabled:opacity-50"
        :disabled="isBusy"
        @click="handleSkip"
      >
        <AppIcon v-if="isSkipping" name="Loader2" size="xs" :animate="true" aria-hidden="true" />
        {{ t('blogger.skip') }}
      </button>
    </div>
  </div>
</template>
