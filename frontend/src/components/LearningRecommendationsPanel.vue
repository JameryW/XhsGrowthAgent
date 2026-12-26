<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import {
  getLearningRecommendations,
  type LearningTopicRecommendation,
} from '@/api/analytics'

const props = defineProps<{
  accountId: string
}>()

const emit = defineEmits<{
  applyTopic: [topic: string]
}>()

const { t } = useI18n()
const router = useRouter()

const loading = ref(false)
const empty = ref(false)
const emptyReason = ref<string | null>(null)
const items = ref<LearningTopicRecommendation[]>([])
const outcomeDoc = ref('docs/outcome-learning.md')
let requestToken = 0

async function load() {
  const accountId = (props.accountId || '').trim()
  if (!accountId) {
    items.value = []
    empty.value = true
    emptyReason.value = 'no_account'
    return
  }
  const token = ++requestToken
  loading.value = true
  try {
    const data = await getLearningRecommendations(accountId, 5)
    if (token !== requestToken) return
    items.value = data.recommendations || []
    empty.value = Boolean(data.empty) || items.value.length === 0
    emptyReason.value = data.empty_reason
    outcomeDoc.value = data.outcome_learning_doc || 'docs/outcome-learning.md'
  } catch {
    if (token !== requestToken) return
    items.value = []
    empty.value = true
    emptyReason.value = 'load_failed'
  } finally {
    if (token === requestToken) loading.value = false
  }
}

watch(() => props.accountId, () => { void load() }, { immediate: true })

function apply(item: LearningTopicRecommendation) {
  emit('applyTopic', item.topic)
}

function openEvidence(item: LearningTopicRecommendation) {
  const href = item.evidence_href || '/analytics'
  if (href.startsWith('/')) {
    void router.push(href)
    return
  }
  window.open(href, '_blank', 'noopener')
}

function formatRate(rate: number): string {
  if (!Number.isFinite(rate) || rate <= 0) return '—'
  return `${(rate * 100).toFixed(1)}%`
}
</script>

<template>
  <section class="studio-card learning-panel" aria-labelledby="learning-recs-title">
    <header class="learning-head">
      <span class="learning-icon" aria-hidden="true">
        <AppIcon name="Sparkles" size="sm" variant="pink" />
      </span>
      <div class="min-w-0 flex-1">
        <p class="studio-label">{{ t('home.learningRecs.title') }}</p>
        <p class="learning-subtitle">{{ t('home.learningRecs.subtitle') }}</p>
      </div>
      <h2 id="learning-recs-title" class="sr-only">{{ t('home.learningRecs.title') }}</h2>
    </header>

    <div v-if="loading" class="learning-loading" role="status">
      {{ t('home.learningRecs.loading') }}
    </div>

    <div v-else-if="empty" role="status" class="learning-empty">
      <p class="learning-empty-title">{{ t('home.learningRecs.emptyTitle') }}</p>
      <p class="mt-1 text-[11px] leading-5 text-[color:var(--studio-muted)]">
        {{ t('home.learningRecs.emptyBody') }}
      </p>
      <p v-if="emptyReason === 'load_failed'" class="mt-1 text-[10px] text-[color:var(--studio-gold-ink)]">
        {{ t('home.learningRecs.loadFailed') }}
      </p>
    </div>

    <ul v-else class="space-y-2" role="list">
      <li v-for="item in items" :key="item.related_note_id + item.topic" class="learning-item">
        <div class="min-w-0 flex-1">
          <p class="truncate text-sm font-semibold text-[color:var(--studio-ink)]">{{ item.topic }}</p>
          <p class="mt-0.5 truncate text-[11px] text-[color:var(--studio-muted)]">
            {{ item.note_title || item.related_note_id }}
            · {{ t('home.learningRecs.engagement', { rate: formatRate(item.engagement_rate) }) }}
          </p>
        </div>
        <div class="flex shrink-0 items-center gap-2">
          <button type="button" class="studio-btn studio-btn-pine studio-btn-sm" @click="apply(item)">
            <AppIcon name="Check" size="sm" variant="white" aria-hidden="true" />
            {{ t('home.learningRecs.apply') }}
          </button>
          <button type="button" class="studio-btn studio-btn-line studio-btn-sm" @click="openEvidence(item)">
            <AppIcon name="ExternalLink" size="sm" variant="muted" aria-hidden="true" />
            {{ t('home.learningRecs.evidence') }}
          </button>
        </div>
      </li>
    </ul>

    <p class="learning-trace">
      {{ t('home.learningRecs.traceHint', { doc: outcomeDoc }) }}
    </p>
  </section>
</template>

<style scoped>
.learning-panel {
  padding: 1.1rem;
}

.learning-head {
  display: flex;
  align-items: flex-start;
  gap: 0.65rem;
  margin-bottom: 0.9rem;
}

.learning-icon {
  display: inline-flex;
  width: 2rem;
  height: 2rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: var(--studio-accent-soft);
}

.learning-subtitle {
  margin-top: 0.2rem;
  color: var(--studio-muted);
  font-size: 10.5px;
  line-height: 1.55;
}

.learning-loading {
  padding: 1rem 0;
  color: var(--studio-muted);
  font-size: 0.72rem;
  text-align: center;
}

.learning-empty {
  border: 1px dashed var(--studio-line-strong);
  border-radius: 13px;
  background: var(--studio-surface-soft);
  padding: 0.8rem;
  text-align: center;
}

.learning-empty-title {
  color: var(--studio-ink-soft);
  font-size: 0.75rem;
  font-weight: 650;
}

.learning-item {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
  border: 1px solid var(--studio-line);
  border-radius: 13px;
  background: var(--studio-surface-soft);
  padding: 0.65rem 0.75rem;
}

.learning-trace {
  margin-top: 0.75rem;
  color: var(--studio-faint);
  font-size: 10px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

@media (min-width: 640px) {
  .learning-item {
    flex-direction: row;
    align-items: center;
  }
}
</style>
