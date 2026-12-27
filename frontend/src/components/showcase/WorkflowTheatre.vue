<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { vReveal } from '@/directives/reveal'

type StageKey = 'scouting' | 'planning' | 'creating' | 'reviewing' | 'publishing' | 'analyzing'
type StageTone = 'coral' | 'gold' | 'plum' | 'pine' | 'ember' | 'ocean'

interface Stage {
  key: StageKey
  icon: string
  tone: StageTone
}

const stages: Stage[] = [
  { key: 'scouting', icon: 'Compass', tone: 'coral' },
  { key: 'planning', icon: 'Workflow', tone: 'gold' },
  { key: 'creating', icon: 'Palette', tone: 'plum' },
  { key: 'reviewing', icon: 'UserCheck', tone: 'pine' },
  { key: 'publishing', icon: 'Send', tone: 'ember' },
  { key: 'analyzing', icon: 'BarChart3', tone: 'ocean' },
]

const { t } = useI18n()
const activeKey = ref<StageKey>('scouting')
const tabRefs = ref<HTMLButtonElement[]>([])

const activeIndex = computed(() => stages.findIndex(stage => stage.key === activeKey.value))
const activeStage = computed(() => stages[activeIndex.value] || stages[0])

function selectStage(key: StageKey) {
  activeKey.value = key
}

function focusStage(index: number) {
  const count = stages.length
  const nextIndex = (index + count) % count
  activeKey.value = stages[nextIndex].key
  void nextTick(() => tabRefs.value[nextIndex]?.focus())
}

function onStageKeydown(event: KeyboardEvent, index: number) {
  switch (event.key) {
    case 'ArrowRight':
    case 'ArrowDown':
      event.preventDefault()
      focusStage(index + 1)
      break
    case 'ArrowLeft':
    case 'ArrowUp':
      event.preventDefault()
      focusStage(index - 1)
      break
    case 'Home':
      event.preventDefault()
      focusStage(0)
      break
    case 'End':
      event.preventDefault()
      focusStage(stages.length - 1)
      break
  }
}
</script>

<template>
  <section id="studio-tour" v-reveal class="workflow-showcase" aria-labelledby="workflow-tour-heading">
    <div class="tour-heading">
      <div class="min-w-0">
        <p class="studio-eyebrow">{{ t('showcase.workflowShowcase.eyebrow') }}</p>
        <h2 id="workflow-tour-heading" class="tour-title">{{ t('showcase.workflowShowcase.title') }}</h2>
        <p class="tour-desc">{{ t('showcase.workflowShowcase.description') }}</p>
      </div>
      <span class="tour-index" aria-hidden="true">01</span>
    </div>

    <div class="workflow-theatre studio-card" :class="`tone-${activeStage.tone}`">
      <div class="stage-tabs" role="tablist" :aria-label="t('showcase.workflowShowcase.tablistLabel')">
        <button
          v-for="(stage, index) in stages"
          :id="`stage-tab-${stage.key}`"
          :key="stage.key"
          ref="tabRefs"
          type="button"
          role="tab"
          class="stage-tab"
          :class="[`tone-${stage.tone}`, { 'stage-tab-active': stage.key === activeKey }]"
          :aria-selected="stage.key === activeKey"
          :aria-controls="`stage-panel-${stage.key}`"
          :tabindex="stage.key === activeKey ? 0 : -1"
          @click="selectStage(stage.key)"
          @keydown="onStageKeydown($event, index)"
        >
          <span class="stage-tab-icon" aria-hidden="true">
            <AppIcon :name="stage.icon" size="sm" variant="white" />
          </span>
          <span class="stage-tab-copy">
            <span class="stage-tab-num" aria-hidden="true">0{{ index + 1 }}</span>
            <span class="stage-tab-label">{{ t(`showcase.workflowShowcase.stages.${stage.key}.short`) }}</span>
          </span>
        </button>
      </div>

      <Transition name="stage-swap" mode="out-in">
        <div
          :id="`stage-panel-${activeStage.key}`"
          :key="activeStage.key"
          class="stage-panel"
          :class="`tone-${activeStage.tone}`"
          role="tabpanel"
          :aria-labelledby="`stage-tab-${activeStage.key}`"
          tabindex="0"
        >
          <div class="stage-summary">
            <span class="stage-watermark" aria-hidden="true">{{ String(activeIndex + 1).padStart(2, '0') }}</span>
            <div class="stage-summary-head">
              <span class="stage-mark" aria-hidden="true">
                <AppIcon :name="activeStage.icon" size="md" variant="white" />
              </span>
              <p class="stage-counter">{{ t('showcase.workflowShowcase.stepCounter', { current: activeIndex + 1, total: stages.length }) }}</p>
            </div>
            <h3 class="stage-title">{{ t(`showcase.workflowShowcase.stages.${activeStage.key}.title`) }}</h3>
            <p class="stage-tagline">{{ t(`showcase.workflowShowcase.stages.${activeStage.key}.tagline`) }}</p>
            <p class="stage-desc">{{ t(`showcase.workflowShowcase.stages.${activeStage.key}.description`) }}</p>
            <a href="#cases" class="stage-case-link">
              {{ t('showcase.workflowShowcase.toCases') }}
              <AppIcon name="ArrowRight" size="xs" variant="white" aria-hidden="true" />
            </a>
          </div>

          <div class="stage-details">
            <div class="stage-detail">
              <span class="stage-detail-icon" aria-hidden="true"><AppIcon name="ClipboardList" size="sm" variant="white" /></span>
              <div>
                <p class="stage-detail-label">{{ t('showcase.workflowShowcase.inputLabel') }}</p>
                <p class="stage-detail-value">{{ t(`showcase.workflowShowcase.stages.${activeStage.key}.input`) }}</p>
              </div>
            </div>
            <div class="stage-detail">
              <span class="stage-detail-icon" aria-hidden="true"><AppIcon name="Sparkles" size="sm" variant="white" /></span>
              <div>
                <p class="stage-detail-label">{{ t('showcase.workflowShowcase.outputLabel') }}</p>
                <p class="stage-detail-value">{{ t(`showcase.workflowShowcase.stages.${activeStage.key}.output`) }}</p>
              </div>
            </div>
            <div class="stage-detail stage-detail-human">
              <span class="stage-detail-icon" aria-hidden="true"><AppIcon name="UserCheck" size="sm" variant="white" /></span>
              <div>
                <p class="stage-detail-label">{{ t('showcase.workflowShowcase.humanLabel') }}</p>
                <p class="stage-detail-value">{{ t(`showcase.workflowShowcase.stages.${activeStage.key}.human`) }}</p>
              </div>
            </div>
            <div class="stage-dots" aria-hidden="true">
              <span
                v-for="stage in stages"
                :key="stage.key"
                class="stage-dot"
                :class="{ 'stage-dot-active': stage.key === activeKey }"
              />
            </div>
          </div>
        </div>
      </Transition>
    </div>
  </section>
</template>

<style scoped>
.workflow-showcase {
  margin-top: clamp(3.5rem, 7vw, 6.2rem);
  scroll-margin-top: 5.5rem;
}

.tour-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1.25rem;
}

.tour-title {
  max-width: 44rem;
  margin-top: 0.5rem;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: clamp(1.75rem, 3.2vw, 2.6rem);
  font-weight: 700;
  letter-spacing: -0.03em;
  line-height: 1.24;
  text-wrap: balance;
}

.tour-desc {
  max-width: 42rem;
  margin-top: 0.7rem;
  color: var(--studio-muted);
  font-size: 0.86rem;
  line-height: 1.8;
}

.tour-index {
  flex: none;
  color: transparent;
  font-family: var(--studio-font-display);
  font-size: clamp(3rem, 6vw, 5rem);
  font-style: italic;
  font-weight: 700;
  letter-spacing: -0.05em;
  line-height: 0.9;
  -webkit-text-stroke: 1px var(--studio-line-strong);
  user-select: none;
}

.workflow-theatre {
  margin-top: 1.75rem;
  overflow: hidden;
  border-radius: 28px;
}

.tone-coral {
  --stage-accent: var(--studio-accent);
  --stage-soft: rgba(var(--studio-accent-rgb), 0.11);
  --stage-rim: rgba(var(--studio-accent-rgb), 0.28);
}
.tone-gold {
  --stage-accent: var(--studio-gold);
  --stage-soft: rgba(var(--studio-gold-rgb), 0.16);
  --stage-rim: rgba(var(--studio-gold-rgb), 0.3);
}
.tone-plum {
  --stage-accent: var(--studio-plum);
  --stage-soft: rgba(var(--studio-plum-rgb), 0.15);
  --stage-rim: rgba(var(--studio-plum-rgb), 0.3);
}
.tone-pine {
  --stage-accent: var(--studio-pine);
  --stage-soft: rgba(var(--studio-pine-rgb), 0.15);
  --stage-rim: rgba(var(--studio-pine-rgb), 0.28);
}
.tone-ember {
  --stage-accent: var(--studio-plum);
  --stage-soft: rgba(var(--studio-plum-rgb), 0.13);
  --stage-rim: rgba(var(--studio-plum-rgb), 0.3);
}
.tone-ocean {
  --stage-accent: var(--studio-ocean);
  --stage-soft: rgba(var(--studio-accent-rgb), 0.12);
  --stage-rim: rgba(var(--studio-accent-rgb), 0.28);
}

:global(html.dark) .tone-coral { --stage-accent: var(--studio-accent); --stage-soft: rgba(var(--studio-accent-rgb), 0.15); --stage-rim: rgba(var(--studio-accent-rgb), 0.34); }
:global(html.dark) .tone-gold { --stage-accent: var(--studio-gold); --stage-soft: rgba(var(--studio-gold-rgb), 0.14); --stage-rim: rgba(var(--studio-gold-rgb), 0.32); }
:global(html.dark) .tone-plum { --stage-accent: var(--studio-plum); --stage-soft: rgba(var(--studio-plum-rgb), 0.14); --stage-rim: rgba(var(--studio-plum-rgb), 0.32); }
:global(html.dark) .tone-pine { --stage-accent: var(--studio-pine); --stage-soft: rgba(var(--studio-pine-rgb), 0.14); --stage-rim: rgba(var(--studio-pine-rgb), 0.3); }
:global(html.dark) .tone-ember { --stage-accent: var(--studio-plum); --stage-soft: rgba(var(--studio-plum-rgb), 0.13); --stage-rim: rgba(var(--studio-plum-rgb), 0.32); }
:global(html.dark) .tone-ocean { --stage-accent: var(--studio-ocean); --stage-soft: rgba(var(--studio-ocean-rgb), 0.13); --stage-rim: rgba(var(--studio-ocean-rgb), 0.3); }

.stage-tabs {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.4rem;
  border-bottom: 1px solid var(--studio-line);
  background: var(--studio-surface-soft);
  padding: 0.55rem;
}

.stage-tab {
  position: relative;
  display: flex;
  min-width: 0;
  min-height: 3.25rem;
  align-items: center;
  gap: 0.55rem;
  border: 1px solid transparent;
  border-radius: 14px;
  padding: 0.5rem 0.55rem;
  text-align: left;
  transition: background-color 0.2s ease, border-color 0.2s ease, transform 0.2s ease;
}

.stage-tab:hover {
  background: var(--studio-surface);
}

.stage-tab:focus-visible {
  outline: 2px solid var(--stage-accent);
  outline-offset: 2px;
}

.stage-tab-active {
  border-color: var(--stage-rim);
  background: var(--studio-surface);
  box-shadow: var(--studio-shadow-sm), inset 0 1px 0 rgba(255, 255, 255, 0.55);
}

:global(html.dark) .stage-tab-active {
  box-shadow: var(--studio-shadow-sm), inset 0 1px 0 rgba(247,251,252, 0.06);
}

.stage-tab-icon {
  display: inline-flex;
  width: 1.9rem;
  height: 1.9rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border: 1px solid transparent;
  border-radius: 10px;
  background: var(--stage-soft);
  color: var(--stage-accent);
}

.stage-tab-icon :deep(svg) {
  color: var(--stage-accent);
}

.stage-tab-active .stage-tab-icon {
  border-color: var(--stage-rim);
}

.stage-tab-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 0.08rem;
}

.stage-tab-num {
  color: var(--stage-accent);
  font-family: var(--studio-font-sans);
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.12em;
  line-height: 1.2;
}

.stage-tab-label {
  color: var(--studio-ink-soft);
  font-size: 0.72rem;
  font-weight: 650;
  line-height: 1.35;
}

.stage-tab-active .stage-tab-label {
  color: var(--studio-ink);
}

.stage-panel {
  display: grid;
  background: var(--studio-surface);
}

.stage-panel:focus-visible {
  outline: 2px solid var(--stage-accent);
  outline-offset: -2px;
}

.stage-summary {
  position: relative;
  min-width: 0;
  overflow: hidden;
  padding: clamp(1.35rem, 3vw, 2.3rem);
  background:
    radial-gradient(78% 100% at 100% 0%, var(--stage-soft), transparent 68%),
    var(--studio-surface);
}

.stage-watermark {
  position: absolute;
  right: 1rem;
  bottom: -2.5rem;
  color: transparent;
  font-family: var(--studio-font-display);
  font-size: clamp(8rem, 14vw, 11rem);
  font-style: italic;
  font-weight: 700;
  letter-spacing: -0.08em;
  line-height: 1;
  -webkit-text-stroke: 1px var(--stage-rim);
  opacity: 0.56;
  pointer-events: none;
  user-select: none;
}

.stage-summary-head {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.stage-mark {
  display: inline-flex;
  width: 2.8rem;
  height: 2.8rem;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--stage-rim);
  border-radius: 14px;
  background: var(--stage-soft);
  color: var(--stage-accent);
  box-shadow: 0 12px 24px -18px var(--stage-accent);
}

.stage-mark :deep(svg) {
  color: var(--stage-accent);
}

.stage-counter {
  color: var(--stage-accent);
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.15em;
  text-transform: uppercase;
}

.stage-title {
  position: relative;
  margin-top: 1.15rem;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: clamp(1.75rem, 3.4vw, 2.65rem);
  font-weight: 700;
  letter-spacing: -0.035em;
  line-height: 1.18;
  text-wrap: balance;
}

.stage-tagline {
  position: relative;
  margin-top: 0.65rem;
  color: var(--studio-ink-soft);
  font-family: var(--studio-font-display);
  font-size: clamp(1rem, 1.6vw, 1.2rem);
  font-weight: 600;
  line-height: 1.5;
}

.stage-desc {
  position: relative;
  max-width: 37rem;
  margin-top: 0.7rem;
  color: var(--studio-muted);
  font-size: 0.86rem;
  line-height: 1.85;
}

.stage-case-link {
  position: relative;
  display: inline-flex;
  min-height: 2.75rem;
  align-items: center;
  gap: 0.4rem;
  margin-top: 1.1rem;
  border-radius: 10px;
  color: var(--stage-accent);
  font-size: 0.78rem;
  font-weight: 700;
  line-height: 1.4;
}

.stage-case-link :deep(svg) {
  color: currentColor;
  transition: transform 0.2s ease;
}

.stage-case-link:hover :deep(svg) {
  transform: translateX(3px);
}

.stage-details {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 0;
  border-top: 1px solid var(--studio-line);
  background:
    radial-gradient(70% 65% at 100% 100%, var(--stage-soft), transparent 75%),
    var(--studio-surface-soft);
  padding: 0.65rem clamp(1.25rem, 2.5vw, 2rem) 1rem;
}

.stage-detail {
  display: flex;
  align-items: flex-start;
  gap: 0.75rem;
  border-bottom: 1px solid var(--studio-line);
  padding: 0.95rem 0;
}

.stage-detail-icon {
  display: inline-flex;
  width: 1.8rem;
  height: 1.8rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: var(--stage-soft);
  color: var(--stage-accent);
}

.stage-detail-icon :deep(svg) {
  color: var(--stage-accent);
}

.stage-detail-label {
  color: var(--stage-accent);
  font-size: 0.66rem;
  font-weight: 700;
  letter-spacing: 0.13em;
  line-height: 1.4;
  text-transform: uppercase;
}

.stage-detail-value {
  margin-top: 0.25rem;
  color: var(--studio-ink-soft);
  font-size: 0.82rem;
  line-height: 1.7;
}

.stage-detail-human {
  border-bottom: 0;
}

.stage-dots {
  display: flex;
  gap: 0.4rem;
  margin-top: auto;
  padding-top: 0.35rem;
}

.stage-dot {
  width: 1.3rem;
  height: 0.22rem;
  border-radius: 999px;
  background: var(--studio-line-strong);
  transition: width 0.25s ease, background-color 0.25s ease;
  pointer-events: none;
}

.stage-dot-active {
  width: 2.2rem;
  background: var(--stage-accent);
}

.stage-swap-enter-active,
.stage-swap-leave-active {
  transition: opacity 0.22s ease, transform 0.22s cubic-bezier(0.22, 1, 0.36, 1);
}

.stage-swap-enter-from {
  opacity: 0;
  transform: translateY(8px);
}

.stage-swap-leave-to {
  opacity: 0;
  transform: translateY(-5px);
}

@media (min-width: 768px) {
  .stage-tabs {
    grid-template-columns: repeat(6, minmax(0, 1fr));
    padding: 0.6rem;
  }

  .stage-tab {
    padding: 0.55rem 0.6rem;
  }
}

@media (min-width: 900px) {
  .stage-panel {
    grid-template-columns: minmax(0, 1.08fr) minmax(20rem, 0.92fr);
  }

  .stage-summary {
    min-height: 24rem;
    padding: clamp(1.65rem, 3.2vw, 2.6rem);
  }

  .stage-details {
    justify-content: center;
    border-top: 0;
    border-left: 1px solid var(--studio-line);
    padding: 0.9rem clamp(1.4rem, 2.6vw, 2.1rem) 1.1rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  .stage-swap-enter-active,
  .stage-swap-leave-active,
  .stage-tab,
  .stage-dot,
  .stage-case-link :deep(svg) {
    transition: none !important;
  }

  .stage-swap-enter-from,
  .stage-swap-leave-to {
    transform: none;
  }
}
</style>
