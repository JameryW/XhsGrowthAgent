<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps<{
  branch?: string
}>()

const { t, te } = useI18n()

const visible = computed(() => Boolean(props.branch) && props.branch !== 'general')

const label = computed(() => {
  const key = `review.intentBranch.branches.${props.branch}`
  return te(key) ? t(key) : String(props.branch)
})
</script>

<template>
  <span
    v-if="visible"
    class="review-intent-chip"
    data-test="review-intent-branch"
    role="note"
    :title="t('review.intentBranch.hint')"
  >
    {{ t('review.intentBranch.title') }}：{{ label }}
  </span>
</template>

<style scoped>
.review-intent-chip {
  display: inline-flex;
  align-items: center;
  border: 1px solid rgba(var(--studio-gold-rgb), 0.22);
  border-radius: 999px;
  background: var(--studio-gold-soft);
  padding: 0.15rem 0.55rem;
  color: var(--studio-gold-ink);
  font-size: 0.68rem;
  font-weight: 600;
  line-height: 1.5;
}
</style>
