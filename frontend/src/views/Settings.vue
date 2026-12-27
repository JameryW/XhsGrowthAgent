<script setup lang="ts">
import { ref, computed, nextTick, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import PageHeader from '@/components/PageHeader.vue'
import AcceptanceSignoffPanel from '@/components/settings/AcceptanceSignoffPanel.vue'
import ChannelsGovernancePanel from '@/components/settings/ChannelsGovernancePanel.vue'
import DataSovereigntyPanel from '@/components/settings/DataSovereigntyPanel.vue'
import ConsoleUsersPanel from '@/components/settings/ConsoleUsersPanel.vue'
import XhsAccountsPanel from '@/components/settings/XhsAccountsPanel.vue'
import SystemConfigPanel from '@/components/settings/SystemConfigPanel.vue'
import PublicUxTelemetryPanel from '@/components/settings/PublicUxTelemetryPanel.vue'
import SafetyGatesPanel from '@/components/settings/SafetyGatesPanel.vue'
import MaturityPanel from '@/components/settings/MaturityPanel.vue'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()

type TabId = 'console-users' | 'xhs-accounts' | 'channels-governance' | 'system-config' | 'public-ux-telemetry' | 'safety-gates' | 'maturity' | 'acceptance'

const TABS: { id: TabId; labelKey: string; icon: string; descKey: string }[] = [
  { id: 'console-users', labelKey: 'settings.nav.consoleUsers', icon: 'User', descKey: 'settings.nav.consoleUsersDesc' },
  { id: 'xhs-accounts', labelKey: 'settings.nav.xhsAccounts', icon: 'Users', descKey: 'settings.nav.xhsAccountsDesc' },
  { id: 'channels-governance', labelKey: 'settings.nav.channelsGovernance', icon: 'Globe', descKey: 'settings.nav.channelsGovernanceDesc' },
  { id: 'system-config', labelKey: 'settings.nav.systemConfig', icon: 'Settings', descKey: 'settings.nav.systemConfigDesc' },
  { id: 'public-ux-telemetry', labelKey: 'settings.nav.publicUxTelemetry', icon: 'BarChart3', descKey: 'settings.nav.publicUxTelemetryDesc' },
  { id: 'safety-gates', labelKey: 'settings.nav.safetyGates', icon: 'Lock', descKey: 'settings.nav.safetyGatesDesc' },
  { id: 'maturity', labelKey: 'settings.nav.maturity', icon: 'TrendingUp', descKey: 'settings.nav.maturityDesc' },
  { id: 'acceptance', labelKey: 'settings.nav.acceptance', icon: 'ClipboardCheck', descKey: 'settings.nav.acceptanceDesc' },
]

const activeTab = ref<TabId>('xhs-accounts')
const tabsNavRef = ref<HTMLElement | null>(null)

function syncFromRoute() {
  const q = route.query.tab
  if (typeof q === 'string' && TABS.some(t => t.id === q)) {
    activeTab.value = q as TabId
  }
}

onMounted(() => {
  syncFromRoute()
  void centerActiveTab('auto')
})
watch(() => route.query.tab, syncFromRoute)
watch(activeTab, () => {
  void centerActiveTab()
})

/** On mobile the tabs form a horizontal scroller; deep links to later tabs
 *  (telemetry, safety gates, acceptance) must reveal the selected tab. */
async function centerActiveTab(behavior: ScrollBehavior = 'smooth') {
  await nextTick()
  const nav = tabsNavRef.value
  if (!nav || nav.scrollWidth <= nav.clientWidth + 1 || typeof nav.scrollTo !== 'function') return
  const active = nav.querySelector<HTMLElement>('.settings-tab-active')
  if (!active) return
  const navRect = nav.getBoundingClientRect()
  const tabRect = active.getBoundingClientRect()
  const delta = (tabRect.left + tabRect.width / 2) - (navRect.left + navRect.width / 2)
  const reduced = typeof window.matchMedia === 'function'
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches
  nav.scrollTo({ left: Math.max(0, nav.scrollLeft + delta), behavior: reduced ? 'auto' : behavior })
}

function selectTab(id: TabId) {
  activeTab.value = id
  router.replace({ query: { ...route.query, tab: id } })
}

const currentTab = computed(() => TABS.find(t => t.id === activeTab.value)!)
</script>

<template>
  <div class="app-page-content space-y-4 md:space-y-6">
    <PageHeader
      :title="t('settings.title')"
      :description="t('settings.subtitle')"
      :eyebrow="t('nav.systemInfo')"
      icon="Settings"
      tone="slate"
    />

    <!-- Two-column layout: sidebar nav + content -->
    <div class="settings-layout flex flex-col gap-4 sm:flex-row sm:gap-6">
      <!-- Sidebar -->
      <aside class="settings-aside w-full shrink-0 sm:w-60">
        <nav ref="tabsNavRef" class="settings-tabs" :aria-label="t('settings.title')">
          <button
            v-for="tab in TABS"
            :key="tab.id"
            @click="selectTab(tab.id)"
            :aria-current="activeTab === tab.id ? 'page' : undefined"
            class="settings-tab"
            :class="activeTab === tab.id ? 'settings-tab-active' : ''"
          >
            <span class="settings-tab-icon" aria-hidden="true">
              <AppIcon :name="tab.icon" size="sm" :variant="activeTab === tab.id ? 'white' : 'pink'" />
            </span>
            <span class="min-w-0 flex-1">
              <span class="settings-tab-label block">
                {{ t(tab.labelKey) }}
              </span>
              <span class="settings-tab-desc hidden sm:block">
                {{ t(tab.descKey) }}
              </span>
            </span>
          </button>
        </nav>
      </aside>

      <!-- Content -->
      <main class="settings-content min-w-0 flex-1">
        <ConsoleUsersPanel v-if="currentTab.id === 'console-users'" />
        <XhsAccountsPanel v-else-if="currentTab.id === 'xhs-accounts'" />
        <ChannelsGovernancePanel v-else-if="currentTab.id === 'channels-governance'">
          <template #sovereignty>
            <DataSovereigntyPanel />
          </template>
        </ChannelsGovernancePanel>
        <SystemConfigPanel v-else-if="currentTab.id === 'system-config'" />
        <PublicUxTelemetryPanel v-else-if="currentTab.id === 'public-ux-telemetry'" />
        <SafetyGatesPanel v-else-if="currentTab.id === 'safety-gates'" />
        <MaturityPanel v-else-if="currentTab.id === 'maturity'" />
        <AcceptanceSignoffPanel v-else />
      </main>
    </div>
  </div>
</template>

<style scoped>
.settings-tabs {
  display: flex;
  gap: 0.3rem;
  overflow-x: auto;
  border: 1px solid var(--studio-line);
  border-radius: 20px;
  background: var(--studio-surface);
  padding: 0.5rem;
  box-shadow: var(--studio-shadow-sm);
  scrollbar-width: thin;
}

.settings-tab {
  display: flex;
  min-height: 2.9rem;
  min-width: 10.5rem;
  flex: 0 0 auto;
  align-items: flex-start;
  gap: 0.65rem;
  border: 1px solid transparent;
  border-radius: 14px;
  padding: 0.55rem 0.65rem;
  color: var(--studio-muted);
  text-align: left;
  transition: background-color 0.18s ease, border-color 0.18s ease, color 0.18s ease;
}

.settings-tab:hover {
  background: var(--studio-surface-soft);
  color: var(--studio-ink);
}

.settings-tab-active,
.settings-tab-active:hover {
  border-color: var(--studio-accent-fill);
  background: var(--studio-accent-fill);
  color: var(--studio-on-fill);
  box-shadow: 0 12px 22px -16px rgba(var(--studio-accent-rgb), 0.55);
}

.settings-tab-icon {
  display: inline-flex;
  width: 2rem;
  height: 2rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: var(--studio-accent-soft);
}

.settings-tab-active .settings-tab-icon {
  background: rgba(255, 255, 255, 0.18);
}

.settings-tab-label {
  font-size: 0.8rem;
  font-weight: 650;
  line-height: 1.45;
}

.settings-tab-desc {
  margin-top: 0.15rem;
  color: var(--studio-muted);
  font-size: 10.5px;
  line-height: 1.5;
}

.settings-tab-active .settings-tab-desc {
  color: rgba(247,251,252, 0.78);
}

.settings-aside :deep(.app-icon) {
  flex: none;
}

@media (min-width: 640px) {
  .settings-tabs {
    position: sticky;
    top: 1rem;
    flex-direction: column;
    overflow: visible;
  }

  .settings-tab {
    width: 100%;
    min-width: 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .settings-tab {
    transition: none;
  }
}
</style>
