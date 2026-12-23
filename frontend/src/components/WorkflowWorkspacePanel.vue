<script setup lang="ts">
import { ref, watch } from 'vue'
import { getWorkflowWorkspace } from '@/api/workflow'
import ReviewWorkspaceSnapshot from '@/components/ReviewWorkspaceSnapshot.vue'
import type { WorkspaceSnapshot } from '@/types'

const props = defineProps<{
  threadId?: string
}>()

const snapshot = ref<WorkspaceSnapshot | null>(null)

watch(
  () => props.threadId,
  async (threadId) => {
    if (!threadId) {
      snapshot.value = null
      return
    }
    try {
      snapshot.value = await getWorkflowWorkspace(threadId)
    } catch {
      snapshot.value = null
    }
  },
  { immediate: true },
)
</script>

<template>
  <div data-test="workflow-workspace-panel">
    <ReviewWorkspaceSnapshot :snapshot="snapshot ?? undefined" />
  </div>
</template>
