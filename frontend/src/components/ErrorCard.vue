<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ErrorType } from '@/types/error'
import AppIcon from '@/components/AppIcon.vue'
import NeonButton from '@/components/NeonButton.vue'

const { t } = useI18n()

/**
 * Tailwind class mapping for error types
 */
const ERROR_BG_CLASSES: Record<ErrorType, string> = {
  api: 'bg-rose-50/80 border-rose-200/50 dark:bg-rose-950/40 dark:border-rose-500/30 dark-explicit',
  timeout: 'bg-amber-50/80 border-amber-200/50 dark:bg-amber-950/40 dark:border-amber-500/30 dark-explicit',
  unknown: 'bg-violet-50/80 border-violet-200/50 dark:bg-violet-950/40 dark:border-violet-500/30 dark-explicit',
  retry_success: 'bg-green-50/80 border-green-200/50 dark:bg-emerald-950/40 dark:border-emerald-500/30 dark-explicit',
}

const ERROR_ICON_BG_CLASSES: Record<ErrorType, string> = {
  api: 'bg-rose-100 dark:bg-rose-900/50 dark-explicit',
  timeout: 'bg-amber-100 dark:bg-amber-900/50 dark-explicit',
  unknown: 'bg-violet-100 dark:bg-violet-900/50 dark-explicit',
  retry_success: 'bg-green-100 dark:bg-emerald-900/50 dark-explicit',
}

const ERROR_TEXT_CLASSES: Record<ErrorType, { title: string; message: string }> = {
  api: { title: 'text-rose-700 dark:text-rose-300 dark-explicit', message: 'text-rose-600 dark:text-rose-300 dark-explicit' },
  timeout: { title: 'text-amber-700 dark:text-amber-300 dark-explicit', message: 'text-amber-600 dark:text-amber-300 dark-explicit' },
  unknown: { title: 'text-violet-700 dark:text-violet-300 dark-explicit', message: 'text-violet-600 dark:text-violet-300 dark-explicit' },
  retry_success: { title: 'text-green-700 dark:text-emerald-300 dark-explicit', message: 'text-green-600 dark:text-emerald-300 dark-explicit' },
}

// Props
const props = defineProps<{
  type: ErrorType
  message: string
  retryCount?: number
}>()

// Emits
const emit = defineEmits<{
  retry: []
  dismiss: []
}>()

// Shake animation state
const isShaking = ref(false)
let shakeTimer: ReturnType<typeof setTimeout> | undefined

// Trigger shake animation on mount and clear the timer when navigating away so
// a late callback never touches an unmounted component (or a torn-down test env).
onMounted(() => {
  isShaking.value = true
  shakeTimer = setTimeout(() => {
    isShaking.value = false
    shakeTimer = undefined
  }, 300)
})
onUnmounted(() => {
  if (shakeTimer !== undefined) clearTimeout(shakeTimer)
  shakeTimer = undefined
})

// Computed
const bgClasses = computed(() => ERROR_BG_CLASSES[props.type])
const iconBgClasses = computed(() => ERROR_ICON_BG_CLASSES[props.type])
const textClasses = computed(() => ERROR_TEXT_CLASSES[props.type])
const iconName = computed(() => {
  switch (props.type) {
    case 'api':
      return 'AlertCircle'
    case 'timeout':
      return 'Clock'
    case 'unknown':
      return 'HelpCircle'
    case 'retry_success':
      return 'CheckCircle'
    default:
      return 'AlertCircle'
  }
})
const iconVariant = computed(() => {
  switch (props.type) {
    case 'api':
      return 'purple'
    case 'timeout':
      return 'peach'
    case 'unknown':
      return 'pink'
    case 'retry_success':
      return 'cyan'
    default:
      return 'purple'
  }
})
const title = computed(() => {
  switch (props.type) {
    case 'api':
      return t('common.apiError')
    case 'timeout':
      return t('common.timeoutError')
    case 'unknown':
      return t('common.unknownError')
    case 'retry_success':
      return t('common.retrySuccess')
    default:
      return t('common.error')
  }
})
const showRetryButton = computed(() => props.type !== 'retry_success')
const retryButtonText = computed(() => {
  if (props.retryCount && props.retryCount > 0) {
    return t('common.retryCount', { count: props.retryCount })
  }
  return t('common.retry')
})
</script>

<template>
  <div class="rounded-2xl p-6 border" :class="[bgClasses, { 'shake-animation': isShaking }]">
    <div class="flex items-start gap-4">
      <!-- Error icon -->
      <div class="w-12 h-12 rounded-xl flex items-center justify-center" :class="iconBgClasses">
        <AppIcon :name="iconName" size="lg" :variant="iconVariant" />
      </div>

      <!-- Error content -->
      <div class="flex-1">
        <h3 class="text-lg font-semibold mb-1" :class="textClasses.title">
          {{ title }}
        </h3>
        <p class="text-sm mb-2" :class="textClasses.message">
          {{ message }}
        </p>
        <p v-if="retryCount && retryCount > 0" class="text-xs opacity-70" :class="textClasses.message">
          {{ t('common.retriedTimes', { count: retryCount }) }}
        </p>
      </div>

      <!-- Actions -->
      <div class="flex flex-col gap-2">
        <NeonButton
          v-if="showRetryButton"
          variant="pink"
          size="sm"
          @click="emit('retry')"
        >
          <span class="inline-flex items-center gap-2">
            <AppIcon name="RefreshCw" size="sm" variant="white" />
            <span>{{ retryButtonText }}</span>
          </span>
        </NeonButton>
        <NeonButton
          variant="ghost"
          size="sm"
          :class="textClasses.message"
          @click="emit('dismiss')"
        >
          <span class="inline-flex items-center gap-2">
            <AppIcon name="X" size="sm" :variant="iconVariant" />
            <span>{{ t('common.close') }}</span>
          </span>
        </NeonButton>
      </div>
    </div>
  </div>
</template>

<style scoped>
.shake-animation {
  animation: shake 300ms ease-in-out;
}

@keyframes shake {
  0%, 100% {
    transform: translateX(0);
  }
  10%, 30%, 50%, 70%, 90% {
    transform: translateX(-4px);
  }
  20%, 40%, 60%, 80% {
    transform: translateX(4px);
  }
}
</style>
