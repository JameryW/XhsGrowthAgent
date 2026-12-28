<script setup lang="ts">
withDefaults(
  defineProps<{
    platform: string
    size?: 'sm' | 'md' | 'lg'
  }>(),
  { size: 'md' },
)
</script>

<template>
  <span
    class="platform-mark"
    :class="[`platform-mark--${size}`, `platform-mark--${platform}`]"
    :data-platform="platform"
    aria-hidden="true"
  >
    <svg v-if="platform === 'x'" viewBox="0 0 32 32">
      <path
        fill="#fff"
        transform="translate(4.4 4.4) scale(0.94)"
        d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24h-6.657l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"
      />
    </svg>
    <svg v-else-if="platform === 'xhs'" viewBox="0 0 32 32">
      <text
        x="16"
        y="19"
        text-anchor="middle"
        fill="#fff"
        font-size="7.4"
        font-weight="700"
        font-family="'PingFang SC','Microsoft YaHei','Noto Sans SC',sans-serif"
      >小红书</text>
    </svg>
    <svg v-else-if="platform === 'hongguo'" viewBox="0 0 32 32">
      <path d="M19 6.5c2.2-1.4 4.4-1 5.5-.2-1.2 1.8-3 2.5-5 2.3z" fill="#fff" opacity=".94" />
      <circle cx="16" cy="16.5" r="8.8" fill="#fff" />
      <path d="M13.9 12.1l6.9 4.4-6.9 4.4z" fill="#ff4d23" />
    </svg>
    <svg v-else-if="platform === 'douyin'" viewBox="0 0 32 32">
      <text x="14.1" y="24" text-anchor="middle" font-size="21" fill="#25f4ee" font-family="'Segoe UI Symbol','Apple Symbols',Arial,sans-serif">♪</text>
      <text x="17.9" y="24" text-anchor="middle" font-size="21" fill="#fe2c55" font-family="'Segoe UI Symbol','Apple Symbols',Arial,sans-serif">♪</text>
      <text x="16" y="23.4" text-anchor="middle" font-size="21" fill="#fff" font-family="'Segoe UI Symbol','Apple Symbols',Arial,sans-serif">♪</text>
    </svg>
    <svg v-else-if="platform === 'bilibili'" viewBox="0 0 32 32">
      <path d="M10 7.3l5 4.5M22 7.3l-5 4.5" fill="none" stroke="#fff" stroke-width="2.3" stroke-linecap="round" />
      <rect x="5.5" y="11.4" width="21" height="15.2" rx="4" fill="none" stroke="#fff" stroke-width="2.2" />
      <path d="M11.4 17l2.6 2-2.6 2M20.6 17l-2.6 2 2.6 2" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
    </svg>
    <svg v-else-if="platform === 'zhihu'" viewBox="0 0 32 32">
      <text
        x="16"
        y="20.4"
        text-anchor="middle"
        fill="#fff"
        font-size="12.4"
        font-weight="800"
        font-family="'PingFang SC','Microsoft YaHei','Noto Sans SC',sans-serif"
      >知乎</text>
    </svg>
    <svg v-else-if="platform === 'weibo'" viewBox="0 0 32 32">
      <ellipse cx="15.4" cy="19.6" rx="8.2" ry="5.6" fill="none" stroke="#fff" stroke-width="2.2" />
      <circle cx="15.4" cy="19.6" r="2.6" fill="#fff" />
      <path d="M20.5 10c3.2 0 5.8 2 7 5M19.8 6.8c4.8 0 8.7 2.8 10.2 6.8" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" />
    </svg>
    <svg v-else-if="platform === 'wechat_mp'" viewBox="0 0 32 32">
      <ellipse cx="12.5" cy="18.5" rx="8.2" ry="6.2" fill="#fff" />
      <path d="M7.5 23.2l-1.8 3.6 4.5-2.1z" fill="#fff" />
      <ellipse cx="22" cy="12.5" rx="6.2" ry="4.8" fill="#fff" opacity=".96" />
      <path d="M25.2 16.2l1.8 2.6-3.4-1.4z" fill="#fff" opacity=".96" />
      <circle cx="9.8" cy="17.2" r="1" fill="#07c160" />
      <circle cx="14.6" cy="17.2" r="1" fill="#07c160" />
      <circle cx="20.2" cy="11.7" r=".85" fill="#07c160" />
      <circle cx="23.6" cy="11.7" r=".85" fill="#07c160" />
    </svg>
    <span v-else class="platform-mark-fallback">{{ (platform || '?').slice(0, 2).toUpperCase() }}</span>
  </span>
</template>

<style scoped>
.platform-mark {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  line-height: 1;
  user-select: none;
  box-shadow: 0 6px 14px -8px rgba(0, 0, 0, 0.45);
}

.platform-mark svg {
  display: block;
  width: 100%;
  height: 100%;
}

.platform-mark--sm {
  width: 22px;
  height: 22px;
  border-radius: 7px;
}

.platform-mark--md {
  width: 42px;
  height: 42px;
  border-radius: 12px;
}

.platform-mark--lg {
  width: 56px;
  height: 56px;
  border-radius: 16px;
}

.platform-mark--x {
  background: #0f1419;
}

.platform-mark--xhs {
  background: #ff2442;
}

.platform-mark--hongguo {
  background: linear-gradient(140deg, #ff7b2f, #ff2e2e);
}

.platform-mark--douyin {
  background: #0b0b0f;
}

.platform-mark--bilibili {
  background: #fb7299;
}

.platform-mark--zhihu {
  background: #056de8;
}

.platform-mark--weibo {
  background: #e6162d;
}

.platform-mark--wechat_mp {
  background: #07c160;
}

.platform-mark-fallback {
  display: flex;
  width: 100%;
  height: 100%;
  align-items: center;
  justify-content: center;
  background: var(--studio-line);
  color: var(--studio-ink);
  font-size: 0.5rem;
  font-weight: 700;
  letter-spacing: 0.02em;
}
</style>
