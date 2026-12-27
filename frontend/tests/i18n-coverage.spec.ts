import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import i18n from '@/locales'
import LanguageSwitcher from '@/components/LanguageSwitcher.vue'
import { useLanguageStore } from '@/stores/language'
import { localizeBuiltinText } from '@/utils/localizedBuiltins'
import { localizeNiche, nicheTranslationKey } from '@/utils/niche'

describe('bilingual coverage helpers', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
  })

  afterEach(() => {
    i18n.global.locale.value = 'zh-CN'
    document.documentElement.lang = 'zh-CN'
    localStorage.clear()
  })

  it('maps known niche identifiers for display without touching the canonical value', () => {
    const t = (key: string) => key
    expect(localizeNiche('家居', t)).toBe('home.form.niches.homeDecor')
    expect(localizeNiche('医美', t)).toBe('home.form.niches.aesthetic')
    expect(localizeNiche(' 母婴 ', t)).toBe('home.form.niches.baby')
    expect(nicheTranslationKey('亲子旅行')).toBeNull()
    expect(localizeNiche('亲子旅行', t)).toBe('亲子旅行')
    expect(localizeNiche('', t)).toBe('')
  })

  it('localizes built-in governance copy only in English and passes unknown data through', () => {
    expect(localizeBuiltinText('三档走查', 'en')).toBe('Three-tier walkthrough')
    expect(localizeBuiltinText('空态复审', 'en')).toBe('Empty-state re-review')
    expect(localizeBuiltinText('三档走查', 'zh-CN')).toBe('三档走查')
    expect(localizeBuiltinText('Custom finding', 'en')).toBe('Custom finding')
    expect(localizeBuiltinText('', 'en')).toBe('')
  })

  it('switches the full language control, persists it and updates html lang', async () => {
    const wrapper = mount(LanguageSwitcher)
    await flushPromises()
    const store = useLanguageStore()

    expect(wrapper.find('[data-testid="language-switch-zh"]').attributes('aria-pressed')).toBe('true')
    await wrapper.find('[data-testid="language-switch-en"]').trigger('click')
    await vi.waitFor(() => expect(store.currentLocale).toBe('en'))
    await flushPromises()
    expect(i18n.global.locale.value).toBe('en')
    expect(localStorage.getItem('language')).toBe('en')
    expect(document.documentElement.lang).toBe('en')
    expect(wrapper.find('[data-testid="language-switch-en"]').attributes('aria-pressed')).toBe('true')
    wrapper.unmount()
  })

  it('offers an accessible compact toggle that alternates between English and Chinese', async () => {
    const wrapper = mount(LanguageSwitcher, { props: { compact: true } })
    await flushPromises()
    const store = useLanguageStore()
    const button = wrapper.find('[data-testid="language-switch-compact"]')

    expect(button.attributes('aria-label')).toBe('切换到英文')
    expect(button.text()).toContain('EN')
    await button.trigger('click')
    await vi.waitFor(() => expect(store.currentLocale).toBe('en'))
    await flushPromises()
    expect(button.attributes('aria-label')).toBe('Switch to Chinese')
    expect(button.text()).toContain('中')
    await button.trigger('click')
    await vi.waitFor(() => expect(store.currentLocale).toBe('zh-CN'))
    await flushPromises()
    wrapper.unmount()
  })
})
