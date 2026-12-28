<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import PlatformMark from '@/components/PlatformMark.vue'
import { useToastStore } from '@/stores'
import {
  adaptCanonicalAsset,
  approveDistributionRun,
  createCanonicalAsset,
  listAssetRuns,
  listCanonicalAssets,
  publishDistributionRun,
  reconcileDistributionRun,
  scheduleDistributionRun,
  type CanonicalAsset,
  type ChannelDistributionRun,
} from '@/api/channels'

const props = defineProps<{
  accountId?: string
}>()

const { t, te } = useI18n()
const toastStore = useToastStore()

const assets = ref<CanonicalAsset[]>([])
const selectedAssetId = ref('')
const runs = ref<ChannelDistributionRun[]>([])
const isCreating = ref(false)
const isAdapting = ref(false)

const newThesis = ref('')
const newPointsText = ref('')
const newAudienceIntent = ref('')
const newTagsText = ref('')

function platformLabel(platform: string): string {
  const key = `governance.platformLabels.${platform}`
  return te(key) ? t(key) : platform
}

async function loadAssets() {
  assets.value = await listCanonicalAssets()
  if (!selectedAssetId.value && assets.value.length > 0) {
    selectedAssetId.value = assets.value[0].asset_id
    await loadRuns(selectedAssetId.value)
  }
}

async function loadRuns(assetId: string) {
  if (!assetId) {
    runs.value = []
    return
  }
  runs.value = await listAssetRuns(assetId)
}

async function handleCreateAsset() {
  if (!newThesis.value.trim()) return
  isCreating.value = true
  try {
    const keyPoints = newPointsText.value
      .split(/\n+/)
      .map(s => s.trim())
      .filter(Boolean)
    const tags = newTagsText.value
      .split(/[,，]/)
      .map(s => s.trim())
      .filter(Boolean)
    const asset = await createCanonicalAsset({
      thesis: newThesis.value.trim(),
      audience_intent: newAudienceIntent.value.trim(),
      structured_body: {
        title: newThesis.value.trim().slice(0, 60),
        summary: newThesis.value.trim(),
        key_points: keyPoints,
        tags,
      },
      account_id: props.accountId || '',
    })
    newThesis.value = ''
    newPointsText.value = ''
    newAudienceIntent.value = ''
    newTagsText.value = ''
    toastStore.success(t('studio.createdToast'))
    await loadAssets()
    selectedAssetId.value = asset.asset_id
    await loadRuns(asset.asset_id)
  } finally {
    isCreating.value = false
  }
}

async function handleAdaptParallel() {
  if (!selectedAssetId.value) return
  isAdapting.value = true
  try {
    await adaptCanonicalAsset(selectedAssetId.value, {})
    toastStore.success(t('studio.adaptedToast'))
    await loadRuns(selectedAssetId.value)
  } finally {
    isAdapting.value = false
  }
}

async function handleApprove(run: ChannelDistributionRun, approved: boolean) {
  await approveDistributionRun(run.run_id, approved)
  toastStore.success(approved ? t('studio.approvedToast') : t('studio.rejectedToast'))
  await loadRuns(selectedAssetId.value)
}

async function handlePublish(run: ChannelDistributionRun) {
  await publishDistributionRun(run.run_id, true)
  toastStore.success(t('studio.publishedDryRunToast'))
  await loadRuns(selectedAssetId.value)
}

async function handleReconcile(run: ChannelDistributionRun) {
  await reconcileDistributionRun(run.run_id)
  await loadRuns(selectedAssetId.value)
}

async function handleSchedule(run: ChannelDistributionRun) {
  const job = await scheduleDistributionRun(run.run_id, { dry_run: false })
  toastStore.success(t('studio.scheduledToast', { job: job.job_id }))
}

onMounted(() => {
  void loadAssets()
})
</script>

<template>
  <div class="space-y-5">
    <div class="studio-card p-5 space-y-3">
      <div>
        <h2 class="text-base font-semibold text-[var(--studio-ink)]">{{ t('studio.title') }}</h2>
        <p class="text-xs text-[var(--studio-muted)]">{{ t('studio.subtitle') }}</p>
      </div>
      <input v-model="newThesis" class="mc-input" :placeholder="t('studio.thesisPlaceholder')" />
      <textarea v-model="newPointsText" rows="3" class="mc-input" :placeholder="t('studio.pointsPlaceholder')" />
      <div class="grid gap-2 sm:grid-cols-2">
        <input v-model="newAudienceIntent" class="mc-input" :placeholder="t('studio.audiencePlaceholder')" />
        <input v-model="newTagsText" class="mc-input" :placeholder="t('capture.tagsPlaceholder')" />
      </div>
      <button
        type="button"
        class="studio-btn studio-btn-primary studio-btn-sm"
        :disabled="isCreating || !newThesis.trim()"
        @click="handleCreateAsset"
      >
        <AppIcon name="Plus" size="xs" variant="white" />
        <span>{{ t('studio.createAssetBtn') }}</span>
      </button>
    </div>

    <div v-if="assets.length" class="studio-card p-5 space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <select v-model="selectedAssetId" class="mc-input !w-auto min-w-[240px]" @change="loadRuns(selectedAssetId)">
          <option v-for="asset in assets" :key="asset.asset_id" :value="asset.asset_id">
            {{ asset.thesis }}
          </option>
        </select>
        <button
          type="button"
          class="studio-btn studio-btn-pine studio-btn-sm"
          :disabled="isAdapting"
          @click="handleAdaptParallel"
        >
          <AppIcon name="Sparkles" size="xs" variant="white" />
          <span>{{ t('studio.adaptAllBtn') }}</span>
        </button>
      </div>

      <div v-if="!runs.length" class="py-6 text-center text-sm text-[var(--studio-muted)]">
        {{ t('studio.noRuns') }}
      </div>

      <div class="grid gap-4 lg:grid-cols-2">
        <article v-for="run in runs" :key="run.run_id" class="studio-card-soft p-4 space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <PlatformMark :platform="run.platform" size="sm" />
              <span class="studio-chip studio-chip-accent" :title="run.platform">{{ platformLabel(run.platform) }}</span>
              <span class="studio-chip">{{ run.draft.format_kind }}</span>
              <span
                class="studio-chip"
                :class="run.status === 'published' || run.status === 'approved' ? 'studio-chip-pine' : run.status === 'rejected' || run.status === 'failed' ? 'studio-chip-plum' : 'studio-chip-gold'"
              >
                {{ run.status }}
              </span>
            </div>
            <span class="text-xs text-[var(--studio-muted)]">{{ run.latency_ms }} ms</span>
          </div>

          <div>
            <h3 class="text-sm font-semibold text-[var(--studio-ink)]">{{ run.draft.title }}</h3>
            <pre class="mt-2 max-h-48 overflow-auto whitespace-pre-wrap rounded-xl border border-[var(--studio-line)] bg-[var(--studio-surface)] p-3 text-xs text-[var(--studio-ink-soft)]">{{ run.draft.body }}</pre>
          </div>

          <div class="flex flex-wrap items-center gap-1.5 text-xs">
            <span class="studio-chip" :class="run.compliance.allowed ? 'studio-chip-pine' : 'studio-chip-plum'">
              {{ run.compliance.allowed ? t('studio.compliancePass') : t('studio.complianceFail') }}
            </span>
            <span v-for="rule in run.compliance.rules_checked" :key="rule" class="text-[var(--studio-muted)]">{{ rule }}</span>
          </div>

          <div class="flex flex-wrap gap-2">
            <button
              v-if="run.status === 'draft'"
              type="button"
              class="studio-btn studio-btn-pine studio-btn-sm"
              :disabled="!run.compliance.allowed"
              @click="handleApprove(run, true)"
            >
              {{ t('studio.approveBtn') }}
            </button>
            <button
              v-if="run.status === 'draft'"
              type="button"
              class="studio-btn studio-btn-line studio-btn-sm"
              @click="handleApprove(run, false)"
            >
              {{ t('studio.rejectBtn') }}
            </button>
            <button
              v-if="run.status === 'approved'"
              type="button"
              class="studio-btn studio-btn-primary studio-btn-sm"
              @click="handlePublish(run)"
            >
              {{ t('studio.publishDryRunBtn') }}
            </button>
            <button
              v-if="run.status === 'approved'"
              type="button"
              class="studio-btn studio-btn-line studio-btn-sm"
              @click="handleSchedule(run)"
            >
              {{ t('studio.scheduleBtn') }}
            </button>
            <button
              v-if="run.status === 'unknown'"
              type="button"
              class="studio-btn studio-btn-line studio-btn-sm"
              @click="handleReconcile(run)"
            >
              {{ t('studio.reconcileBtn') }}
            </button>
          </div>
        </article>
      </div>
    </div>
  </div>
</template>

<style scoped>
.mc-input {
  width: 100%;
  border: 1px solid var(--studio-line-strong);
  border-radius: 12px;
  background: var(--studio-surface-soft);
  color: var(--studio-ink);
  padding: 0.55rem 0.75rem;
  font-size: 0.84rem;
}

.mc-input:focus {
  outline: none;
  border-color: var(--studio-accent);
  box-shadow: 0 0 0 3px rgba(var(--studio-accent-rgb), 0.14);
}
</style>
