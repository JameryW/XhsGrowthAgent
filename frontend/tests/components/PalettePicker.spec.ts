import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import PalettePicker from '@/components/PalettePicker.vue'
import { useThemeStore } from '@/stores/theme'

describe('PalettePicker', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    document.body.innerHTML = ''
  })

  afterEach(() => {
    document.body.innerHTML = ''
    document.documentElement.removeAttribute('data-palette')
    document.documentElement.classList.remove('dark')
    localStorage.clear()
  })

  it('lists all schemes, applies one immediately, persists it and closes the menu', async () => {
    const wrapper = mount(PalettePicker, { attachTo: document.body })
    const trigger = wrapper.find('[data-testid="palette-picker-trigger"]')
    expect(trigger.attributes('aria-expanded')).toBe('false')
    await trigger.trigger('click')
    await flushPromises()
    expect(trigger.attributes('aria-expanded')).toBe('true')
    const options = Array.from(document.querySelectorAll<HTMLElement>('[role="menuitemradio"]'))
    expect(options).toHaveLength(4)
    expect(options[0].getAttribute('aria-checked')).toBe('true')

    options[1].click()
    await nextTick()
    await flushPromises()
    const store = useThemeStore()
    expect(store.palette).toBe('cedar')
    expect(document.documentElement.dataset.palette).toBe('cedar')
    expect(localStorage.getItem('xhs-palette')).toBe('cedar')
    expect(trigger.attributes('aria-expanded')).toBe('false')
    wrapper.unmount()
  })

  it('closes on Escape and restores focus to the trigger', async () => {
    const wrapper = mount(PalettePicker, { attachTo: document.body })
    const trigger = wrapper.find('[data-testid="palette-picker-trigger"]')
    await trigger.trigger('click')
    await flushPromises()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await nextTick()
    expect(trigger.attributes('aria-expanded')).toBe('false')
    expect(document.activeElement).toBe(trigger.element)
    wrapper.unmount()
  })
})
