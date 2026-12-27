<!-- frontend/src/components/PageTransition.vue -->
<script setup lang="ts">
/**
 * PageTransition component
 * Vue transition wrapper with fade + slide animation
 * Route components are lazy loaded, so keep them inside Suspense. The
 * transition intentionally does not use out-in: Vue Router resolves lazy
 * route components asynchronously and out-in can remove the old page before
 * the new component has a renderable vnode, leaving a blank RouterView.
 */
import { useI18n } from 'vue-i18n'

interface Props {
  /** Transition duration in milliseconds */
  duration?: number
}

const props = withDefaults(defineProps<Props>(), {
  duration: 200
})

const { t } = useI18n()

// Compute transition style based on duration
const transitionStyle = {
  '--transition-duration': `${props.duration}ms`
}
</script>

<template>
  <RouterView v-slot="{ Component, route }">
    <Transition
      :name="route.name === 'showcase' || route.name === 'replay' ? 'page-fade' : 'fade-slide'"
      :style="transitionStyle"
    >
      <Suspense timeout="0">
        <!-- Query-only changes (for example Replay's ?step=) should update the
             mounted view through its reactive route watcher, not remount the
             whole page and replay its entrance animation. -->
        <component :is="Component" :key="route.path" />
        <template #fallback>
          <div class="page-transition-loading" role="status" aria-busy="true" :aria-label="t('common.loadingPage')">
            <span class="dark-explicit h-8 w-8 rounded-full border-2 border-slate-200 border-t-teal-500 animate-spin dark:border-slate-700 dark:border-t-teal-400" aria-hidden="true" />
          </div>
        </template>
      </Suspense>
    </Transition>
  </RouterView>
</template>

<style scoped>
/* Fade slide transition styles */
.fade-slide-enter-active {
  animation: fade-slide-in var(--transition-duration, 200ms) cubic-bezier(0.16, 1, 0.3, 1) both;
}

.fade-slide-leave-active {
  animation: fade-slide-out var(--transition-duration, 200ms) cubic-bezier(0.4, 0, 1, 1) both;
  /* No out-in mode (see script note), so the leaving page overlaps the
     entering one: pull it out of flow to avoid stacking/scroll jumps. */
  position: absolute;
  inset: 0;
  width: 100%;
  pointer-events: none;
}

/* Immersive public pages own fixed backdrop layers. Translating their route
   wrapper would temporarily turn it into the containing block for those fixed
   layers, then snap them back to the viewport when the class is removed (a
   measurable CLS on first paint). Fade only keeps the stage steady. */
.page-fade-enter-active {
  animation: page-fade-in var(--transition-duration, 200ms) ease both;
}

.page-fade-leave-active {
  animation: page-fade-out var(--transition-duration, 200ms) ease both;
  position: absolute;
  inset: 0;
  width: 100%;
  pointer-events: none;
}

.page-transition-loading {
  display: flex;
  min-height: 12rem;
  align-items: center;
  justify-content: center;
}

@keyframes fade-slide-in {
  from {
    opacity: 0;
    transform: translate3d(0, 12px, 0);
  }
  to {
    opacity: 1;
    transform: translate3d(0, 0, 0);
  }
}

@keyframes fade-slide-out {
  from {
    opacity: 1;
    transform: translate3d(0, 0, 0);
  }
  to {
    opacity: 0;
    transform: translate3d(0, -6px, 0);
  }
}

@keyframes page-fade-in {
  from { opacity: 0; }
  to { opacity: 1; }
}

@keyframes page-fade-out {
  from { opacity: 1; }
  to { opacity: 0.001; }
}

@media (prefers-reduced-motion: reduce) {
  .fade-slide-enter-active,
  .fade-slide-leave-active,
  .page-fade-enter-active,
  .page-fade-leave-active {
    animation: none;
  }
}
</style>
