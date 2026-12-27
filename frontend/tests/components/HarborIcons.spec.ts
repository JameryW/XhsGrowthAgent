import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import AppIcon from '@/components/AppIcon.vue'
import BrandMark from '@/components/BrandMark.vue'
import { HARBOR_GLYPHS } from '@/components/icons/harborGlyphs'

describe('Harbor iconography', () => {
  it('renders bespoke harbor glyphs on the shared 24px stroke grid', () => {
    expect(Object.keys(HARBOR_GLYPHS).length).toBeGreaterThanOrEqual(50)
    const wrapper = mount(AppIcon, { props: { name: 'Sparkles', size: 'sm', variant: 'pink' } })
    const svg = wrapper.find('svg.harbor-glyph')
    expect(svg.exists()).toBe(true)
    expect(svg.attributes('viewBox')).toBe('0 0 24 24')
    expect(svg.attributes('width')).toBe('16')
    expect(svg.attributes('stroke-width')).toBe('1.7')
    expect(svg.attributes('stroke-linecap')).toBe('round')
    expect(svg.attributes('aria-hidden')).toBe('true')
    expect(svg.html()).toContain('<path')
  })

  it('keeps the Lucide fallback for rarer utility glyphs at the same stroke weight', () => {
    const wrapper = mount(AppIcon, { props: { name: 'Baby', size: 'md', ariaLabel: 'Baby' } })
    const svg = wrapper.find('svg.harbor-fallback')
    expect(svg.exists()).toBe(true)
    expect(svg.attributes('stroke-width')).toBe('1.7')
    expect(svg.attributes('role')).toBe('img')
    expect(svg.attributes('aria-label')).toBe('Baby')
  })

  it('renders the twin-sail Harbor brand mark as decorative vector art', () => {
    const wrapper = mount(BrandMark)
    const svg = wrapper.find('svg.brand-mark')
    expect(svg.exists()).toBe(true)
    expect(svg.attributes('viewBox')).toBe('0 0 32 32')
    expect(svg.attributes('aria-hidden')).toBe('true')
    expect(svg.findAll('path')).toHaveLength(3)
    expect(svg.findAll('circle')).toHaveLength(1)
  })
})
