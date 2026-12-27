<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { useToastStore } from '@/stores'
import { getPersonalIdentity, type ChannelBinding, type PersonalIdentity } from '@/api/creatorAgent'
import {
  eraseChannelData,
  erasePersonData,
  exportPersonalArchive,
  getMcpAudit,
  listMcpTools,
  restorePersonalArchive,
  type ArchiveExportResponse,
  type ArchiveRestoreResult,
  type ErasureResult,
  type McpAuditResponse,
  type McpToolDescriptor,
} from '@/api/mcp'

const { t } = useI18n()
const toastStore = useToastStore()

const identity = ref<PersonalIdentity | null>(null)
const channels = ref<ChannelBinding[]>([])
const mcpTools = ref<McpToolDescriptor[]>([])
const mcpAudit = ref<McpAuditResponse | null>(null)
const archiveResult = ref<ArchiveExportResponse | null>(null)
const archiveFileInput = ref<HTMLInputElement | null>(null)
const archiveToRestore = ref<ArchiveExportResponse['archive'] | null>(null)
const restorePreview = ref<ArchiveRestoreResult | null>(null)
const restoreResult = ref<ArchiveRestoreResult | null>(null)
const restoreFileName = ref('')
const isRestoring = ref(false)
const erasureResult = ref<ErasureResult | null>(null)
const confirmPersonId = ref('')
const isExporting = ref(false)
const isErasing = ref(false)

async function loadAll() {
  const [idRes, toolsRes, auditRes] = await Promise.allSettled([
    getPersonalIdentity(),
    listMcpTools(),
    getMcpAudit(),
  ])
  if (idRes.status === 'fulfilled') {
    identity.value = idRes.value.identity
    channels.value = idRes.value.channels
  }
  mcpTools.value = toolsRes.status === 'fulfilled' ? toolsRes.value : []
  mcpAudit.value = auditRes.status === 'fulfilled' ? auditRes.value : null
}

async function handleExportArchive() {
  isExporting.value = true
  try {
    const res = await exportPersonalArchive()
    archiveResult.value = res
    toastStore.success(t('sovereignty.exportReady'))
  } finally {
    isExporting.value = false
  }
}

function handleDownloadArchive() {
  if (!archiveResult.value) return
  const blob = new Blob([JSON.stringify(archiveResult.value.archive, null, 2)], {
    type: 'application/json',
  })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `personal-archive-${archiveResult.value.archive.manifest.person_id}.json`
  link.click()
  URL.revokeObjectURL(url)
}

function triggerArchivePick() {
  archiveFileInput.value?.click()
}

async function handleArchiveFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  isRestoring.value = true
  restorePreview.value = null
  restoreResult.value = null
  try {
    const parsed: unknown = JSON.parse(await file.text())
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      throw new Error(t('sovereignty.restoreInvalidFile'))
    }
    archiveToRestore.value = parsed as ArchiveExportResponse['archive']
    restoreFileName.value = file.name
    restorePreview.value = await restorePersonalArchive(archiveToRestore.value, true)
    toastStore.success(t('sovereignty.restorePreviewReady'))
  } catch (err) {
    archiveToRestore.value = null
    restorePreview.value = null
    toastStore.error((err as Error).message || t('sovereignty.restoreFailed'))
  } finally {
    isRestoring.value = false
  }
}

async function handleConfirmRestore() {
  if (!archiveToRestore.value) return
  isRestoring.value = true
  try {
    restoreResult.value = await restorePersonalArchive(archiveToRestore.value, false)
    restorePreview.value = null
    archiveToRestore.value = null
    toastStore.success(t('sovereignty.restoreDone'))
    await loadAll()
  } catch (err) {
    toastStore.error((err as Error).message || t('sovereignty.restoreFailed'))
  } finally {
    isRestoring.value = false
  }
}

async function handleEraseChannel(channelId: string) {
  isErasing.value = true
  try {
    erasureResult.value = await eraseChannelData(channelId)
    toastStore.success(t('sovereignty.channelErased'))
    await loadAll()
  } finally {
    isErasing.value = false
  }
}

async function handleErasePerson() {
  if (!identity.value || confirmPersonId.value.trim() !== identity.value.person_id) return
  isErasing.value = true
  try {
    erasureResult.value = await erasePersonData(confirmPersonId.value.trim())
    confirmPersonId.value = ''
    toastStore.success(t('sovereignty.personErased'))
    await loadAll()
  } finally {
    isErasing.value = false
  }
}

onMounted(() => {
  void loadAll()
})
</script>

<template>
  <div class="space-y-5">
    <!-- MCP Governance Audit -->
    <section class="studio-card p-5 space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex items-center gap-2">
          <AppIcon name="Lock" size="sm" variant="cyan" />
          <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('sovereignty.mcpTitle') }}</h2>
        </div>
        <span
          v-if="mcpAudit"
          class="studio-chip"
          :class="mcpAudit.server.passed ? 'studio-chip-pine' : 'studio-chip-plum'"
        >
          {{ mcpAudit.server.passed ? t('sovereignty.auditPass') : t('sovereignty.auditFail') }}
        </span>
      </div>
      <p class="text-xs text-[var(--studio-muted)]">{{ t('sovereignty.mcpSubtitle') }}</p>
      <div v-if="mcpTools.length" class="grid gap-2 sm:grid-cols-2">
        <div v-for="tool in mcpTools" :key="tool.name" class="studio-card-soft p-3 space-y-1">
          <div class="flex items-center justify-between gap-2">
            <span class="font-mono text-xs font-semibold text-[var(--studio-ink)]">{{ tool.name }}</span>
            <span class="studio-chip" :class="tool.access === 'read_only' ? 'studio-chip-pine' : 'studio-chip-gold'">
              {{ tool.access }}
            </span>
          </div>
          <p class="text-xs text-[var(--studio-muted)]">{{ tool.description }}</p>
        </div>
      </div>
      <div v-if="mcpAudit" class="text-xs text-[var(--studio-ink-soft)]">
        {{ t('sovereignty.clientGuard', {
          trust: mcpAudit.client.forced_trust_class,
          layer: mcpAudit.client.forced_layer,
        }) }}
      </div>
    </section>

    <!-- Portable Archive Export -->
    <section class="studio-card p-5 space-y-3">
      <div class="flex items-center gap-2">
        <AppIcon name="Database" size="sm" variant="cyan" />
        <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('sovereignty.archiveTitle') }}</h2>
      </div>
      <p class="text-xs text-[var(--studio-muted)]">{{ t('sovereignty.archiveSubtitle') }}</p>
      <div class="flex flex-wrap gap-2">
        <button
          type="button"
          class="studio-btn studio-btn-primary studio-btn-sm"
          :disabled="isExporting"
          @click="handleExportArchive"
        >
          <AppIcon name="Download" size="xs" variant="white" />
          <span>{{ t('sovereignty.exportBtn') }}</span>
        </button>
        <button
          v-if="archiveResult"
          type="button"
          class="studio-btn studio-btn-line studio-btn-sm"
          @click="handleDownloadArchive"
        >
          <span>{{ t('sovereignty.downloadBtn') }}</span>
        </button>
      </div>
      <div v-if="archiveResult" class="studio-card-soft p-3 text-xs space-y-1">
        <div class="flex flex-wrap items-center gap-2">
          <span class="studio-chip" :class="archiveResult.verification.valid ? 'studio-chip-pine' : 'studio-chip-plum'">
            {{ archiveResult.verification.valid ? t('sovereignty.checksumValid') : t('sovereignty.checksumInvalid') }}
          </span>
          <span class="text-[var(--studio-ink-soft)]">
            {{ t('sovereignty.fileCount', { count: archiveResult.archive.manifest.file_count }) }}
          </span>
        </div>
      </div>
    </section>

    <!-- Portable Archive Restore -->
    <section class="studio-card p-5 space-y-3">
      <div class="flex items-center gap-2">
        <AppIcon name="Upload" size="sm" variant="cyan" />
        <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('sovereignty.restoreTitle') }}</h2>
      </div>
      <p class="text-xs text-[var(--studio-muted)]">{{ t('sovereignty.restoreSubtitle') }}</p>
      <input
        ref="archiveFileInput"
        type="file"
        accept="application/json,.json"
        class="hidden"
        data-test="archive-file-input"
        @change="handleArchiveFile"
      />
      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          class="studio-btn studio-btn-line studio-btn-sm"
          :disabled="isRestoring"
          @click="triggerArchivePick"
        >
          <AppIcon name="Upload" size="xs" variant="muted" />
          <span>{{ t('sovereignty.restorePickBtn') }}</span>
        </button>
        <span v-if="restoreFileName" class="text-xs text-[var(--studio-muted)]">{{ restoreFileName }}</span>
      </div>
      <div v-if="restorePreview" class="studio-card-soft p-3 text-xs space-y-2" data-test="archive-restore-preview">
        <div class="font-semibold text-[var(--studio-ink)]">{{ t('sovereignty.restorePreviewTitle') }}</div>
        <div class="flex flex-wrap gap-1.5">
          <span class="studio-chip">{{ t('sovereignty.restoreChannels', { count: restorePreview.channels.restored }) }}</span>
          <span class="studio-chip">{{ t('sovereignty.restoreCaptures', { count: restorePreview.captures.restored }) }}</span>
          <span class="studio-chip">{{ t('sovereignty.restoreAssets', { count: restorePreview.canonical_assets.restored }) }}</span>
          <span class="studio-chip">{{ t('sovereignty.restoreRuns', { count: restorePreview.distribution_runs.restored }) }}</span>
          <span class="studio-chip">{{ t('sovereignty.restoreRevisions', { count: restorePreview.model_revisions.restored }) }}</span>
          <span class="studio-chip">{{ t('sovereignty.restoreDecisions', { count: restorePreview.decisions.restored }) }}</span>
          <span class="studio-chip">{{ t('sovereignty.restoreSnapshots', { count: restorePreview.scorecard_snapshots.restored }) }}</span>
          <span class="studio-chip">{{ t('sovereignty.restoreReviews', { count: restorePreview.periodic_reviews.restored }) }}</span>
        </div>
        <p class="text-[var(--studio-muted)]">{{ t('sovereignty.restoreDryRunHint') }}</p>
        <button
          type="button"
          class="studio-btn studio-btn-primary studio-btn-sm"
          :disabled="isRestoring"
          data-test="archive-restore-confirm"
          @click="handleConfirmRestore"
        >
          <AppIcon name="Check" size="xs" variant="white" />
          <span>{{ t('sovereignty.restoreConfirmBtn') }}</span>
        </button>
      </div>
      <div v-if="restoreResult" class="studio-card-soft p-3 text-xs space-y-1" data-test="archive-restore-result">
        <span class="studio-chip studio-chip-pine">{{ t('sovereignty.restoreDoneChip') }}</span>
        <div class="text-[var(--studio-muted)]">
          {{ t('sovereignty.restoreSummary', {
            captures: restoreResult.captures.restored,
            assets: restoreResult.canonical_assets.restored,
            revisions: restoreResult.model_revisions.restored,
          }) }}
        </div>
        <div v-if="restoreResult.warnings.length" class="text-[var(--studio-muted)]">
          {{ restoreResult.warnings.join('; ') }}
        </div>
      </div>
    </section>

    <!-- Graded Erasure -->
    <section class="studio-card p-5 space-y-4">
      <div class="flex items-center gap-2">
        <AppIcon name="Trash2" size="sm" variant="peach" />
        <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('sovereignty.erasureTitle') }}</h2>
      </div>
      <p class="text-xs text-[var(--studio-muted)]">{{ t('sovereignty.erasureSubtitle') }}</p>

      <div v-if="channels.length" class="space-y-2">
        <div v-for="ch in channels" :key="ch.channel_id" class="studio-card-soft flex flex-wrap items-center justify-between gap-2 p-3 text-xs">
          <div class="flex items-center gap-2">
            <span class="studio-chip studio-chip-accent">{{ ch.platform }}</span>
            <span class="font-medium text-[var(--studio-ink)]">{{ ch.display_name }}</span>
          </div>
          <button
            type="button"
            class="studio-btn studio-btn-line studio-btn-sm"
            :disabled="isErasing"
            @click="handleEraseChannel(ch.channel_id)"
          >
            {{ t('sovereignty.eraseChannelBtn') }}
          </button>
        </div>
      </div>

      <div class="studio-card-soft p-4 space-y-2">
        <div class="text-xs font-semibold text-[var(--studio-ink)]">{{ t('sovereignty.fullEraseLabel') }}</div>
        <p class="text-xs text-[var(--studio-muted)]">
          {{ t('sovereignty.confirmHint', { id: identity?.person_id || '—' }) }}
        </p>
        <div class="flex flex-wrap gap-2">
          <input v-model="confirmPersonId" class="sov-input flex-1 min-w-[220px]" :placeholder="identity?.person_id || 'person_id'" />
          <button
            type="button"
            class="studio-btn studio-btn-primary studio-btn-sm"
            :disabled="isErasing || !identity || confirmPersonId.trim() !== identity.person_id"
            @click="handleErasePerson"
          >
            {{ t('sovereignty.erasePersonBtn') }}
          </button>
        </div>
      </div>

      <div v-if="erasureResult" class="studio-card-soft p-3 text-xs space-y-1">
        <span class="studio-chip" :class="erasureResult.complete ? 'studio-chip-pine' : 'studio-chip-gold'">
          {{ erasureResult.complete ? t('sovereignty.erasureComplete') : t('sovereignty.erasurePartial') }}
        </span>
        <div v-if="erasureResult.warnings.length" class="text-[var(--studio-muted)]">
          {{ erasureResult.warnings.join('; ') }}
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.sov-input {
  border: 1px solid var(--studio-line-strong);
  border-radius: 12px;
  background: var(--studio-surface);
  color: var(--studio-ink);
  padding: 0.45rem 0.7rem;
  font-size: 0.82rem;
}
</style>
