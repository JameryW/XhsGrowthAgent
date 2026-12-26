import type { Directive } from 'vue'

interface MotionPauseElement extends HTMLElement {
  __motionPauseCleanup?: () => void
}

/**
 * v-motion-pause — pauses decorative CSS animations (via `.motion-paused`)
 * while the element is outside the viewport (plus a short pre-roll margin).
 * Apply it to the element that owns the animation or to an ancestor whose
 * scoped CSS pauses its `.motion-paused` descendants.
 *
 * Browsers already throttle hidden tabs; this guards the long-scroll case
 * where a public hero or dashboard aura would otherwise animate for minutes
 * below the fold. No rAF loop is involved — the observer only toggles a class.
 */
export const vMotionPause: Directive<MotionPauseElement> = {
  mounted(el) {
    if (typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[entries.length - 1]
        if (entry) el.classList.toggle('motion-paused', !entry.isIntersecting)
      },
      { rootMargin: '140px 0px' },
    )
    observer.observe(el)
    el.__motionPauseCleanup = () => {
      observer.disconnect()
      el.classList.remove('motion-paused')
    }
  },
  unmounted(el) {
    el.__motionPauseCleanup?.()
    delete el.__motionPauseCleanup
  },
}
