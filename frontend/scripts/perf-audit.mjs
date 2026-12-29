#!/usr/bin/env node
/**
 * Interaction performance audit for the frontend (research-only).
 *
 * Connects Playwright's CDP client to Blood Browser (see blood-browser.mjs).
 * Uses the deterministic fixtures from visual-qa.mjs, warms Vite once, then
 * records frame pacing, main-thread task/style/layout time (CDP Performance),
 * long tasks and click-to-next-paint latency for core routes. Numbers are
 * Blood Browser's own engine and are not comparable with old Chrome baselines.
 *
 * Usage: node scripts/perf-audit.mjs --tag baseline
 */
import { mkdir, writeFile } from 'node:fs/promises'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { launchBloodBrowser } from './blood-browser.mjs'
import { BASE, PAGES, USER, THREAD, apiFixture, ok } from './visual-qa.mjs'

const __dirname = dirname(fileURLToPath(import.meta.url))
const rawArgs = process.argv.slice(2)
function arg(name, fallback) {
  const i = rawArgs.indexOf(`--${name}`)
  return i >= 0 && rawArgs[i + 1] ? rawArgs[i + 1] : fallback
}
const TAG = arg('tag', 'current')
const PAGES_TO_TEST = arg('pages', 'showcase,home,dashboard,history,analytics').split(',')
const OVERRIDE_CSS = arg('css', '')
const OUT = resolve(__dirname, '../../.trellis/tasks/12-26-frontend-visual-refresh/research')
const VIEWPORT = { width: 1440, height: 1000 }

const INTERACTIONS = {
  showcase: [
    { name: 'filter-completed', selector: '.filter-chip', index: 1 },
    { name: 'filter-all', selector: '.filter-chip', index: 0 },
  ],
  home: [
    { name: 'mode-brief', selector: 'button[role="radio"]', index: 1 },
    { name: 'mode-free', selector: 'button[role="radio"]', index: 2 },
    { name: 'mode-trend', selector: 'button[role="radio"]', index: 0 },
    { name: 'toggle-advanced', selector: '.advanced-toggle', index: 0 },
    { name: 'select-niche', selector: '.niche-chip', index: 2 },
  ],
  dashboard: [
    { name: 'help-open', selector: '.help-trigger', index: 0 },
    { name: 'help-close', selector: '.help-trigger', index: 0 },
  ],
  history: [
    { name: 'status-running', selector: '.status-filter-chip', index: 1 },
    { name: 'status-all', selector: '.status-filter-chip', index: 0 },
  ],
  analytics: [],
  settings: [],
}

const HOVER_TARGETS = {
  showcase: ['.showcase-brand', '.hero-actions .studio-btn', '.filter-chip:nth-child(1)', '.filter-chip:nth-child(2)', '.filter-chip:nth-child(3)'],
  home: ['.home-quick-link:nth-child(1)', '.home-quick-link:nth-child(2)', '.mode-card:nth-child(1)', '.mode-card:nth-child(2)', '.mode-card:nth-child(3)'],
  dashboard: ['.sidebar-nav-item:nth-child(1)', '.sidebar-nav-item:nth-child(2)', '.sidebar-nav > section:nth-child(2) .sidebar-nav-item:nth-child(1)', '.sidebar-nav > section:nth-child(2) .sidebar-nav-item:nth-child(2)', '.dash-todo-chip'],
  history: ['.status-filter-chip:nth-child(1)', '.status-filter-chip:nth-child(2)', '.history-row:nth-child(1)', '.history-row:nth-child(2)', '.history-row:nth-child(3)'],
  analytics: ['.metric-card:nth-child(1)', '.metric-card:nth-child(2)', '.metric-card:nth-child(3)', '.metric-card:nth-child(4)', '.metric-card:nth-child(5)'],
}

function sleep(ms) {
  return new Promise(r => setTimeout(r, ms))
}

async function getMetrics(cdp) {
  const { metrics } = await cdp.send('Performance.getMetrics')
  return Object.fromEntries(metrics.map(m => [m.name, m.value]))
}

function diffMetrics(before, after) {
  const ms = (key) => Math.max(0, (after[key] ?? 0) - (before[key] ?? 0)) * 1000
  const count = (key) => Math.max(0, Math.round((after[key] ?? 0) - (before[key] ?? 0)))
  return {
    taskMs: Number(ms('TaskDuration').toFixed(2)),
    scriptMs: Number(ms('ScriptDuration').toFixed(2)),
    layoutMs: Number(ms('LayoutDuration').toFixed(2)),
    styleMs: Number(ms('RecalcStyleDuration').toFixed(2)),
    layoutCount: count('LayoutCount'),
    styleRecalcCount: count('RecalcStyleCount'),
  }
}

async function snapshotLongTasks(page) {
  return page.evaluate(() => {
    const p = window.__perfAudit
    return { count: p.longtasks.length, total: p.longtasks.reduce((s, d) => s + d, 0), entries: [...p.longtasks] }
  })
}

async function setupPage(context, page, def) {
  const consoleErrors = []
  page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text().slice(0, 200)) })
  page.on('pageerror', (err) => consoleErrors.push('PAGEERROR ' + err.message.slice(0, 200)))
  if (def.auth && typeof page.routeWebSocket === 'function') {
    await page.routeWebSocket('**/ws', (ws) => { ws.onMessage(() => {}) })
  }
  await page.addInitScript(() => {
    window.__perfAudit = { longtasks: [], lcp: 0, cls: 0, eventDurations: [] }
    try {
      new PerformanceObserver((list) => {
        for (const e of list.getEntries()) window.__perfAudit.longtasks.push(Math.round(e.duration))
      }).observe({ type: 'longtask', buffered: true })
    } catch { /* older engine */ }
    try {
      new PerformanceObserver((list) => {
        for (const e of list.getEntries()) window.__perfAudit.lcp = Math.max(window.__perfAudit.lcp, Math.round(e.startTime))
      }).observe({ type: 'largest-contentful-paint', buffered: true })
    } catch { /* older engine */ }
    try {
      new PerformanceObserver((list) => {
        for (const e of list.getEntries()) if (!e.hadRecentInput) window.__perfAudit.cls += e.value
      }).observe({ type: 'layout-shift', buffered: true })
    } catch { /* older engine */ }
    try {
      new PerformanceObserver((list) => {
        for (const e of list.getEntries()) window.__perfAudit.eventDurations.push({ name: e.name, duration: Math.round(e.duration), start: Math.round(e.startTime) })
      }).observe({ type: 'event', durationThreshold: 16, buffered: true })
    } catch { /* older engine */ }
  })
  return consoleErrors
}

async function runScroll(page, isDocument) {
  return page.evaluate(async (docScroll) => {
    const scroller = docScroll ? document.scrollingElement : (document.getElementById('main-content') || document.scrollingElement)
    const original = scroller.scrollTop
    const max = Math.max(0, scroller.scrollHeight - scroller.clientHeight)
    const times = []
    const start = performance.now()
    await new Promise((resolve) => {
      let frames = 0
      const tick = () => {
        times.push(performance.now())
        frames += 1
        scroller.scrollTop = Math.min(max, (max * frames) / 100)
        if (frames < 100 && performance.now() - start < 5000) requestAnimationFrame(tick)
        else resolve()
      }
      requestAnimationFrame(tick)
    })
    scroller.scrollTop = original
    const gaps = times.slice(1).map((t, i) => t - times[i]).sort((a, b) => a - b)
    const pick = (p) => gaps.length ? gaps[Math.min(gaps.length - 1, Math.floor(gaps.length * p))] : 0
    const round = (n) => Math.round(n * 10) / 10
    return {
      frames: times.length,
      distancePx: max,
      durationMs: round(performance.now() - start),
      avgFps: round(1000 / (gaps.reduce((s, g) => s + g, 0) / Math.max(1, gaps.length))),
      avgGapMs: round(gaps.reduce((s, g) => s + g, 0) / Math.max(1, gaps.length)),
      p95GapMs: round(pick(0.95)),
      maxGapMs: round(gaps[gaps.length - 1] || 0),
      over20ms: gaps.filter(g => g > 20).length,
      over33ms: gaps.filter(g => g > 33).length,
      over50ms: gaps.filter(g => g > 50).length,
    }
  }, isDocument)
}

async function clickAndPaint(page, selector, index = 0) {
  return page.evaluate(async ({ sel, idx }) => {
    const nodes = [...document.querySelectorAll(sel)].filter((el) => {
      const r = el.getBoundingClientRect()
      const style = getComputedStyle(el)
      return r.width > 0 && r.height > 0 && style.visibility !== 'hidden' && !el.disabled
    })
    const el = nodes[idx]
    if (!el) return { error: `missing ${sel}[${idx}]` }
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))
    const start = performance.now()
    el.click()
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))
    return { ms: Math.round((performance.now() - start) * 10) / 10 }
  }, { sel: selector, idx: index })
}

async function hoverStress(page, selectors) {
  if (!selectors?.length) return null
  const recording = page.evaluate(() => new Promise((resolve) => {
    const gaps = []
    let previous = 0
    const start = performance.now()
    const tick = (t) => {
      if (previous) gaps.push(t - previous)
      previous = t
      if (performance.now() - start < 1800) requestAnimationFrame(tick)
      else {
        const sorted = [...gaps].sort((a, b) => a - b)
        const round = (n) => Math.round(n * 10) / 10
        resolve({
          frames: gaps.length,
          avgFps: round(1000 / (gaps.reduce((s, g) => s + g, 0) / Math.max(1, gaps.length))),
          p95GapMs: round(sorted[Math.floor(sorted.length * 0.95)] || 0),
          maxGapMs: round(sorted[sorted.length - 1] || 0),
          over20ms: gaps.filter(g => g > 20).length,
          over50ms: gaps.filter(g => g > 50).length,
        })
      }
    }
    requestAnimationFrame(tick)
  }))
  const hovered = []
  for (const selector of selectors) {
    try {
      const locator = page.locator(selector).first()
      if (await locator.isVisible()) {
        await locator.hover({ timeout: 1500 })
        hovered.push(selector)
        await sleep(120)
      }
    } catch { /* decorative target absent in this fixture */ }
  }
  const result = await recording
  return { ...result, hovered }
}

async function auditPage(browser, name) {
  const def = PAGES[name]
  const context = await browser.newContext({ viewport: VIEWPORT, colorScheme: 'light', locale: 'zh-CN' })
  await context.route('**/*', async (route) => {
    const req = route.request()
    const url = new URL(req.url())
    if (url.origin !== BASE) return route.abort()
    if (url.pathname.startsWith('/api/')) {
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(ok(apiFixture(url.pathname, req.method()))) })
    }
    return route.continue()
  })
  await context.addInitScript(({ theme, auth, user, activeThread }) => {
    localStorage.setItem('xhs-theme-mode', theme)
    localStorage.setItem('xhs_growth_onboarding', JSON.stringify({ has_completed_onboarding: true, skipped: true }))
    if (auth) {
      localStorage.setItem('auth_token', 'perf-audit-session')
      localStorage.setItem('auth_user', JSON.stringify(user))
    }
    if (activeThread) {
      localStorage.setItem('activeThreadId', activeThread)
      localStorage.setItem('openTabIds', JSON.stringify([activeThread]))
      localStorage.setItem('tabLabels', JSON.stringify({ [activeThread]: '冬日治愈系客厅' }))
    }
  }, { theme: 'light', auth: def.auth, user: USER, activeThread: def.activeThread || null })

  // Warm Vite's module graph and browser HTTP cache; measurements use a fresh document.
  const warm = await context.newPage()
  await warm.goto(BASE + def.route, { waitUntil: 'domcontentloaded', timeout: 30000 })
  await sleep(1200)
  await warm.close()

  const page = await context.newPage()
  const consoleErrors = await setupPage(context, page, def)
  const cdp = await context.newCDPSession(page)
  await cdp.send('Performance.enable')
  await page.goto(BASE + def.route, { waitUntil: 'domcontentloaded', timeout: 30000 })
  await sleep(Math.max(def.wait || 1200, 1600))
  if (OVERRIDE_CSS) await page.addStyleTag({ content: OVERRIDE_CSS })

  const navigation = await page.evaluate(() => {
    const nav = performance.getEntriesByType('navigation')[0]
    const paints = Object.fromEntries(performance.getEntriesByType('paint').map(e => [e.name, Math.round(e.startTime)]))
    const audit = window.__perfAudit
    return {
      domContentLoadedMs: Math.round(nav?.domContentLoadedEventEnd || 0),
      loadMs: Math.round(nav?.loadEventEnd || 0),
      responseStartMs: Math.round(nav?.responseStart || 0),
      firstPaintMs: paints['first-paint'] ?? null,
      firstContentfulPaintMs: paints['first-contentful-paint'] ?? null,
      lcpMs: audit.lcp,
      cls: Math.round(audit.cls * 1000) / 1000,
      domNodes: document.getElementsByTagName('*').length,
      initialLongTasks: [...audit.longtasks],
    }
  })

  // ── Scroll block ──────────────────────────────────────────────────────────
  await page.evaluate(() => { window.scrollTo(0, 0); document.getElementById('main-content')?.scrollTo(0, 0) })
  await sleep(150)
  const longBeforeScroll = await snapshotLongTasks(page)
  const mBeforeScroll = await getMetrics(cdp)
  const scroll = await runScroll(page, name === 'showcase' || name === 'replay')
  const mAfterScroll = await getMetrics(cdp)
  const longAfterScroll = await snapshotLongTasks(page)
  await sleep(250)

  // ── Hover stress (pointer across primary interactive surfaces) ───────────
  const hover = await hoverStress(page, HOVER_TARGETS[name])
  await page.mouse.move(4, 4)
  await sleep(180)

  // ── Interaction block ─────────────────────────────────────────────────────
  const mBeforeClicks = await getMetrics(cdp)
  const longBeforeClicks = await snapshotLongTasks(page)
  const clicks = []
  for (const step of INTERACTIONS[name] || []) {
    const res = await clickAndPaint(page, step.selector, step.index)
    await sleep(120)
    clicks.push({ name: step.name, ...res })
  }
  const mAfterClicks = await getMetrics(cdp)
  const longAfterClicks = await snapshotLongTasks(page)
  await sleep(200)

  // ── Theme toggle block (whole-app restyle) ────────────────────────────────
  let themeToggle = null
  if (def.auth) {
    const mBefore = await getMetrics(cdp)
    const longBefore = await snapshotLongTasks(page)
    const first = await clickAndPaint(page, '.theme-toggle', 0)
    await sleep(200)
    const second = await clickAndPaint(page, '.theme-toggle', 0)
    await sleep(200)
    const mAfter = await getMetrics(cdp)
    const longAfter = await snapshotLongTasks(page)
    themeToggle = {
      lightToDarkMs: first.ms ?? null,
      darkToLightMs: second.ms ?? null,
      metricsDelta: diffMetrics(mBefore, mAfter),
      longTasks: longAfter.entries.slice(longBefore.count),
    }
  }

  const finalAudit = await page.evaluate(() => ({
    eventDurationsOver16ms: window.__perfAudit.eventDurations.slice(0, 30),
    finalLcpMs: window.__perfAudit.lcp,
    finalCls: Math.round(window.__perfAudit.cls * 10000) / 10000,
    nodesAfter: document.getElementsByTagName('*').length,
  }))
  const finalMetrics = await getMetrics(cdp)
  const result = {
    route: def.route,
    navigation,
    scroll: {
      ...scroll,
      metricsDelta: diffMetrics(mBeforeScroll, mAfterScroll),
      longTasks: longAfterScroll.entries.slice(longBeforeScroll.count),
    },
    hover,
    interactions: {
      steps: clicks,
      metricsDelta: diffMetrics(mBeforeClicks, mAfterClicks),
      longTasks: longAfterClicks.entries.slice(longBeforeClicks.count),
      eventEntries: finalAudit.eventDurationsOver16ms,
    },
    themeToggle,
    resources: {
      nodes: Math.round(finalMetrics.Nodes || 0),
      listeners: Math.round(finalMetrics.JSEventListeners || 0),
      documents: Math.round(finalMetrics.Documents || 0),
    },
    consoleErrors,
  }
  await page.close()
  await context.close()
  return result
}

async function main() {
  await mkdir(OUT, { recursive: true })
  const { browser, close } = await launchBloodBrowser()
  const results = { tag: TAG, base: BASE, generatedAt: new Date().toISOString(), browser: 'blood-browser', viewport: VIEWPORT, pages: {} }
  try {
    for (const name of PAGES_TO_TEST) {
      if (!PAGES[name]) throw new Error(`Unknown page: ${name}`)
      const started = Date.now()
      results.pages[name] = await auditPage(browser, name)
      const p = results.pages[name]
      console.log(`✓ ${name} (${Date.now() - started}ms) load=${p.navigation.loadMs}ms nodes=${p.navigation.domNodes} scroll=${p.scroll.avgFps}fps clicks=${p.interactions.steps.map(s => s.ms ?? s.error).join('/')} toggle=${p.themeToggle ? `${p.themeToggle.lightToDarkMs}/${p.themeToggle.darkToLightMs}` : '—'}`)
    }
  } finally {
    await close()
  }
  const outFile = resolve(OUT, `perf-${TAG}.json`)
  await writeFile(outFile, JSON.stringify(results, null, 2))
  console.log(`Report: ${outFile}`)
}

main().catch((error) => { console.error(error); process.exitCode = 1 })
