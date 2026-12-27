<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import NeonButton from '@/components/NeonButton.vue'
import AppIcon from '@/components/AppIcon.vue'
import BrandMark from '@/components/BrandMark.vue'
import { useAuthStore } from '@/stores'

const { t } = useI18n()

const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()

const username = ref('')
const password = ref('')
const localError = ref<string | null>(null)
const usernameInput = ref<HTMLInputElement | null>(null)

onMounted(() => {
  // Auto-focus username field
  usernameInput.value?.focus()
})

const handleLogin = async () => {
  localError.value = null

  if (!username.value.trim()) {
    localError.value = t('login.error.usernameRequired')
    return
  }
  if (!password.value.trim()) {
    localError.value = t('login.error.passwordRequired')
    return
  }

  try {
    await authStore.login(username.value.trim(), password.value.trim())
    // Redirect to intended destination or dashboard.  A console-user switch
    // needs a full navigation so every store drops the previous user's
    // in-memory account state (router.push would keep it alive).
    const redirect = safeRedirect(route.query.redirect)
    if (authStore.requiresFullReset) {
      window.location.assign(redirect)
    } else {
      router.push(redirect)
    }
  } catch (e: any) {
    localError.value = e.message || t('login.error.loginFailed')
    // Clear password on failed login
    password.value = ''
  }
}

const handleDismissError = () => {
  localError.value = null
}

/** Only allow same-origin absolute paths as post-login destinations.
 *  Rejects protocol-relative (`//evil.com`), scheme URLs and backslash
 *  tricks that `window.location.assign` would follow off-site. */
function safeRedirect(raw: unknown): string {
  const value = typeof raw === 'string' ? raw : ''
  if (/^\/(?!\/|\\)/.test(value)) return value
  return '/dashboard'
}
</script>

<template>
  <main class="login-page" aria-labelledby="login-title">
    <div class="login-shell studio-rise">
      <!-- Brand stage -->
      <aside class="login-stage">
        <div class="login-stage-grid" aria-hidden="true" />
        <div class="login-stage-glow" aria-hidden="true" />

        <div class="login-stage-brand">
          <span class="login-stage-mark" aria-hidden="true">
            <BrandMark />
          </span>
          <div>
            <p class="login-stage-brand-name">{{ t('nav.appName') }}</p>
            <p class="login-stage-brand-sub">{{ t('nav.brandEyebrow') }}</p>
          </div>
        </div>

        <div class="login-stage-body">
          <p class="login-stage-eyebrow">{{ t('home.eyebrow') }}</p>
          <h2 class="login-stage-title studio-display">{{ t('home.welcomeTitle') }}</h2>
          <p class="login-stage-copy">{{ t('home.welcomeSubtitle') }}</p>
        </div>

        <div class="login-stage-foot">
          <span class="login-stage-rule" aria-hidden="true" />
          <p>{{ t('login.version') }}</p>
        </div>
      </aside>

      <!-- Sign-in panel -->
      <section class="login-panel">
        <div class="login-panel-head">
          <p class="studio-eyebrow studio-eyebrow-plain">{{ t('nav.brandEyebrow') }}</p>
          <h1 id="login-title" class="login-title studio-display">{{ t('login.title') }}</h1>
          <p class="login-subtitle">{{ t('login.subtitle') }}</p>
        </div>

        <form @submit.prevent="handleLogin" class="login-form" :aria-label="t('login.title')">
          <div class="login-field-group">
            <label for="username" class="login-label">{{ t('login.username') }}</label>
            <div class="login-input-wrap">
              <AppIcon name="UserCheck" size="sm" variant="muted" class="login-input-icon" aria-hidden="true" />
              <input
                id="username"
                ref="usernameInput"
                v-model="username"
                type="text"
                autocomplete="username"
                class="studio-field login-field"
                :placeholder="t('login.usernamePlaceholder')"
              />
            </div>
          </div>

          <div class="login-field-group">
            <label for="password" class="login-label">{{ t('login.password') }}</label>
            <div class="login-input-wrap">
              <AppIcon name="Lock" size="sm" variant="muted" class="login-input-icon" aria-hidden="true" />
              <input
                id="password"
                v-model="password"
                type="password"
                autocomplete="current-password"
                class="studio-field login-field"
                :placeholder="t('login.passwordPlaceholder')"
              />
            </div>
          </div>

          <div v-if="localError" id="login-error" role="alert" class="login-error">
            <span class="login-error-icon" aria-hidden="true">
              <AppIcon name="AlertCircle" size="sm" variant="pink" />
            </span>
            <span class="min-w-0 flex-1 text-xs leading-5">{{ localError }}</span>
            <button
              type="button"
              @click="handleDismissError"
              class="studio-btn studio-btn-quiet !min-h-11 !min-w-11 !px-0"
              :aria-label="t('login.dismissError')"
            >
              <AppIcon name="X" size="sm" variant="pink" aria-hidden="true" />
            </button>
          </div>

          <NeonButton
            type="submit"
            variant="pink"
            size="lg"
            class="login-submit w-full"
            :loading="authStore.isLoading"
          >
            <span class="inline-flex items-center gap-2">
              <AppIcon name="LogIn" size="sm" variant="white" aria-hidden="true" />
              <span>{{ t('login.submit') }}</span>
              <AppIcon name="ArrowRight" size="sm" variant="white" class="ml-2" aria-hidden="true" />
            </span>
          </NeonButton>
        </form>

        <div class="login-panel-foot">
          <span class="login-foot-mark" aria-hidden="true">✦</span>
          <span>{{ t('nav.appName') }} · {{ t('login.version') }}</span>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.login-page {
  display: flex;
  min-height: min(82vh, 50rem);
  align-items: center;
  justify-content: center;
  padding: 1rem 0 2rem;
}

.login-shell {
  display: grid;
  width: 100%;
  max-width: 72rem;
  overflow: hidden;
  border: 1px solid var(--studio-line);
  border-radius: 30px;
  background: var(--studio-surface);
  box-shadow: var(--studio-shadow-lg);
}

.login-stage {
  position: relative;
  display: none;
  isolation: isolate;
  flex-direction: column;
  justify-content: space-between;
  overflow: hidden;
  min-height: 38rem;
  background: var(--studio-stage);
  padding: clamp(2rem, 4vw, 3.25rem);
  color: var(--studio-stage-ink);
}

.login-stage-grid {
  position: absolute;
  inset: 0;
  z-index: -1;
  background-image:
    linear-gradient(rgba(var(--studio-ink-rgb), 0.04) 1px, transparent 1px),
    linear-gradient(90deg, rgba(var(--studio-ink-rgb), 0.04) 1px, transparent 1px);
  background-size: 48px 48px;
  -webkit-mask-image: linear-gradient(160deg, #000 0%, transparent 78%);
  mask-image: linear-gradient(160deg, #000 0%, transparent 78%);
}

.login-stage-glow {
  position: absolute;
  left: -8rem;
  bottom: -12rem;
  z-index: -1;
  width: 34rem;
  height: 34rem;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(var(--studio-accent-rgb), 0.22) 0%, rgba(var(--studio-accent-rgb), 0.08) 40%, transparent 70%);
}

.login-stage::after {
  content: '✎';
  position: absolute;
  right: 2rem;
  top: 30%;
  z-index: -1;
  color: rgba(var(--studio-ink-rgb), 0.045);
  font-family: var(--studio-font-display);
  font-size: 15rem;
  line-height: 1;
  transform: rotate(-12deg);
  pointer-events: none;
}

.login-stage-brand {
  display: flex;
  align-items: center;
  gap: 0.8rem;
}

.login-stage-mark {
  display: inline-flex;
  width: 2.65rem;
  height: 2.65rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 14px;
  background: var(--studio-accent-fill);
  box-shadow: 0 14px 28px -14px rgba(var(--studio-accent-rgb), 0.6);
}

.login-stage-brand-name {
  color: var(--studio-stage-ink);
  font-family: var(--studio-font-display);
  font-size: 1.05rem;
  font-weight: 700;
  line-height: 1.35;
}

.login-stage-brand-sub {
  margin-top: 0.1rem;
  color: var(--studio-stage-muted);
  font-size: 10px;
  letter-spacing: 0.10em;
  line-height: 1.5;
}

.login-stage-body {
  padding-block: 2.5rem;
}

.login-stage-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 0.6rem;
  color: var(--studio-accent);
  font-size: 0.7rem;
  font-weight: 700;
  letter-spacing: 0.2em;
  line-height: 1.5;
}

.login-stage-eyebrow::before {
  content: '';
  width: 1.8rem;
  height: 1px;
  background: currentColor;
}

.login-stage-title {
  margin-top: 1.15rem;
  max-width: 27rem;
  color: var(--studio-stage-ink);
  font-size: clamp(2.6rem, 4.2vw, 3.7rem);
  letter-spacing: -0.04em;
  line-height: 1.16;
}

.login-stage-copy {
  margin-top: 1.15rem;
  max-width: 28rem;
  color: var(--studio-stage-muted);
  font-size: 0.86rem;
  line-height: 1.85;
  text-wrap: pretty;
}

.login-stage-foot {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  color: var(--studio-stage-muted);
  font-size: 0.72rem;
  line-height: 1.5;
}

.login-stage-rule {
  width: 2rem;
  height: 1px;
  background: rgba(var(--studio-ink-rgb), 0.22);
}

.login-panel {
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: clamp(1.5rem, 4.5vw, 4rem);
  background: var(--studio-surface);
}

.login-panel-head {
  margin-bottom: 2rem;
}

.login-title {
  margin-top: 0.7rem;
  color: var(--studio-ink);
  font-size: clamp(2.1rem, 3.5vw, 2.8rem);
  letter-spacing: -0.04em;
}

.login-subtitle {
  margin-top: 0.55rem;
  color: var(--studio-muted);
  font-size: 0.86rem;
  line-height: 1.75;
}

.login-form {
  display: flex;
  flex-direction: column;
  gap: 1.15rem;
}

.login-field-group {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}

.login-label {
  color: var(--studio-ink-soft);
  font-size: 0.75rem;
  font-weight: 650;
  letter-spacing: 0.04em;
  line-height: 1.5;
}

.login-input-wrap {
  position: relative;
}

.login-input-icon {
  position: absolute;
  left: 0.9rem;
  top: 50%;
  z-index: 1;
  transform: translateY(-50%);
  pointer-events: none;
}

.login-field {
  min-height: 3.15rem;
  padding-left: 2.65rem;
  font-size: 0.88rem;
}

.login-submit {
  min-height: 3.2rem;
  margin-top: 0.25rem;
  font-size: 0.9rem;
}

.login-error {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  border: 1px solid rgba(var(--studio-accent-rgb), 0.24);
  border-radius: 13px;
  background: var(--studio-accent-soft);
  padding: 0.45rem 0.35rem 0.45rem 0.65rem;
  color: var(--studio-accent-ink);
}

.login-error-icon {
  display: inline-flex;
  width: 1.75rem;
  height: 1.75rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  background: rgba(var(--studio-surface-rgb), 0.6);
}

.login-panel-foot {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  margin-top: 2.2rem;
  color: var(--studio-faint);
  font-size: 10.5px;
  letter-spacing: 0.03em;
  line-height: 1.6;
}

.login-foot-mark {
  color: var(--studio-accent);
  font-size: 0.85rem;
}

@media (min-width: 960px) {
  .login-shell {
    grid-template-columns: minmax(0, 1.02fr) minmax(0, 0.98fr);
  }

  .login-stage {
    display: flex;
  }

  .login-panel {
    padding: clamp(2.5rem, 4vw, 4rem);
  }
}

@media (max-width: 640px) {
  .login-shell {
    border-radius: 22px;
  }
}

/* Light theme: clean neutral sheet matching the rest of the workspace. */
html:not(.dark) .login-shell {
  border-color: var(--studio-line);
  box-shadow: 0 34px 74px -42px rgba(var(--studio-shadow-rgb), 0.2);
}

html:not(.dark) .login-stage {
  --studio-stage-ink: var(--studio-ink);
  --studio-stage-muted: var(--studio-muted);
  background:
    radial-gradient(24rem 22rem at 8% 104%, rgba(var(--studio-pine-rgb), 0.09), transparent 68%),
    linear-gradient(145deg, var(--studio-surface) 0%, var(--studio-surface-soft) 100%);
  color: var(--studio-ink);
}

html:not(.dark) .login-stage-grid {
  background-image:
    linear-gradient(rgba(var(--studio-ink-rgb), 0.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(var(--studio-ink-rgb), 0.05) 1px, transparent 1px);
}

html:not(.dark) .login-stage-glow {
  background:
    radial-gradient(circle at 26% 78%, rgba(var(--studio-accent-rgb), 0.14), transparent 45%),
    radial-gradient(circle at 80% 16%, rgba(var(--studio-plum-rgb), 0.1), transparent 48%),
    radial-gradient(circle at 82% 86%, rgba(var(--studio-pine-rgb), 0.1), transparent 48%);
}

html:not(.dark) .login-stage::after {
  color: rgba(var(--studio-ink-rgb), 0.05);
}

html:not(.dark) .login-stage-eyebrow {
  color: var(--studio-accent-ink);
}

html:not(.dark) .login-stage-rule {
  background: var(--studio-line-strong);
}

html:not(.dark) .login-stage-mark {
  box-shadow: 0 14px 28px -16px rgba(var(--studio-accent-rgb), 0.55);
}
</style>
