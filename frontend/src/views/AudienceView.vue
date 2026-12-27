<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import PageHeader from '@/components/PageHeader.vue'
import { useAccountsStore, useToastStore } from '@/stores'
import {
  deleteAudienceMember,
  executeAction,
  exportAudienceMember,
  getRelationship,
  listActions,
  listDecisionDataset,
  resolveAction,
  type ActionIntent,
  type DecisionRecord,
  type RelationshipMemory,
} from '@/api/creatorAgent'
import { askDigitalTwin, type DigitalTwinResponse } from '@/api/mcp'

const { t } = useI18n()
const accountsStore = useAccountsStore()
const toastStore = useToastStore()

const selectedAccountId = ref('')
const question = ref('')
const audienceId = ref('')
const isAsking = ref(false)
const twinResponse = ref<DigitalTwinResponse | null>(null)
const twinError = ref('')

const lookupAudienceId = ref('')
const relationship = ref<RelationshipMemory | null>(null)
const relationshipEmpty = ref(false)

const decisions = ref<DecisionRecord[]>([])
const actions = ref<ActionIntent[]>([])
const executionReceipts = ref<Record<string, Record<string, unknown>>>({})

const accounts = computed(() => accountsStore.accounts)

async function loadLedger() {
  if (!selectedAccountId.value) return
  const [decRes, actRes] = await Promise.allSettled([
    listDecisionDataset(selectedAccountId.value, { limit: 10 }),
    listActions(selectedAccountId.value),
  ])
  decisions.value = decRes.status === 'fulfilled' ? decRes.value.items : []
  actions.value = actRes.status === 'fulfilled' ? actRes.value : []
}

async function handleAskTwin() {
  if (!selectedAccountId.value || !question.value.trim()) return
  isAsking.value = true
  twinError.value = ''
  try {
    twinResponse.value = await askDigitalTwin({
      account_id: selectedAccountId.value,
      question: question.value.trim(),
      audience_id: audienceId.value.trim() || undefined,
    })
  } catch (err) {
    twinError.value = err instanceof Error ? err.message : t('audience.twinError')
  } finally {
    isAsking.value = false
  }
}

async function handleLookupRelationship() {
  if (!selectedAccountId.value || !lookupAudienceId.value.trim()) return
  relationshipEmpty.value = false
  try {
    relationship.value = await getRelationship(
      selectedAccountId.value,
      lookupAudienceId.value.trim(),
    )
  } catch {
    relationship.value = null
    relationshipEmpty.value = true
  }
}

async function handleExportRelationship() {
  if (!selectedAccountId.value || !lookupAudienceId.value.trim()) return
  const data = await exportAudienceMember(selectedAccountId.value, lookupAudienceId.value.trim())
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `audience-${lookupAudienceId.value.trim()}.json`
  link.click()
  URL.revokeObjectURL(url)
  toastStore.success(t('audience.exportedToast'))
}

async function handleDeleteRelationship() {
  if (!selectedAccountId.value || !lookupAudienceId.value.trim()) return
  await deleteAudienceMember(selectedAccountId.value, lookupAudienceId.value.trim())
  relationship.value = null
  relationshipEmpty.value = true
  toastStore.success(t('audience.deletedToast'))
}

async function handleResolve(actionId: string, disposition: 'confirmed' | 'cancelled') {
  if (!selectedAccountId.value) return
  await resolveAction(selectedAccountId.value, actionId, disposition)
  await loadLedger()
}

async function handleExecute(actionId: string) {
  if (!selectedAccountId.value) return
  const receipt = await executeAction(selectedAccountId.value, actionId)
  executionReceipts.value[actionId] = receipt.result
  await loadLedger()
}

watch(selectedAccountId, () => {
  twinResponse.value = null
  relationship.value = null
  void loadLedger()
})

onMounted(async () => {
  if (!accountsStore.accounts.length) {
    await accountsStore.fetchAccounts()
  }
  selectedAccountId.value =
    accountsStore.activeAccountId || accountsStore.accounts[0]?.id || ''
  await loadLedger()
})
</script>

<template>
  <div class="app-page-content space-y-5">
    <PageHeader
      :title="t('audience.title')"
      :description="t('audience.subtitle')"
      icon="Users"
      tone="peach"
    >
      <template #actions>
        <select
          v-if="accounts.length"
          v-model="selectedAccountId"
          class="aud-input !w-auto min-w-[180px]"
          :aria-label="t('audience.accountSelect')"
        >
          <option v-for="acc in accounts" :key="acc.id" :value="acc.id">
            {{ acc.name }}
          </option>
        </select>
      </template>
    </PageHeader>

    <div v-if="!selectedAccountId" class="studio-card p-8 text-center text-sm text-[var(--studio-muted)]">
      {{ t('audience.noAccount') }}
    </div>

    <template v-else>
      <!-- Digital Twin Sandbox -->
      <section class="studio-card p-5 space-y-4">
        <div class="flex items-center gap-2">
          <AppIcon name="Sparkles" size="sm" variant="peach" />
          <h2 class="text-base font-semibold text-[var(--studio-ink)]">{{ t('audience.twinTitle') }}</h2>
        </div>
        <p class="text-xs text-[var(--studio-muted)]">{{ t('audience.twinSubtitle') }}</p>
        <textarea
          v-model="question"
          rows="3"
          class="aud-input"
          :placeholder="t('audience.questionPlaceholder')"
        />
        <div class="flex flex-wrap gap-2">
          <input
            v-model="audienceId"
            class="aud-input flex-1 min-w-[200px]"
            :placeholder="t('audience.audienceIdPlaceholder')"
          />
          <button
            type="button"
            class="studio-btn studio-btn-primary studio-btn-sm"
            :disabled="isAsking || !question.trim()"
            @click="handleAskTwin"
          >
            <AppIcon name="MessageSquare" size="xs" variant="white" />
            <span>{{ t('audience.askBtn') }}</span>
          </button>
        </div>

        <div v-if="twinError" class="studio-card-soft p-3 text-xs text-[var(--studio-muted)]">
          {{ twinError }}
        </div>

        <div v-if="twinResponse" class="studio-card-soft p-4 space-y-3">
          <div class="flex flex-wrap items-center gap-2">
            <span
              class="studio-chip"
              :class="twinResponse.status === 'grounded' ? 'studio-chip-pine' : 'studio-chip-gold'"
            >
              {{ twinResponse.status === 'grounded' ? t('audience.statusGrounded') : t('audience.statusInsufficient') }}
            </span>
            <span class="text-xs text-[var(--studio-muted)]">
              rev {{ twinResponse.model_revision }}
            </span>
          </div>
          <p class="whitespace-pre-wrap text-sm leading-relaxed text-[var(--studio-ink)]">
            {{ twinResponse.answer }}
          </p>
          <div v-if="twinResponse.relationship_summary" class="text-xs text-[var(--studio-ink-soft)]">
            {{ t('audience.relationshipContext') }}: {{ twinResponse.relationship_summary }}
          </div>
          <div v-if="twinResponse.applied_boundaries.length" class="flex flex-wrap gap-1.5">
            <span
              v-for="boundary in twinResponse.applied_boundaries"
              :key="boundary"
              class="studio-chip studio-chip-accent"
            >
              {{ boundary }}
            </span>
          </div>
          <div v-if="twinResponse.citations.length" class="space-y-2">
            <div class="text-xs font-semibold text-[var(--studio-muted)]">{{ t('audience.citationsTitle') }}</div>
            <div
              v-for="cit in twinResponse.citations"
              :key="`${cit.source_section}-${cit.evidence_id}`"
              class="rounded-xl border border-[var(--studio-line)] bg-[var(--studio-surface)] p-3 text-xs space-y-1"
            >
              <div class="flex flex-wrap items-center gap-2">
                <span class="studio-chip">{{ cit.source_section }}</span>
                <span class="font-mono text-[var(--studio-muted)]">{{ cit.evidence_id }}</span>
                <span class="text-[var(--studio-muted)]">{{ cit.source_ref }}</span>
              </div>
              <div class="text-[var(--studio-ink)]">{{ cit.claim }}</div>
            </div>
          </div>
        </div>
      </section>

      <!-- Relationship Memory -->
      <section class="studio-card p-5 space-y-4">
        <div class="flex items-center gap-2">
          <AppIcon name="UserCheck" size="sm" variant="cyan" />
          <h2 class="text-base font-semibold text-[var(--studio-ink)]">{{ t('audience.relTitle') }}</h2>
        </div>
        <div class="flex flex-wrap gap-2">
          <input
            v-model="lookupAudienceId"
            class="aud-input flex-1 min-w-[200px]"
            :placeholder="t('audience.audienceIdPlaceholder')"
          />
          <button type="button" class="studio-btn studio-btn-line studio-btn-sm" @click="handleLookupRelationship">
            {{ t('audience.lookupBtn') }}
          </button>
          <button
            v-if="relationship"
            type="button"
            class="studio-btn studio-btn-line studio-btn-sm"
            @click="handleExportRelationship"
          >
            <AppIcon name="Download" size="xs" variant="muted" />
            <span>{{ t('audience.exportBtn') }}</span>
          </button>
          <button
            v-if="relationship"
            type="button"
            class="studio-btn studio-btn-quiet studio-btn-sm"
            @click="handleDeleteRelationship"
          >
            <AppIcon name="Trash2" size="xs" variant="muted" />
          </button>
        </div>
        <div v-if="relationship" class="studio-card-soft p-3 text-xs space-y-1">
          <div class="font-semibold text-[var(--studio-ink)]">{{ relationship.audience_id }}</div>
          <div class="text-[var(--studio-muted)]">
            {{ t('audience.interactionCount', { count: relationship.interaction_count }) }}
          </div>
          <div v-if="relationship.summary" class="text-[var(--studio-ink-soft)]">{{ relationship.summary }}</div>
          <div v-if="relationship.latest_correction" class="text-[var(--studio-ink-soft)]">
            {{ t('audience.latestCorrection') }}: {{ relationship.latest_correction }}
          </div>
          <div v-if="relationship.accepted_candidate_ids?.length" class="text-[var(--studio-muted)]">
            {{ t('audience.acceptedLabel') }}: {{ relationship.accepted_candidate_ids.join(', ') }}
          </div>
          <div v-if="relationship.rejected_candidate_ids?.length" class="text-[var(--studio-muted)]">
            {{ t('audience.rejectedLabel') }}: {{ relationship.rejected_candidate_ids.join(', ') }}
          </div>
          <div v-if="relationship.last_interaction_at" class="text-[var(--studio-muted)]">
            {{ t('audience.lastInteraction') }}: {{ relationship.last_interaction_at }}
          </div>
        </div>
        <div v-else-if="relationshipEmpty" class="text-xs text-[var(--studio-muted)]">
          {{ t('audience.relEmpty') }}
        </div>
      </section>

      <!-- Decisions & Action Intents -->
      <section class="grid gap-5 lg:grid-cols-2">
        <div class="studio-card p-5 space-y-3">
          <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('audience.decisionsTitle') }}</h2>
          <div v-if="!decisions.length" class="text-xs text-[var(--studio-muted)]">
            {{ t('audience.decisionsEmpty') }}
          </div>
          <div v-for="dec in decisions" :key="dec.decision_id" class="studio-card-soft p-3 text-xs space-y-1">
            <div class="flex items-center justify-between gap-2">
              <span class="font-semibold text-[var(--studio-ink)]">{{ dec.goal }}</span>
              <span class="studio-chip">{{ dec.status }}</span>
            </div>
            <div class="text-[var(--studio-muted)]">{{ dec.audience_id }} · rev {{ dec.model_revision }}</div>
          </div>
        </div>

        <div class="studio-card p-5 space-y-3">
          <h2 class="text-sm font-semibold text-[var(--studio-ink)]">{{ t('audience.actionsTitle') }}</h2>
          <div v-if="!actions.length" class="text-xs text-[var(--studio-muted)]">
            {{ t('audience.actionsEmpty') }}
          </div>
          <div v-for="act in actions" :key="act.action_id" class="studio-card-soft p-3 text-xs space-y-2">
            <div class="flex flex-wrap items-center justify-between gap-2">
              <span class="studio-chip studio-chip-accent">{{ act.action_kind }}</span>
              <span class="studio-chip" :class="act.status === 'executed' ? 'studio-chip-pine' : 'studio-chip-gold'">
                {{ act.status }}
              </span>
            </div>
            <div class="text-[var(--studio-ink-soft)]">{{ act.rationale }}</div>
            <div class="flex flex-wrap gap-2">
              <button
                v-if="act.status === 'pending_confirmation'"
                type="button"
                class="studio-btn studio-btn-pine studio-btn-sm"
                @click="handleResolve(act.action_id, 'confirmed')"
              >
                {{ t('audience.confirmBtn') }}
              </button>
              <button
                v-if="act.status === 'pending_confirmation'"
                type="button"
                class="studio-btn studio-btn-line studio-btn-sm"
                @click="handleResolve(act.action_id, 'cancelled')"
              >
                {{ t('audience.rejectBtn') }}
              </button>
              <button
                v-if="act.status === 'confirmed'"
                type="button"
                class="studio-btn studio-btn-primary studio-btn-sm"
                @click="handleExecute(act.action_id)"
              >
                {{ t('audience.executeBtn') }}
              </button>
            </div>
            <pre
              v-if="executionReceipts[act.action_id]"
              class="overflow-auto rounded-lg border border-[var(--studio-line)] bg-[var(--studio-surface)] p-2 text-[11px]"
            >{{ JSON.stringify(executionReceipts[act.action_id], null, 2) }}</pre>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.aud-input {
  width: 100%;
  border: 1px solid var(--studio-line-strong);
  border-radius: 12px;
  background: var(--studio-surface-soft);
  color: var(--studio-ink);
  padding: 0.5rem 0.75rem;
  font-size: 0.84rem;
}

.aud-input:focus {
  outline: none;
  border-color: var(--studio-accent);
  box-shadow: 0 0 0 3px rgba(var(--studio-accent-rgb), 0.14);
}
</style>
