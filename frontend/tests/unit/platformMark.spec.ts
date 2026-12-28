import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import PlatformMark from '@/components/PlatformMark.vue'

const PRIMARY_PLATFORMS = ['x', 'xhs', 'hongguo', 'douyin', 'bilibili', 'zhihu', 'weibo', 'wechat_mp']

describe('PlatformMark', () => {
  it.each(PRIMARY_PLATFORMS)('renders a dedicated SVG platform mark for %s', (platform) => {
    const wrapper = mount(PlatformMark, { props: { platform, size: 'md' } })
    expect(wrapper.attributes('data-platform')).toBe(platform)
    expect(wrapper.attributes('aria-hidden')).toBe('true')
    expect(wrapper.find('svg').exists()).toBe(true)
  })

  it('falls back to a compact letter tile for legacy or unknown adapters', () => {
    const wrapper = mount(PlatformMark, { props: { platform: 'own_site', size: 'sm' } })
    expect(wrapper.find('svg').exists()).toBe(false)
    expect(wrapper.text()).toBe('OW')
    expect(wrapper.classes()).toContain('platform-mark--sm')
  })
})
