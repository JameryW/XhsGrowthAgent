<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { useToastStore } from '@/stores'
import {
  createCanonicalAssetFromCapture,
  createCapture,
  deleteCapture,
  distillCapture,
  listCaptures,
  type CaptureItem,
  type CaptureSourceKind,
  type CaptureStatus,
} from '@/api/captures'
import type { EvidenceProposal } from '@/api/creatorAgent'

const props = defineProps<{
  accountId: string
  adoptingId?: string | null
}>()

const emit = defineEmits<{
  (e: 'copy-proposal', proposal: EvidenceProposal): void
  (e: 'adopt-proposal', captureId: string): void
  (e: 'asset-created', assetId: string): void
}>()

const { t } = useI18n()
const toastStore = useToastStore()

const items = ref<CaptureItem[]>([])
const statusFilter = ref<'all' | CaptureStatus>('all')
const isLoading = ref(false)
const isSaving = ref(false)
const distillingId = ref<string | null>(null)
const creatingAssetId = ref<string | null>(null)
const lastProposals = ref<Record<string, EvidenceProposal>>({})

const newTitle = ref('')
const newContent = ref('')
const newSourceKind = ref<CaptureSourceKind>('note')
const newTagsText = ref('')
const newSourceRef = ref('')

const sourceKinds: CaptureSourceKind[] = ['note', 'reflection', 'url', 'conversation', 'code', 'rss']

const filteredItems = computed(() =>
  statusFilter.value === 'all'
    ? items.value
    : items.value.filter(it => it.status === statusFilter.value),
)

async function loadItems() {
  isLoading.value = true
  try {
    items.value = await listCaptures({ limit: 100 })
  } finally {
    isLoading.value = false
  }
}

async function handleCreate() {
  if (!newContent.value.trim()) return
  isSaving.value = true
  try {
    const tags = newTagsText.value.split(/[,，]/).map(s => s.trim()).filter(Boolean)
    await createCapture({
      title: newTitle.value.trim(),
      content: newContent.value.trim(),
      source_kind: newSourceKind.value,
      source_ref: newSourceRef.value.trim(),
      tags,
      account_id: props.accountId,
    })
    newTitle.value = ''
    newContent.value = ''
    newTagsText.value = ''
    newSourceRef.value = ''
    toastStore.success(t('capture.createdToast'))
    await loadItems()
  } finally {
    isSaving.value = false
  }
}

async function handleDistill(item: CaptureItem) {
  distillingId.value = item.capture_id
  try {
    const res = await distillCapture(item.capture_id)
    lastProposals.value[item.capture_id] = res.proposal
    toastStore.success(t('capture.distilledToast'))
    await loadItems()
  } finally {
    distillingId.value = null
  }
}

async function handleDelete(item: CaptureItem) {
  await deleteCapture(item.capture_id)
  toastStore.success(t('capture.deletedToast'))
  await loadItems()
}

function handleCopyProposal(item: CaptureItem) {
  const existing = lastProposals.value[item.capture_id]
  if (existing) {
    emit('copy-proposal', existing)
    return
  }
  const thesis = item.distilled_card?.thesis || item.title || item.content.slice(0, 120)
  emit('copy-proposal', {
    proposal_id: `capprop_${item.capture_id}`,
    evidence: {
      evidence_id: `ev_cap_${item.capture_id}`,
      source_kind: 'creator_content',
      source_ref: `capture://${item.source_kind}/${item.capture_id}`,
      claim: thesis,
      observed_at: item.updated_at || item.created_at,
      confidence: item.trust_class === 'external_document' ? 0.45 : 0.6,
    },
    draft_preference: null,
  })
}

function handleAdoptProposal(item: CaptureItem) {
  if (!props.accountId || props.adoptingId === item.capture_id) return
  emit('adopt-proposal', item.capture_id)
}

async function handleCreateAsset(item: CaptureItem) {
  creatingAssetId.value = item.capture_id
  try {
    const asset = await createCanonicalAssetFromCapture(item.capture_id)
    toastStore.success(t('capture.assetCreatedToast'))
    emit('asset-created', asset.asset_id)
  } finally {
    creatingAssetId.value = null
  }
}

onMounted(() => {
  void loadItems()
})
</script>

<template>
  <div class="space-y-4">
    <div class="studio-card p-5 space-y-3">
      <div>
        <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('capture.title') }}</h2>
        <p class="text-xs text-[var(--studio-muted)]">{{ t('capture.subtitle') }}</p>
      </div>
      <div class="grid gap-2.5 sm:grid-cols-2">
        <input v-model="newTitle" class="cap-input" :placeholder="t('capture.titlePlaceholder')" />
        <input v-model="newSourceRef" class="cap-input" :placeholder="t('capture.sourceRefPlaceholder')" />
      </div>
      <textarea v-model="newContent" rows="3" class="cap-input" :placeholder="t('capture.contentPlaceholder')" />
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-1.5">
          <button
            v-for="k in sourceKinds"
            :key="k"
            type="button"
            class="studio-chip"
            :class="newSourceKind === k ? 'studio-chip-accent' : ''"
            @click="newSourceKind = k"
          >
            {{ k }}
          </button>
          <input v-model="newTagsText" class="cap-input !w-44" :placeholder="t('capture.tagsPlaceholder')" />
        </div>
        <button
          type="button"
          class="studio-btn studio-btn-primary studio-btn-sm"
          :disabled="isSaving || !newContent.trim()"
          @click="handleCreate"
        >
          <AppIcon name="Plus" size="xs" variant="white" />
          <span>{{ t('capture.saveBtn') }}</span>
        </button>
      </div>
    </div>

    <div class="flex flex-wrap items-center gap-2">
      <button
        v-for="st in (['all', 'inbox', 'distilled'] as const)"
        :key="st"
        type="button"
        class="studio-btn studio-btn-sm"
        :class="statusFilter === st ? 'studio-btn-primary' : 'studio-btn-line'"
        @click="statusFilter = st"
      >
        {{ t(`capture.filter.${st}`) }}
      </button>
    </div>

    <div v-if="!filteredItems.length" class="studio-card p-8 text-center text-sm text-[var(--studio-muted)]">
      {{ isLoading ? t('common.loading') : t('capture.empty') }}
    </div>

    <div v-for="item in filteredItems" :key="item.capture_id" class="studio-card p-4 space-y-2.5">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-2">
          <span class="studio-chip studio-chip-accent">{{ item.source_kind }}</span>
          <span class="studio-chip" :class="item.status === 'distilled' ? 'studio-chip-pine' : 'studio-chip-gold'">
            {{ item.status }}
          </span>
          <span class="studio-chip">{{ item.trust_class }}</span>
        </div>
        <button type="button" class="studio-btn studio-btn-quiet studio-btn-sm" @click="handleDelete(item)">
          <AppIcon name="Trash2" size="xs" variant="muted" />
        </button>
      </div>
      <div class="text-sm font-semibold text-[var(--studio-ink)]">{{ item.title }}</div>
      <p class="text-sm text-[var(--studio-ink-soft)] whitespace-pre-wrap">{{ item.content }}</p>
      <div v-if="item.distilled_card" class="studio-card-soft p-3 space-y-1 text-xs">
        <div class="font-semibold text-[var(--studio-pine-ink)]">{{ t('capture.distilledCardTitle') }}</div>
        <div class="text-[var(--studio-ink)]">{{ item.distilled_card.thesis }}</div>
        <div v-if="item.distilled_card.reusable_frames.length" class="text-[var(--studio-muted)]">
          {{ item.distilled_card.reusable_frames.join(' · ') }}
        </div>
      </div>
      <div class="flex flex-wrap gap-2">
        <button
          type="button"
          class="studio-btn studio-btn-pine studio-btn-sm"
          :disabled="distillingId === item.capture_id"
          @click="handleDistill(item)"
        >
          <AppIcon name="Sparkles" size="xs" variant="white" />
          <span>{{ t('capture.distillBtn') }}</span>
        </button>
        <button
          v-if="item.status === 'distilled'"
          type="button"
          class="studio-btn studio-btn-line studio-btn-sm"
          @click="handleCopyProposal(item)"
        >
          <AppIcon name="Copy" size="xs" variant="muted" />
          <span>{{ t('brain.proposals.copyToDraft') }}</span>
        </button>
        <button
          v-if="item.status === 'distilled'"
          type="button"
          class="studio-btn studio-btn-primary studio-btn-sm"
          :disabled="!accountId || adoptingId === item.capture_id"
          @click="handleAdoptProposal(item)"
        >
          <AppIcon name="Check" size="xs" variant="white" />
          <span>{{ adoptingId === item.capture_id ? t('capture.adoptingBtn') : t('capture.adoptBtn') }}</span>
        </button>
        <button
          v-if="item.status === 'distilled'"
          type="button"
          class="studio-btn studio-btn-line studio-btn-sm"
          :disabled="creatingAssetId === item.capture_id"
          @click="handleCreateAsset(item)"
        >
          <AppIcon name="Sparkles" size="xs" variant="muted" />
          <span>{{ creatingAssetId === item.capture_id ? t('capture.creatingAssetBtn') : t('capture.createAssetBtn') }}</span>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cap-input {
  width: 100%;
  border: 1px solid var(--studio-line-strong);
  border-radius: 12px;
  background: var(--studio-surface-soft);
  color: var(--studio-ink);
  padding: 0.55rem 0.75rem;
  font-size: 0.84rem;
}

.cap-input:focus {
  outline: none;
  border-color: var(--studio-accent);
  box-shadow: 0 0 0 3px rgba(var(--studio-accent-rgb), 0.14);
}
</style>
