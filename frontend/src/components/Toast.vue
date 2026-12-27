<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useToastStore } from "@/stores/toast"
import type { ToastType } from "@/stores/toast"
import AppIcon from "@/components/AppIcon.vue"

const { t } = useI18n()

const toastStore = useToastStore()

const toastStyles: Record<ToastType, {
  borderClass: string
  bgClass: string
  iconVariant: 'pink' | 'cyan' | 'purple' | 'peach' | 'white'
  icon: string
}> = {
  info: {
    borderClass: "border-[rgba(var(--studio-accent-rgb),0.28)]",
    bgClass: "dark-explicit bg-[color:var(--studio-surface)]",
    iconVariant: 'pink',
    icon: "Info",
  },
  success: {
    borderClass: "border-[rgba(var(--studio-pine-rgb),0.28)]",
    bgClass: "dark-explicit bg-[color:var(--studio-surface)]",
    iconVariant: 'cyan',
    icon: "CheckCircle",
  },
  warning: {
    borderClass: "border-[rgba(var(--studio-gold-rgb),0.28)]",
    bgClass: "dark-explicit bg-[color:var(--studio-surface)]",
    iconVariant: 'peach',
    icon: "AlertTriangle",
  },
  error: {
    borderClass: "border-[rgba(var(--studio-plum-rgb),0.3)]",
    bgClass: "dark-explicit bg-[color:var(--studio-surface)]",
    iconVariant: 'purple',
    icon: "XCircle",
  },
}

function closeToast(id: string) {
  toastStore.removeToast(id)
}

// Keyboard: Escape to dismiss latest toast
function handleKeyDown(e: KeyboardEvent) {
  if (e.key === 'Escape' && toastStore.toasts.length > 0) {
    const latestToast = toastStore.toasts[toastStore.toasts.length - 1]
    closeToast(latestToast.id)
  }
}

onMounted(() => {
  window.addEventListener('keydown', handleKeyDown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', handleKeyDown)
})
</script>

<template>
  <div class="fixed top-16 right-4 z-modal flex flex-col gap-2 max-w-sm pointer-events-none" role="region" :aria-label="t('toast.notifications')">
    <TransitionGroup name="toast">
      <div
        v-for="toast in toastStore.toasts"
        :key="toast.id"
        class="p-4 rounded-xl liquid-glass-elevated pointer-events-auto"
        :class="[toastStyles[toast.type].borderClass]"
        role="alert"
        :aria-live="toast.type === 'error' ? 'assertive' : 'polite'"
      >
        <div class="flex items-start gap-3">
          <!-- Icon -->
          <div class="dark-explicit w-8 h-8 rounded-lg flex items-center justify-center bg-[color:var(--studio-surface-soft)]">
            <AppIcon
              :name="toastStyles[toast.type].icon"
              size="md"
              :variant="toastStyles[toast.type].iconVariant"
              :aria-label="toast.type"
            />
          </div>

          <!-- Content -->
          <div class="flex-1 min-w-0">
            <h4 class="dark-explicit text-sm font-semibold text-[color:var(--studio-ink)] truncate">
              {{ toast.title }}
            </h4>
            <p v-if="toast.message" class="dark-explicit text-xs text-[color:var(--studio-muted)] mt-1 line-clamp-2 leading-relaxed">
              {{ toast.message }}
            </p>
          </div>

          <!-- Close button -->
          <button
            class="dark-explicit w-6 h-6 rounded-lg flex items-center justify-center text-[color:var(--studio-muted)] hover:text-[color:var(--studio-ink)] hover:bg-[color:var(--studio-surface-soft)] transition-all duration-150"
            @click="closeToast(toast.id)"
            :aria-label="t('common.close')"
          >
            <AppIcon name="X" size="sm" variant="muted" />
          </button>
        </div>

        <!-- Progress bar for auto-dismiss -->
        <div class="dark-explicit mt-3 h-1 bg-[color:var(--studio-surface-soft)] rounded-full overflow-hidden">
          <div
            class="h-full rounded-full animate-progress"
            :class="toast.type === 'error' ? 'bg-[color:var(--studio-plum)]' : toast.type === 'warning' ? 'bg-[color:var(--studio-gold)]' : toast.type === 'success' ? 'bg-[color:var(--studio-pine)]' : 'bg-[color:var(--studio-accent)]'"
          />
        </div>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.toast-enter-active {
  transition: all 0.4s ease-out;
}

.toast-leave-active {
  transition: all 0.3s ease-in;
}

.toast-enter-from {
  opacity: 0;
  transform: translateX(20px) scale(0.95);
}

.toast-leave-to {
  opacity: 0;
  transform: translateX(20px) scale(0.95);
}

.toast-move {
  transition: transform 0.3s ease;
}

.line-clamp-2 {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.animate-progress {
  animation: progress-shrink 5s linear forwards;
}

@keyframes progress-shrink {
  from { width: 100%; }
  to { width: 0%; }
}
</style>