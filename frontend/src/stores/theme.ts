import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

export type ThemeMode = 'light' | 'dark' | 'system'
export type PaletteId = 'harbor' | 'cedar' | 'camellia' | 'nocturne'

const STORAGE_KEY = 'xhs-theme-mode'
const PALETTE_KEY = 'xhs-palette'
export const PALETTE_PRESETS: ReadonlyArray<{
  id: PaletteId
  labelKey: string
  descKey: string
  swatches: [string, string, string, string]
  meta: { light: string; dark: string }
}> = [
  { id: 'harbor', labelKey: 'palette.harbor', descKey: 'palette.harborDesc', swatches: ['#f7f8fa', '#14668a', '#f0be64', '#0f1318'], meta: { light: '#f7f8fa', dark: '#0f1318' } },
  { id: 'cedar', labelKey: 'palette.cedar', descKey: 'palette.cedarDesc', swatches: ['#f7f8f6', '#1e7154', '#f2a96b', '#0f1412'], meta: { light: '#f7f8f6', dark: '#0f1412' } },
  { id: 'camellia', labelKey: 'palette.camellia', descKey: 'palette.camelliaDesc', swatches: ['#faf7f6', '#b83248', '#f2c679', '#141114'], meta: { light: '#faf7f6', dark: '#141114' } },
  { id: 'nocturne', labelKey: 'palette.nocturne', descKey: 'palette.nocturneDesc', swatches: ['#f6f7f8', '#0f6f68', '#45dfcf', '#0c0e11'], meta: { light: '#f6f7f8', dark: '#0c0e11' } },
]

function readStoredPalette(): PaletteId {
  if (typeof window === 'undefined') return 'harbor'
  try {
    const stored = window.localStorage.getItem(PALETTE_KEY)
    if (PALETTE_PRESETS.some((preset) => preset.id === stored)) return stored as PaletteId
  } catch {
    // Keep the default palette when storage is unavailable.
  }
  return 'harbor'
}

function readStoredMode(): ThemeMode {
  if (typeof window === 'undefined') return 'system'

  try {
    const stored = window.localStorage.getItem(STORAGE_KEY)
    if (stored === 'light' || stored === 'dark' || stored === 'system') return stored
  } catch {
    // Storage can be unavailable in private browsing or restricted iframes.
  }

  return 'system'
}

function prefersDark(): boolean {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    ? window.matchMedia('(prefers-color-scheme: dark)').matches
    : false
}

export const useThemeStore = defineStore('theme', () => {
  const mode = ref<ThemeMode>(readStoredMode())
  const palette = ref<PaletteId>(readStoredPalette())
  const systemPrefersDark = ref(prefersDark())
  let mediaQuery: MediaQueryList | null = null
  let initialized = false
  let themeSwitchFrame: number | null = null

  const isDark = computed(() => mode.value === 'dark' || (mode.value === 'system' && systemPrefersDark.value))

  function releaseThemeSwitchGuard() {
    if (typeof document !== 'undefined') {
      document.documentElement.classList.remove('theme-switching')
    }
    themeSwitchFrame = null
  }

  function startThemeSwitchGuard() {
    if (typeof document === 'undefined') return

    const root = document.documentElement
    root.classList.add('theme-switching')

    if (typeof window === 'undefined') {
      releaseThemeSwitchGuard()
      return
    }

    if (typeof window.requestAnimationFrame !== 'function') {
      window.setTimeout(releaseThemeSwitchGuard, 32)
      return
    }

    if (themeSwitchFrame !== null && typeof window.cancelAnimationFrame === 'function') {
      window.cancelAnimationFrame(themeSwitchFrame)
    }

    // Keep the guard through one painted frame so the new palette is applied
    // immediately, without animating every card's color/border transition.
    themeSwitchFrame = window.requestAnimationFrame(() => {
      themeSwitchFrame = window.requestAnimationFrame(releaseThemeSwitchGuard)
    })
  }

  function applyTheme(withSwitchGuard = false) {
    if (typeof document === 'undefined') return

    if (withSwitchGuard) startThemeSwitchGuard()

    const root = document.documentElement
    root.classList.toggle('dark', isDark.value)
    root.dataset.theme = isDark.value ? 'dark' : 'light'
    root.dataset.palette = palette.value
    root.style.colorScheme = isDark.value ? 'dark' : 'light'
    const preset = PALETTE_PRESETS.find((item) => item.id === palette.value) ?? PALETTE_PRESETS[0]
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', isDark.value ? preset.meta.dark : preset.meta.light)
  }

  const handleSystemThemeChange = (event: MediaQueryListEvent) => {
    systemPrefersDark.value = event.matches
    if (mode.value === 'system') applyTheme()
  }

  function init() {
    applyTheme()
    if (initialized || typeof window === 'undefined' || typeof window.matchMedia !== 'function') return

    initialized = true
    mediaQuery = window.matchMedia('(prefers-color-scheme: dark)')
    systemPrefersDark.value = mediaQuery.matches
    if (typeof mediaQuery.addEventListener === 'function') {
      mediaQuery.addEventListener('change', handleSystemThemeChange)
    } else {
      mediaQuery.addListener(handleSystemThemeChange)
    }
    applyTheme()
  }

  function dispose() {
    if (
      themeSwitchFrame !== null
      && typeof window !== 'undefined'
      && typeof window.cancelAnimationFrame === 'function'
    ) {
      window.cancelAnimationFrame(themeSwitchFrame)
    }
    releaseThemeSwitchGuard()

    if (!mediaQuery) return
    if (typeof mediaQuery.removeEventListener === 'function') {
      mediaQuery.removeEventListener('change', handleSystemThemeChange)
    } else {
      mediaQuery.removeListener(handleSystemThemeChange)
    }
    mediaQuery = null
    initialized = false
  }

  function setMode(nextMode: ThemeMode) {
    mode.value = nextMode
    try {
      window.localStorage.setItem(STORAGE_KEY, nextMode)
    } catch {
      // Keep the in-memory preference when persistent storage is unavailable.
    }
    applyTheme(true)
  }

  const MODE_CYCLE: Record<ThemeMode, ThemeMode> = {
    light: 'dark',
    dark: 'system',
    system: 'light',
  }

  function toggle() {
    setMode(MODE_CYCLE[mode.value])
  }

  function setPalette(next: PaletteId) {
    if (!PALETTE_PRESETS.some((item) => item.id === next)) return
    palette.value = next
    try {
      window.localStorage.setItem(PALETTE_KEY, next)
    } catch {
      // Keep the in-memory palette when storage is unavailable.
    }
    applyTheme(true)
  }

  /** Home routes (public Showcase + signed-in Start) only offer dark/light
   *  and default to dark. An unresolved "system" preference is promoted to
   *  an explicit dark choice; explicit light/dark selections are preserved. */
  function ensureHomeTheme() {
    if (mode.value === 'system') setMode('dark')
  }

  return { mode, palette, systemPrefersDark, isDark, init, dispose, setMode, toggle, setPalette, ensureHomeTheme }
})
