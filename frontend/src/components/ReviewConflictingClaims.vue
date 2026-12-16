<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ConflictingClaim } from '@/types'

const props = defineProps<{
  claims?: ConflictingClaim[]
}>()

const { t } = useI18n()

const visible = computed(() => (props.claims?.length ?? 0) > 0)
</script>

<template>
  <div
    v-if="visible"
    class="rounded-lg border border-amber-200 bg-amber-50/70 p-3 text-xs dark:border-amber-800 dark:bg-amber-950/30"
    data-test="review-conflicting-claims"
    role="note"
  >
    <div class="mb-1.5 font-semibold text-amber-700 dark:text-amber-300">
      {{ t('review.conflictingClaims.title') }}
    </div>
    <ul class="space-y-1 text-amber-700 dark:text-amber-200">
      <li v-for="conflict in claims || []" :key="conflict.keyword">
        <span class="font-medium">{{ conflict.keyword }}：</span>
        <span v-for="claim in conflict.claims" :key="`${claim.source}-${claim.value}`">
          {{ claim.source }} = {{ claim.value }}{{ claim.unit }}；
        </span>
      </li>
    </ul>
    <p class="mt-1.5 text-[11px] text-amber-600/80 dark:text-amber-300/70">
      {{ t('review.conflictingClaims.hint') }}
    </p>
  </div>
</template>
