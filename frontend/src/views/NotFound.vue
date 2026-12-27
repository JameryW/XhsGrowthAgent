<script setup lang="ts">
import NeonButton from '@/components/NeonButton.vue'
import AppIcon from '@/components/AppIcon.vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()

const router = useRouter()

const goHome = () => {
  router.push('/start')
}

const goBack = () => {
  // Direct hits on a bad link have no in-app history — fall back to /start.
  if (window.history.state?.back) router.back()
  else router.push('/start')
}
</script>

<template>
  <main class="notfound-page" aria-labelledby="not-found-title">
    <section class="notfound-card studio-card studio-rise">
      <div class="notfound-grid" aria-hidden="true" />
      <span class="notfound-watermark" aria-hidden="true">404</span>
      <span class="notfound-mark" aria-hidden="true">
        <AppIcon name="SearchX" size="lg" variant="white" />
      </span>
      <p class="studio-eyebrow notfound-eyebrow">{{ t('notFound.label') }}</p>
      <h1 id="not-found-title" class="notfound-title studio-display">{{ t('notFound.title') }}</h1>
      <p class="notfound-message">{{ t('notFound.message') }}</p>
      <div class="notfound-actions">
        <NeonButton variant="pink" size="md" @click="goHome">
          <span class="inline-flex items-center gap-2">
            <AppIcon name="Home" size="sm" variant="white" aria-hidden="true" />
            <span>{{ t('notFound.backHome') }}</span>
          </span>
        </NeonButton>
        <NeonButton variant="ghost" size="md" @click="goBack">
          <span class="inline-flex items-center gap-2">
            <AppIcon name="ArrowLeft" size="sm" variant="pink" aria-hidden="true" />
            <span>{{ t('notFound.backPrev') }}</span>
          </span>
        </NeonButton>
      </div>
    </section>
  </main>
</template>

<style scoped>
.notfound-page {
  display: flex;
  min-height: 80vh;
  align-items: center;
  justify-content: center;
  padding: 1.5rem 0;
}

.notfound-card {
  position: relative;
  isolation: isolate;
  width: 100%;
  max-width: 39rem;
  overflow: hidden;
  border-radius: 28px;
  padding: clamp(2rem, 5vw, 3.5rem);
  text-align: center;
}

.notfound-grid {
  position: absolute;
  inset: 0;
  z-index: -1;
  background-image:
    linear-gradient(var(--studio-line) 1px, transparent 1px),
    linear-gradient(90deg, var(--studio-line) 1px, transparent 1px);
  background-size: 44px 44px;
  opacity: 0.45;
  -webkit-mask-image: radial-gradient(circle at 50% 40%, #000, transparent 78%);
  mask-image: radial-gradient(circle at 50% 40%, #000, transparent 78%);
}

.notfound-watermark {
  position: absolute;
  left: 50%;
  top: 0.1rem;
  z-index: -2;
  color: transparent;
  font-family: var(--studio-font-display);
  font-size: clamp(8rem, 24vw, 15rem);
  font-weight: 700;
  font-style: italic;
  letter-spacing: -0.07em;
  line-height: 1;
  -webkit-text-stroke: 1px var(--studio-line-strong);
  transform: translateX(-50%);
  user-select: none;
}

.notfound-mark {
  display: inline-flex;
  width: 3.2rem;
  height: 3.2rem;
  align-items: center;
  justify-content: center;
  margin-bottom: 1.2rem;
  border-radius: 16px;
  background: var(--studio-accent-fill);
  box-shadow: 0 18px 34px -18px rgba(var(--studio-accent-rgb), 0.6);
}

.notfound-eyebrow {
  justify-content: center;
}

.notfound-title {
  margin-top: 0.55rem;
  color: var(--studio-ink);
  font-size: clamp(4rem, 12vw, 7rem);
  letter-spacing: -0.06em;
  line-height: 0.95;
}

.notfound-message {
  margin: 1rem auto 0;
  max-width: 26rem;
  color: var(--studio-muted);
  font-size: 0.86rem;
  line-height: 1.75;
}

.notfound-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 0.6rem;
  margin-top: 1.75rem;
}
</style>
