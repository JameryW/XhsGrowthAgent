import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import ReviewVersionHistory from '@/components/ReviewVersionHistory.vue'
import type { ContentVersion, CopyContent } from '@/types'

const VERSIONS: ContentVersion[] = [
  {
    version_id: 'v1',
    version_type: 'A',
    title: '旧标题',
    body: '旧正文内容',
    hashtags: ['#川西'],
    changes_summary: '调整了开头',
  },
  {
    version_id: 'v2',
    title: '第二版标题',
    body: '第二版正文',
    hashtags: [],
  },
]

const CURRENT: CopyContent = {
  title_candidates: ['新标题'],
  selected_title: '新标题',
  body_text: '新正文内容',
  hashtags: [],
  cta: '',
  emoji_usage: [],
  tone: 'friendly',
}

function mountHistory(versions: ContentVersion[], current?: CopyContent) {
  return mount(ReviewVersionHistory, { props: { versions, current } })
}

describe('ReviewVersionHistory', () => {
  it('is hidden without versions', () => {
    expect(mountHistory([]).find('[data-test="review-version-history"]').exists()).toBe(false)
  })

  it('renders version summaries', () => {
    const wrapper = mountHistory(VERSIONS, CURRENT)

    expect(wrapper.text()).toContain('版本历史')
    expect(wrapper.text()).toContain('旧标题')
    expect(wrapper.text()).toContain('调整了开头')
    expect(wrapper.text()).toContain('第二版标题')
  })

  it('expands a version and compares it with the current copy', async () => {
    const wrapper = mountHistory(VERSIONS, CURRENT)
    const button = wrapper.find('[data-test="toggle-version-body"]')

    expect(wrapper.text()).not.toContain('版本对比')
    await button.trigger('click')
    expect(button.attributes('aria-expanded')).toBe('true')
    expect(wrapper.text()).toContain('版本对比')
    expect(wrapper.text()).toContain('旧标题')
    expect(wrapper.text()).toContain('新标题')
    expect(wrapper.text()).toContain('旧正文内容')
    expect(wrapper.text()).toContain('新正文内容')
    expect(wrapper.text()).toContain('#川西')
    expect(wrapper.text()).toContain('A')

    await button.trigger('click')
    expect(button.attributes('aria-expanded')).toBe('false')
    expect(wrapper.text()).not.toContain('版本对比')
  })


  it('copies a version to the clipboard', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText },
      configurable: true,
    })
    const wrapper = mountHistory(VERSIONS, CURRENT)

    await wrapper.find('[data-test="copy-version"]').trigger('click')
    expect(writeText).toHaveBeenCalledWith('旧标题\n\n旧正文内容\n\n#川西')
    expect(wrapper.text()).toContain('已复制')
  })


  it('does not claim copied when the clipboard is unavailable', async () => {
    Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true })
    const wrapper = mountHistory(VERSIONS, CURRENT)

    await wrapper.find('[data-test="copy-version"]').trigger('click')
    expect(wrapper.text()).not.toContain('已复制')
  })
})
