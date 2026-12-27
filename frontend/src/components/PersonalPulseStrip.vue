<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { useToastStore } from '@/stores'
import {
  createCapture,
  distillCapture,
  listCaptures,
  type CaptureSourceKind,
} from '@/api/captures'
import {
  getCreatorModel,
  listLearningSignals,
  type GrowthGoal,
} from '@/api/creatorAgent'

const props = defineProps<{
  accountId: string
}>()

const { t } = useI18n()
const router = useRouter()
const toastStore = useToastStore()

const captureText = ref('')
const sourceKind = ref<CaptureSourceKind>('note')
const isSubmitting = ref(false)
const inboxCount = ref(0)
const pendingSignalCount = ref(0)
const activeGoals = ref<GrowthGoal[]>([])

const sourceOptions: CaptureSourceKind[] = ['note', 'reflection', 'url', 'conversation', 'code', 'rss']

async function refreshPulse() {
  const [capturesRes, signalsRes, modelRes] = await Promise.allSettled([
    listCaptures({ status: 'inbox', limit: 20 }),
    props.accountId ? listLearningSignals(props.accountId, 'pending_review') : Promise.resolve([]),
    props.accountId ? getCreatorModel(props.accountId) : Promise.resolve(null),
  ])
  inboxCount.value = capturesRes.status === 'fulfilled' ? capturesRes.value.length : 0
  pendingSignalCount.value = signalsRes.status === 'fulfilled' ? signalsRes.value.length : 0
  if (modelRes.status === 'fulfilled' && modelRes.value?.growth_goals) {
    activeGoals.value = modelRes.value.growth_goals.filter(g => g.status === 'active').slice(0, 3)
  } else {
    activeGoals.value = []
  }
}

async function handleQuickCapture(andDistill: boolean) {
  const body = captureText.value.trim()
  if (!body) return
  isSubmitting.value = true
  try {
    const item = await createCapture({
      content: body,
      source_kind: sourceKind.value,
      account_id: props.accountId || '',
    })
    if (andDistill) {
      await distillCapture(item.capture_id)
      toastStore.success(t('pulse.distilledToast'))
    } else {
      toastStore.success(t('pulse.capturedToast'))
    }
    captureText.value = ''
    await refreshPulse()
  } finally {
    isSubmitting.value = false
  }
}

watch(() => props.accountId, () => {
  void refreshPulse()
})

onMounted(() => {
  void refreshPulse()
})
</script>

<template>
  <section class="studio-card p-5 space-y-4" aria-labelledby="personal-pulse-title">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2.5">
        <span class="pulse-icon" aria-hidden="true">
          <AppIcon name="Inbox" size="sm" variant="cyan" />
        </span>
        <div>
          <h2 id="personal-pulse-title" class="text-sm font-semibold text-[var(--studio-ink)]">
            {{ t('pulse.title') }}
          </h2>
          <p class="text-xs text-[var(--studio-muted)]">{{ t('pulse.subtitle') }}</p>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button type="button" class="studio-chip studio-chip-accent" @click="router.push('/brain')">
          {{ t('pulse.inboxBadge', { count: inboxCount }) }}
        </button>
        <button
          v-if="pendingSignalCount > 0"
          type="button"
          class="studio-chip studio-chip-gold"
          @click="router.push('/brain')"
        >
          {{ t('pulse.signalsBadge', { count: pendingSignalCount }) }}
        </button>
      </div>
    </div>

    <div class="space-y-2.5">
      <textarea
        v-model="captureText"
        rows="2"
        class="pulse-input"
        :placeholder="t('pulse.placeholder')"
      />
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="kind in sourceOptions"
            :key="kind"
            type="button"
            class="studio-chip"
            :class="sourceKind === kind ? 'studio-chip-accent' : ''"
            @click="sourceKind = kind"
          >
            {{ kind }}
          </button>
        </div>
        <div class="flex gap-2">
          <button
            type="button"
            class="studio-btn studio-btn-line studio-btn-sm"
            :disabled="isSubmitting || !captureText.trim()"
            @click="handleQuickCapture(false)"
          >
            <AppIcon name="Plus" size="xs" variant="muted" />
            <span>{{ t('pulse.saveInbox') }}</span>
          </button>
          <button
            type="button"
            class="studio-btn studio-btn-primary studio-btn-sm"
            :disabled="isSubmitting || !captureText.trim()"
            @click="handleQuickCapture(true)"
          >
            <AppIcon name="Sparkles" size="xs" variant="white" />
            <span>{{ t('pulse.saveAndDistill') }}</span>
          </button>
        </div>
      </div>
    </div>

    <div v-if="activeGoals.length" class="grid gap-2 sm:grid-cols-3 pt-1">
      <div v-for="goal in activeGoals" :key="goal.goal_id" class="studio-card-soft px-3 py-2.5">
        <div class="text-[11px] font-semibold uppercase tracking-wide text-[var(--studio-accent-ink)]">
          {{ goal.horizon }}
        </div>
        <div class="mt-0.5 truncate text-xs font-medium text-[var(--studio-ink)]">{{ goal.title }}</div>
        <div v-if="goal.metric_target" class="mt-0.5 truncate text-[11px] text-[var(--studio-muted)]">
          {{ goal.metric_target }}
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.pulse-icon {
  display: inline-flex;
  width: 2rem;
  height: 2rem;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: var(--studio-accent-soft);
}

.pulse-input {
  width: 100%;
  border: 1px solid var(--studio-line-strong);
  border-radius: 14px;
  background: var(--studio-surface-soft);
  color: var(--studio-ink);
  padding: 0.65rem 0.85rem;
  font-size: 0.85rem;
}

.pulse-input:focus {
  outline: none;
  border-color: var(--studio-accent);
  box-shadow: 0 0 0 3px rgba(var(--studio-accent-rgb), 0.14);
}
</style>
