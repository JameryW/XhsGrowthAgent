import { afterEach, describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent } from 'vue'
import { vMotionPause } from '@/directives/motionPause'
import { vPointerGlow } from '@/directives/pointerGlow'
import { vReveal } from '@/directives/reveal'
import { vSpotlight } from '@/directives/spotlight'

function stubMatchMedia({ reduced = false, coarse = false } = {}) {
  vi.spyOn(window, 'matchMedia').mockImplementation((query: string) => ({
    matches: query.includes('prefers-reduced-motion') ? reduced : query.includes('pointer: coarse') ? coarse : false,
    media: query,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }) as unknown as MediaQueryList)
}

function stubIntersectionObserver() {
  let callback: IntersectionObserverCallback | null = null
  const observe = vi.fn()
  const unobserve = vi.fn()
  const disconnect = vi.fn()
  class MockIntersectionObserver implements IntersectionObserver {
    readonly root = null
    readonly rootMargin = '140px 0px'
    readonly thresholds = [0]
    constructor(cb: IntersectionObserverCallback) {
      callback = cb
    }
    observe = observe
    unobserve = unobserve
    disconnect = disconnect
    takeRecords = () => []
  }
  vi.stubGlobal('IntersectionObserver', MockIntersectionObserver)
  return {
    observe,
    unobserve,
    disconnect,
    fire(target: Element, isIntersecting: boolean) {
      callback?.([{ target, isIntersecting } as IntersectionObserverEntry], {} as IntersectionObserver)
    },
  }
}

describe('vMotionPause', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('pauses only while outside the viewport and cleans up on unmount', () => {
    const io = stubIntersectionObserver()
    const wrapper = mount(defineComponent({
      directives: { motionPause: vMotionPause },
      template: '<section v-motion-pause data-test="target" />',
    }))
    const el = wrapper.find('[data-test="target"]').element
    expect(el.classList.contains('motion-paused')).toBe(false)
    expect(io.observe).toHaveBeenCalledWith(el)

    io.fire(el, false)
    expect(el.classList.contains('motion-paused')).toBe(true)
    io.fire(el, true)
    expect(el.classList.contains('motion-paused')).toBe(false)

    wrapper.unmount()
    expect(io.disconnect).toHaveBeenCalledTimes(1)
    expect(el.classList.contains('motion-paused')).toBe(false)
  })
})

describe('vReveal settle cleanup', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('drops reveal-base after the opacity transition completes', () => {
    stubMatchMedia({ reduced: false })
    const io = stubIntersectionObserver()
    const wrapper = mount(defineComponent({
      directives: { reveal: vReveal },
      template: '<div v-reveal="60" data-test="target" />',
    }))
    const el = wrapper.find('[data-test="target"]').element as HTMLElement
    expect(el.classList.contains('reveal-base')).toBe(true)

    io.fire(el, true)
    expect(el.classList.contains('reveal-visible')).toBe(true)
    expect(el.classList.contains('reveal-base')).toBe(true)

    const ended = new Event('transitionend', { bubbles: true })
    Object.defineProperty(ended, 'propertyName', { value: 'opacity' })
    el.dispatchEvent(ended)
    expect(el.classList.contains('reveal-base')).toBe(false)
    expect(el.classList.contains('reveal-settled')).toBe(true)
    expect(el.classList.contains('reveal-visible')).toBe(true)
    wrapper.unmount()
  })

  it('skips the hidden state entirely under reduced motion', () => {
    stubMatchMedia({ reduced: true })
    stubIntersectionObserver()
    const wrapper = mount(defineComponent({
      directives: { reveal: vReveal },
      template: '<div v-reveal data-test="target" />',
    }))
    const el = wrapper.find('[data-test="target"]').element
    expect(el.classList.contains('reveal-visible')).toBe(true)
    expect(el.classList.contains('reveal-base')).toBe(false)
    wrapper.unmount()
  })
})

describe('vSpotlight compositor offsets', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('writes offsets relative to the card centre', async () => {
    stubMatchMedia({ reduced: false, coarse: false })
    const wrapper = mount(defineComponent({
      directives: { spotlight: vSpotlight },
      template: '<div v-spotlight data-test="target" />',
    }))
    const el = wrapper.find('[data-test="target"]').element as HTMLElement
    vi.spyOn(el, 'getBoundingClientRect').mockReturnValue({
      left: 100, top: 50, width: 200, height: 100, right: 300, bottom: 150, x: 100, y: 50, toJSON: () => ({}),
    })
    el.dispatchEvent(new MouseEvent('pointerenter'))
    el.dispatchEvent(new MouseEvent('pointermove', { clientX: 130, clientY: 90 }))
    await new Promise(resolve => requestAnimationFrame(resolve))
    expect(el.style.getPropertyValue('--sx')).toBe('-70px')
    expect(el.style.getPropertyValue('--sy')).toBe('-10px')
    wrapper.unmount()
  })
})

describe('vPointerGlow compositor offsets', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('tracks a fine pointer relative to the hero centre and fades on leave', async () => {
    stubMatchMedia({ reduced: false, coarse: false })
    const wrapper = mount(defineComponent({
      directives: { pointerGlow: vPointerGlow },
      template: '<section v-pointer-glow data-test="target" />',
    }))
    const el = wrapper.find('[data-test="target"]').element as HTMLElement
    vi.spyOn(el, 'getBoundingClientRect').mockReturnValue({
      left: 100, top: 50, width: 200, height: 100, right: 300, bottom: 150, x: 100, y: 50, toJSON: () => ({}),
    })
    el.dispatchEvent(new MouseEvent('pointerenter', { clientX: 160, clientY: 110 }))
    el.dispatchEvent(new MouseEvent('pointermove', { clientX: 170, clientY: 120 }))
    await new Promise(resolve => requestAnimationFrame(resolve))
    await new Promise(resolve => requestAnimationFrame(resolve))
    expect(el.classList.contains('pointer-glow-active')).toBe(true)
    expect(el.style.getPropertyValue('--pgx')).toBe('-30px')
    expect(el.style.getPropertyValue('--pgy')).toBe('20px')
    el.dispatchEvent(new MouseEvent('pointerleave'))
    expect(el.classList.contains('pointer-glow-active')).toBe(false)
    wrapper.unmount()
  })

  it('installs no glow behaviour for coarse pointers or reduced motion', async () => {
    for (const flags of [{ coarse: true }, { reduced: true }]) {
      vi.restoreAllMocks()
      stubMatchMedia(flags)
      const wrapper = mount(defineComponent({
        directives: { pointerGlow: vPointerGlow },
        template: '<section v-pointer-glow data-test="target" />',
      }))
      const el = wrapper.find('[data-test="target"]').element as HTMLElement
      el.dispatchEvent(new MouseEvent('pointerenter', { clientX: 160, clientY: 110 }))
      el.dispatchEvent(new MouseEvent('pointermove', { clientX: 170, clientY: 120 }))
      await new Promise(resolve => requestAnimationFrame(resolve))
      expect(el.classList.contains('pointer-glow-active')).toBe(false)
      expect(el.style.getPropertyValue('--pgx')).toBe('')
      wrapper.unmount()
    }
  })
})
