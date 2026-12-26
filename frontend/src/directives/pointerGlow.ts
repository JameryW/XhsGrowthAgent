import type { Directive } from 'vue'

interface PointerGlowElement extends HTMLElement {
  __pointerGlowCleanup?: () => void
}

/**
 * v-pointer-glow — one soft, compositor-only light that follows a fine pointer
 * across a hero surface. Offsets are written as CSS variables relative to the
 * element centre; `.pointer-glow-layer` translates its pre-painted radial
 * gradient sprite. Coarse pointers and reduced-motion users install no
 * listeners at all (touch/keyboard UX is unchanged).
 */
export const vPointerGlow: Directive<PointerGlowElement> = {
  mounted(el: PointerGlowElement) {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const coarse = window.matchMedia('(pointer: coarse)').matches
    if (reduced || coarse) return

    let rafId = 0
    let lastX = 0
    let lastY = 0

    const commit = () => {
      rafId = 0
      const rect = el.getBoundingClientRect()
      el.style.setProperty('--pgx', `${Math.round(lastX - rect.left - rect.width / 2)}px`)
      el.style.setProperty('--pgy', `${Math.round(lastY - rect.top - rect.height / 2)}px`)
    }

    const onMove = (event: PointerEvent) => {
      lastX = event.clientX
      lastY = event.clientY
      if (rafId) return
      rafId = window.requestAnimationFrame(commit)
    }
    const onEnter = (event: PointerEvent) => {
      lastX = event.clientX
      lastY = event.clientY
      if (!rafId) rafId = window.requestAnimationFrame(commit)
      el.classList.add('pointer-glow-active')
    }
    const onLeave = () => el.classList.remove('pointer-glow-active')

    el.addEventListener('pointerenter', onEnter)
    el.addEventListener('pointermove', onMove)
    el.addEventListener('pointerleave', onLeave)
    el.__pointerGlowCleanup = () => {
      el.removeEventListener('pointerenter', onEnter)
      el.removeEventListener('pointermove', onMove)
      el.removeEventListener('pointerleave', onLeave)
      if (rafId) window.cancelAnimationFrame(rafId)
      el.classList.remove('pointer-glow-active')
    }
  },
  unmounted(el: PointerGlowElement) {
    el.__pointerGlowCleanup?.()
    delete el.__pointerGlowCleanup
  },
}
