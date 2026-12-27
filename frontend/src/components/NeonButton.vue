<script setup lang="ts">
import { computed, ref, watch, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { cn } from '@/utils/cn'

const { t } = useI18n()

interface Props {
  variant?: 'pink' | 'cyan' | 'purple' | 'peach' | 'ghost'
  size?: 'xs' | 'sm' | 'md' | 'lg'
  disabled?: boolean
  loading?: boolean
  success?: boolean
  ariaLabel?: string
  title?: string // Tooltip text
}

const props = withDefaults(defineProps<Props>(), {
  variant: 'pink',
  size: 'md',
  disabled: false,
  loading: false,
  success: false,
  ariaLabel: '',
  title: '',
})

const emit = defineEmits<{
  click: [event: MouseEvent]
}>()

// Success animation state
const showSuccessAnimation = ref(false)

// Watch success prop for animation trigger
watch(
  () => props.success,
  (newSuccess, oldSuccess) => {
    if (newSuccess && !oldSuccess) {
      showSuccessAnimation.value = true
      setTimeout(() => {
        showSuccessAnimation.value = false
      }, 600)
    }
  }
)

// Cleanup on unmount
onUnmounted(() => {
  showSuccessAnimation.value = false
})

const variantClasses = computed(() => {
  const variants = {
    pink: 'studio-btn-primary',
    cyan: 'studio-btn-pine',
    purple: 'studio-btn-ink',
    peach: 'studio-btn-gold',
    ghost: 'studio-btn-line',
  }
  return variants[props.variant]
})

const sizeClasses = computed(() => {
  const sizes = {
    xs: 'studio-btn-sm',
    sm: 'studio-btn-sm',
    md: '',
    lg: 'studio-btn-lg',
  }
  return sizes[props.size]
})

const statusIconVariant = computed(() => (props.variant === 'ghost' ? 'pink' : 'white'))

const handleClick = (e: MouseEvent) => {
  if (!props.disabled && !props.loading) {
    emit('click', e)
  }
}
</script>

<template>
  <button
    @click="handleClick"
    :disabled="disabled || loading"
    :aria-label="ariaLabel || undefined"
    :aria-busy="loading"
    :title="title || undefined"
    :class="[
      'studio-btn relative overflow-hidden transition-all duration-200',
      variant !== 'ghost' && variant !== 'purple' && 'text-white',
      variantClasses,
      sizeClasses,
      { 'scale-bounce-animation': showSuccessAnimation },
    ]"
  >
    <!-- Content -->
    <span :class="cn('relative z-10 flex items-center justify-center gap-2', loading && 'opacity-80')">
      <span v-if="loading" class="inline-flex items-center gap-2">
        <AppIcon name="Loader2" size="sm" :variant="statusIconVariant" animate :aria-label="t('common.loading')" />
        <span>{{ t('common.loading') }}</span>
      </span>
      <span v-else-if="success" class="inline-flex items-center gap-2">
        <AppIcon name="Check" size="sm" :variant="statusIconVariant" :aria-label="t('common.success')" />
        <slot />
      </span>
      <slot v-else />
    </span>
  </button>
</template>

<style scoped>
.scale-bounce-animation {
  animation: scale-bounce 600ms ease-out;
}

@keyframes scale-bounce {
  0% {
    transform: scale(1);
  }
  30% {
    transform: scale(1.1);
  }
  50% {
    transform: scale(0.95);
  }
  70% {
    transform: scale(1.05);
  }
  100% {
    transform: scale(1);
  }
}
</style>
