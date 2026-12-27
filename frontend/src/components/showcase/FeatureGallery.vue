<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { vMotionPause } from '@/directives/motionPause'
import { vReveal } from '@/directives/reveal'
import { vSpotlight } from '@/directives/spotlight'

type ModeKey = 'trend' | 'brief' | 'free'
type ModeTone = 'coral' | 'gold' | 'plum'

interface ShowcaseMode {
  key: ModeKey
  icon: string
  tone: ModeTone
}

const modes: ShowcaseMode[] = [
  { key: 'trend', icon: 'TrendingUp', tone: 'coral' },
  { key: 'brief', icon: 'ClipboardList', tone: 'gold' },
  { key: 'free', icon: 'Terminal', tone: 'plum' },
]

const emit = defineEmits<{ start: [] }>()
const { t } = useI18n()
</script>

<template>
  <section id="signature-modes" v-motion-pause class="feature-gallery" aria-labelledby="signature-modes-heading">
    <div class="gallery-heading">
      <div class="min-w-0">
        <p class="studio-eyebrow">{{ t('showcase.signature.eyebrow') }}</p>
        <h2 id="signature-modes-heading" class="gallery-title">{{ t('showcase.signature.title') }}</h2>
        <p class="gallery-desc">{{ t('showcase.signature.description') }}</p>
      </div>
      <span class="gallery-index" aria-hidden="true">04</span>
    </div>

    <div class="feature-grid">
      <article
        v-for="(mode, index) in modes"
        :key="mode.key"
        v-reveal="index * 90"
        v-spotlight
        class="feature-card studio-card studio-card-hover"
        :class="`tone-${mode.tone}`"
        :data-feature-mode="mode.key"
      >
        <div class="feature-art" aria-hidden="true">
          <span class="feature-art-index">0{{ index + 1 }}</span>

          <div v-if="mode.key === 'trend'" class="art-trend">
            <span class="art-signal-dot" />
            <span class="art-signal-line art-signal-line-long" />
            <span class="art-signal-line" />
            <div class="trend-bars">
              <span
                v-for="(height, barIndex) in [32, 46, 40, 64, 82, 70]"
                :key="barIndex"
                :style="{ height: `${height}%`, animationDelay: `${barIndex * 0.34}s` }"
              />
            </div>
            <span class="art-trend-badge"><AppIcon name="TrendingUp" size="sm" variant="white" /></span>
          </div>

          <div v-else-if="mode.key === 'brief'" class="art-brief">
            <div class="brief-sheet">
              <div class="brief-head">
                <span class="brief-pill" />
                <span class="brief-head-line" />
              </div>
              <div v-for="row in 3" :key="row" class="brief-row">
                <span class="brief-check"><AppIcon name="Check" size="xs" variant="white" /></span>
                <span class="brief-line" :class="`brief-line-${row}`" />
              </div>
            </div>
            <span class="art-brief-seal"><AppIcon name="ClipboardList" size="md" variant="white" /></span>
          </div>

          <div v-else class="art-agent">
            <div class="agent-window">
              <div class="agent-bar">
                <span /><span /><span />
              </div>
              <div class="agent-bubble agent-bubble-user">
                <span class="agent-line agent-line-short" />
              </div>
              <div class="agent-bubble agent-bubble-agent">
                <span class="agent-line agent-line-mid" />
                <span class="agent-line agent-line-long" />
                <span class="agent-cursor" />
              </div>
              <div class="agent-bubble agent-bubble-user agent-bubble-small">
                <span class="agent-line agent-line-short" />
              </div>
            </div>
            <span class="art-agent-spark"><AppIcon name="Sparkles" size="sm" variant="white" /></span>
          </div>
        </div>

        <div class="feature-body">
          <div class="feature-meta">
            <span class="feature-icon" aria-hidden="true">
              <AppIcon :name="mode.icon" size="md" variant="white" />
            </span>
            <p class="feature-kicker">{{ t(`showcase.signature.modes.${mode.key}.kicker`) }}</p>
          </div>
          <h3 class="feature-title">{{ t(`showcase.signature.modes.${mode.key}.title`) }}</h3>
          <p class="feature-desc">{{ t(`showcase.signature.modes.${mode.key}.description`) }}</p>
          <ul class="feature-tags">
            <li v-for="n in 3" :key="n">{{ t(`showcase.signature.modes.${mode.key}.tag${n}`) }}</li>
          </ul>
        </div>
      </article>
    </div>

    <div class="gallery-cta">
      <p class="gallery-cta-copy">{{ t('showcase.signature.ctaDesc') }}</p>
      <button type="button" class="studio-btn studio-btn-primary" @click="emit('start')">
        {{ t('showcase.signature.cta') }}
        <AppIcon name="ArrowRight" size="sm" variant="white" aria-hidden="true" />
      </button>
    </div>
  </section>
</template>

<style scoped>
.feature-gallery {
  margin-top: clamp(3.5rem, 7vw, 6.2rem);
  scroll-margin-top: 5.5rem;
}

.gallery-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1.25rem;
}

.gallery-title {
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

.gallery-desc {
  max-width: 42rem;
  margin-top: 0.7rem;
  color: var(--studio-muted);
  font-size: 0.86rem;
  line-height: 1.8;
}

.gallery-index {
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

.tone-coral {
  --mode-accent: var(--studio-accent);
  --mode-soft: rgba(var(--studio-accent-rgb), 0.11);
  --mode-rim: rgba(var(--studio-accent-rgb), 0.25);
}
.tone-gold {
  --mode-accent: var(--studio-gold);
  --mode-soft: rgba(var(--studio-gold-rgb), 0.16);
  --mode-rim: rgba(var(--studio-gold-rgb), 0.28);
}
.tone-plum {
  --mode-accent: var(--studio-plum);
  --mode-soft: rgba(var(--studio-plum-rgb), 0.15);
  --mode-rim: rgba(var(--studio-plum-rgb), 0.28);
}
:global(html.dark) .tone-coral { --mode-accent: var(--studio-accent); --mode-soft: rgba(var(--studio-accent-rgb), 0.14); --mode-rim: rgba(var(--studio-accent-rgb), 0.3); }
:global(html.dark) .tone-gold { --mode-accent: var(--studio-gold); --mode-soft: rgba(var(--studio-gold-rgb), 0.13); --mode-rim: rgba(var(--studio-gold-rgb), 0.3); }
:global(html.dark) .tone-plum { --mode-accent: var(--studio-plum); --mode-soft: rgba(var(--studio-plum-rgb), 0.13); --mode-rim: rgba(var(--studio-plum-rgb), 0.3); }

.feature-grid {
  display: grid;
  gap: 1rem;
  margin-top: 1.75rem;
}

.feature-card {
  display: flex;
  min-width: 0;
  flex-direction: column;
  overflow: hidden;
  border-radius: 24px;
}

.feature-art {
  position: relative;
  height: 10.8rem;
  overflow: hidden;
  border-bottom: 1px solid var(--studio-line);
  background:
    radial-gradient(90% 120% at 100% 0%, var(--mode-soft), transparent 72%),
    var(--studio-surface-soft);
}

.feature-art::before {
  content: '';
  position: absolute;
  inset: 0;
  background-image: radial-gradient(rgba(95,120,130, 0.14) 0.65px, transparent 0.85px);
  background-size: 16px 16px;
  -webkit-mask-image: linear-gradient(100deg, rgba(0, 0, 0, 0.65), transparent 75%);
  mask-image: linear-gradient(100deg, rgba(0, 0, 0, 0.65), transparent 75%);
  pointer-events: none;
}

:global(html.dark) .feature-art::before {
  background-image: radial-gradient(rgba(213,236,245, 0.12) 0.65px, transparent 0.85px);
}

.feature-art-index {
  position: absolute;
  right: 1rem;
  top: 0.75rem;
  color: var(--mode-accent);
  font-family: var(--studio-font-display);
  font-size: 0.82rem;
  font-style: italic;
  font-weight: 700;
  letter-spacing: 0.04em;
}

/* Artwork 01 — trend pulse */
.art-trend {
  position: absolute;
  inset: 1.15rem 1.25rem 0.95rem;
}

.art-signal-dot {
  display: inline-block;
  width: 0.38rem;
  height: 0.38rem;
  border-radius: 50%;
  background: var(--mode-accent);
  box-shadow: 0 0 0 4px var(--mode-soft);
}

.art-signal-line {
  position: absolute;
  left: 0.9rem;
  top: 0.25rem;
  width: 2.1rem;
  height: 0.3rem;
  border-radius: 999px;
  background: var(--studio-line-strong);
}

.art-signal-line-long {
  left: 3.25rem;
  width: 3.4rem;
}

.trend-bars {
  position: absolute;
  left: 1rem;
  right: 2.4rem;
  bottom: 0;
  display: flex;
  height: 5.6rem;
  align-items: flex-end;
  gap: 0.62rem;
}

.trend-bars span {
  flex: 1;
  max-width: 2.1rem;
  border-radius: 7px 7px 2px 2px;
  background: linear-gradient(180deg, var(--mode-accent), var(--mode-soft));
  opacity: 0.82;
  transform-origin: center bottom;
  animation: trend-bar-breathe 4.6s ease-in-out infinite alternate;
  will-change: transform, opacity;
}

.trend-bars span:nth-child(5) {
  opacity: 0.95;
  box-shadow: 0 0 0 1px var(--mode-rim), 0 12px 24px -12px var(--mode-accent);
}

.art-trend-badge,
.art-brief-seal,
.art-agent-spark {
  position: absolute;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--mode-rim);
  background: var(--studio-surface);
  color: var(--mode-accent);
  box-shadow: var(--studio-shadow-sm);
}

.art-trend-badge {
  right: 0;
  top: 1.65rem;
  width: 2.5rem;
  height: 2.5rem;
  border-radius: 14px;
  transform: rotate(5deg);
}

.art-trend-badge :deep(svg),
.art-brief-seal :deep(svg),
.art-agent-spark :deep(svg) {
  color: var(--mode-accent);
}

/* Artwork 02 — brief checklist */
.art-brief {
  position: absolute;
  inset: 0;
}

.brief-sheet {
  position: absolute;
  left: 1.4rem;
  top: 1.15rem;
  width: 62%;
  max-width: 15.5rem;
  border: 1px solid var(--studio-line);
  border-radius: 12px;
  background: var(--studio-surface);
  padding: 0.9rem 0.95rem 0.8rem;
  box-shadow: var(--studio-shadow-md);
  transform: rotate(-2deg);
}

.brief-head {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  margin-bottom: 0.65rem;
}

.brief-pill {
  width: 2.1rem;
  height: 0.42rem;
  border-radius: 999px;
  background: var(--mode-accent);
  opacity: 0.82;
}

.brief-head-line {
  width: 2.6rem;
  height: 0.28rem;
  border-radius: 999px;
  background: var(--studio-line-strong);
}

.brief-row {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  border-top: 1px solid var(--studio-line);
  padding: 0.43rem 0;
}

.brief-check {
  display: inline-flex;
  width: 1.05rem;
  height: 1.05rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--mode-soft);
  color: var(--mode-accent);
}

.brief-check :deep(svg) {
  color: var(--mode-accent);
}

.brief-line {
  display: block;
  height: 0.3rem;
  border-radius: 999px;
  background: var(--studio-line-strong);
}

.brief-line-1 { width: 76%; }
.brief-line-2 { width: 55%; }
.brief-line-3 { width: 68%; }

.art-brief-seal {
  right: 1.2rem;
  bottom: 1.1rem;
  width: 3.2rem;
  height: 3.2rem;
  border-radius: 16px;
  transform: rotate(6deg);
}

/* Artwork 03 — free-form agent workspace */
.art-agent {
  position: absolute;
  inset: 0;
}

.agent-window {
  position: absolute;
  left: 1.35rem;
  top: 1.15rem;
  width: 68%;
  max-width: 16.2rem;
  border: 1px solid var(--studio-line);
  border-radius: 13px;
  background: var(--studio-surface);
  box-shadow: var(--studio-shadow-md);
  padding: 0.5rem 0.65rem 0.7rem;
}

.agent-bar {
  display: flex;
  gap: 0.25rem;
  padding-bottom: 0.45rem;
  border-bottom: 1px solid var(--studio-line);
}

.agent-bar span {
  width: 0.3rem;
  height: 0.3rem;
  border-radius: 50%;
  background: var(--mode-accent);
  opacity: 0.56;
}

.agent-bubble {
  max-width: 88%;
  border-radius: 9px;
  padding: 0.45rem 0.55rem;
}

.agent-bubble-user {
  margin-top: 0.5rem;
  margin-left: auto;
  background: var(--mode-soft);
}

.agent-bubble-agent {
  margin-top: 0.42rem;
  border: 1px solid var(--studio-line);
  background: var(--studio-surface-soft);
}

.agent-bubble-small {
  width: 48%;
  margin-top: 0.42rem;
}

.agent-line {
  display: block;
  height: 0.27rem;
  border-radius: 999px;
  background: var(--studio-line-strong);
}

.agent-line + .agent-line {
  margin-top: 0.27rem;
}

.agent-line-short { width: 70%; }
.agent-line-mid { width: 58%; }
.agent-line-long { width: 88%; }

.agent-cursor {
  display: inline-block;
  width: 2px;
  height: 0.64rem;
  margin-top: 0.28rem;
  border-radius: 1px;
  background: var(--mode-accent);
  vertical-align: middle;
  animation: agent-cursor-blink 1.45s steps(2, start) infinite;
}

.art-agent-spark {
  right: 1.1rem;
  top: 1.15rem;
  width: 2.35rem;
  height: 2.35rem;
  border-radius: 50%;
  transform: rotate(8deg);
}

.feature-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  padding: 1.2rem 1.25rem 1.3rem;
}

.feature-meta {
  display: flex;
  align-items: center;
  gap: 0.6rem;
}

.feature-icon {
  display: inline-flex;
  width: 2.15rem;
  height: 2.15rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--mode-rim);
  border-radius: 11px;
  background: var(--mode-soft);
  color: var(--mode-accent);
}

.feature-icon :deep(svg) {
  color: var(--mode-accent);
}

.feature-kicker {
  color: var(--mode-accent);
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.12em;
  line-height: 1.4;
  text-transform: uppercase;
}

.feature-title {
  margin-top: 0.9rem;
  color: var(--studio-ink);
  font-family: var(--studio-font-display);
  font-size: clamp(1.18rem, 1.8vw, 1.42rem);
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.35;
  text-wrap: balance;
}

.feature-desc {
  margin-top: 0.55rem;
  color: var(--studio-muted);
  font-size: 0.82rem;
  line-height: 1.82;
}

.feature-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  margin-top: auto;
  padding-top: 1rem;
  list-style: none;
}

.feature-tags li {
  border: 1px solid var(--studio-line);
  border-radius: 999px;
  background: var(--studio-surface-soft);
  padding: 0.22rem 0.55rem;
  color: var(--studio-ink-soft);
  font-size: 0.67rem;
  font-weight: 600;
  line-height: 1.45;
}

.gallery-cta {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.75rem;
  margin-top: 1.2rem;
}

.gallery-cta-copy {
  color: var(--studio-muted);
  font-size: 0.78rem;
  line-height: 1.7;
}

@keyframes trend-bar-breathe {
  from { transform: scaleY(0.86); opacity: 0.7; }
  to { transform: scaleY(1); opacity: 1; }
}

@keyframes agent-cursor-blink {
  0%, 48% { opacity: 1; }
  49%, 100% { opacity: 0; }
}

.feature-gallery.motion-paused .trend-bars span,
.feature-gallery.motion-paused .agent-cursor {
  animation-play-state: paused;
}

@media (min-width: 720px) {
  .feature-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .gallery-cta {
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    gap: 1.5rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  .trend-bars span,
  .agent-cursor {
    animation: none !important;
    will-change: auto;
  }

  .agent-cursor {
    opacity: 1;
  }
}

@media (max-width: 639px) {
  .trend-bars span,
  .agent-cursor {
    animation: none;
    will-change: auto;
  }

  .agent-cursor {
    opacity: 1;
  }
}
</style>
