<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import AppIcon from '@/components/AppIcon.vue'
import { PALETTE_PRESETS, useThemeStore, type PaletteId } from '@/stores/theme'

const props = withDefaults(defineProps<{
  /** Dense icon button that matches the public header and TUI controls. */
  compact?: boolean
  tone?: 'default' | 'sidebar' | 'onDark'
}>(), {
  compact: false,
  tone: 'default',
})

const { t } = useI18n()
const themeStore = useThemeStore()
const triggerRef = ref<HTMLButtonElement | null>(null)
const menuRef = ref<HTMLElement | null>(null)
const open = ref(false)
const menuId = `palette-menu-${Math.random().toString(36).slice(2, 9)}`
const menuStyle = ref<Record<string, string>>({})
const currentLabel = computed(() => PALETTE_PRESETS.find((item) => item.id === themeStore.palette)?.labelKey || 'palette.harbor')

function placeMenu() {
  if (!triggerRef.value || !menuRef.value) return
  const rect = triggerRef.value.getBoundingClientRect()
  const width = menuRef.value.offsetWidth || 272
  const height = menuRef.value.offsetHeight || 360
  const margin = 8
  const left = Math.max(margin, Math.min(window.innerWidth - width - margin, rect.right - width))
  const below = rect.bottom + margin
  const top = below + height <= window.innerHeight - margin ? below : Math.max(margin, rect.top - height - margin)
  menuStyle.value = { left: `${Math.round(left)}px`, top: `${Math.round(top)}px` }
}

async function openMenu(focusSelected = false) {
  open.value = true
  menuStyle.value = { left: '-9999px', top: '-9999px' }
  await nextTick()
  placeMenu()
  if (focusSelected) {
    const selected = menuRef.value?.querySelector<HTMLElement>('[role="menuitemradio"][aria-checked="true"]')
    selected?.focus()
  }
}

function closeMenu(restoreFocus = false) {
  if (!open.value) return
  open.value = false
  if (restoreFocus) void nextTick(() => triggerRef.value?.focus())
}

function toggleMenu() {
  if (open.value) closeMenu()
  else void openMenu()
}

function choosePalette(id: PaletteId) {
  themeStore.setPalette(id)
  closeMenu(true)
}

function moveMenuFocus(direction: number | 'first' | 'last') {
  const items = Array.from(menuRef.value?.querySelectorAll<HTMLElement>('[role="menuitemradio"]') || [])
  if (!items.length) return
  const index = items.indexOf(document.activeElement as HTMLElement)
  const next = direction === 'first' ? 0
    : direction === 'last' ? items.length - 1
      : (index + direction + items.length) % items.length
  items[next]?.focus()
}

function onMenuKeydown(event: KeyboardEvent) {
  if (event.key === 'ArrowDown') { event.preventDefault(); moveMenuFocus(1) }
  else if (event.key === 'ArrowUp') { event.preventDefault(); moveMenuFocus(-1) }
  else if (event.key === 'Home') { event.preventDefault(); moveMenuFocus('first') }
  else if (event.key === 'End') { event.preventDefault(); moveMenuFocus('last') }
  else if (event.key === 'Tab') closeMenu()
}

function onDocumentPointerDown(event: PointerEvent) {
  if (!open.value) return
  const target = event.target as Node | null
  if (target && (triggerRef.value?.contains(target) || menuRef.value?.contains(target))) return
  closeMenu()
}

function onDocumentKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && open.value) {
    event.stopPropagation()
    closeMenu(true)
  }
}

function onViewportChange() {
  if (open.value) placeMenu()
}

onMounted(() => {
  document.addEventListener('pointerdown', onDocumentPointerDown)
  document.addEventListener('keydown', onDocumentKeydown, true)
  window.addEventListener('resize', onViewportChange)
  window.addEventListener('scroll', onViewportChange, true)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocumentPointerDown)
  document.removeEventListener('keydown', onDocumentKeydown, true)
  window.removeEventListener('resize', onViewportChange)
  window.removeEventListener('scroll', onViewportChange, true)
})
</script>

<template>
  <button
    ref="triggerRef"
    type="button"
    class="appearance-trigger"
    :class="[`appearance-trigger--${props.tone}`, { 'appearance-trigger--compact': props.compact }]"
    :aria-label="`${t('palette.trigger')}: ${t(currentLabel)}`"
    :title="`${t('palette.trigger')} · ${t(currentLabel)}`"
    aria-haspopup="menu"
    :aria-expanded="open"
    :aria-controls="menuId"
    data-testid="palette-picker-trigger"
    @click.stop="toggleMenu"
    @keydown.down.prevent="openMenu(true)"
  >
    <AppIcon name="Palette" size="sm" variant="white" aria-hidden="true" />
  </button>
  <Teleport to="body">
    <Transition name="palette-pop">
      <div
        v-if="open"
        :id="menuId"
        ref="menuRef"
        class="palette-menu"
        :class="{ 'palette-menu--terminal': props.tone === 'onDark' }"
        :style="menuStyle"
        role="menu"
        :aria-label="t('palette.choose')"
        data-testid="palette-picker-menu"
        @click.stop
        @keydown="onMenuKeydown"
      >
        <p class="palette-menu-title">{{ t('palette.choose') }}</p>
        <button
          v-for="preset in PALETTE_PRESETS"
          :key="preset.id"
          type="button"
          class="palette-option"
          role="menuitemradio"
          :aria-checked="themeStore.palette === preset.id"
          :data-testid="`palette-option-${preset.id}`"
          @click="choosePalette(preset.id)"
        >
          <span class="palette-swatches" aria-hidden="true">
            <i v-for="color in preset.swatches" :key="color" :style="{ backgroundColor: color }" />
          </span>
          <span class="min-w-0 flex-1 text-left">
            <span class="palette-option-name">{{ t(preset.labelKey) }}</span>
            <span class="palette-option-desc">{{ t(preset.descKey) }}</span>
          </span>
          <span class="palette-check" aria-hidden="true">{{ themeStore.palette === preset.id ? '✓' : '' }}</span>
        </button>
        <p class="palette-menu-hint">{{ t('palette.hint') }}</p>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.appearance-trigger {
  display: inline-flex;
  width: 2.75rem;
  height: 2.75rem;
  flex: none;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--studio-line);
  border-radius: 999px;
  background: var(--studio-surface);
  color: var(--studio-accent);
  box-shadow: var(--studio-shadow-sm);
  transition: transform 0.2s ease, border-color 0.2s ease, background-color 0.2s ease;
}

.appearance-trigger:hover {
  transform: translateY(-1px);
  border-color: var(--studio-line-strong);
  background: var(--studio-surface-raised);
}

.appearance-trigger:focus-visible {
  outline: 2px solid var(--studio-accent);
  outline-offset: 2px;
}

.appearance-trigger :deep(svg) {
  color: var(--studio-accent) !important;
}

.appearance-trigger--sidebar {
  width: 2.25rem;
  height: 2.25rem;
  border-color: transparent;
  background: transparent;
  box-shadow: none;
}

.appearance-trigger--sidebar:hover {
  transform: none;
  border-color: var(--studio-sidebar-line);
  background: var(--studio-sidebar-raised);
}

.appearance-trigger--sidebar :deep(svg) {
  color: var(--studio-sidebar-muted) !important;
}

.appearance-trigger--sidebar:hover :deep(svg) {
  color: var(--studio-accent) !important;
}

.appearance-trigger--onDark {
  width: 2rem;
  height: 1.75rem;
  min-width: 2rem;
  border-color: rgba(122, 162, 247, 0.24);
  border-radius: 7px;
  background: rgba(122, 162, 247, 0.1);
  box-shadow: none;
}

.appearance-trigger--onDark:hover {
  transform: none;
  border-color: rgba(122, 162, 247, 0.5);
  background: rgba(122, 162, 247, 0.2);
}

.appearance-trigger--onDark :deep(svg) {
  color: #7aa2f7 !important;
}

.palette-menu {
  position: fixed;
  z-index: 1200;
  width: min(17rem, calc(100vw - 1rem));
  max-height: min(32rem, calc(100dvh - 1rem));
  overflow-y: auto;
  border: 1px solid var(--studio-line-strong);
  border-radius: 18px;
  background: var(--studio-surface-raised);
  padding: 0.55rem;
  color: var(--studio-ink);
  box-shadow: 0 24px 56px -20px rgba(var(--studio-shadow-rgb), 0.36);
}

.palette-menu--terminal {
  --studio-surface-raised: #182135;
  --studio-surface-soft: rgba(122, 162, 247, 0.1);
  --studio-line-strong: rgba(192, 202, 245, 0.26);
  --studio-ink: #f3f6ff;
  --studio-muted: #b9c4de;
  --studio-accent: #7aa2f7;
  border-color: #3b4261;
  background: #182135;
}

.palette-menu-title {
  margin: 0 0 0.35rem;
  padding: 0.35rem 0.45rem 0.2rem;
  color: var(--studio-muted);
  font-family: var(--studio-font-sans);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.13em;
  text-transform: uppercase;
}

.palette-option {
  display: flex;
  width: 100%;
  min-height: 3.35rem;
  align-items: center;
  gap: 0.65rem;
  border: 1px solid transparent;
  border-radius: 12px;
  padding: 0.45rem 0.5rem;
  color: var(--studio-ink);
  transition: background-color 0.18s ease, border-color 0.18s ease;
}

.palette-option:hover {
  background: var(--studio-surface-soft);
}

.palette-option:focus-visible {
  outline: 2px solid var(--studio-accent);
  outline-offset: -1px;
}

.palette-option[aria-checked="true"] {
  border-color: var(--studio-line-strong);
  background: var(--studio-surface-soft);
}

.palette-swatches {
  display: grid;
  width: 2.65rem;
  height: 2.4rem;
  flex: none;
  grid-template-columns: repeat(2, 1fr);
  gap: 1px;
  overflow: hidden;
  border: 1px solid var(--studio-line-strong);
  border-radius: 9px;
  background: var(--studio-line);
}

.palette-swatches i {
  display: block;
  width: 100%;
  height: 100%;
}

.palette-option-name {
  display: block;
  font-family: var(--studio-font-sans);
  font-size: 0.79rem;
  font-weight: 700;
  line-height: 1.4;
}

.palette-option-desc {
  display: block;
  margin-top: 0.12rem;
  color: var(--studio-muted);
  font-family: var(--studio-font-sans);
  font-size: 10.5px;
  font-weight: 500;
  line-height: 1.45;
}

.palette-check {
  width: 1.15rem;
  flex: none;
  color: var(--studio-accent);
  font-size: 0.85rem;
  font-weight: 800;
  text-align: center;
}

.palette-menu-hint {
  margin: 0.45rem 0.45rem 0.2rem;
  padding-top: 0.45rem;
  border-top: 1px solid var(--studio-line);
  color: var(--studio-muted);
  font-family: var(--studio-font-sans);
  font-size: 10px;
  line-height: 1.55;
}

.palette-pop-enter-active,
.palette-pop-leave-active {
  transition: opacity 0.16s ease, transform 0.16s ease;
}

.palette-pop-enter-from,
.palette-pop-leave-to {
  opacity: 0;
  transform: translateY(-4px) scale(0.985);
}

@media (prefers-reduced-motion: reduce) {
  .appearance-trigger,
  .palette-option,
  .palette-pop-enter-active,
  .palette-pop-leave-active {
    transition: none;
  }
  .appearance-trigger:hover {
    transform: none;
  }
}
</style>
