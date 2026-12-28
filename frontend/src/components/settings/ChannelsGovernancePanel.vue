<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { useToastStore } from '@/stores'
import {
  bindChannel,
  getPersonalIdentity,
  unbindChannel,
  updatePersonalIdentity,
  type ChannelBinding,
  type PersonalIdentity,
} from '@/api/creatorAgent'
import {
  cancelScheduledJob,
  getQuotas,
  listScheduledJobs,
  triggerSchedulerTick,
  updateQuotas,
  type QuotaPolicy,
  type QuotaUsage,
  type ScheduledJob,
} from '@/api/scheduler'
import {
  importKnowledgeFromChannel,
  listChannelMetricSnapshots,
  syncChannelMetrics,
  type ChannelMetricSnapshot,
  type KnowledgeImportResult,
  type MetricsSyncSummary,
} from '@/api/channels'

const { t, te } = useI18n()
const toastStore = useToastStore()

const identity = ref<PersonalIdentity | null>(null)
const displayName = ref('')
const bio = ref('')
const channels = ref<ChannelBinding[]>([])
const newPlatform = ref('own_site')
const newAccountRef = ref('')
const newChannelName = ref('')
const newExportDir = ref('')
const newSourceDir = ref('')
const importingChannelId = ref<string | null>(null)
const importResults = ref<Record<string, KnowledgeImportResult>>({})
const metricSnapshots = ref<ChannelMetricSnapshot[]>([])
const metricsSummary = ref<MetricsSyncSummary | null>(null)
const isSyncingMetrics = ref(false)

const jobs = ref<ScheduledJob[]>([])
const quota = ref<QuotaPolicy | null>(null)
const usage = ref<QuotaUsage | null>(null)

const platformOptions = [
  'xhs',
  'x',
  'hongguo',
  'douyin',
  'bilibili',
  'zhihu',
  'weibo',
  'own_site',
  'newsletter',
  'wechat_mp',
  'jike',
  'podcast',
  'video',
  'notion',
  'obsidian',
  'github',
]
const knowledgePlatforms = new Set(['notion', 'obsidian', 'github'])
const formatPackagePlatforms = new Set(['wechat_mp', 'jike'])

function platformLabel(platform: string): string {
  const key = `governance.platformLabels.${platform}`
  return te(key) ? t(key) : platform
}

function platformHint(platform: string): string {
  if (platform === 'x') return t('governance.platformHintX')
  if (platform === 'xhs') return ''
  if (formatPackagePlatforms.has(platform)) return t('governance.platformHintFormat')
  return t('governance.platformHintLocal')
}

async function loadAll() {
  const [idRes, jobRes, quotaRes, metricsRes] = await Promise.allSettled([
    getPersonalIdentity(),
    listScheduledJobs(),
    getQuotas(),
    listChannelMetricSnapshots(20),
  ])
  if (idRes.status === 'fulfilled') {
    identity.value = idRes.value.identity
    displayName.value = idRes.value.identity.display_name
    bio.value = idRes.value.identity.bio
    channels.value = idRes.value.channels
  }
  jobs.value = jobRes.status === 'fulfilled' ? jobRes.value : []
  if (quotaRes.status === 'fulfilled') {
    quota.value = quotaRes.value.policy
    usage.value = quotaRes.value.usage
  }
  metricSnapshots.value = metricsRes.status === 'fulfilled' ? metricsRes.value : []
}

async function handleSaveIdentity() {
  const updated = await updatePersonalIdentity({
    display_name: displayName.value.trim(),
    bio: bio.value.trim(),
  })
  identity.value = updated
  toastStore.success(t('governance.identitySaved'))
}

async function handleBindChannel() {
  if (!newAccountRef.value.trim()) return
  const config: Record<string, unknown> = {}
  if (newExportDir.value.trim()) config.export_dir = newExportDir.value.trim()
  if (newSourceDir.value.trim()) config.source_dir = newSourceDir.value.trim()
  await bindChannel({
    platform: newPlatform.value,
    account_ref: newAccountRef.value.trim(),
    display_name: newChannelName.value.trim() || newAccountRef.value.trim(),
    scopes: ['channel:read', 'channel:write'],
    config,
  })
  newAccountRef.value = ''
  newChannelName.value = ''
  newExportDir.value = ''
  newSourceDir.value = ''
  toastStore.success(t('governance.channelBound'))
  await loadAll()
}

async function handleUnbind(channelId: string) {
  await unbindChannel(channelId)
  await loadAll()
}

async function handleImportKnowledge(channel: ChannelBinding) {
  importingChannelId.value = channel.channel_id
  try {
    const result = await importKnowledgeFromChannel(channel.channel_id)
    importResults.value = { ...importResults.value, [channel.channel_id]: result }
    toastStore.success(
      t('governance.knowledgeImported', {
        created: result.created,
        skipped: result.skipped_existing,
      }),
    )
  } finally {
    importingChannelId.value = null
  }
}

async function handleSyncMetrics() {
  isSyncingMetrics.value = true
  try {
    metricsSummary.value = await syncChannelMetrics(50)
    metricSnapshots.value = await listChannelMetricSnapshots(20)
    toastStore.success(
      t('governance.metricsSynced', {
        channels: metricsSummary.value.bindings_synced,
        withData: metricsSummary.value.metrics_with_data,
      }),
    )
  } finally {
    isSyncingMetrics.value = false
  }
}

async function handleSaveQuotas() {
  if (!quota.value) return
  await updateQuotas({
    channel_cooldown_seconds: quota.value.channel_cooldown_seconds,
    daily_publish_limit: quota.value.daily_publish_limit,
    daily_outreach_limit: quota.value.daily_outreach_limit,
    max_concurrent_jobs: quota.value.max_concurrent_jobs,
    daily_llm_budget_usd: quota.value.daily_llm_budget_usd,
  })
  toastStore.success(t('governance.quotasSaved'))
  await loadAll()
}

async function handleTick() {
  await triggerSchedulerTick()
  await loadAll()
}

async function handleCancelJob(jobId: string) {
  await cancelScheduledJob(jobId)
  await loadAll()
}

onMounted(() => {
  void loadAll()
})
</script>

<template>
  <div class="space-y-5">
    <!-- Personal Identity -->
    <section class="studio-card p-5 space-y-3">
      <div>
        <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('governance.identityTitle') }}</h2>
        <p class="text-xs text-[var(--studio-muted)]">{{ identity?.person_id || '—' }}</p>
      </div>
      <div class="grid gap-3 sm:grid-cols-2">
        <input v-model="displayName" class="gov-input" :placeholder="t('governance.displayName')" />
        <input v-model="bio" class="gov-input" :placeholder="t('governance.bio')" />
      </div>
      <button type="button" class="studio-btn studio-btn-primary studio-btn-sm" @click="handleSaveIdentity">
        {{ t('governance.saveIdentity') }}
      </button>
    </section>

    <!-- Channel Bindings -->
    <section class="studio-card p-5 space-y-4">
      <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('governance.channelsTitle') }}</h2>
      <div v-if="channels.length" class="space-y-2">
        <div v-for="ch in channels" :key="ch.channel_id" class="studio-card-soft flex flex-wrap items-center justify-between gap-2 p-3">
          <div class="flex flex-wrap items-center gap-2 text-sm">
            <span class="studio-chip studio-chip-accent" :title="ch.platform">{{ platformLabel(ch.platform) }}</span>
            <span class="font-medium text-[var(--studio-ink)]">{{ ch.display_name }}</span>
            <span class="text-xs text-[var(--studio-muted)]">{{ ch.account_ref }}</span>
          </div>
          <div class="flex items-center gap-2">
            <button
              v-if="knowledgePlatforms.has(ch.platform)"
              type="button"
              class="studio-btn studio-btn-pine studio-btn-sm"
              :disabled="importingChannelId === ch.channel_id"
              @click="handleImportKnowledge(ch)"
            >
              <AppIcon name="Database" size="xs" variant="white" />
              <span>{{ importingChannelId === ch.channel_id ? t('governance.importingKnowledge') : t('governance.importKnowledgeBtn') }}</span>
            </button>
            <button type="button" class="studio-btn studio-btn-quiet studio-btn-sm" @click="handleUnbind(ch.channel_id)">
              <AppIcon name="Trash2" size="xs" variant="muted" />
            </button>
          </div>
          <div v-if="importResults[ch.channel_id]" class="w-full text-xs text-[var(--studio-muted)]">
            {{ t('governance.knowledgeImportSummary', {
              scanned: importResults[ch.channel_id].scanned,
              created: importResults[ch.channel_id].created,
              skipped: importResults[ch.channel_id].skipped_existing,
            }) }}
          </div>
        </div>
      </div>

      <div class="grid gap-2 sm:grid-cols-3 lg:grid-cols-5">
        <select v-model="newPlatform" class="gov-input">
          <option v-for="p in platformOptions" :key="p" :value="p">{{ platformLabel(p) }}</option>
        </select>
        <input v-model="newAccountRef" class="gov-input" :placeholder="t('governance.accountRef')" />
        <input v-model="newChannelName" class="gov-input" :placeholder="t('governance.channelName')" />
        <input v-model="newExportDir" class="gov-input" :placeholder="t('governance.exportDir')" />
        <input v-model="newSourceDir" class="gov-input" :placeholder="t('governance.sourceDir')" />
      </div>
      <p v-if="platformHint(newPlatform)" class="text-xs leading-relaxed text-[var(--studio-muted)]">
        {{ platformHint(newPlatform) }}
      </p>
      <button
        type="button"
        class="studio-btn studio-btn-line studio-btn-sm"
        :disabled="!newAccountRef.trim()"
        @click="handleBindChannel"
      >
        <AppIcon name="Plus" size="xs" variant="muted" />
        <span>{{ t('governance.bindBtn') }}</span>
      </button>

      <div class="space-y-2 border-t border-[var(--studio-line)] pt-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <span class="text-xs font-semibold text-[var(--studio-ink)]">{{ t('governance.metricsTitle') }}</span>
          <button
            type="button"
            class="studio-btn studio-btn-line studio-btn-sm"
            :disabled="isSyncingMetrics"
            @click="handleSyncMetrics"
          >
            <AppIcon name="Sparkles" size="xs" variant="muted" />
            <span>{{ isSyncingMetrics ? t('governance.syncingMetrics') : t('governance.syncMetricsBtn') }}</span>
          </button>
        </div>
        <p v-if="metricsSummary" class="text-xs text-[var(--studio-muted)]">
          {{ t('governance.metricsSynced', {
            channels: metricsSummary.bindings_synced,
            withData: metricsSummary.metrics_with_data,
          }) }}
        </p>
        <div v-if="metricSnapshots.length" class="flex flex-wrap gap-1.5">
          <span v-for="snap in metricSnapshots.slice(0, 8)" :key="snap.snapshot_id" class="studio-chip">
            {{ snap.platform }} ·
            {{ snap.has_data
              ? t('governance.metricsHasData', {
                impressions: snap.impressions ?? 0,
                engagements: snap.engagements ?? 0,
              })
              : t('governance.metricsNoData') }}
          </span>
        </div>
      </div>
    </section>

    <!-- Quotas & Scheduler -->
    <section v-if="quota" class="studio-card p-5 space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('governance.quotaTitle') }}</h2>
        <span v-if="usage" class="text-xs text-[var(--studio-muted)]">
          {{ t('governance.usageLine', { pubs: usage.publishes_today, spend: usage.llm_spend_today_usd.toFixed(2) }) }}
        </span>
      </div>
      <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <label class="gov-field">
          <span>{{ t('governance.cooldown') }}</span>
          <input v-model.number="quota.channel_cooldown_seconds" type="number" class="gov-input" />
        </label>
        <label class="gov-field">
          <span>{{ t('governance.dailyPublish') }}</span>
          <input v-model.number="quota.daily_publish_limit" type="number" class="gov-input" />
        </label>
        <label class="gov-field">
          <span>{{ t('governance.dailyOutreach') }}</span>
          <input v-model.number="quota.daily_outreach_limit" type="number" class="gov-input" />
        </label>
        <label class="gov-field">
          <span>{{ t('governance.maxConcurrent') }}</span>
          <input v-model.number="quota.max_concurrent_jobs" type="number" class="gov-input" />
        </label>
        <label class="gov-field">
          <span>{{ t('governance.dailyBudget') }}</span>
          <input v-model.number="quota.daily_llm_budget_usd" type="number" step="0.5" class="gov-input" />
        </label>
      </div>
      <div class="flex flex-wrap gap-2">
        <button type="button" class="studio-btn studio-btn-primary studio-btn-sm" @click="handleSaveQuotas">
          {{ t('governance.saveQuotas') }}
        </button>
        <button type="button" class="studio-btn studio-btn-line studio-btn-sm" @click="handleTick">
          {{ t('governance.tickBtn') }}
        </button>
      </div>

      <div v-if="jobs.length" class="space-y-2 pt-2">
        <div v-for="job in jobs" :key="job.job_id" class="studio-card-soft flex flex-wrap items-center justify-between gap-2 p-3 text-xs">
          <div class="flex items-center gap-2">
            <span class="studio-chip">{{ job.kind }}</span>
            <span class="studio-chip" :class="job.status === 'completed' ? 'studio-chip-pine' : job.status === 'paused_quota' ? 'studio-chip-gold' : ''">{{ job.status }}</span>
            <span class="text-[var(--studio-ink-soft)]">{{ job.idempotency_key }}</span>
          </div>
          <button
            v-if="job.status === 'queued' || job.status === 'paused_quota'"
            type="button"
            class="studio-btn studio-btn-quiet studio-btn-sm"
            @click="handleCancelJob(job.job_id)"
          >
            {{ t('governance.cancelJob') }}
          </button>
        </div>
      </div>
    </section>

    <slot name="sovereignty" />
  </div>
</template>

<style scoped>
.gov-input {
  width: 100%;
  border: 1px solid var(--studio-line-strong);
  border-radius: 12px;
  background: var(--studio-surface-soft);
  color: var(--studio-ink);
  padding: 0.5rem 0.7rem;
  font-size: 0.82rem;
}

.gov-field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  font-size: 0.72rem;
  font-weight: 600;
  color: var(--studio-muted);
}
</style>
