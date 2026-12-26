import type { Directive } from 'vue'

let observer: IntersectionObserver | null = null

interface RevealElement extends HTMLElement {
  __revealCleanup?: () => void
}

function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined'
    && typeof window.matchMedia === 'function'
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/**
 * Once the entrance transition has finished, drop the `will-change` hint and
 * the persistent `transform: translateY(0)` from `.reveal-base`. Hover lifts
 * and later transitions on the element are then free to use their own timings.
 * A fallback timer covers jsdom, hidden tabs and transitions interrupted by
 * display changes (where `transitionend` may not fire).
 */
function scheduleRevealSettle(el: RevealElement) {
  el.__revealCleanup?.()
  const delay = Number.parseFloat(el.style.getPropertyValue('--reveal-delay')) || 0
  let settled = false
  let timer = 0

  const finish = () => {
    if (settled) return
    settled = true
    el.removeEventListener('transitionend', onEnd)
    window.clearTimeout(timer)
    el.classList.remove('reveal-base')
    el.classList.add('reveal-settled')
    delete el.__revealCleanup
  }
  const onEnd = (event: TransitionEvent) => {
    if (event.target === el && (event.propertyName === 'opacity' || event.propertyName === 'transform')) {
      finish()
    }
  }

  timer = window.setTimeout(finish, delay + 950)
  el.addEventListener('transitionend', onEnd)
  el.__revealCleanup = () => {
    settled = true
    el.removeEventListener('transitionend', onEnd)
    window.clearTimeout(timer)
    delete el.__revealCleanup
  }
}

function getObserver(): IntersectionObserver | null {
  if (typeof IntersectionObserver === 'undefined') return null
  if (!observer) {
    observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue
          entry.target.classList.add('reveal-visible')
          observer?.unobserve(entry.target)
          scheduleRevealSettle(entry.target as RevealElement)
        }
      },
      { threshold: 0.15, rootMargin: '0px 0px -6% 0px' },
    )
  }
  return observer
}

/**
 * v-reveal — fades/slides an element in the first time it scrolls into view.
 * Binding value: optional stagger delay in ms (`v-reveal="120"`).
 * Styles live in `src/styles/public-pages.css` (.reveal-base/.reveal-visible).
 * Falls back to immediately visible when IntersectionObserver is unavailable.
 */
export const vReveal: Directive<RevealElement, number | string | undefined> = {
  mounted(el, binding) {
    const delay = Number(binding.value)
    if (Number.isFinite(delay) && delay > 0) {
      el.style.setProperty('--reveal-delay', `${Math.round(delay)}ms`)
    }
    const activeObserver = getObserver()
    if (!activeObserver || prefersReducedMotion()) {
      el.classList.add('reveal-visible')
      return
    }
    el.classList.add('reveal-base')
    activeObserver.observe(el)
  },
  unmounted(el) {
    el.__revealCleanup?.()
    observer?.unobserve(el)
  },
}
