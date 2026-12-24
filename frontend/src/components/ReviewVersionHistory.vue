<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ContentVersion, CopyContent } from '@/types'

defineProps<{
  versions: ContentVersion[]
  current?: CopyContent
}>()

const { t } = useI18n()
const openId = ref<string | null>(null)
const copiedId = ref<string | null>(null)

function toggle(versionId: string): void {
  openId.value = openId.value === versionId ? null : versionId
}

function differs(left?: string, right?: string): boolean {
  return (left || '') !== (right || '')
}

async function copyVersion(version: ContentVersion): Promise<void> {
  const text = [version.title, version.body, (version.hashtags || []).join(' ')]
    .filter(Boolean)
    .join('\n\n')
  if (!navigator.clipboard?.writeText) {
    copiedId.value = null
    return
  }
  try {
    await navigator.clipboard.writeText(text)
    copiedId.value = version.version_id
  } catch {
    copiedId.value = null
  }
}
</script>

<template>
  <details
    v-if="versions.length"
    class="rounded-lg border border-indigo-200/80 bg-indigo-50/50 p-3 text-xs dark:border-indigo-500/30 dark:bg-indigo-950/30"
    data-test="review-version-history"
  >
    <summary class="cursor-pointer font-semibold text-indigo-700 dark:text-indigo-200">
      {{ t('review.versionHistory.title') }} · {{ versions.length }} {{ t('review.versionHistory.count') }}
    </summary>
    <ul class="mt-2 space-y-2">
      <li
        v-for="version in versions"
        :key="version.version_id"
        class="rounded border border-indigo-200/70 bg-white/70 p-2 dark:border-indigo-500/20 dark:bg-slate-900/40"
      >
        <div class="flex items-start gap-2">
          <div class="min-w-0 flex-1">
            <div class="font-medium text-indigo-800 dark:text-indigo-200">
              {{ version.title || version.version_id }}
            </div>
            <div v-if="version.changes_summary" class="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
              {{ version.changes_summary }}
            </div>
            <div
              v-if="version.version_type || version.created_at"
              class="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10px] text-slate-400 dark:text-slate-500"
            >
              <span
                v-if="version.version_type"
                class="rounded bg-indigo-100/70 px-1 py-0.5 font-medium text-indigo-600 dark:bg-indigo-900/40 dark:text-indigo-200"
              >{{ version.version_type }}</span>
              <span v-if="version.created_at">{{ version.created_at }}</span>
            </div>
          </div>
          <button
            type="button"
            class="shrink-0 rounded border border-indigo-300 px-1.5 py-0.5 text-[10px] font-medium text-indigo-700 hover:bg-indigo-100 dark:border-indigo-600 dark:text-indigo-200 dark:hover:bg-indigo-900/40"
            data-test="copy-version"
            @click="copyVersion(version)"
          >
            {{
              copiedId === version.version_id
                ? t('review.versionHistory.copied')
                : t('review.versionHistory.copyVersion')
            }}
          </button>
          <button
            type="button"
            class="shrink-0 rounded border border-indigo-300 px-1.5 py-0.5 text-[10px] font-medium text-indigo-700 hover:bg-indigo-100 dark:border-indigo-600 dark:text-indigo-200 dark:hover:bg-indigo-900/40"
            data-test="toggle-version-body"
            :aria-expanded="openId === version.version_id"
            @click="toggle(version.version_id)"
          >
            {{
              openId === version.version_id
                ? t('review.versionHistory.collapse')
                : t('review.versionHistory.expand')
            }}
          </button>
        </div>
        <div v-if="openId === version.version_id" class="mt-2">
          <div class="text-[11px] font-medium text-indigo-700 dark:text-indigo-200">
            {{ t('review.versionHistory.comparison') }}
          </div>
          <div class="mt-1 grid grid-cols-2 gap-2">
            <div class="text-[10px] font-medium text-slate-500 dark:text-slate-400">
              {{ t('review.versionHistory.before') }}
            </div>
            <div class="text-[10px] font-medium text-slate-500 dark:text-slate-400">
              {{ t('review.versionHistory.after') }}
            </div>
            <div>
              <div class="text-[10px] font-medium text-slate-500 dark:text-slate-400">
                {{ t('review.versionHistory.titleLabel') }}
              </div>
              <div
                class="text-[11px] text-slate-700 dark:text-slate-200"
                :class="differs(version.title, current?.selected_title) ? 'rounded bg-amber-100/70 px-1 dark:bg-amber-900/30' : ''"
              >{{ version.title }}</div>
            </div>
            <div>
              <div class="text-[10px] font-medium text-slate-500 dark:text-slate-400">
                {{ t('review.versionHistory.titleLabel') }}
              </div>
              <div
                class="text-[11px] text-slate-700 dark:text-slate-200"
                :class="differs(version.title, current?.selected_title) ? 'rounded bg-amber-100/70 px-1 dark:bg-amber-900/30' : ''"
              >
                {{ current?.selected_title }}
              </div>
            </div>
            <div>
              <div class="text-[10px] font-medium text-slate-500 dark:text-slate-400">
                {{ t('review.versionHistory.bodyLabel') }}
              </div>
              <pre
                class="max-h-48 overflow-auto whitespace-pre-wrap break-words text-[10px] leading-4 text-slate-700 dark:text-slate-200"
                :class="differs(version.body, current?.body_text) ? 'rounded bg-amber-100/70 p-1 dark:bg-amber-900/30' : ''"
              >{{ version.body }}</pre>
            </div>
            <div>
              <div class="text-[10px] font-medium text-slate-500 dark:text-slate-400">
                {{ t('review.versionHistory.bodyLabel') }}
              </div>
              <pre
                class="max-h-48 overflow-auto whitespace-pre-wrap break-words text-[10px] leading-4 text-slate-700 dark:text-slate-200"
                :class="differs(version.body, current?.body_text) ? 'rounded bg-amber-100/70 p-1 dark:bg-amber-900/30' : ''"
              >{{ current?.body_text }}</pre>
            </div>
            <div>
              <div class="text-[10px] font-medium text-slate-500 dark:text-slate-400">
                {{ t('review.versionHistory.hashtagLabel') }}
              </div>
              <div
                class="text-[11px] text-slate-700 dark:text-slate-200"
                :class="differs((version.hashtags || []).join(' '), (current?.hashtags || []).join(' ')) ? 'rounded bg-amber-100/70 px-1 dark:bg-amber-900/30' : ''"
              >{{ (version.hashtags || []).join(' ') }}</div>
            </div>
            <div>
              <div class="text-[10px] font-medium text-slate-500 dark:text-slate-400">
                {{ t('review.versionHistory.hashtagLabel') }}
              </div>
              <div
                class="text-[11px] text-slate-700 dark:text-slate-200"
                :class="differs((version.hashtags || []).join(' '), (current?.hashtags || []).join(' ')) ? 'rounded bg-amber-100/70 px-1 dark:bg-amber-900/30' : ''"
              >{{ (current?.hashtags || []).join(' ') }}</div>
            </div>
          </div>
        </div>
      </li>
    </ul>
  </details>
</template>
