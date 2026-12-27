// INF-03 / AN-02: shared ECharts theme. Charts read axis/splitLine/tooltip
// text colors from here so dark mode is readable and theme switches re-render
// without a page reload (chartOption is a computed that depends on isDark).
//
// ponytail: returns plain option fragments, no ECharts registerTheme — keeps
// each chart's option composable. If a 5th chart needs the palette, add it
// to the consumer rather than growing a registry here.
import { computed } from 'vue'
import { useThemeStore } from '@/stores/theme'

/** Canvas APIs cannot parse `var(...)`, so resolve the active palette first. */
export function cssColor(name: string, fallback: string): string {
  if (typeof document === 'undefined') return fallback
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback
}

export function cssRgba(name: string, alpha: number, fallbackRgb: string): string {
  if (typeof document === 'undefined') return `rgba(${fallbackRgb}, ${alpha})`
  const rgb = getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallbackRgb
  return `rgba(${rgb}, ${alpha})`
}

export interface ChartTheme {
  axisLabel: string
  axisLine: string
  splitLine: string
  tooltipBg: string
  tooltipText: string
  tooltipShadow: string
}

export function useChartTheme() {
  const themeStore = useThemeStore()
  const isDark = computed(() => themeStore.isDark)

  const theme = computed<ChartTheme>(() => {
    // Register both theme and scheme dependencies so charts redraw live.
    const dark = isDark.value
    void themeStore.palette
    return {
      axisLabel: cssColor('--studio-muted', dark ? '#b6d0da' : '#5f747c'),
      axisLine: cssColor('--studio-line-strong', dark ? 'rgba(213,236,245,.34)' : 'rgba(23,50,62,.24)'),
      splitLine: cssColor('--studio-line', dark ? 'rgba(213,236,245,.2)' : 'rgba(23,50,62,.13)'),
      tooltipBg: cssColor('--studio-surface-raised', dark ? '#23475c' : '#ffffff'),
      tooltipText: cssColor('--studio-ink', dark ? '#f5fafb' : '#17272f'),
      tooltipShadow: dark ? 'rgba(4, 15, 24, 0.45)' : 'rgba(23, 50, 62, 0.16)',
    }
  })

  return { theme, isDark }
}
