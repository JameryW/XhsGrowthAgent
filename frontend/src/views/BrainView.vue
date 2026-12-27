<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import CaptureInboxPanel from '@/components/CaptureInboxPanel.vue'
import PageHeader from '@/components/PageHeader.vue'
import { useAccountsStore, useToastStore } from '@/stores'
import {
  getCreatorModel,
  listEvidence,
  listEvidenceProposals,
  listLearningSignals,
  listModelRevisions,
  reviewLearningSignal,
  saveCreatorModel,
  type CreatorModel,
  type CreatorModelDefinition,
  type DecisionPolicy,
  type Evidence,
  type EvidenceGraphEntry,
  type EvidenceProposal,
  type GrowthGoal,
  type KnowledgeClaim,
  type LearningSignal,
  type ModelRevision,
  type Preference,
  type SkillNode,
  type ValueBoundary,
} from '@/api/creatorAgent'
import { adoptCaptureProposal } from '@/api/captures'

const { t } = useI18n()
const accountsStore = useAccountsStore()
const toastStore = useToastStore()

type BrainTab = 'model' | 'captures' | 'revisions' | 'signals' | 'evidence'

const activeTab = ref<BrainTab>('model')
const selectedAccountId = ref<string>('')
const isLoading = ref(false)
const isSaving = ref(false)
const modelMissing = ref(false)
const errorMessage = ref<string | null>(null)
const conflictMessage = ref<string | null>(null)

const currentModel = ref<CreatorModel | null>(null)
const revisions = ref<ModelRevision[]>([])
const selectedRevision = ref<ModelRevision | null>(null)
const signals = ref<LearningSignal[]>([])
const signalFilter = ref<'all' | 'pending_review'>('pending_review')
const evidenceEntries = ref<EvidenceGraphEntry[]>([])
const proposals = ref<EvidenceProposal[]>([])
const adoptingCaptureId = ref<string | null>(null)

const reviewNotes = ref<Record<string, string>>({})
const reviewingSignalId = ref<string | null>(null)

// Editable draft copy of PersonalModel
const draftIdentitySummary = ref('')
const draftDomainsText = ref('')
const draftEvidence = ref<Evidence[]>([])
const draftPreferences = ref<Preference[]>([])
const draftKnowledge = ref<KnowledgeClaim[]>([])
const draftPolicies = ref<DecisionPolicy[]>([])
const draftBoundaries = ref<ValueBoundary[]>([])
const draftGoals = ref<GrowthGoal[]>([])
const draftSkills = ref<SkillNode[]>([])

// Quick-add forms inside model editor
const newEvidenceClaim = ref('')
const newEvidenceRef = ref('')
const newPrefLabel = ref('')
const newPrefStance = ref<'prefer' | 'avoid' | 'require'>('prefer')
const newPrefTags = ref('')
const newPrefRationale = ref('')
const newClaimStatement = ref('')
const newPolicyLabel = ref('')
const newPolicyRationale = ref('')
const newBoundaryPrinciple = ref('')
const newGoalTitle = ref('')
const newGoalTarget = ref('')
const newSkillName = ref('')

const tabs = computed<{ id: BrainTab; icon: string; label: string; count?: number }[]>(() => [
  { id: 'model', icon: 'Brain', label: t('brain.tabs.model') },
  { id: 'captures', icon: 'Inbox', label: t('brain.tabs.captures') },
  { id: 'revisions', icon: 'History', label: t('brain.tabs.revisions'), count: revisions.value.length || undefined },
  {
    id: 'signals',
    icon: 'Sparkles',
    label: t('brain.tabs.signals'),
    count: signals.value.filter(s => s.status === 'pending_review').length || undefined,
  },
  {
    id: 'evidence',
    icon: 'GitBranch',
    label: t('brain.tabs.evidence'),
    count: proposals.value.length || undefined,
  },
])

const filteredSignals = computed(() =>
  signalFilter.value === 'pending_review'
    ? signals.value.filter(s => s.status === 'pending_review')
    : signals.value,
)

const activeAccountName = computed(
  () => accountsStore.accounts.find(a => a.id === selectedAccountId.value)?.name || selectedAccountId.value,
)

function hydrateDraft(model: CreatorModel | null) {
  if (!model) {
    draftIdentitySummary.value = ''
    draftDomainsText.value = ''
    draftEvidence.value = []
    draftPreferences.value = []
    draftKnowledge.value = []
    draftPolicies.value = []
    draftBoundaries.value = []
    draftGoals.value = []
    draftSkills.value = []
    return
  }
  draftIdentitySummary.value = model.identity_summary
  draftDomainsText.value = model.domains.join(', ')
  draftEvidence.value = model.evidence.map(e => ({ ...e }))
  draftPreferences.value = model.preferences.map(p => ({ ...p, tags: [...p.tags], evidence_ids: [...p.evidence_ids] }))
  draftKnowledge.value = model.knowledge.map(k => ({ ...k, evidence_ids: [...k.evidence_ids] }))
  draftPolicies.value = model.policies.map(p => ({
    ...p,
    preferred_tags: [...p.preferred_tags],
    excluded_tags: [...p.excluded_tags],
    evidence_ids: [...p.evidence_ids],
  }))
  draftBoundaries.value = (model.values_and_boundaries || []).map(b => ({ ...b, evidence_ids: [...b.evidence_ids] }))
  draftGoals.value = (model.growth_goals || []).map(g => ({ ...g }))
  draftSkills.value = (model.skill_graph || []).map(s => ({
    ...s,
    signature_works: [...s.signature_works],
    blind_spots: [...s.blind_spots],
  }))
}

function buildDefinitionFromDraft(): CreatorModelDefinition {
  const domains = draftDomainsText.value
    .split(/[,，]/)
    .map(d => d.trim())
    .filter(Boolean)

  return {
    identity_summary: draftIdentitySummary.value.trim(),
    domains,
    evidence: draftEvidence.value,
    preferences: draftPreferences.value,
    knowledge: draftKnowledge.value,
    policies: draftPolicies.value,
    values_and_boundaries: draftBoundaries.value,
    growth_goals: draftGoals.value,
    skill_graph: draftSkills.value,
  }
}

async function loadAll() {
  const accountId = selectedAccountId.value
  if (!accountId) return
  isLoading.value = true
  errorMessage.value = null
  conflictMessage.value = null
  modelMissing.value = false
  try {
    const [modelRes, revRes, sigRes, evRes, propRes] = await Promise.allSettled([
      getCreatorModel(accountId),
      listModelRevisions(accountId, 50),
      listLearningSignals(accountId),
      listEvidence(accountId),
      listEvidenceProposals(accountId, 50),
    ])

    if (modelRes.status === 'fulfilled') {
      currentModel.value = modelRes.value
      hydrateDraft(modelRes.value)
    } else {
      const code = (modelRes.reason as { code?: string } | undefined)?.code
      if (code === 'ERROR_CREATOR_MODEL_NOT_FOUND') {
        currentModel.value = null
        modelMissing.value = true
        hydrateDraft(null)
      } else {
        errorMessage.value = (modelRes.reason as Error)?.message || t('brain.errors.loadFailed')
      }
    }

    revisions.value = revRes.status === 'fulfilled' ? revRes.value.items : []
    selectedRevision.value = revisions.value[0] || null
    signals.value = sigRes.status === 'fulfilled' ? sigRes.value : []
    evidenceEntries.value = evRes.status === 'fulfilled' ? evRes.value : []
    proposals.value = propRes.status === 'fulfilled' ? propRes.value.items : []
  } finally {
    isLoading.value = false
  }
}

function initStarterModel() {
  const starterEvidenceId = `ev_init_${Date.now()}`
  modelMissing.value = false
  draftIdentitySummary.value = t('brain.editor.starterSummary', { name: activeAccountName.value })
  draftDomainsText.value = ''
  draftEvidence.value = [
    {
      evidence_id: starterEvidenceId,
      source_kind: 'creator_model',
      source_ref: 'brain://initial-statement',
      claim: t('brain.editor.starterEvidenceClaim'),
      observed_at: new Date().toISOString(),
      confidence: 0.9,
    },
  ]
  draftPreferences.value = []
  draftKnowledge.value = []
  draftPolicies.value = []
}

function addEvidenceItem() {
  if (!newEvidenceClaim.value.trim()) return
  const id = `ev_${Date.now().toString(36)}`
  draftEvidence.value.push({
    evidence_id: id,
    source_kind: 'creator_model',
    source_ref: newEvidenceRef.value.trim() || `brain://note/${id}`,
    claim: newEvidenceClaim.value.trim(),
    observed_at: new Date().toISOString(),
    confidence: 0.85,
  })
  newEvidenceClaim.value = ''
  newEvidenceRef.value = ''
}

function removeEvidenceItem(evidenceId: string) {
  draftEvidence.value = draftEvidence.value.filter(e => e.evidence_id !== evidenceId)
}

function addPreferenceItem() {
  if (!newPrefLabel.value.trim()) return
  if (draftEvidence.value.length === 0) {
    toastStore.warning(t('brain.editor.needEvidenceFirst'))
    return
  }
  draftPreferences.value.push({
    preference_id: `pref_${Date.now().toString(36)}`,
    label: newPrefLabel.value.trim(),
    stance: newPrefStance.value,
    strength: 0.8,
    tags: newPrefTags.value.split(/[,，]/).map(x => x.trim()).filter(Boolean),
    applies_when: {},
    rationale: newPrefRationale.value.trim() || newPrefLabel.value.trim(),
    evidence_ids: [draftEvidence.value[0].evidence_id],
  })
  newPrefLabel.value = ''
  newPrefTags.value = ''
  newPrefRationale.value = ''
}

function removePreferenceItem(id: string) {
  draftPreferences.value = draftPreferences.value.filter(p => p.preference_id !== id)
}

function addKnowledgeItem() {
  if (!newClaimStatement.value.trim()) return
  if (draftEvidence.value.length === 0) {
    toastStore.warning(t('brain.editor.needEvidenceFirst'))
    return
  }
  draftKnowledge.value.push({
    claim_id: `claim_${Date.now().toString(36)}`,
    statement: newClaimStatement.value.trim(),
    confidence: 0.85,
    evidence_ids: [draftEvidence.value[0].evidence_id],
  })
  newClaimStatement.value = ''
}

function removeKnowledgeItem(id: string) {
  draftKnowledge.value = draftKnowledge.value.filter(k => k.claim_id !== id)
}

function addPolicyItem() {
  if (!newPolicyLabel.value.trim()) return
  if (draftEvidence.value.length === 0) {
    toastStore.warning(t('brain.editor.needEvidenceFirst'))
    return
  }
  draftPolicies.value.push({
    policy_id: `pol_${Date.now().toString(36)}`,
    label: newPolicyLabel.value.trim(),
    applies_when: {},
    signal_weights: {},
    preferred_tags: [],
    excluded_tags: [],
    rationale: newPolicyRationale.value.trim() || newPolicyLabel.value.trim(),
    evidence_ids: [draftEvidence.value[0].evidence_id],
  })
  newPolicyLabel.value = ''
  newPolicyRationale.value = ''
}

function removePolicyItem(id: string) {
  draftPolicies.value = draftPolicies.value.filter(p => p.policy_id !== id)
}

function addBoundaryItem() {
  if (!newBoundaryPrinciple.value.trim()) return
  draftBoundaries.value.push({
    boundary_id: `bnd_${Date.now().toString(36)}`,
    principle: newBoundaryPrinciple.value.trim(),
    category: 'editorial',
    non_negotiable: true,
    rationale: '',
    evidence_ids: [],
  })
  newBoundaryPrinciple.value = ''
}

function removeBoundaryItem(id: string) {
  draftBoundaries.value = draftBoundaries.value.filter(b => b.boundary_id !== id)
}

function addGoalItem() {
  if (!newGoalTitle.value.trim()) return
  draftGoals.value.push({
    goal_id: `goal_${Date.now().toString(36)}`,
    title: newGoalTitle.value.trim(),
    horizon: 'quarterly',
    target_audience: '',
    metric_target: newGoalTarget.value.trim(),
    cadence: 'weekly',
    status: 'active',
  })
  newGoalTitle.value = ''
  newGoalTarget.value = ''
}

function removeGoalItem(id: string) {
  draftGoals.value = draftGoals.value.filter(g => g.goal_id !== id)
}

function addSkillItem() {
  if (!newSkillName.value.trim()) return
  draftSkills.value.push({
    skill_id: `skill_${Date.now().toString(36)}`,
    name: newSkillName.value.trim(),
    domain: '',
    proficiency: 0.6,
    signature_works: [],
    blind_spots: [],
  })
  newSkillName.value = ''
}

function removeSkillItem(id: string) {
  draftSkills.value = draftSkills.value.filter(s => s.skill_id !== id)
}

function copyProposalToDraft(proposal: EvidenceProposal) {
  const exists = draftEvidence.value.some(e => e.evidence_id === proposal.evidence.evidence_id)
  if (!exists) {
    draftEvidence.value.push({ ...proposal.evidence })
  }
  if (
    proposal.draft_preference
    && !draftPreferences.value.some(p => p.preference_id === proposal.draft_preference!.preference_id)
  ) {
    draftPreferences.value.push({
      ...proposal.draft_preference,
      tags: [...proposal.draft_preference.tags],
      evidence_ids: [...proposal.draft_preference.evidence_ids],
    })
  }
  modelMissing.value = false
  activeTab.value = 'model'
  toastStore.success(t('brain.proposals.copiedToDraft'))
}

async function handleSaveModel() {
  if (!selectedAccountId.value) return
  if (!draftIdentitySummary.value.trim()) {
    toastStore.warning(t('brain.editor.summaryRequired'))
    return
  }
  isSaving.value = true
  conflictMessage.value = null
  try {
    const expectedRevision = currentModel.value?.revision ?? 0
    const saved = await saveCreatorModel(
      selectedAccountId.value,
      buildDefinitionFromDraft(),
      expectedRevision,
    )
    currentModel.value = saved
    modelMissing.value = false
    hydrateDraft(saved)
    toastStore.success(t('brain.editor.savedSuccess', { rev: saved.revision }))
    await loadAll()
  } catch (err: unknown) {
    const apiErr = err as { code?: string; message?: string }
    if (apiErr?.code === 'ERROR_CREATOR_MODEL_REVISION_CONFLICT') {
      conflictMessage.value = t('brain.errors.revisionConflict')
    } else {
      errorMessage.value = apiErr?.message || t('brain.errors.saveFailed')
    }
  } finally {
    isSaving.value = false
  }
}

async function handleAdoptProposal(captureId: string) {
  if (!selectedAccountId.value) return
  if (!currentModel.value) {
    toastStore.warning(t('capture.adoptNeedsModel'))
    return
  }
  adoptingCaptureId.value = captureId
  conflictMessage.value = null
  try {
    const result = await adoptCaptureProposal(
      captureId,
      selectedAccountId.value,
      currentModel.value.revision,
    )
    if (result.adopted) {
      toastStore.success(t('capture.adoptSuccess', { rev: result.revision }))
    } else {
      toastStore.success(t('capture.adoptAlready'))
    }
    await loadAll()
  } catch (err: unknown) {
    const apiErr = err as { code?: string; message?: string }
    if (apiErr?.code === 'ERROR_CREATOR_MODEL_REVISION_CONFLICT') {
      conflictMessage.value = t('brain.errors.revisionConflict')
    } else {
      toastStore.error(apiErr?.message || t('capture.adoptFailed'))
    }
  } finally {
    adoptingCaptureId.value = null
  }
}

async function handleReviewSignal(signal: LearningSignal, disposition: 'approved' | 'dismissed') {
  if (!selectedAccountId.value) return
  reviewingSignalId.value = signal.signal_id
  try {
    const note = (reviewNotes.value[signal.signal_id] || '').trim()
    if (disposition === 'approved') {
      const def = buildDefinitionFromDraft()
      if (!def.identity_summary) {
        toastStore.warning(t('brain.editor.summaryRequired'))
        return
      }
      await reviewLearningSignal(selectedAccountId.value, signal.signal_id, {
        disposition: 'approved',
        review_note: note,
        expected_revision: currentModel.value?.revision ?? 0,
        model: def,
      })
      toastStore.success(t('brain.signals.approvedToast'))
    } else {
      await reviewLearningSignal(selectedAccountId.value, signal.signal_id, {
        disposition: 'dismissed',
        review_note: note,
      })
      toastStore.success(t('brain.signals.dismissedToast'))
    }
    await loadAll()
  } finally {
    reviewingSignalId.value = null
  }
}

function formatTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString()
}

watch(selectedAccountId, (next, prev) => {
  if (next && next !== prev) void loadAll()
})

onMounted(async () => {
  if (accountsStore.accounts.length === 0) {
    await accountsStore.fetchAccounts()
  }
  selectedAccountId.value = accountsStore.activeAccountId || accountsStore.accounts[0]?.id || ''
  if (selectedAccountId.value) {
    await loadAll()
  }
})
</script>

<template>
  <div class="app-page-content space-y-5">
    <PageHeader
      :title="t('brain.title')"
      :description="t('brain.subtitle')"
      :eyebrow="t('brain.eyebrow')"
      icon="Brain"
      tone="cyan"
    >
      <template #actions>
        <div class="flex flex-wrap items-center gap-2">
          <select
            v-if="accountsStore.accounts.length > 0"
            v-model="selectedAccountId"
            class="brain-select"
            :aria-label="t('nav.activeAccount')"
          >
            <option v-for="acc in accountsStore.accounts" :key="acc.id" :value="acc.id">
              {{ acc.name }}
            </option>
          </select>
          <button
            type="button"
            class="studio-btn studio-btn-line studio-btn-sm"
            :disabled="isLoading || !selectedAccountId"
            @click="loadAll"
          >
            <AppIcon name="RefreshCw" size="xs" :variant="isLoading ? 'cyan' : 'muted'" :animate="isLoading" />
            <span>{{ t('brain.actions.refresh') }}</span>
          </button>
        </div>
      </template>
    </PageHeader>

    <div v-if="!selectedAccountId" class="studio-card p-8 text-center">
      <AppIcon name="User" size="lg" variant="muted" class="mx-auto mb-3" />
      <p class="text-sm text-[var(--studio-muted)]">{{ t('brain.empty.noAccount') }}</p>
    </div>

    <template v-else>
      <!-- Summary strip -->
      <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div class="studio-card-soft p-4">
          <div class="text-xs font-medium text-[var(--studio-muted)]">{{ t('brain.stats.revision') }}</div>
          <div class="mt-1 text-2xl font-semibold text-[var(--studio-ink)]">
            {{ currentModel ? `v${currentModel.revision}` : '—' }}
          </div>
        </div>
        <div class="studio-card-soft p-4">
          <div class="text-xs font-medium text-[var(--studio-muted)]">{{ t('brain.stats.evidence') }}</div>
          <div class="mt-1 text-2xl font-semibold text-[var(--studio-ink)]">{{ draftEvidence.length }}</div>
        </div>
        <div class="studio-card-soft p-4">
          <div class="text-xs font-medium text-[var(--studio-muted)]">{{ t('brain.stats.pendingSignals') }}</div>
          <div class="mt-1 text-2xl font-semibold text-[var(--studio-accent-ink)]">
            {{ signals.filter(s => s.status === 'pending_review').length }}
          </div>
        </div>
        <div class="studio-card-soft p-4">
          <div class="text-xs font-medium text-[var(--studio-muted)]">{{ t('brain.stats.proposals') }}</div>
          <div class="mt-1 text-2xl font-semibold text-[var(--studio-pine-ink)]">{{ proposals.length }}</div>
        </div>
      </div>

      <!-- Tab switcher -->
      <div class="brain-tabs" role="tablist" :aria-label="t('brain.title')">
        <button
          v-for="tab in tabs"
          :key="tab.id"
          type="button"
          role="tab"
          :aria-selected="activeTab === tab.id"
          class="brain-tab"
          :class="activeTab === tab.id ? 'brain-tab-active' : ''"
          @click="activeTab = tab.id"
        >
          <AppIcon :name="tab.icon" size="sm" :variant="activeTab === tab.id ? 'white' : 'muted'" />
          <span>{{ tab.label }}</span>
          <span v-if="tab.count" class="brain-tab-count">{{ tab.count }}</span>
        </button>
      </div>

      <div v-if="conflictMessage" class="studio-card border-[var(--studio-gold)] bg-[var(--studio-gold-soft)] p-4">
        <div class="flex flex-wrap items-center justify-between gap-2 text-sm text-[var(--studio-gold-ink)]">
          <span class="flex items-center gap-2">
            <AppIcon name="AlertCircle" size="sm" variant="peach" />
            {{ conflictMessage }}
          </span>
          <button type="button" class="studio-btn studio-btn-line studio-btn-sm" @click="loadAll">
            {{ t('brain.actions.reloadLatest') }}
          </button>
        </div>
      </div>

      <div v-if="errorMessage" class="studio-card border-[var(--studio-plum)] bg-[var(--studio-plum-soft)] p-4 text-sm text-[var(--studio-plum-ink)]">
        {{ errorMessage }}
      </div>

      <!-- TAB: Personal Model -->
      <section v-if="activeTab === 'model'" class="space-y-4">
        <div v-if="modelMissing && !draftIdentitySummary" class="studio-card p-8 text-center space-y-4">
          <AppIcon name="Brain" size="xl" variant="cyan" class="mx-auto" />
          <div>
            <h2 class="text-base font-semibold text-[var(--studio-ink)]">{{ t('brain.editor.uninitializedTitle') }}</h2>
            <p class="mt-1 text-sm text-[var(--studio-muted)]">{{ t('brain.editor.uninitializedDesc') }}</p>
          </div>
          <button type="button" class="studio-btn studio-btn-primary" @click="initStarterModel">
            <AppIcon name="Plus" size="sm" variant="white" />
            <span>{{ t('brain.editor.initializeBtn') }}</span>
          </button>
        </div>

        <template v-else>
          <div class="studio-card p-5 space-y-4">
            <div class="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 class="text-base font-semibold text-[var(--studio-ink)]">{{ t('brain.editor.title') }}</h2>
                <p class="text-xs text-[var(--studio-muted)]">{{ t('brain.editor.immutableNotice') }}</p>
              </div>
              <button
                type="button"
                class="studio-btn studio-btn-primary studio-btn-sm"
                :disabled="isSaving"
                @click="handleSaveModel"
              >
                <AppIcon :name="isSaving ? 'Loader2' : 'Save'" size="xs" variant="white" :animate="isSaving" />
                <span>{{ currentModel ? t('brain.editor.saveNewRevision', { next: currentModel.revision + 1 }) : t('brain.editor.createV1') }}</span>
              </button>
            </div>

            <div class="space-y-3">
              <div>
                <label class="brain-label">{{ t('brain.editor.identitySummary') }}</label>
                <textarea
                  v-model="draftIdentitySummary"
                  rows="3"
                  class="brain-input"
                  :placeholder="t('brain.editor.identitySummaryPlaceholder')"
                />
              </div>
              <div>
                <label class="brain-label">{{ t('brain.editor.domains') }}</label>
                <input
                  v-model="draftDomainsText"
                  type="text"
                  class="brain-input"
                  :placeholder="t('brain.editor.domainsPlaceholder')"
                />
              </div>
            </div>
          </div>

          <!-- Evidence nodes -->
          <div class="studio-card p-5 space-y-3">
            <h3 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('brain.editor.evidenceSection') }}</h3>
            <div v-if="draftEvidence.length" class="space-y-2">
              <div
                v-for="ev in draftEvidence"
                :key="ev.evidence_id"
                class="brain-list-row"
              >
                <div class="min-w-0 flex-1">
                  <div class="text-sm text-[var(--studio-ink)]">{{ ev.claim }}</div>
                  <div class="mt-0.5 text-xs text-[var(--studio-muted)]">
                    {{ ev.evidence_id }} · {{ ev.source_kind }} · {{ ev.source_ref }}
                  </div>
                </div>
                <button
                  type="button"
                  class="studio-btn studio-btn-quiet studio-btn-sm"
                  @click="removeEvidenceItem(ev.evidence_id)"
                >
                  <AppIcon name="Trash2" size="xs" variant="muted" />
                </button>
              </div>
            </div>
            <div class="grid gap-2 sm:grid-cols-[1fr_200px_auto]">
              <input v-model="newEvidenceClaim" class="brain-input" :placeholder="t('brain.editor.addEvidenceClaim')" />
              <input v-model="newEvidenceRef" class="brain-input" :placeholder="t('brain.editor.addEvidenceRef')" />
              <button type="button" class="studio-btn studio-btn-line studio-btn-sm" @click="addEvidenceItem">
                <AppIcon name="Plus" size="xs" variant="muted" />
                <span>{{ t('brain.actions.add') }}</span>
              </button>
            </div>
          </div>

          <!-- Preferences, Knowledge, Policies -->
          <div class="grid gap-4 lg:grid-cols-3">
            <div class="studio-card p-5 space-y-3">
              <h3 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('brain.editor.preferencesSection') }}</h3>
              <div v-for="pref in draftPreferences" :key="pref.preference_id" class="brain-list-row">
                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-2">
                    <span class="studio-chip" :class="pref.stance === 'avoid' ? 'studio-chip-plum' : 'studio-chip-accent'">
                      {{ pref.stance }}
                    </span>
                    <span class="truncate text-sm font-medium text-[var(--studio-ink)]">{{ pref.label }}</span>
                  </div>
                  <p class="mt-1 text-xs text-[var(--studio-muted)]">{{ pref.rationale }}</p>
                </div>
                <button type="button" class="studio-btn studio-btn-quiet studio-btn-sm" @click="removePreferenceItem(pref.preference_id)">
                  <AppIcon name="X" size="xs" variant="muted" />
                </button>
              </div>
              <div class="space-y-2 pt-1">
                <input v-model="newPrefLabel" class="brain-input" :placeholder="t('brain.editor.prefLabel')" />
                <div class="flex gap-2">
                  <select v-model="newPrefStance" class="brain-select flex-1">
                    <option value="prefer">prefer</option>
                    <option value="avoid">avoid</option>
                    <option value="require">require</option>
                  </select>
                  <input v-model="newPrefTags" class="brain-input flex-1" :placeholder="t('brain.editor.prefTags')" />
                </div>
                <input v-model="newPrefRationale" class="brain-input" :placeholder="t('brain.editor.prefRationale')" />
                <button type="button" class="studio-btn studio-btn-line studio-btn-sm w-full" @click="addPreferenceItem">
                  <AppIcon name="Plus" size="xs" variant="muted" />
                  <span>{{ t('brain.editor.addPreference') }}</span>
                </button>
              </div>
            </div>

            <div class="studio-card p-5 space-y-3">
              <h3 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('brain.editor.knowledgeSection') }}</h3>
              <div v-for="claim in draftKnowledge" :key="claim.claim_id" class="brain-list-row">
                <div class="min-w-0 flex-1 text-sm text-[var(--studio-ink)]">{{ claim.statement }}</div>
                <button type="button" class="studio-btn studio-btn-quiet studio-btn-sm" @click="removeKnowledgeItem(claim.claim_id)">
                  <AppIcon name="X" size="xs" variant="muted" />
                </button>
              </div>
              <div class="space-y-2 pt-1">
                <textarea v-model="newClaimStatement" rows="2" class="brain-input" :placeholder="t('brain.editor.claimPlaceholder')" />
                <button type="button" class="studio-btn studio-btn-line studio-btn-sm w-full" @click="addKnowledgeItem">
                  <AppIcon name="Plus" size="xs" variant="muted" />
                  <span>{{ t('brain.editor.addClaim') }}</span>
                </button>
              </div>
            </div>

            <div class="studio-card p-5 space-y-3">
              <h3 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('brain.editor.policiesSection') }}</h3>
              <div v-for="pol in draftPolicies" :key="pol.policy_id" class="brain-list-row">
                <div class="min-w-0 flex-1">
                  <div class="text-sm font-medium text-[var(--studio-ink)]">{{ pol.label }}</div>
                  <p class="mt-0.5 text-xs text-[var(--studio-muted)]">{{ pol.rationale }}</p>
                </div>
                <button type="button" class="studio-btn studio-btn-quiet studio-btn-sm" @click="removePolicyItem(pol.policy_id)">
                  <AppIcon name="X" size="xs" variant="muted" />
                </button>
              </div>
              <div class="space-y-2 pt-1">
                <input v-model="newPolicyLabel" class="brain-input" :placeholder="t('brain.editor.policyLabel')" />
                <input v-model="newPolicyRationale" class="brain-input" :placeholder="t('brain.editor.policyRationale')" />
                <button type="button" class="studio-btn studio-btn-line studio-btn-sm w-full" @click="addPolicyItem">
                  <AppIcon name="Plus" size="xs" variant="muted" />
                  <span>{{ t('brain.editor.addPolicy') }}</span>
                </button>
              </div>
            </div>
          </div>

          <!-- Values & Boundaries, Growth Goals, Skill Graph (M1) -->
          <div class="grid gap-4 lg:grid-cols-3">
            <div class="studio-card p-5 space-y-3">
              <h3 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('brain.editor.boundariesSection') }}</h3>
              <div v-for="b in draftBoundaries" :key="b.boundary_id" class="brain-list-row">
                <div class="min-w-0 flex-1 text-sm text-[var(--studio-ink)]">{{ b.principle }}</div>
                <button type="button" class="studio-btn studio-btn-quiet studio-btn-sm" @click="removeBoundaryItem(b.boundary_id)">
                  <AppIcon name="X" size="xs" variant="muted" />
                </button>
              </div>
              <div class="flex gap-2">
                <input v-model="newBoundaryPrinciple" class="brain-input flex-1" :placeholder="t('brain.editor.boundaryPlaceholder')" />
                <button type="button" class="studio-btn studio-btn-line studio-btn-sm" @click="addBoundaryItem">
                  <AppIcon name="Plus" size="xs" variant="muted" />
                </button>
              </div>
            </div>

            <div class="studio-card p-5 space-y-3">
              <h3 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('brain.editor.goalsSection') }}</h3>
              <div v-for="g in draftGoals" :key="g.goal_id" class="brain-list-row">
                <div class="min-w-0 flex-1">
                  <div class="text-sm font-medium text-[var(--studio-ink)]">{{ g.title }}</div>
                  <div v-if="g.metric_target" class="text-xs text-[var(--studio-muted)]">{{ g.metric_target }}</div>
                </div>
                <button type="button" class="studio-btn studio-btn-quiet studio-btn-sm" @click="removeGoalItem(g.goal_id)">
                  <AppIcon name="X" size="xs" variant="muted" />
                </button>
              </div>
              <div class="space-y-2">
                <input v-model="newGoalTitle" class="brain-input" :placeholder="t('brain.editor.goalTitlePlaceholder')" />
                <div class="flex gap-2">
                  <input v-model="newGoalTarget" class="brain-input flex-1" :placeholder="t('brain.editor.goalTargetPlaceholder')" />
                  <button type="button" class="studio-btn studio-btn-line studio-btn-sm" @click="addGoalItem">
                    <AppIcon name="Plus" size="xs" variant="muted" />
                  </button>
                </div>
              </div>
            </div>

            <div class="studio-card p-5 space-y-3">
              <h3 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('brain.editor.skillsSection') }}</h3>
              <div v-for="s in draftSkills" :key="s.skill_id" class="brain-list-row">
                <div class="min-w-0 flex-1 text-sm text-[var(--studio-ink)]">{{ s.name }}</div>
                <button type="button" class="studio-btn studio-btn-quiet studio-btn-sm" @click="removeSkillItem(s.skill_id)">
                  <AppIcon name="X" size="xs" variant="muted" />
                </button>
              </div>
              <div class="flex gap-2">
                <input v-model="newSkillName" class="brain-input flex-1" :placeholder="t('brain.editor.skillPlaceholder')" />
                <button type="button" class="studio-btn studio-btn-line studio-btn-sm" @click="addSkillItem">
                  <AppIcon name="Plus" size="xs" variant="muted" />
                </button>
              </div>
            </div>
          </div>
        </template>
      </section>

      <!-- TAB: Capture Inbox (M1) -->
      <section v-else-if="activeTab === 'captures'">
        <CaptureInboxPanel
          :account-id="selectedAccountId"
          :adopting-id="adoptingCaptureId"
          @copy-proposal="copyProposalToDraft"
          @adopt-proposal="handleAdoptProposal"
        />
      </section>

      <!-- TAB: Revision History -->
      <section v-else-if="activeTab === 'revisions'" class="grid gap-4 lg:grid-cols-[320px_1fr]">
        <div class="studio-card p-4 space-y-2">
          <h2 class="px-1 text-sm font-semibold text-[var(--studio-ink)]">{{ t('brain.revisions.title') }}</h2>
          <p v-if="!revisions.length" class="p-3 text-sm text-[var(--studio-muted)]">{{ t('brain.revisions.empty') }}</p>
          <button
            v-for="rev in revisions"
            :key="rev.revision"
            type="button"
            class="brain-rev-item"
            :class="selectedRevision?.revision === rev.revision ? 'brain-rev-item-active' : ''"
            @click="selectedRevision = rev"
          >
            <div class="flex items-center justify-between gap-2">
              <span class="studio-chip studio-chip-accent">v{{ rev.revision }}</span>
              <span class="text-xs text-[var(--studio-muted)]">{{ rev.source }}</span>
            </div>
            <div class="mt-1 text-xs text-[var(--studio-muted)]">{{ formatTime(rev.recorded_at) }}</div>
          </button>
        </div>

        <div class="studio-card p-5 space-y-3">
          <template v-if="selectedRevision">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <h3 class="text-base font-semibold text-[var(--studio-ink)]">
                {{ t('brain.revisions.snapshotTitle', { rev: selectedRevision.revision }) }}
              </h3>
              <span class="studio-chip">{{ selectedRevision.source }}</span>
            </div>
            <p class="text-sm text-[var(--studio-ink-soft)]">{{ selectedRevision.model.identity_summary }}</p>
            <div class="flex flex-wrap gap-1.5">
              <span v-for="d in selectedRevision.model.domains" :key="d" class="studio-chip studio-chip-pine">{{ d }}</span>
            </div>
            <div class="grid gap-3 pt-2 sm:grid-cols-3 text-xs text-[var(--studio-muted)]">
              <div class="studio-card-soft p-3">{{ t('brain.editor.preferencesSection') }}: {{ selectedRevision.model.preferences.length }}</div>
              <div class="studio-card-soft p-3">{{ t('brain.editor.knowledgeSection') }}: {{ selectedRevision.model.knowledge.length }}</div>
              <div class="studio-card-soft p-3">{{ t('brain.editor.evidenceSection') }}: {{ selectedRevision.model.evidence.length }}</div>
            </div>
          </template>
          <p v-else class="text-sm text-[var(--studio-muted)]">{{ t('brain.revisions.empty') }}</p>
        </div>
      </section>

      <!-- TAB: Learning Signals -->
      <section v-else-if="activeTab === 'signals'" class="space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('brain.signals.title') }}</h2>
          <div class="flex gap-2">
            <button
              type="button"
              class="studio-btn studio-btn-sm"
              :class="signalFilter === 'pending_review' ? 'studio-btn-primary' : 'studio-btn-line'"
              @click="signalFilter = 'pending_review'"
            >
              {{ t('brain.signals.filterPending') }}
            </button>
            <button
              type="button"
              class="studio-btn studio-btn-sm"
              :class="signalFilter === 'all' ? 'studio-btn-primary' : 'studio-btn-line'"
              @click="signalFilter = 'all'"
            >
              {{ t('brain.signals.filterAll') }}
            </button>
          </div>
        </div>

        <div v-if="!filteredSignals.length" class="studio-card p-8 text-center text-sm text-[var(--studio-muted)]">
          {{ t('brain.signals.empty') }}
        </div>

        <div v-for="sig in filteredSignals" :key="sig.signal_id" class="studio-card p-5 space-y-3">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <span
                class="studio-chip"
                :class="sig.status === 'pending_review' ? 'studio-chip-gold' : sig.status === 'approved' ? 'studio-chip-pine' : ''"
              >
                {{ sig.status }}
              </span>
              <span class="text-sm font-medium text-[var(--studio-ink)]">{{ sig.outcome }}</span>
            </div>
            <span class="text-xs text-[var(--studio-muted)]">{{ formatTime(sig.created_at) }}</span>
          </div>
          <p class="text-sm text-[var(--studio-ink-soft)]">{{ sig.summary || sig.correction || sig.signal_id }}</p>
          <div v-if="sig.status === 'pending_review'" class="flex flex-col gap-2 sm:flex-row sm:items-center">
            <input
              v-model="reviewNotes[sig.signal_id]"
              class="brain-input flex-1"
              :placeholder="t('brain.signals.reviewNotePlaceholder')"
            />
            <div class="flex gap-2">
              <button
                type="button"
                class="studio-btn studio-btn-pine studio-btn-sm"
                :disabled="reviewingSignalId === sig.signal_id"
                @click="handleReviewSignal(sig, 'approved')"
              >
                <AppIcon name="Check" size="xs" variant="white" />
                <span>{{ t('brain.signals.approve') }}</span>
              </button>
              <button
                type="button"
                class="studio-btn studio-btn-line studio-btn-sm"
                :disabled="reviewingSignalId === sig.signal_id"
                @click="handleReviewSignal(sig, 'dismissed')"
              >
                <AppIcon name="X" size="xs" variant="muted" />
                <span>{{ t('brain.signals.dismiss') }}</span>
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- TAB: Evidence & Proposals -->
      <section v-else class="grid gap-4 lg:grid-cols-2">
        <div class="studio-card p-5 space-y-3">
          <div>
            <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('brain.proposals.title') }}</h2>
            <p class="text-xs text-[var(--studio-muted)]">{{ t('brain.proposals.readonlyNotice') }}</p>
          </div>
          <p v-if="!proposals.length" class="py-4 text-sm text-[var(--studio-muted)]">{{ t('brain.proposals.empty') }}</p>
          <div v-for="prop in proposals" :key="prop.proposal_id" class="studio-card-soft p-4 space-y-2">
            <div class="text-sm text-[var(--studio-ink)]">{{ prop.evidence.claim }}</div>
            <div class="flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--studio-muted)]">
              <span>{{ prop.evidence.source_ref }}</span>
              <span>{{ Math.round(prop.evidence.confidence * 100) }}%</span>
            </div>
            <button type="button" class="studio-btn studio-btn-line studio-btn-sm" @click="copyProposalToDraft(prop)">
              <AppIcon name="Copy" size="xs" variant="muted" />
              <span>{{ t('brain.proposals.copyToDraft') }}</span>
            </button>
          </div>
        </div>

        <div class="studio-card p-5 space-y-3">
          <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('brain.evidenceGraph.title') }}</h2>
          <p v-if="!evidenceEntries.length" class="py-4 text-sm text-[var(--studio-muted)]">{{ t('brain.evidenceGraph.empty') }}</p>
          <div v-for="entry in evidenceEntries" :key="entry.evidence.evidence_id" class="studio-card-soft p-4 space-y-2">
            <div class="text-sm text-[var(--studio-ink)]">{{ entry.evidence.claim }}</div>
            <div class="text-xs text-[var(--studio-muted)]">{{ entry.evidence.source_kind }} · {{ entry.evidence.source_ref }}</div>
            <div v-if="entry.references.length" class="flex flex-wrap gap-1.5">
              <span v-for="ref in entry.references" :key="`${ref.reference_type}-${ref.target_id}`" class="studio-chip">
                {{ ref.reference_type }}: {{ ref.label }}
              </span>
            </div>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.brain-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
  border: 1px solid var(--studio-line);
  border-radius: 18px;
  background: var(--studio-surface);
  padding: 0.4rem;
}

.brain-tab {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  border-radius: 12px;
  padding: 0.55rem 0.9rem;
  color: var(--studio-muted);
  font-size: 0.82rem;
  font-weight: 600;
  transition: background-color 0.16s ease, color 0.16s ease;
}

.brain-tab:hover {
  background: var(--studio-surface-soft);
  color: var(--studio-ink);
}

.brain-tab-active,
.brain-tab-active:hover {
  background: var(--studio-accent-fill);
  color: var(--studio-on-fill);
}

.brain-tab-count {
  display: inline-flex;
  min-width: 1.25rem;
  height: 1.25rem;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.22);
  font-size: 0.7rem;
  padding-inline: 0.3rem;
}

.brain-tab:not(.brain-tab-active) .brain-tab-count {
  background: var(--studio-surface-strong);
  color: var(--studio-ink-soft);
}

.brain-label {
  display: block;
  margin-bottom: 0.35rem;
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--studio-muted);
}

.brain-input,
.brain-select {
  width: 100%;
  border: 1px solid var(--studio-line-strong);
  border-radius: 12px;
  background: var(--studio-surface-soft);
  color: var(--studio-ink);
  padding: 0.55rem 0.75rem;
  font-size: 0.84rem;
}

.brain-select {
  width: auto;
  min-width: 130px;
}

.brain-input:focus,
.brain-select:focus {
  outline: none;
  border-color: var(--studio-accent);
  box-shadow: 0 0 0 3px rgba(var(--studio-accent-rgb), 0.14);
}

.brain-list-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 0.5rem;
  border: 1px solid var(--studio-line);
  border-radius: 12px;
  background: var(--studio-surface-soft);
  padding: 0.65rem 0.75rem;
}

.brain-rev-item {
  width: 100%;
  border: 1px solid var(--studio-line);
  border-radius: 14px;
  background: var(--studio-surface-soft);
  padding: 0.7rem;
  text-align: left;
  transition: border-color 0.16s ease, background-color 0.16s ease;
}

.brain-rev-item-active {
  border-color: var(--studio-accent);
  background: var(--studio-accent-soft);
}
</style>
