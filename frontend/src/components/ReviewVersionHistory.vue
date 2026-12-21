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

function toggle(versionId: string): void {
  openId.value = openId.value === versionId ? null : versionId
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
          </div>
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
              <div class="text-[11px] text-slate-700 dark:text-slate-200">{{ version.title }}</div>
            </div>
            <div>
              <div class="text-[10px] font-medium text-slate-500 dark:text-slate-400">
                {{ t('review.versionHistory.titleLabel') }}
              </div>
              <div class="text-[11px] text-slate-700 dark:text-slate-200">
                {{ current?.selected_title }}
              </div>
            </div>
            <div>
              <div class="text-[10px] font-medium text-slate-500 dark:text-slate-400">
                {{ t('review.versionHistory.bodyLabel') }}
              </div>
              <pre class="max-h-48 overflow-auto whitespace-pre-wrap break-words text-[10px] leading-4 text-slate-700 dark:text-slate-200">{{ version.body }}</pre>
            </div>
            <div>
              <div class="text-[10px] font-medium text-slate-500 dark:text-slate-400">
                {{ t('review.versionHistory.bodyLabel') }}
              </div>
              <pre class="max-h-48 overflow-auto whitespace-pre-wrap break-words text-[10px] leading-4 text-slate-700 dark:text-slate-200">{{ current?.body_text }}</pre>
            </div>
          </div>
        </div>
      </li>
    </ul>
  </details>
</template>
