<script setup lang="ts">
/**
 * AgentTUI — xterm.js-powered terminal page for Personal Growth OS.
 *
 * Two modes:
 * 1. Agent mode (default): WebSocket to omp bridge for AI agent conversation
 * 2. Command mode (fallback): direct API calls for workflow operations
 *
 * v6 upgrade: import from '@xterm/xterm', no canvas addon (removed in v6).
 * CJK: IME composition tracking, wcwidth-aware cursor, CJK font stack.
 * UX: search, shortcuts, copy/paste, right-click menu, WebGL renderer.
 * Mobile: native input bar, visualViewport, responsive layout.
 */
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import LanguageSwitcher from '@/components/LanguageSwitcher.vue'
import PalettePicker from '@/components/PalettePicker.vue'
import { useRoute, useRouter } from 'vue-router'
import { Terminal } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import { WebLinksAddon } from '@xterm/addon-web-links'
import { SearchAddon } from '@xterm/addon-search'
// ponytail: WebglAddon (~150K) lazy-loaded — only mobile-excluded + webgl2
// capable users hit it. Static import forced it into the AgentTUI route chunk
// for everyone, bloating the 520K bundle. Dynamic import trims it to on-demand.
import type { WebglAddon as WebglAddonType } from '@xterm/addon-webgl'
import '@xterm/xterm/css/xterm.css'
import { useAccountsStore, useWorkflowStore } from '@/stores'
import {
  startWorkflow,
  pauseWorkflow,
  resumeWorkflow,
  cancelWorkflow,
  getWorkflowStatus,
} from '@/api/workflow'
import { submitReview } from '@/api/review'
import client from '@/api/client'
import { markdownToAnsi, ANSI } from '@/utils/markdownToAnsi'
import {
  buildFreeDraftHistoryLocation,
  parseFreeDraftTuiSourceContext,
} from '@/utils/freeDraftReviewContext'
import {
  getStringWidth,
  padEndDisplay,
  truncateDisplay,
  wrapDisplay,
  cardWidth,
  writeBoxTitle,
  boxLine,
  boxBottom,
  hr,
  kvLine,
  badge,
  writeEmptyState,
  writeError,
} from '@/utils/ansiCards'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const workflowStore = useWorkflowStore()
const accountsStore = useAccountsStore()

// Keep the free-mode boundary close to the route so every input surface can
// make the same decision. Free mode is intentionally thread-less.
const isFreeCreationEntry = computed(() => route.query.mode === 'free')
const freeCreationGoal = computed(() => {
  const goal = typeof route.query.goal === 'string' ? route.query.goal.trim() : ''
  if (goal) return goal
  // Backward compatibility for links created before the goal/topic split.
  return typeof route.query.topic === 'string' ? route.query.topic : ''
})
const freeRouteAccountId = computed(() => (
  typeof route.query.account_id === 'string' ? route.query.account_id.trim() : ''
))
const freeRouteDraftId = computed(() => (
  typeof route.query.draft_id === 'string' ? route.query.draft_id.trim() : ''
))
type FreeDraftDeepLinkAction = 'publish' | 'analytics'
const FREE_DRAFT_DEEP_LINK_ACTIONS = new Set<FreeDraftDeepLinkAction>(['publish', 'analytics'])
const freeRouteAction = computed<FreeDraftDeepLinkAction | null>(() => {
  const raw = typeof route.query.action === 'string' ? route.query.action.trim() : ''
  return FREE_DRAFT_DEEP_LINK_ACTIONS.has(raw as FreeDraftDeepLinkAction)
    ? raw as FreeDraftDeepLinkAction
    : null
})
const resolvedFreeAccountId = computed(() => {
  if (!isFreeCreationEntry.value) return accountsStore.activeAccountId
  const requested = freeRouteAccountId.value
  const isOwned = requested && accountsStore.accounts.some((account) => account.id === requested)
  return isOwned ? requested : accountsStore.activeAccountId
})
const freeDraftReviewSource = computed(() => (
  isFreeCreationEntry.value ? parseFreeDraftTuiSourceContext(route.query) : null
))
const resolvedOwnedReviewAccountId = computed(() => {
  const accountId = resolvedFreeAccountId.value
  return accountId && accountsStore.accounts.some(account => account.id === accountId)
    ? accountId
    : null
})
const freeDraftReviewReturnLocation = computed(() => {
  const context = freeDraftReviewSource.value
  const accountId = resolvedOwnedReviewAccountId.value
  const draftId = freeRouteDraftId.value || null
  // A generated History deep link carries the same account in both the TUI
  // operation and its review source, and carries either the same draft or no
  // draft on both sides for New Draft. Reject mismatches instead of aliasing
  // a source identity onto different operational route state.
  return context
    && accountId
    && context.accountId === accountId
    && context.draftId === draftId
    ? buildFreeDraftHistoryLocation(context, accountId)
    : null
})

function returnToFreeDraftReview() {
  const location = freeDraftReviewReturnLocation.value
  if (location) void router.push(location)
}

/** Resolve the selected XHS account, not the console user's UUID. */
async function getCurrentAccountId(): Promise<string> {
  const needsAccountRefresh = !accountsStore.accounts.length || (
    isFreeCreationEntry.value
    && Boolean(freeRouteAccountId.value)
    && !accountsStore.accounts.some((account) => account.id === freeRouteAccountId.value)
  )
  if (needsAccountRefresh) {
    await accountsStore.fetchAccounts()
  }
  return resolvedFreeAccountId.value || accountsStore.activeAccountId || 'default'
}

/**
 * Free mode needs a real bound account: the 'default' sentinel only makes the
 * backend fall through to "resolve an owned account", which 400s in English
 * ("no owned account available") when the console user owns none — surfaced
 * raw with no next step. Guard the account-dependent free handlers up front so
 * they show a localized, actionable empty state instead of that round-trip.
 * Workflow handlers pass through (the guard is a free-mode-only gate).
 */
function requireFreeAccount(): boolean {
  if (!isFreeCreationEntry.value || resolvedFreeAccountId.value) return true
  writeEmptyState(writeLine, {
    width: cardWidth(termCols),
    icon: '🔗',
    title: t('tui.freeNoAccountTitle'),
    hint: t('tui.freeNoAccountHint'),
  })
  return false
}

// ── Mobile detection ──────────────────────────────────────────────────
const isMobile = computed(() =>
  'ontouchstart' in window || navigator.maxTouchPoints > 0 || window.innerWidth < 768,
)

// ── xterm.js setup ──────────────────────────────────────────────────────
const termRef = ref<HTMLDivElement | null>(null)
let term: Terminal | null = null
let fitAddon: FitAddon | null = null
let searchAddon: SearchAddon | null = null

// ── State ───────────────────────────────────────────────────────────────
const activeThreadId = ref<string | null>(null)
const isProcessing = ref(false)
// Distinguish an in-flight Agent turn from local free-mode commands such as
// /suggest and /drafts. The stop control is driven by this narrower state.
const agentTurnProcessing = ref(false)
const currentInput = ref('')
const cursorPos = ref(0)
const commandHistory = ref<string[]>([])
const historyIndex = ref(-1)

type TuiMode = 'agent' | 'command'
const mode = ref<TuiMode>('command')

// ── IME composition tracking ──────────────────────────────────────────
let isComposing = false

// ── Search state ──────────────────────────────────────────────────────
const searchVisible = ref(false)
const searchQuery = ref('')
const searchCaseSensitive = ref(false)
const searchRegex = ref(false)
const searchResultInfo = ref('')

// ── Context menu state ────────────────────────────────────────────────
const contextMenuVisible = ref(false)
const contextMenuPos = ref({ x: 0, y: 0 })
const contextMenuHasSelection = ref(false)

// ── Mobile input state ────────────────────────────────────────────────
const mobileInput = ref('')

// ── Scroll-to-bottom FAB ───────────────────────────────────────────────
// xterm keeps the viewport pinned when the user scrolls up into scrollback —
// new output arrives silently below. The FAB surfaces that state and jumps
// back down on click.
const scrolledUp = ref(false)

function updateScrolledUp() {
  if (!term) return
  const buf = term.buffer.active
  scrolledUp.value = buf.viewportY < buf.baseY
}

function scrollToBottom() {
  term?.scrollToBottom()
  scrolledUp.value = false
  term?.focus()
}

// ── Agent mode: WebSocket ───────────────────────────────────────────────
// Base WS URL — mode query param appended in connectAgentWs based on
// isFreeCreationEntry so free mode sessions register the free tool subset.
const WS_BASE_URL = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/agent/ws`
let ws: WebSocket | null = null
let reconnectTimer: ReturnType<typeof setTimeout> | null = null
let reconnectAttempts = 0
const MAX_RECONNECT_ATTEMPTS = 3
const wsConnected = ref(false)
const wsConnecting = ref(false)
const wsStatus = ref<'idle' | 'running' | 'streaming'>('idle')
const MAX_PENDING_AGENT_MESSAGES = 5
// Messages typed while the free-mode socket is connecting are kept only for
// this component instance. They must never leak into another account/session.
const pendingAgentMessages: string[] = []
const pendingAgentMessageCount = ref(0)
// A new-session request is kept separately so it can invalidate older queued
// messages and be sent before messages typed after the reset request.
let pendingFreeNewSession = false
// Reconnect continuity: the backend assigns a session_id and tags every
// session event with a monotonically increasing seq. Persisting both lets an
// auto-reconnect (or page reload in the same tab) resume the SAME omp session
// and replay exactly the events missed during the drop, instead of silently
// starting a fresh conversation.
let agentSessionId = ''
let agentLastSeq = 0

function agentSessionStorageKey(): string {
  return `xhs.agent.tuiSession.${isFreeCreationEntry.value ? 'free' : 'workflow'}`
}

function loadAgentSessionCursor(): void {
  agentSessionId = ''
  agentLastSeq = 0
  try {
    const raw = sessionStorage.getItem(agentSessionStorageKey())
    if (raw) {
      const parsed = JSON.parse(raw) as { sessionId?: unknown; lastSeq?: unknown }
      if (typeof parsed.sessionId === 'string') agentSessionId = parsed.sessionId
      if (typeof parsed.lastSeq === 'number') agentLastSeq = parsed.lastSeq
    }
  } catch { /* corrupted storage — start fresh */ }
}

function saveAgentSessionCursor(): void {
  try {
    if (agentSessionId) {
      sessionStorage.setItem(
        agentSessionStorageKey(),
        JSON.stringify({ sessionId: agentSessionId, lastSeq: agentLastSeq }),
      )
    } else {
      sessionStorage.removeItem(agentSessionStorageKey())
    }
  } catch { /* storage unavailable — reconnect continuity just degrades */ }
}
// Whether the ◆ AI turn marker has been emitted for the in-flight reply.
// Reset when the turn closes (done / error / session_end / disconnect).
let aiTurnMarkerShown = false
// Turn start timestamp (status=running) — the closing rule shows elapsed time.
let turnStartedAt = 0

// ── Terminal column tracking (for adaptive markdown width) ────────────
let termCols = 80

// ── Terminal helpers ────────────────────────────────────────────────────

// Tracks whether the last thing on screen is an input prompt. A turn end
// emits done + status-idle + session_end, each of which used to write its own
// prompt — collapsing consecutive prompts here keeps exactly one ❯ per turn.
let promptVisible = false

// ── Agent "thinking" spinner ────────────────────────────────────────────
// Native-terminal waiting indicator: braille frames on the last line while an
// agent turn has produced no output yet. Frames are written straight to xterm
// (bypassing writeLine/promptVisible); ANY line output stops it (writeLine
// below), and handleAgentEvent restarts it only between events — never
// mid-stream — so a tick can never erase real output or typed input.
const SPINNER_FRAMES = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏']
let spinnerTimer: ReturnType<typeof setInterval> | null = null
let spinnerFrame = 0
let spinnerText = ''
// Current long-running activity label — set by status events (retrying /
// compacting) so the spinner can say WHY the turn is taking long; undefined
// falls back to the generic processing label.
let activityLabel: string | undefined

function stopSpinner() {
  if (!spinnerTimer) return
  clearInterval(spinnerTimer)
  spinnerTimer = null
  term?.write('\r\x1b[2K')
}

function startSpinner(label?: string) {
  const text = label ?? t('tui.processing')
  if (spinnerTimer) {
    // Already spinning — relabel in place (running → retrying → running)
    spinnerText = text
    return
  }
  if (!term) return
  spinnerText = text
  spinnerFrame = 0
  const draw = () => {
    const frame = SPINNER_FRAMES[spinnerFrame % SPINNER_FRAMES.length]
    term?.write(`\r\x1b[2K${ANSI.BRIGHT_MAGENTA}${frame}${ANSI.RESET} ${ANSI.DIM}${spinnerText}${ANSI.RESET}`)
    spinnerFrame++
  }
  draw()
  spinnerTimer = setInterval(draw, 100)
}

function writeLine(text: string) {
  stopSpinner()
  if (promptVisible && !currentInput.value) {
    // Async output (agent events, connection messages) arriving while a bare
    // prompt is on screen would glue onto the ❯ — erase it first; the next
    // writePrompt re-renders the prompt below the new line.
    term?.write('\r\x1b[2K')
  }
  promptVisible = false
  term?.writeln(text)
}

function write(text: string) {
  promptVisible = false
  term?.write(text)
}

function writeLineColored(text: string, color: string) {
  writeLine(`${color}${text}${ANSI.RESET}`)
}

/** Pad a label string to a fixed display width (accounting for CJK width) for aligned terminal output */
function padLabel(label: string, width: number): string {
  const w = getStringWidth(label)
  return w >= width ? label : label + ' '.repeat(width - w)
}

/** Compact timestamp for terminal display, in LOCAL time:
 *  2026-07-24T14:49:42.950654+00:00 → 07-24 22:49 (UTC+8).
 *  Naive ISO strings (no offset) are already local — Date.parse treats them
 *  as such, so they pass through unchanged. Unparseable input falls back to
 *  the old slice behavior. */
function fmtTs(iso: string): string {
  const ms = Date.parse(iso)
  if (Number.isNaN(ms)) return iso.length >= 16 ? iso.slice(5, 16).replace('T', ' ') : iso
  const d = new Date(ms)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

function writePrompt(force = false) {
  if (!force && promptVisible) return
  const prompt = isProcessing.value
    ? `${ANSI.DIM}⏳${ANSI.RESET} `
    : mode.value === 'agent' && wsConnected.value
      ? `${ANSI.BRIGHT_GREEN}❯${ANSI.RESET} `
      : `${ANSI.BRIGHT_CYAN}❯${ANSI.RESET} `
  write(prompt)
  promptVisible = true
}

/** Clear current input line and rewrite — uses display width for cursor positioning */
function refreshInputLine() {
  if (!term) return
  term.write('\r\x1b[2K')
  // Force: the erase above wiped the on-screen prompt even though it is still
  // logically "visible" (the flag must stay set — input continues on this line)
  writePrompt(true)
  if (currentInput.value) {
    term.write(currentInput.value)
    // Position cursor: move left by the width of text after cursor
    const afterCursor = currentInput.value.slice(cursorPos.value)
    const afterWidth = getStringWidth(afterCursor)
    if (afterWidth > 0) term.write(`\x1b[${afterWidth}D`)
  }
}

// ── Command history ─────────────────────────────────────────────────────

const MAX_HISTORY = 100

function pushHistory(cmd: string) {
  if (!cmd.trim()) return
  if (commandHistory.value[commandHistory.value.length - 1] !== cmd) {
    commandHistory.value.push(cmd)
    if (commandHistory.value.length > MAX_HISTORY) commandHistory.value.shift()
  }
  historyIndex.value = -1
}

function historyUp() {
  if (commandHistory.value.length === 0) return
  if (historyIndex.value < commandHistory.value.length - 1) {
    historyIndex.value++
    currentInput.value = commandHistory.value[commandHistory.value.length - 1 - historyIndex.value]
    cursorPos.value = currentInput.value.length
    refreshInputLine()
  }
}

function historyDown() {
  if (historyIndex.value > 0) {
    historyIndex.value--
    currentInput.value = commandHistory.value[commandHistory.value.length - 1 - historyIndex.value]
  } else if (historyIndex.value === 0) {
    historyIndex.value = -1
    currentInput.value = ''
  } else {
    return
  }
  cursorPos.value = currentInput.value.length
  refreshInputLine()
}

// ── Tab completion ──────────────────────────────────────────────────────

const SLASH_COMMANDS = [
  '/start', '/status', '/pause', '/resume', '/cancel',
  '/approve', '/reject', '/mode', '/help', '/clear', '/new', '/abort', '/drafts', '/draft', '/delete', '/analytics', '/edit', '/evaluate', '/suggest',
]

function tabComplete() {
  const input = currentInput.value
  if (!input.startsWith('/')) return

  const matches = SLASH_COMMANDS.filter(c => c.startsWith(input))
  if (matches.length === 1) {
    currentInput.value = matches[0] + ' '
    cursorPos.value = currentInput.value.length
    refreshInputLine()
  } else if (matches.length > 1) {
    writeLine('')
    writeLineColored(matches.join('  '), ANSI.DIM)
    writePrompt()
    term?.write(currentInput.value)
  }
}

// ── Input handling (CJK-aware) ──────────────────────────────────────────

function handleTermData(data: string) {
  if (!term) return

  // Typed input shares the line the spinner draws on — stop it first so the
  // next tick can't erase the user's text.
  stopSpinner()

  // During IME composition, ignore intermediate data
  if (isComposing) return

  const code = data.charCodeAt(0)

  if (data === '\r') {
    // Enter
    const cmd = currentInput.value
    writeLine('')
    currentInput.value = ''
    cursorPos.value = 0
    historyIndex.value = -1
    if (cmd.trim()) {
      pushHistory(cmd.trim())
      processCommand(cmd)
    } else {
      writePrompt()
    }
  } else if (data === '\x7f' || data === '\b') {
    // Backspace — delete one codepoint before cursor
    if (cursorPos.value > 0) {
      // For CJK: one backspace deletes one codepoint (which may be width 2)
      const before = currentInput.value.slice(0, cursorPos.value - 1)
      const after = currentInput.value.slice(cursorPos.value)
      currentInput.value = before + after
      cursorPos.value--
      refreshInputLine()
    }
  } else if (data === '\t') {
    tabComplete()
  } else if (data === '\x03') {
    // Ctrl+C
    if (mode.value === 'agent' && agentTurnProcessing.value) {
      requestAgentAbort(false)
    }
    writeLineColored('^C', ANSI.YELLOW)
    currentInput.value = ''
    cursorPos.value = 0
    writePrompt()
  } else if (data === '\x1b[A') {
    historyUp()
  } else if (data === '\x1b[B') {
    historyDown()
  } else if (data === '\x1b[C') {
    // Right arrow — move by one codepoint
    if (cursorPos.value < currentInput.value.length) {
      cursorPos.value++
      refreshInputLine()
    }
  } else if (data === '\x1b[D') {
    // Left arrow
    if (cursorPos.value > 0) {
      cursorPos.value--
      refreshInputLine()
    }
  } else if (data === '\x1b[3~') {
    // Delete (forward)
    if (cursorPos.value < currentInput.value.length) {
      const before = currentInput.value.slice(0, cursorPos.value)
      const after = currentInput.value.slice(cursorPos.value + 1)
      currentInput.value = before + after
      refreshInputLine()
    }
  } else if (data === '\x1b[H') {
    // Home
    cursorPos.value = 0
    refreshInputLine()
  } else if (data === '\x1b[F') {
    // End
    cursorPos.value = currentInput.value.length
    refreshInputLine()
  } else if (code >= 32) {
    // Printable character — including CJK, emoji, etc.
    // data may be multi-character (IME composition result)
    const before = currentInput.value.slice(0, cursorPos.value)
    const after = currentInput.value.slice(cursorPos.value)
    currentInput.value = before + data + after
    cursorPos.value += [...data].length // advance by grapheme count
    if (after) {
      term.write(data + after)
      const afterWidth = getStringWidth(after)
      if (afterWidth > 0) term.write(`\x1b[${afterWidth}D`)
    } else {
      term.write(data)
    }
  }
}

// ── Keyboard shortcuts (via attachCustomKeyEventHandler) ──────────────

function setupKeyEventHandler() {
  if (!term) return
  term.attachCustomKeyEventHandler((ev: KeyboardEvent) => {
    if (ev.type !== 'keydown') return true

    // Ctrl+Shift+F: toggle search
    if (ev.ctrlKey && ev.shiftKey && ev.key === 'F') {
      toggleSearch()
      return false
    }
    // Ctrl+L: clear screen
    if (ev.ctrlKey && !ev.shiftKey && ev.key === 'l') {
      term?.clear()
      writePrompt(true) // force: clear() wiped the on-screen prompt
      return false
    }
    // Ctrl+U: clear input line
    if (ev.ctrlKey && ev.key === 'u') {
      currentInput.value = ''
      cursorPos.value = 0
      refreshInputLine()
      return false
    }
    // Ctrl+W: delete word backward
    if (ev.ctrlKey && ev.key === 'w') {
      if (cursorPos.value > 0) {
        const before = currentInput.value.slice(0, cursorPos.value)
        const after = currentInput.value.slice(cursorPos.value)
        const trimmed = before.replace(/\S+\s*$/, '')
        currentInput.value = trimmed + after
        cursorPos.value = trimmed.length
        refreshInputLine()
      }
      return false
    }
    // Ctrl+A: cursor to start
    if (ev.ctrlKey && ev.key === 'a' && !ev.shiftKey) {
      cursorPos.value = 0
      refreshInputLine()
      return false
    }
    // Ctrl+E: cursor to end
    if (ev.ctrlKey && ev.key === 'e') {
      cursorPos.value = currentInput.value.length
      refreshInputLine()
      return false
    }
    // Ctrl+K: kill to end of line
    if (ev.ctrlKey && ev.key === 'k') {
      currentInput.value = currentInput.value.slice(0, cursorPos.value)
      refreshInputLine()
      return false
    }
    // Ctrl+Shift+C: copy selection
    if (ev.ctrlKey && ev.shiftKey && ev.key === 'C') {
      copySelection()
      return false
    }
    // Ctrl+Shift+V: paste
    if (ev.ctrlKey && ev.shiftKey && ev.key === 'V') {
      pasteFromClipboard()
      return false
    }
    // Escape: close search / context menu
    if (ev.key === 'Escape') {
      if (searchVisible.value) { closeSearch(); return false }
      if (contextMenuVisible.value) { closeContextMenu(); return false }
    }
    return true
  })
}

// ── Search ─────────────────────────────────────────────────────────────

function toggleSearch() {
  searchVisible.value = !searchVisible.value
  if (!searchVisible.value) {
    searchAddon?.clearDecorations()
    searchResultInfo.value = ''
  }
}

function closeSearch() {
  searchVisible.value = false
  searchAddon?.clearDecorations()
  searchResultInfo.value = ''
  term?.focus()
}

function doSearch(direction: 'next' | 'prev') {
  if (!searchAddon || !searchQuery.value) return
  const opts = {
    caseSensitive: searchCaseSensitive.value,
    regex: searchRegex.value,
    decorations: {
      matchBackground: '#33467c',
      matchBorder: '#7aa2f7',
      matchOverviewRuler: '#7aa2f7',
      activeMatchBackground: '#bb9af7',
      activeMatchBorder: '#c0caf5',
      activeMatchColorOverviewRuler: '#bb9af7',
    },
  }
  const found = direction === 'next'
    ? searchAddon.findNext(searchQuery.value, opts)
    : searchAddon.findPrevious(searchQuery.value, opts)
  // ponytail: searchAddon doesn't expose result count directly in v6; show found/not-found
  searchResultInfo.value = found ? '' : t('tui.searchNotFound')
}

function onSearchInput() {
  if (!searchAddon || !searchQuery.value) {
    searchAddon?.clearDecorations()
    searchResultInfo.value = ''
    return
  }
  doSearch('next')
}

// ── Clipboard ──────────────────────────────────────────────────────────

async function copySelection() {
  const sel = term?.getSelection()
  if (!sel) return
  try {
    await navigator.clipboard.writeText(sel)
  } catch { /* clipboard API may fail in non-HTTPS */ }
}

async function pasteFromClipboard() {
  try {
    const text = await navigator.clipboard.readText()
    if (text) injectInput(text)
  } catch { /* clipboard API may fail */ }
}

/** Inject text into the terminal input buffer (for paste, mobile input, etc.).
 *  Multi-line text simulates Enter between lines; with submit=true the final
 *  line is submitted too (mobile send button), otherwise it stays in the
 *  input buffer for further editing (paste). */
function injectInput(text: string, opts: { submit?: boolean } = {}) {
  if (!term) return
  // Strip carriage returns; keep newlines as Enter
  const lines = text.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n')
  for (let i = 0; i < lines.length; i++) {
    if (i > 0) {
      // Simulate Enter
      const cmd = currentInput.value
      writeLine('')
      currentInput.value = ''
      cursorPos.value = 0
      if (cmd.trim()) {
        pushHistory(cmd.trim())
        processCommand(cmd)
      } else {
        writePrompt()
      }
    }
    if (lines[i]) {
      // Inject as if typed
      handleTermData(lines[i])
    }
  }
  if (opts.submit) handleTermData('\r')
}

// ── Context menu ───────────────────────────────────────────────────────

function handleContextMenu(ev: MouseEvent) {
  ev.preventDefault()
  contextMenuPos.value = { x: ev.clientX, y: ev.clientY }
  contextMenuHasSelection.value = !!term?.getSelection()
  contextMenuVisible.value = true
}

function closeContextMenu() {
  contextMenuVisible.value = false
}

function menuCopy() {
  copySelection()
  closeContextMenu()
}

function menuPaste() {
  pasteFromClipboard()
  closeContextMenu()
}

function menuSelectAll() {
  term?.selectAll()
  closeContextMenu()
}

function menuSearch() {
  closeContextMenu()
  searchVisible.value = true
}

function menuClear() {
  term?.clear()
  writePrompt(true) // force: clear() wiped the on-screen prompt
  closeContextMenu()
}

// ── Mobile input ───────────────────────────────────────────────────────

function submitMobileInput() {
  const text = mobileInput.value
  if (!text.trim()) return
  injectInput(text, { submit: true })
  mobileInput.value = ''
}

function runQuickAction(command: string) {
  if (isProcessing.value) return
  // No typed line exists for button-triggered commands — echo so the user
  // sees what was run.
  void processCommand(command, { echo: true })
}

/** Put a natural-language example into the active input surface without
 * sending it. The user can edit the example before committing a request that
 * may create or update a draft. */
function prefillFreePrompt(prompt: string) {
  if (isProcessing.value) return
  if (isMobile.value) {
    mobileInput.value = prompt
    return
  }
  currentInput.value = prompt
  cursorPos.value = prompt.length
  historyIndex.value = -1
  refreshInputLine()
  term?.focus()
}

// ── WebSocket ───────────────────────────────────────────────────────────

function connectAgentWs() {
  // A manual retry can happen while an automatic retry is already opening a
  // socket. Reusing that attempt avoids duplicate agent sessions and mixed
  // event streams.
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return
  if (reconnectTimer) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
  wsConnecting.value = true

  // Free mode appends ?mode=free so the backend registers only the free-mode
  // tool subset (no thread-bound workflow tools visible to the LLM). A stored
  // session cursor (session_id + last_seq) resumes the same omp session after
  // a drop and replays exactly the events missed while disconnected.
  const params = new URLSearchParams()
  if (isFreeCreationEntry.value) params.set('mode', 'free')
  if (agentSessionId) {
    params.set('session_id', agentSessionId)
    if (agentLastSeq > 0) params.set('last_seq', String(agentLastSeq))
  }
  const query = params.toString()
  const wsUrl = query ? `${WS_BASE_URL}?${query}` : WS_BASE_URL
  let socket: WebSocket
  try {
    socket = new WebSocket(wsUrl)
  } catch {
    wsConnecting.value = false
    writeLineColored(
      isFreeCreationEntry.value ? t('tui.freeAgentUnavailable') : t('tui.agentUnavailable'),
      ANSI.YELLOW,
    )
    return
  }
  ws = socket

  socket.onopen = () => {
    if (ws !== socket) return
    wsConnected.value = true
    wsConnecting.value = false
    reconnectAttempts = 0
    mode.value = 'agent'
    writeLineColored(t('tui.agentConnected'), ANSI.BRIGHT_GREEN)
    const { queuedCount, startedNewSession } = flushPendingAgentMessages()
    if (startedNewSession) {
      writeLineColored(t('tui.freeNewSession'), ANSI.BRIGHT_GREEN)
    }
    if (queuedCount > 0) {
      isProcessing.value = true
      writeLineColored(t('tui.freeQueuedMessagesSent', { count: queuedCount }), ANSI.DIM)
    } else {
      writePrompt()
    }
  }

  socket.onmessage = (ev: MessageEvent) => {
    if (ws !== socket) return
    try {
      const event = JSON.parse(ev.data)
      handleAgentEvent(event)
    } catch { /* ignore malformed */ }
  }

  socket.onclose = () => {
    if (ws !== socket) return
    wsConnected.value = false
    wsConnecting.value = false
    aiTurnMarkerShown = false
    turnStartedAt = 0
    activityLabel = undefined
    if (isFreeCreationEntry.value && isProcessing.value) {
      // A disconnected stream cannot be resumed by this TUI instance. Make
      // the prompt usable again instead of leaving it in a permanent busy
      // state after a successful reconnect.
      isProcessing.value = false
      writeLineColored(t('tui.agentTurnInterrupted'), ANSI.YELLOW)
    }
    agentTurnProcessing.value = false
    if (mode.value === 'agent') {
      mode.value = 'command'
      if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
        reconnectAttempts++
        wsConnecting.value = true
        writeLineColored(t('tui.agentDisconnected', { cur: reconnectAttempts, max: MAX_RECONNECT_ATTEMPTS }), ANSI.YELLOW)
        // Keep a live indicator during the 3s backoff — otherwise the
        // terminal looks frozen between the disconnect notice and the retry.
        startSpinner(t('tui.agentRetrying'))
        reconnectTimer = setTimeout(() => {
          reconnectTimer = null
          connectAgentWs()
        }, 3000)
      } else {
        writeLineColored(t('tui.agentDisconnectedMax'), ANSI.RED)
        isProcessing.value = false
        writePrompt()
      }
    }
  }

  socket.onerror = () => { /* onclose will fire */ }
}

function disconnectAgentWs() {
  stopSpinner()
  if (reconnectTimer) clearTimeout(reconnectTimer)
  reconnectTimer = null
  wsConnecting.value = false
  const socket = ws
  ws = null
  socket?.close()
  wsConnected.value = false
  agentTurnProcessing.value = false
}

function sendAgentMessage(msg: Record<string, unknown>): boolean {
  if (ws && ws.readyState === WebSocket.OPEN) {
    try {
      ws.send(JSON.stringify(msg))
      return true
    } catch {
      return false
    }
  }
  return false
}

function queueFreeAgentMessage(text: string) {
  if (pendingAgentMessages.length >= MAX_PENDING_AGENT_MESSAGES) {
    pendingAgentMessages.shift()
    writeLineColored(t('tui.freeMessageQueueFull'), ANSI.YELLOW)
  }
  pendingAgentMessages.push(text)
  pendingAgentMessageCount.value = pendingAgentMessages.length
  writeLineColored(t('tui.freeMessageQueued'), ANSI.YELLOW)
}

function clearPendingAgentMessages() {
  pendingAgentMessages.length = 0
  pendingAgentMessageCount.value = 0
}

function flushPendingAgentMessages(): { queuedCount: number; startedNewSession: boolean } {
  if (!ws || ws.readyState !== WebSocket.OPEN) {
    return { queuedCount: 0, startedNewSession: false }
  }

  let startedNewSession = false
  if (pendingFreeNewSession) {
    if (!sendAgentMessage({ type: 'new_session' })) {
      return { queuedCount: 0, startedNewSession: false }
    }
    pendingFreeNewSession = false
    agentTurnProcessing.value = false
    startedNewSession = true
  }

  let queuedCount = 0
  while (pendingAgentMessages.length > 0) {
    const content = pendingAgentMessages[0]
    if (!sendAgentMessage({ type: 'send_message', content })) break
    pendingAgentMessages.shift()
    pendingAgentMessageCount.value = pendingAgentMessages.length
    queuedCount++
  }
  if (queuedCount > 0) agentTurnProcessing.value = true
  return { queuedCount, startedNewSession }
}

function sendFreeNewSession() {
  // Any messages waiting before /start belong to the old context and must
  // never cross the session boundary.
  clearPendingAgentMessages()
  pendingFreeNewSession = true
  agentTurnProcessing.value = false
  if (sendAgentMessage({ type: 'new_session' })) {
    pendingFreeNewSession = false
    writeLineColored(t('tui.freeNewSession'), ANSI.BRIGHT_GREEN)
  } else {
    writeLineColored(t('tui.freeNewSessionQueued'), ANSI.YELLOW)
  }
}

function requestAgentAbort(writeTerminalPrompt = true) {
  const sent = sendAgentMessage({ type: 'abort' })
  agentTurnProcessing.value = false
  isProcessing.value = false
  writeLineColored(
    sent ? t('tui.agentAbortRequested') : (isFreeCreationEntry.value ? t('tui.freeAgentUnavailable') : t('tui.agentUnavailable')),
    ANSI.YELLOW,
  )
  if (writeTerminalPrompt) writePrompt()
}

function retryFreeAgentConnection() {
  if (!isFreeCreationEntry.value || wsConnected.value || wsConnecting.value) return
  reconnectAttempts = 0
  mode.value = 'agent'
  writeLineColored(t('tui.agentRetrying'), ANSI.YELLOW)
  connectAgentWs()
}

function handleAgentEvent(event: Record<string, unknown>) {
  const type = event.type as string

  if (type === 'ping') {
    // Application-level heartbeat — reply so both directions stay busy.
    sendAgentMessage({ type: 'pong' })
    return
  }

  // Reconnect cursor: seq tags every session event; session_id switches when
  // the backend moves us to a different conversation (new_session, or a
  // server-side replacement after a crash).
  const seq = event.seq as number | undefined
  const sid = event.session_id as string | undefined
  let cursorDirty = false
  if (sid && sid !== agentSessionId) {
    agentSessionId = sid
    agentLastSeq = typeof seq === 'number' ? seq : 0
    cursorDirty = true
  }
  if (type === 'status' && event.status === 'connected' && event.resumed === false) {
    // Fresh subprocess behind a familiar session_id (server restart, dead
    // session replacement) — old seqs don't apply, replay is impossible.
    if (agentLastSeq !== 0) {
      agentLastSeq = 0
      cursorDirty = true
    }
  }
  if (typeof seq === 'number' && seq > agentLastSeq) {
    agentLastSeq = seq
    cursorDirty = true
  }
  if (cursorDirty) saveAgentSessionCursor()

  if (type === 'ready') {
    writeLineColored(t('tui.agentReady'), ANSI.BRIGHT_GREEN)
    wsStatus.value = 'idle'
    writePrompt()
  } else if (type === 'agent_message') {
    const text = event.text as string
    const done = event.done as boolean
    if (!done && text) {
      if (!aiTurnMarkerShown) {
        // Turn marker makes consecutive AI replies distinguishable in scrollback
        writeLine(`${ANSI.BRIGHT_MAGENTA}◆${ANSI.RESET} ${ANSI.DIM}AI${ANSI.RESET}`)
        aiTurnMarkerShown = true
      }
      const ansi = markdownToAnsi(text, termCols)
      write(ansi)
    }
    if (done) {
      // Close the reply block only when this turn actually rendered text.
      // omp emits empty message pairs (no text blocks) whose done events must
      // not leave stray rules behind; the closing prompt for a text-less turn
      // arrives via the status-idle / session_end handlers (prompt writes are
      // deduped by writePrompt, so a turn still ends with exactly one ❯).
      if (aiTurnMarkerShown) {
        aiTurnMarkerShown = false
        // Elapsed time closes the turn — same "how long did that take" cue a
        // native CLI gives after a long command.
        const elapsed = turnStartedAt > 0 ? (Date.now() - turnStartedAt) / 1000 : 0
        turnStartedAt = 0
        // Sub-100ms turns (mocks, local echoes) get no timestamp — "0.0s" is noise.
        const elapsedPart = elapsed >= 0.1 ? ` ${elapsed >= 10 ? Math.round(elapsed) : elapsed.toFixed(1)}s` : ''
        writeLine('')
        writeLine(`${ANSI.BRIGHT_MAGENTA}◆${ANSI.RESET} ${ANSI.DIM}${'─'.repeat(Math.max(8, Math.min(termCols - 4, 38)))}${elapsedPart}${ANSI.RESET}`)
        writePrompt()
      }
      agentTurnProcessing.value = false
      isProcessing.value = false
    }
  } else if (type === 'tool_call') {
    const toolName = event.tool_name as string
    const args = event.args as Record<string, unknown>
    // Cap the whole args preview to the remaining row width — a draft body in
    // the args would otherwise wrap the ▸ line across several terminal rows.
    const argsBudget = Math.max(16, termCols - getStringWidth(toolName) - 6)
    const argsStr = truncateDisplay(formatArgs(args), argsBudget)
    writeLine(`${ANSI.BRIGHT_YELLOW}▸${ANSI.RESET} ${ANSI.BRIGHT_CYAN}${toolName}${ANSI.RESET}${ANSI.DIM}(${argsStr})${ANSI.RESET}`)
  } else if (type === 'tool_result') {
    const toolName = event.tool_name as string
    const isError = event.is_error as boolean
    const lines = formatResultLines(event.result, isError)
    const mark = isError ? `${ANSI.RED}✗${ANSI.RESET}` : `${ANSI.BRIGHT_GREEN}✓${ANSI.RESET}`
    // ponytail: ↳ indent signals result is subordinate to the preceding ▸ call;
    // multi-line structured results (free_evaluate 6-dim, free_guide steps) render
    // across lines indented under the ↳, instead of being flattened+truncated.
    const header = `  ${ANSI.DIM}↳${ANSI.RESET} ${mark} ${ANSI.DIM}${toolName}${ANSI.RESET}`
    writeLine(`${header} ${lines[0]}`)
    // Tree connectors tie continuation lines to the call; the last line uses ╰
    const rest = lines.slice(1)
    for (let i = 0; i < rest.length; i++) {
      const branch = i === rest.length - 1 ? '╰' : '│'
      writeLine(`  ${ANSI.DIM}${branch}${ANSI.RESET} ${rest[i]}`)
    }
  } else if (type === 'status') {
    const status = event.status as string
    wsStatus.value = status as 'idle' | 'running' | 'streaming'
    if (status === 'running') {
      activityLabel = undefined
      agentTurnProcessing.value = true
      isProcessing.value = true
      turnStartedAt = Date.now()
    } else if (status === 'retrying' || status === 'compacting') {
      // LLM provider retry / context compaction — the turn is still alive;
      // relabel the waiting spinner so the terminal doesn't look frozen.
      agentTurnProcessing.value = true
      isProcessing.value = true
      activityLabel = t(status === 'retrying' ? 'tui.agentRetryingProvider' : 'tui.agentCompacting')
    } else if (status === 'idle') {
      activityLabel = undefined
      agentTurnProcessing.value = false
      isProcessing.value = false
      writePrompt()
    }
  } else if (type === 'session_end') {
    aiTurnMarkerShown = false
    turnStartedAt = 0
    activityLabel = undefined
    agentTurnProcessing.value = false
    isProcessing.value = false
    writePrompt()
  } else if (type === 'error') {
    // ponytail: 2-space indent aligns with ▸/↳ tool block; red mark + default-color msg for hierarchy
    writeLine(`  ${ANSI.RED}⚠${ANSI.RESET} ${event.message || t('tui.unknownError')}`)
    aiTurnMarkerShown = false
    turnStartedAt = 0
    activityLabel = undefined
    agentTurnProcessing.value = false
    isProcessing.value = false
    writePrompt()
  }

  // Turn still in flight with nothing on screen yet → keep the waiting
  // indicator alive. Never restart mid-stream: aiTurnMarkerShown means text
  // chunks are being written without trailing newlines, and a spinner tick
  // would erase the partially written line.
  if (agentTurnProcessing.value && !aiTurnMarkerShown) startSpinner(activityLabel)
}

/** Display-width cap for a single arg value in the ▸ tool(...) preview. */
const MAX_ARG_VALUE_WIDTH = 24

function formatArgs(args: Record<string, unknown>): string {
  if (!args || Object.keys(args).length === 0) return ''
  const parts = Object.entries(args)
    .slice(0, 3)
    .map(([k, v]) => `${k}=${truncateDisplay(JSON.stringify(v) ?? '', MAX_ARG_VALUE_WIDTH)}`)
  const suffix = Object.keys(args).length > 3 ? ', ...' : ''
  return parts.join(', ') + suffix
}

// ponytail: line budget for multi-line tool results — keeps the TUI scannable
// without flattening structured output (6-dim scores, guide steps).
const MAX_RESULT_LINES = 12

/** Format a tool result as display lines.
 *  - short primitives / single-key objects: one line, capped adaptively to the
 *    terminal width (max 160 chars — scannable)
 *  - multi-line text or structured JSON (object/array with >1 key/element):
 *    pretty-printed across lines, capped at MAX_RESULT_LINES with a dim overflow footer
 *  - errors: full text, never truncated (diagnostics must stay visible) */
function formatResultLines(result: unknown, isError = false): string[] {
  if (result === null || result === undefined) return [`${ANSI.DIM}(no result)${ANSI.RESET}`]

  // ponytail: omp/extension tools return {content:[{type:"text",text}], details?}.
  // The human-readable multi-line output (6-dim scores, guide steps) lives in
  // content[].text — pretty-printing the {content,details} envelope as JSON would
  // bury that text as an escaped single-line string. Extract it first; fall back to
  // details if no text content. Detection is content-based (shape check), not tool-name.
  const extracted = _extractToolText(result)
  let value: unknown = extracted ?? result

  // ponytail: robustness path — if the extracted text is itself a JSON string
  // (starts with {/[), parse it so JSON.stringify(obj, null, 2) produces real
  // indented lines with each key on its own line. The omp bridge / xhsagent-ext
  // actually emit human-readable pre-formatted text (not JSON), so this branch
  // is a no-op for evaluate/guide today; it exists for any future tool that
  // returns a JSON-string envelope. Free text and parse failures keep the raw
  // string untouched, which is what the human-readable colorizer below expects.
  if (typeof value === 'string') {
    const trimmed = value.trim()
    if (trimmed.startsWith('{') || trimmed.startsWith('[')) {
      try {
        value = JSON.parse(trimmed)
      } catch {
        // not valid JSON — keep the raw string (e.g. guide free text)
      }
    }
  }

  const isObj = typeof value === 'object'
  const str = typeof value === 'string' ? value : JSON.stringify(value, null, 2)

  // Decide multi-line: explicit newlines in string content, OR a structured
  // object/array with more than one member. Note the pretty-printed JSON of
  // ANY object contains newlines, so testing str for '\n' would wrongly make
  // single-key objects ({draft_id: "x"}) multi-line — they stay single-line.
  const multiMember = isObj && _memberCount(value) > 1
  const multiline = isObj ? multiMember : str.includes('\n')

  if (!multiline) {
    const flat = str.replace(/\s*\n\s*/g, ' ').trim()
    // Adaptive cap: 160 on wide terminals, but narrow ones (mobile) get a
    // tighter budget so a single result can't wrap into a multi-row wall.
    const cap = Math.min(160, Math.max(48, termCols - 8))
    return [flat.length > cap && !isError ? flat.slice(0, cap) + `${ANSI.DIM} …${ANSI.RESET}` : flat]
  }

  let lines = str.split('\n')
  // Wrap overlong lines BEFORE colorizing (wrapDisplay measures raw text, not
  // ANSI). Each wrapped continuation becomes its own line downstream, so it
  // gets its own │/╰ tree connector instead of spilling raw across the
  // terminal edge and breaking the ↳ indent. Budget 6 = "  │ " prefix + margin.
  const wrapW = Math.max(24, termCols - 6)
  lines = lines.flatMap((ln) => wrapDisplay(ln, wrapW, { hangingIndent: 2 }))
  // ponytail: errors bypass the line cap so full stacktraces/messages survive
  if (!isError && lines.length > MAX_RESULT_LINES) {
    const omitted = lines.length - MAX_RESULT_LINES
    lines = lines.slice(0, MAX_RESULT_LINES)
    lines.push(`${ANSI.DIM}… (${omitted} more line${omitted === 1 ? '' : 's'})${ANSI.RESET}`)
  }
  // ponytail: semantic color — let the verdict jump out. Color by key/value
  // pattern (content-based), not by tool name, so any tool result with a
  // decision / *_score / bias_warning field benefits. Non-matching JSON lines
  // stay dim as before; non-JSON free text is also dim per-line.
  return lines.map((ln) => colorizeResultLine(ln))
}

/** Extract the human-readable text from an omp ToolResult envelope
 *  ({content:[{type:"text",text}], details?}). Returns the concatenated text,
 *  or null if the value isn't that shape (primitives, plain dicts, etc.). */
function _extractToolText(v: unknown): string | null {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return null
  const obj = v as Record<string, unknown>
  const content = obj.content
  if (!Array.isArray(content)) return null
  const texts: string[] = []
  for (const part of content) {
    if (part && typeof part === 'object' && (part as Record<string, unknown>).type === 'text') {
      const t = (part as Record<string, unknown>).text
      if (typeof t === 'string') texts.push(t)
    }
  }
  return texts.length > 0 ? texts.join('\n') : null
}

/** Count top-level members of a JSON value (object keys or array elements); 0 for primitives. */
function _memberCount(v: unknown): number {
  if (Array.isArray(v)) return v.length
  if (v && typeof v === 'object') return Object.keys(v as Record<string, unknown>).length
  return 0
}

/** Apply semantic color to a tool-result line based on its content.
 *
 *  Two line families are recognized — both detected by content (regex on the
 *  line text), never by tool name:
 *
 *  1. JSON-key form (from JSON.stringify(obj, null, 2)):
 *       `<indent>"<key>": <value>,?`
 *     - `"decision": "approved|needs_revision|rejected"` → verdict color
 *     - `overall_score` / any key ending in `_score` → bright cyan on value
 *     - `bias_warning` truthy (true / non-empty string) → bright magenta; falsy → dim
 *
 *  2. Human-readable form (the omp bridge / xhsagent-ext format evaluation
 *     tools actually emit — pre-formatted text, NOT JSON):
 *       `  Overall: <num>  Decision: <verdict>`  → cyan num + verdict color
 *       `  - <dimension>: <score>[ [BLOCKING]]`   → cyan score
 *       `  ⚠ Bias: <text>`                        → bright magenta (only present when truthy)
 *
 *  Every other line stays dim (the baseline multi-line look). This keeps the
 *  content-based principle: any tool emitting these patterns benefits, and
 *  free text (e.g. xhs_free_guide) is untouched. */
function colorizeResultLine(line: string): string {
  // ── JSON-key form: <indent>"<key>": <value>,? ──────────────────────────
  const jm = line.match(/^(\s*)"(decision|overall_score|\w+_score|bias_warning)"\s*:\s*(.+?)(,?)\s*$/)
  if (jm) {
    const [, indent, key, rawVal, comma] = jm
    if (key === 'decision') {
      const valMatch = rawVal.match(/^"(.+)"$/)
      const verdict = valMatch ? valMatch[1] : rawVal
      let color: string
      if (verdict === 'approved') color = ANSI.BRIGHT_GREEN
      else if (verdict === 'needs_revision') color = ANSI.BRIGHT_YELLOW
      else if (verdict === 'rejected') color = ANSI.RED
      else color = ANSI.DIM
      return `${indent}${ANSI.DIM}"${key}": ${color}${rawVal}${ANSI.RESET}${comma}`
    }
    if (key === 'overall_score' || key.endsWith('_score')) {
      return `${indent}${ANSI.DIM}"${key}": ${ANSI.BRIGHT_CYAN}${rawVal}${ANSI.RESET}${comma}`
    }
    // bias_warning truthy → magenta; falsy ("" / false / null) → dim
    const truthy = rawVal === 'true' || (rawVal.startsWith('"') && rawVal.length > 2)
    const color = key === 'bias_warning' && truthy ? ANSI.BRIGHT_MAGENTA : ANSI.DIM
    return `${indent}${ANSI.DIM}"${key}": ${color}${rawVal}${ANSI.RESET}${comma}`
  }

  // ── Human-readable form: the omp bridge / xhsagent-ext evaluate output ──
  // `  Overall: <num>  Decision: <verdict>` — Overall num cyan, Decision verdict-colored.
  // Matches "N/A" overall (no number to color) and any decision word.
  const od = line.match(/^(\s*Overall:\s*)(\S+)(\s+Decision:\s+)(\S+)\s*$/)
  if (od) {
    const [, preOverall, overallVal, midDecision, decisionVal] = od
    const overallColor = /\d/.test(overallVal) ? ANSI.BRIGHT_CYAN : ANSI.DIM
    let decisionColor: string
    if (decisionVal === 'approved') decisionColor = ANSI.BRIGHT_GREEN
    else if (decisionVal === 'needs_revision') decisionColor = ANSI.BRIGHT_YELLOW
    else if (decisionVal === 'rejected') decisionColor = ANSI.RED
    else decisionColor = ANSI.DIM
    return `${ANSI.DIM}${preOverall}${overallColor}${overallVal}${ANSI.RESET}${ANSI.DIM}${midDecision}${decisionColor}${decisionVal}${ANSI.RESET}`
  }

  // `  - <dimension>: <score>[ [BLOCKING]]` — score number cyan. Trailing
  // rationale (" — ...") or [BLOCKING] tag is left dim.
  const dim = line.match(/^(\s*-\s*[^:]+:\s*)(\d+(?:\.\d+)?)(.*)$/)
  if (dim) {
    const [, preScore, score, tail] = dim
    return `${ANSI.DIM}${preScore}${ANSI.BRIGHT_CYAN}${score}${ANSI.RESET}${ANSI.DIM}${tail}${ANSI.RESET}`
  }

  // `  ⚠ Bias: <text>` — only emitted when bias_warning is non-empty (truthy).
  const bias = line.match(/^(\s*⚠\s*Bias:\s*)(.+)$/)
  if (bias) {
    const [, pre, text] = bias
    return `${ANSI.DIM}${pre}${ANSI.BRIGHT_MAGENTA}${text}${ANSI.RESET}`
  }

  // not a semantic line — keep the dim baseline
  return `${ANSI.DIM}${line}${ANSI.RESET}`
}

// ── Command processing ──────────────────────────────────────────────────

async function processCommand(text: string, opts: { echo?: boolean } = {}) {
  const trimmed = text.trim()
  if (!trimmed) return

  // Echo only when the input never appeared on the terminal line (quick-action
  // buttons). Typed or mobile-injected input already left its line in
  // scrollback — echoing it again shows every command twice.
  if (opts.echo) {
    writeLine(`${ANSI.BRIGHT_BLUE}❯${ANSI.RESET} ${ANSI.BRIGHT_WHITE}${trimmed}${ANSI.RESET}`)
  }

  if (mode.value === 'agent') {
    return processAgentCommand(trimmed)
  } else {
    await processCommandMode(trimmed)
  }
}

async function processAgentCommand(text: string) {
  isProcessing.value = true

  if (text.startsWith('/')) {
    const [cmd] = text.split(/\s+/)
    switch (cmd) {
      case '/start':
        if (isFreeCreationEntry.value) {
          sendFreeNewSession()
        } else {
          writeLineColored(t('tui.unknownCommand', { command: cmd }), ANSI.RED)
        }
        isProcessing.value = false; writePrompt()
        break
      case '/status':
        if (isFreeCreationEntry.value) {
          writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW)
          isProcessing.value = false; writePrompt()
          break
        }
        sendAgentMessage({ type: 'get_status' })
        isProcessing.value = false; writePrompt()
        break
      case '/new':
        if (isFreeCreationEntry.value) {
          sendFreeNewSession()
        } else {
          sendAgentMessage({ type: 'new_session' })
        }
        isProcessing.value = false; writePrompt()
        break
      case '/abort':
        requestAgentAbort()
        break
      case '/pause':
      case '/resume':
      case '/cancel':
      case '/approve':
      case '/reject':
        if (isFreeCreationEntry.value) {
          writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW)
        } else {
          writeLineColored(t('tui.unknownCommand', { command: cmd }), ANSI.RED)
        }
        isProcessing.value = false; writePrompt()
        break
      case '/mode':
        mode.value = 'command'
        writeLineColored(t('tui.modeSwitchedToCommand'), ANSI.YELLOW)
        isProcessing.value = false; writePrompt()
        break
      case '/help':
        showHelp(); isProcessing.value = false; writePrompt()
        break
      case '/clear':
        term?.clear(); writePrompt(true) // force: clear() wiped the on-screen prompt
        isProcessing.value = false
        break
      case '/drafts': {
        const argStr = text.split(/\s+/).slice(1).join(' ').trim()
        await handleDrafts(argStr)
        isProcessing.value = false; writePrompt()
        break
      }
      case '/draft': {
        const parts = text.split(/\s+/)
        const draftId = parts.slice(1).join(' ').trim()
        const loaded = await handleDraft(draftId)
        isProcessing.value = false; writePrompt()
        return loaded
      }
      case '/delete': {
        const parts = text.split(/\s+/)
        const draftId = parts.slice(1).join(' ').trim()
        await handleDelete(draftId)
        isProcessing.value = false; writePrompt()
        break
      }
      case '/analytics': {
        const parts = text.split(/\s+/)
        const draftId = parts.slice(1).join(' ').trim()
        await handleAnalytics(draftId)
        isProcessing.value = false; writePrompt()
        break
      }
      case '/edit': {
        const parts = text.split(/\s+/)
        await handleEdit(parts.slice(1).join(' ').trim())
        isProcessing.value = false; writePrompt()
        break
      }
      case '/evaluate': {
        const parts = text.split(/\s+/)
        await handleEvaluate(parts.slice(1).join(' ').trim())
        isProcessing.value = false; writePrompt()
        break
      }
      case '/suggest': {
        await handleSuggest()
        isProcessing.value = false; writePrompt()
        break
      }
      case '/publish': {
        const argStr = text.split(/\s+/).slice(1).join(' ').trim()
        await handlePublish(argStr)
        isProcessing.value = false; writePrompt()
        break
      }
      case '/copy': {
        const parts = text.split(/\s+/)
        await handleCopy(parts.slice(1).join(' ').trim())
        isProcessing.value = false; writePrompt()
        break
      }
      default:
        writeLineColored(t('tui.unknownCommand', { command: cmd }), ANSI.RED)
        isProcessing.value = false; writePrompt()
    }
  } else {
    if (sendAgentMessage({ type: 'send_message', content: text })) {
      agentTurnProcessing.value = true
    } else {
      if (isFreeCreationEntry.value) {
        queueFreeAgentMessage(text)
      } else {
        writeLineColored(t('tui.agentUnavailable'), ANSI.YELLOW)
      }
      isProcessing.value = false
      writePrompt()
    }
  }
}

async function processCommandMode(text: string) {
  isProcessing.value = true
  try {
    if (text.startsWith('/')) {
      await processSlashCommand(text)
    } else if (isFreeCreationEntry.value) {
      // onclose falls back to command mode so the terminal remains usable.
      // Keep free-mode natural-language input semantics and hold it until the
      // agent reconnects instead of forcing the user to retype the message.
      queueFreeAgentMessage(text)
    } else {
      await handleStart(text)
    }
  } catch (err: any) {
    writeLineColored(`${err.message || err}`, ANSI.RED)
  } finally {
    isProcessing.value = false
    writePrompt()
  }
}

async function processSlashCommand(cmd: string) {
  const [command, ...args] = cmd.split(/\s+/)
  const arg = args.join(' ')

  switch (command) {
    case '/start':
      if (isFreeCreationEntry.value) {
        sendFreeNewSession()
      } else {
        await handleStart(arg || undefined)
      }
      break
    case '/status':
      if (isFreeCreationEntry.value) { writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW); break }
      await handleStatus(arg || activeThreadId.value || ''); break
    case '/pause':
      if (isFreeCreationEntry.value) { writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW); break }
      await handlePause(arg || activeThreadId.value || ''); break
    case '/resume':
      if (isFreeCreationEntry.value) { writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW); break }
      await handleResume(arg || activeThreadId.value || ''); break
    case '/cancel':
      if (isFreeCreationEntry.value) { writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW); break }
      await handleCancel(arg || activeThreadId.value || ''); break
    case '/approve':
      if (isFreeCreationEntry.value) { writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW); break }
      await handleApprove(arg || activeThreadId.value || ''); break
    case '/reject':
      if (isFreeCreationEntry.value) { writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW); break }
      await handleReject(activeThreadId.value || '', arg); break
    case '/analytics':
      await handleAnalytics(arg); break
    case '/edit':
      await handleEdit(arg); break
    case '/evaluate':
      await handleEvaluate(arg); break
    case '/suggest':
      await handleSuggest(); break
    case '/drafts':
      await handleDrafts(arg); break
    case '/draft':
      await handleDraft(arg); break
    case '/delete':
      await handleDelete(arg); break
    case '/publish':
      await handlePublish(arg); break
    case '/copy':
      await handleCopy(arg); break
    case '/mode':
      mode.value = 'agent'
      reconnectAttempts = 0
      connectAgentWs()
      writeLineColored(t('tui.modeSwitchingToAgent'), ANSI.YELLOW)
      break
    case '/help': showHelp(); break
    case '/clear': term?.clear(); writePrompt(true); break // force: clear() wiped the on-screen prompt
    default:
      writeLineColored(t('tui.unknownCommand', { command }), ANSI.RED)
  }
}

// ── Command mode handlers ──────────────────────────────────────────────

async function handleStart(topic?: string) {
  const accountId = await getCurrentAccountId()
  writeLineColored(t('tui.startingWorkflow', { topic: topic ? ` on topic: ${topic}` : '' }), ANSI.YELLOW)

  const result = await startWorkflow({
    account_id: accountId,
    workflow_mode: 'trend',
    ...(topic ? { topic } : {}),
  })

  activeThreadId.value = result.thread_id
  writeLineColored(
    t('tui.workflowStarted', { threadId: result.thread_id, phase: result.phase, status: result.status }),
    ANSI.BRIGHT_GREEN,
  )
}

async function handleStatus(threadId: string) {
  if (!threadId) { writeLineColored(t('tui.noActiveWorkflow'), ANSI.RED); return }
  writeLineColored(t('tui.fetchingStatus', { threadId }), ANSI.YELLOW)

  const state = await getWorkflowStatus(threadId)
  const D = ANSI.DIM, G = ANSI.BRIGHT_GREEN, C = ANSI.BRIGHT_CYAN, W = ANSI.BRIGHT_WHITE, R = ANSI.RESET
  // ponytail: structured status — dim label + bright value, progress as block bar (visual at a glance)
  const pct = Math.max(0, Math.min(100, state.progress_percent ?? 0))
  const barW = 20
  const filled = Math.round((pct / 100) * barW)
  const bar = `${G}${'█'.repeat(filled)}${D}${'░'.repeat(barW - filled)}${R}`
  // Uniform 2-space gap after the padded label — the value column used to be
  // ragged (each row hand-tuned its own trailing spaces).
  const row = (label: string, value: string) => `  ${D}${padLabel(label, 9)}${R}  ${value}`
  writeLine('')
  writeLine(row(t('tui.statusPhase'), `${C}${state.phase}${R}`))
  writeLine(row(t('tui.statusStatus'), `${W}${state.status}${R}`))
  writeLine(row(t('tui.statusProgress'), `${bar} ${G}${pct}%${R}`))
  writeLine(row(t('tui.statusAgent'), `${state.current_agent || `${D}${t('tui.statusNone')}${R}`}`))
  writeLine(row(t('tui.statusNext'), `${state.next_steps?.length ? state.next_steps.join(', ') : `${D}${t('tui.statusNone')}${R}`}`))
  writeLine('')
}

async function handlePause(threadId: string) {
  if (!threadId) { writeLineColored(t('tui.noActiveWorkflow'), ANSI.RED); return }
  await pauseWorkflow(threadId)
  writeLineColored(t('tui.workflowPaused', { threadId }), ANSI.BRIGHT_GREEN)
}

async function handleResume(threadId: string) {
  if (!threadId) { writeLineColored(t('tui.noActiveWorkflow'), ANSI.RED); return }
  await resumeWorkflow(threadId)
  writeLineColored(t('tui.workflowResumed', { threadId }), ANSI.BRIGHT_GREEN)
}

async function handleCancel(threadId: string) {
  if (!threadId) { writeLineColored(t('tui.noActiveWorkflow'), ANSI.RED); return }
  await cancelWorkflow(threadId)
  writeLineColored(t('tui.workflowCancelled', { threadId }), ANSI.BRIGHT_GREEN)
  activeThreadId.value = null
}

async function handleApprove(threadId: string) {
  if (!threadId) { writeLineColored(t('tui.noActiveWorkflow'), ANSI.RED); return }
  await submitReview(threadId, { decision: 'approved' })
  writeLineColored(t('tui.contentApproved', { threadId }), ANSI.BRIGHT_GREEN)
}

async function handleReject(threadId: string, feedback: string) {
  if (!threadId) { writeLineColored(t('tui.noActiveWorkflow'), ANSI.RED); return }
  if (!feedback) { writeLineColored(t('tui.rejectUsage'), ANSI.RED); return }
  await submitReview(threadId, { decision: 'needs_revision', comments: feedback })
  writeLineColored(t('tui.contentRejected', { feedback }), ANSI.BRIGHT_GREEN)
}

const DRAFT_STATUS_FILTERS = new Set([
  'published', 'unpublished', 'publish_failed', 'evaluated', 'unevaluated',
])

/**
 * Parse `/drafts [status] [query...]` args. First token matching the status
 * whitelist is the filter; the rest (or all, if no status token) is the title
 * substring query. Returns normalized status + query strings.
 */
function parseDraftsArgs(argStr: string): { status: string; query: string } {
  const tokens = argStr.split(/\s+/).filter(Boolean)
  let status = 'all'
  let query = ''
  if (tokens.length > 0 && DRAFT_STATUS_FILTERS.has(tokens[0])) {
    status = tokens[0]
    query = tokens.slice(1).join(' ').trim()
  } else {
    query = tokens.join(' ').trim()
  }
  return { status, query }
}

/** Build the localized filter suffix for the drafts title line (e.g. ", published"). */
function draftsFilterLabel(status: string, query: string): string {
  const parts: string[] = []
  if (status !== 'all') {
    const key = `tui.draftsFilter${status.charAt(0).toUpperCase()}${status.slice(1)}`
    parts.push(t(key))
  }
  if (query) parts.push(t('tui.draftsFilterQuery', { q: query }))
  if (parts.length === 0) return ''
  return t('tui.draftsFilterSep', { filter: parts.join(' · ') })
}

/** Score → traffic-light color: green ≥80, yellow ≥60, red below (0–100 scale). */
function scoreColor(score: number | null | undefined): string {
  if (score === null || score === undefined) return ANSI.DIM
  return score >= 80 ? ANSI.BRIGHT_GREEN : score >= 60 ? ANSI.BRIGHT_YELLOW : ANSI.RED
}

async function handleDrafts(argStr = '') {
  if (!isFreeCreationEntry.value) {
    writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW)
    return
  }
  const { status, query } = parseDraftsArgs(argStr)
  // client-side guard mirrors the server whitelist so a typo doesn't round-
  // trip a 400 — fail fast with the localized message before the request.
  if (status !== 'all' && !DRAFT_STATUS_FILTERS.has(status)) {
    writeLineColored(t('tui.draftsInvalidStatus', { status }), ANSI.RED)
    return
  }
  if (!requireFreeAccount()) return
  const accountId = await getCurrentAccountId()
  try {
    const params = new URLSearchParams()
    if (status !== 'all') params.set('status', status)
    if (query) params.set('q', query)
    const qs = params.toString() ? `?${params.toString()}` : ''
    const resp = await client.get(`/free/drafts/${accountId}${qs}`)
    const data = resp as unknown as {
      drafts: Array<{
        draft_id: string
        title: string
        created_at?: string | null
        updated_at?: string | null
        last_evaluation?: { overall_score?: number | null; decision?: string | null; degraded?: boolean } | null
        published?: boolean | null
      }>
      count?: number
      truncated?: boolean
    }
    writeLine('')
    const count = data.count ?? data.drafts?.length ?? 0
    const filterLabel = draftsFilterLabel(status, query)
    const w = cardWidth(termCols)
    writeBoxTitle(writeLine, t('tui.draftsListTitle', { accountId: accountId.slice(0, 8), count, filter: filterLabel }), { width: w })
    if (data.truncated) {
      writeLine(boxLine(`${ANSI.DIM}${t('tui.draftsTruncated')}${ANSI.RESET}`))
    }
    if (!data.drafts || data.drafts.length === 0) {
      // Guided empty state only when the list is genuinely empty (no filter
      // applied) — a filtered-empty (e.g. /drafts published) is expected and
      // stays a single dim line, no "create one" nudge.
      if (status === 'all' && !query) {
        writeEmptyState(writeLine, {
          width: w,
          icon: '✨',
          title: t('tui.draftsEmptyTitle'),
          hint: t('tui.draftsNoneHint'),
        })
      } else {
        writeLine(boxLine(`${ANSI.DIM}${t('tui.draftsNone')}${ANSI.RESET}`))
      }
    } else {
      // Two-line row layout: id + badges on line 1, title + date on line 2.
      // Full draft ids stay visible (commands need them for copy-paste) while
      // the title gets the whole card width instead of a sliver.
      const inner = w - 2 // "│ " prefix
      for (const [idx, d] of data.drafts.entries()) {
        // Breathing room between two-line records so adjacent drafts don't
        // blur into one block when the list is long.
        if (idx > 0) writeLine(boxLine())
        const rightPlain: string[] = []
        const rightColored: string[] = []
        // evaluation badge (only if last_evaluation present). A degraded
        // (fake-approved fallback) eval shows [degraded] — the score is
        // meaningless when the LLM failed.
        const le = d.last_evaluation
        if (le && le.degraded) {
          const b = t('tui.draftsBadgeDegraded')
          rightPlain.push(`[${b}]`)
          rightColored.push(badge(b, ANSI.BRIGHT_YELLOW))
        } else if (le && le.decision) {
          const decColor =
            le.decision === 'approved' ? ANSI.BRIGHT_GREEN
            : le.decision === 'needs_revision' ? ANSI.BRIGHT_YELLOW
            : ANSI.RED
          const score = le.overall_score != null ? le.overall_score : ''
          const b = t('tui.draftEvalBadge', { score, decision: le.decision })
          rightPlain.push(`[${b}]`)
          rightColored.push(badge(b, decColor))
        }
        // published badge
        if (d.published) {
          const b = t('tui.draftPublished')
          rightPlain.push(`[${b}]`)
          rightColored.push(badge(b, ANSI.BRIGHT_CYAN))
        }
        const badgesW = rightPlain.length ? getStringWidth(rightPlain.join(' ')) : 0
        const idGap = badgesW > 0 ? Math.max(2, inner - getStringWidth(d.draft_id) - badgesW) : 0
        const badgePart = rightColored.length ? `${' '.repeat(idGap)}${rightColored.join(' ')}` : ''
        writeLine(boxLine(`${ANSI.BRIGHT_GREEN}${d.draft_id}${ANSI.RESET}${badgePart}`))

        const dateStr = d.updated_at ? fmtTs(d.updated_at) : ''
        const dateW = dateStr ? getStringWidth(dateStr) : 0
        const titleText = d.title || t('tui.draftUntitled')
        const titleBudget = Math.max(8, inner - 2 - (dateW ? dateW + 2 : 0))
        const titleTrunc = truncateDisplay(titleText, titleBudget)
        const titlePart = d.title
          ? `${ANSI.BRIGHT_WHITE}${titleTrunc}${ANSI.RESET}`
          : `${ANSI.DIM}${titleTrunc}${ANSI.RESET}`
        const dateGap = dateStr ? Math.max(2, inner - 2 - getStringWidth(titleTrunc) - dateW) : 0
        const datePart = dateStr ? `${' '.repeat(dateGap)}${ANSI.DIM}${dateStr}${ANSI.RESET}` : ''
        writeLine(boxLine(`  ${titlePart}${datePart}`))
      }
    }
    writeLine(boxBottom(w))
    writeLine('')
  } catch (err: any) {
    writeError(writeLine, err.message || t('tui.draftsFetchFailed'))
  }
}

interface FreeDraftRecord {
  draft_id?: string
  account_id?: string
  title?: string
  body?: string
  hashtags?: string[]
  image_paths?: string[]
  niche?: string
  content_angle?: string
  target_audience?: string
  created_at?: string
  updated_at?: string
  last_evaluation?: { overall_score?: number; decision?: string; revision_hints?: string[]; degraded?: boolean; summary?: string | null } | null
  last_publish?: { status?: string; error?: string | null; error_type?: string | null; at?: string } | null
  published?: boolean
  post_id?: string
  post_url?: string
  /** Persisted engagement snapshot saved by the last successful /analytics fetch. */
  last_analytics?: { views?: number; likes?: number; collects?: number; comments?: number; shares?: number; engagement_rate?: number; fetched_at?: string } | null
  /** Trend series — last N captures, oldest falls off (cap enforced server-side). */
  analytics_snapshots?: { views?: number }[] | null
  /** Creative-memory anchors (task 08-26-free-anchor-display). */
  style_id?: string
  play_id?: string
  material_ids?: string[]
}

let lastDraftDetail: FreeDraftRecord | null = null

function hasRealPost(draft: FreeDraftRecord | null): boolean {
  const postId = draft?.post_id?.trim() || ''
  return Boolean(draft?.published && postId && !postId.startsWith('mock_'))
}

async function handleDraft(draftId: string): Promise<boolean> {
  lastDraftDetail = null
  if (!isFreeCreationEntry.value) {
    writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW)
    return false
  }
  if (!draftId) {
    writeLineColored(t('tui.draftDetailMissing'), ANSI.RED)
    return false
  }
  if (!requireFreeAccount()) return false
  const accountId = await getCurrentAccountId()
  try {
    const resp = await client.get(`/free/draft/${draftId}?account_id=${encodeURIComponent(accountId)}`)
    const data = resp as unknown as { draft_id: string; draft: FreeDraftRecord }
    const draft = data.draft || {}
    lastDraftDetail = draft
    const C = ANSI.BRIGHT_CYAN, G = ANSI.BRIGHT_GREEN, D = ANSI.DIM
    const Y = ANSI.BRIGHT_YELLOW, R = ANSI.RESET
    const w = cardWidth(termCols)
    writeLine('')
    writeBoxTitle(writeLine, t('tui.draftDetailTitle'), { width: w })
    // Primary fields as aligned kv rows — label column is CJK-aware padded
    const mainRows: Array<[string, string]> = [
      [t('tui.draftDetailDraftIdLabel'), `${G}${data.draft_id}${R}`],
    ]
    if (draft.account_id) {
      mainRows.push([t('tui.draftDetailAccountLabel'), `${draft.account_id}`])
    }
    mainRows.push([t('tui.draftDetailTitleLabel'), draft.title || `${D}${t('tui.draftUntitled')}${R}`])
    if (draft.hashtags && draft.hashtags.length > 0) {
      mainRows.push([t('tui.draftDetailHashtagsLabel'), `${G}${draft.hashtags.join(', ')}${R}`])
    }
    if (draft.image_paths && draft.image_paths.length > 0) {
      mainRows.push([t('tui.draftDetailImagesLabel'), `${draft.image_paths.join(', ')}`])
    }
    if (draft.niche) {
      mainRows.push([t('tui.draftDetailNicheLabel'), `${draft.niche}`])
    }
    if (draft.content_angle) {
      mainRows.push([t('tui.draftDetailAngleLabel'), `${draft.content_angle}`])
    }
    if (draft.target_audience) {
      mainRows.push([t('tui.draftDetailAudienceLabel'), `${draft.target_audience}`])
    }
    const mainLw = Math.max(...mainRows.map(([label]) => getStringWidth(label)))
    // Keep the original field order: body renders between title and hashtags
    for (const [label, value] of mainRows) {
      writeLine(boxLine(kvLine(label, value, { labelWidth: mainLw })))
      if (label === t('tui.draftDetailTitleLabel') && draft.body) {
        writeLine(boxLine(`${D}${t('tui.draftDetailBodyLabel')}${R}:`))
        // Wrap the body to the card width (CJK-aware) so long/multi-line text
        // stays inside the box instead of overflowing the terminal row
        for (const bodyLine of wrapDisplay(draft.body, w - 4, { hangingIndent: 2 })) {
          writeLine(boxLine(bodyLine ? `  ${bodyLine}` : ''))
        }
      }
    }
    // Creative-memory anchors (task 08-26-free-anchor-display): show what the
    // draft was built on so post-publish calibration is legible. Missing
    // anchors are skipped; materials render as a count only. Rendered outside
    // the hasStatus guard so legacy drafts without timestamps still show it.
    {
      const anchorParts: string[] = []
      if (draft.style_id) anchorParts.push(t('tui.anchorStyle', { id: draft.style_id }))
      if (draft.play_id) anchorParts.push(t('tui.anchorPlay', { id: draft.play_id }))
      const materialCount = (draft.material_ids || []).length
      if (materialCount > 0) anchorParts.push(t('tui.anchorMaterials', { count: materialCount }))
      if (anchorParts.length > 0) {
        writeLine(boxLine(`${D}${t('tui.draftDetailAnchors', { items: anchorParts.join(' · ') })}${R}`))
      }
    }
    // Status fields — render only if present (graceful for pre-#216 drafts)
    const hasStatus = draft.created_at || draft.updated_at || draft.last_evaluation || draft.published !== undefined
    if (hasStatus) {
      writeLine(boxLine(hr(w - 4)))
      if (draft.last_evaluation) {
        const score = draft.last_evaluation.overall_score
        const decision = draft.last_evaluation.decision
        const degraded = draft.last_evaluation.degraded
        if (degraded) {
          // Degraded (LLM timeout → fake-approved fallback): the 100/approved is
          // not a real score — surface the degradation + cause instead, and point
          // at re-running /evaluate (do not publish on a degraded verdict).
          writeLine(boxLine(`${Y}${t('tui.draftDetailEvalDegraded')}${R}`))
          if (draft.last_evaluation.summary) {
            writeLine(boxLine(`${D}${draft.last_evaluation.summary}${R}`))
          }
          writeLine(boxLine(`${Y}${t('tui.draftDetailReEvaluateHint', { id: data.draft_id })}${R}`))
        } else {
          const scoreStr = score !== undefined ? score.toFixed(1) : '?'
          const decisionColor = decision === 'approved' ? G : (decision === 'rejected' ? ANSI.RED : Y)
          writeLine(boxLine(`${D}${t('tui.draftDetailEvalLabel')}${R}: ${scoreColor(score)}${scoreStr}${R} ${decisionColor}(${decision || '?'})${R}`))
          // revision hints — only render if present + non-empty (graceful for
          // pre-#217 drafts without the revision_hints key)
          const hints = draft.last_evaluation.revision_hints
          if (hints && hints.length > 0) {
            writeLine(boxLine(`${D}${t('tui.draftDetailHintsLabel')}${R}:`))
            for (const hint of hints) {
              writeLine(boxLine(`  ${D}• ${hint}${R}`))
            }
            // Next-step hint for revise-able drafts — closes the evaluate→edit
            // loop. approved drafts already get an analytics hint below; only
            // needs_revision/rejected with concrete hints point at /edit→/evaluate.
            if (decision === 'needs_revision' || decision === 'rejected') {
              writeLine(boxLine(`${Y}${t('tui.draftDetailReviseHint', { id: data.draft_id })}${R}`))
            }
          }
        }
      }
      if (draft.published !== undefined) {
        const pubColor = draft.published ? G : D
        const pubStr = draft.published ? t('tui.draftDetailPublishedYes') : t('tui.draftDetailPublishedNo')
        writeLine(boxLine(`${D}${t('tui.draftDetailPublishedLabel')}${R}: ${pubColor}${pubStr}${R}`))
      }
      // Post URL + action hint — only when published with a post_id (PR #223 persists
      // post_id/post_url on real publish). Mock-published (dry-run) carries a
      // "mock_*" post_id → show the mock hint instead of the analytics hint.
      if (draft.post_url) {
        writeLine(boxLine(`${D}${t('tui.draftDetailPostUrlLabel')}${R}: ${C}${draft.post_url}${R}`))
      }
      const pid = draft.post_id || ''
      if (pid && pid.startsWith('mock_')) {
        writeLine(boxLine(`${Y}${t('tui.draftDetailMockPublishedHint')}${R}`))
      } else if (pid) {
        writeLine(boxLine(`${Y}${t('tui.draftDetailAnalyticsHint', { id: data.draft_id })}${R}`))
      }
      // Persisted engagement snapshot — shows the latest known performance
      // without re-fetching via CDP (saved by the last successful /analytics).
      const la = draft.last_analytics
      if (la && la.fetched_at) {
        writeLine(
          boxLine(
            `${C}${t('tui.draftDetailEngagementLine', {
              views: la.views ?? 0,
              likes: la.likes ?? 0,
              collects: la.collects ?? 0,
              time: fmtTs(la.fetched_at),
            })}${R}`,
          ),
        )
        // Views movement between the last two captures (trend series, task
        // 08-26-free-snapshot-trend). Color carries the direction; the signed
        // number is formatted here so i18n never handles '+'/'-'.
        const snaps = (draft.analytics_snapshots || []).filter(
          (s): s is { views?: number } => Boolean(s && typeof s === 'object'),
        )
        if (snaps.length >= 2) {
          const delta = (snaps[snaps.length - 1].views ?? 0) - (snaps[snaps.length - 2].views ?? 0)
          if (delta !== 0) {
            const trendColor = delta > 0 ? ANSI.BRIGHT_GREEN : ANSI.BRIGHT_RED
            const change = delta > 0 ? `+${delta}` : `${delta}`
            writeLine(boxLine(`${trendColor}${t('tui.draftDetailEngagementDelta', { change })}${R}`))
          }
        }
      }
      // Last publish outcome — on a failure, surface the durable cause + when
      // (#239 only surfaces it for the single publish turn; this persists it).
      // Success is already conveyed by the published/post_url/hint lines above,
      // so only render the failure case to avoid redundancy.
      const lp = draft.last_publish
      if (lp && lp.status && lp.status !== 'published' && lp.status !== 'mock_published') {
        const etype = lp.error_type ? ` (${lp.error_type})` : ''
        const detail = lp.error ? ` — ${lp.error}${etype}` : etype
        const at = lp.at ? `  ${D}${fmtTs(lp.at)}${R}` : ''
        writeLine(boxLine(`${ANSI.RED}${t('tui.draftDetailLastPublishLabel')}${R}: ${ANSI.RED}${lp.status}${detail}${R}${at}`))
      }
      // Follow-up actions close the create→publish loop where the user is
      // looking: unpublished drafts name the exact confirm command; /copy is
      // always offered as the manual-posting fallback.
      if (!draft.published) {
        writeLine(boxLine(`${Y}${t('tui.draftDetailPublishHint', { id: data.draft_id })}${R}`))
      }
      writeLine(boxLine(`${D}${t('tui.draftDetailCopyHint', { id: data.draft_id })}${R}`))
      if (draft.created_at) {
        writeLine(boxLine(`${D}${t('tui.draftDetailCreatedLabel')}${R}: ${fmtTs(draft.created_at)}`))
      }
      if (draft.updated_at) {
        writeLine(boxLine(`${D}${t('tui.draftDetailUpdatedLabel')}${R}: ${fmtTs(draft.updated_at)}`))
      }
    }
    writeLine(boxBottom(w))
    writeLine('')
    return true
  } catch (err: any) {
    writeError(writeLine, err.message || t('tui.draftDetailFetchFailed'))
    return false
  }
}

async function handleDelete(draftId: string) {
  if (!isFreeCreationEntry.value) {
    writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW)
    return
  }
  if (!draftId) {
    writeLineColored(t('tui.draftDeleteUsage'), ANSI.RED)
    return
  }
  if (!requireFreeAccount()) return
  const accountId = await getCurrentAccountId()
  let title = ''
  // GET first so the user sees what is being deleted (acts as confirmation).
  // GET 400 (not found) aborts the delete — no silent success on a bad id.
  try {
    const resp = await client.get(`/free/draft/${draftId}?account_id=${encodeURIComponent(accountId)}`)
    const data = resp as unknown as { draft_id: string; draft: FreeDraftRecord }
    title = data.draft?.title || t('tui.draftUntitled')
    writeLineColored(t('tui.draftDeleting', { title }), ANSI.YELLOW)
  } catch (err: any) {
    writeError(writeLine, t('tui.draftNotFound'))
    return
  }
  try {
    await client.delete(`/free/draft/${draftId}?account_id=${encodeURIComponent(accountId)}`)
    writeLineColored(t('tui.draftDeleted', { title }), ANSI.BRIGHT_GREEN)
  } catch (err: any) {
    writeError(writeLine, err.message || t('tui.draftDeleteFailed'))
  }
}

// /publish <id> [confirm] — publish a free draft through the same real-publish
// path workflows use (POST /free/publish: CDP resolution, XHS publish,
// post_id/post_url persistence, failure tracking). Publishing is an
// irreversible external action, so the first invocation only renders a preview
// (title + verdict) and names the exact confirm command; the POST happens
// solely when the literal `confirm` argument is present. Degraded verdicts are
// fake-approvals — refused outright rather than sent to Xiaohongshu.
async function handlePublish(argStr = '') {
  if (!isFreeCreationEntry.value) {
    writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW)
    return
  }
  const parts = argStr.split(/\s+/).filter(Boolean)
  const draftId = parts[0] || ''
  const confirmed = parts.slice(1).includes('confirm')
  if (!draftId) {
    writeLineColored(t('tui.publishUsage'), ANSI.RED)
    return
  }
  if (!requireFreeAccount()) return
  const accountId = await getCurrentAccountId()
  let draft: FreeDraftRecord = {}
  try {
    const resp = await client.get(`/free/draft/${draftId}?account_id=${encodeURIComponent(accountId)}`)
    const data = resp as unknown as { draft_id: string; draft: FreeDraftRecord }
    draft = data.draft || {}
  } catch {
    writeError(writeLine, t('tui.draftNotFound'))
    return
  }
  const le = draft.last_evaluation
  const title = draft.title || t('tui.draftUntitled')
  const pid = draft.post_id || ''
  if (le?.degraded) {
    writeLineColored(t('tui.publishDegradedBlocked', { id: draftId }), ANSI.BRIGHT_YELLOW)
    return
  }
  // A real (non-mock) post already exists — publishing again would duplicate
  // the note on Xiaohongshu. Mock ids from dry-run are safe to re-publish.
  if (draft.published && pid && !pid.startsWith('mock_')) {
    writeLineColored(t('tui.publishAlreadyPublished', { id: draftId }), ANSI.BRIGHT_YELLOW)
    return
  }
  const G = ANSI.BRIGHT_GREEN, D = ANSI.DIM
  const Y = ANSI.BRIGHT_YELLOW, R = ANSI.RESET
  const w = cardWidth(termCols)
  writeLine('')
  writeBoxTitle(writeLine, t('tui.publishPreviewTitle'), { width: w })
  writeLine(boxLine(kvLine(t('tui.draftDetailTitleLabel'), title, { valueColor: G })))
  if (le && le.decision) {
    const scoreStr = le.overall_score != null ? le.overall_score.toFixed(1) : '?'
    const verdict = `${scoreStr} (${le.decision})`
    writeLine(boxLine(kvLine(t('tui.draftDetailEvalLabel'), verdict, { valueColor: scoreColor(le.overall_score) })))
  } else {
    writeLine(boxLine(`${Y}${t('tui.publishUnevaluated')}${R}`))
  }
  const lp = draft.last_publish
  if (lp && lp.status && lp.status !== 'published' && lp.status !== 'mock_published') {
    writeLine(boxLine(`${ANSI.RED}${t('tui.draftDetailLastPublishLabel')}: ${lp.status}${R}`))
  }
  writeLine(boxBottom(w))
  if (!confirmed) {
    writeLineColored(t('tui.publishNeedsConfirm', { id: draftId }), ANSI.BRIGHT_YELLOW)
    return
  }
  writeLineColored(t('tui.publishStarted', { title }), D)
  try {
    const resp = await client.post('/free/publish', {
      account_id: accountId,
      draft_id: draftId,
    })
    const data = resp as unknown as {
      draft_id: string
      publish_result?: {
        status?: string
        post_id?: string
        post_url?: string
        error?: string | null
        error_type?: string | null
      }
    }
    const pr = data.publish_result || {}
    const status = pr.status || 'unknown'
    if (status === 'published' || status === 'mock_published') {
      writeLineColored(t('tui.publishSuccess', { title }), G)
      if (pr.post_url) {
        writeLineColored(`${t('tui.publishPostUrlLabel')}: ${pr.post_url}`, ANSI.BRIGHT_CYAN)
      }
      if (status === 'mock_published') {
        writeLineColored(t('tui.publishMockHint'), Y)
      } else {
        writeLineColored(t('tui.publishAnalyticsHint', { id: draftId }), Y)
      }
    } else {
      const etype = pr.error_type ? ` (${pr.error_type})` : ''
      const detail = pr.error ? ` — ${pr.error}${etype}` : etype
      writeLineColored(t('tui.publishFailed', { status: `${status}${detail}` }), ANSI.RED)
      writeLineColored(t('tui.publishFailureRecorded', { id: draftId }), D)
    }
  } catch (err: any) {
    writeError(writeLine, err.message || t('tui.publishRequestFailed'))
  }
}

// /copy <id> — put title + body + hashtags on the clipboard as plain text.
// The /draft card wraps the body to the terminal width, which makes mouse
// selection error-prone; this gives manual publishing (CDP unavailable or
// auth expired) a one-command fallback with clean text.
async function handleCopy(draftId: string) {
  if (!isFreeCreationEntry.value) {
    writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW)
    return
  }
  if (!draftId) {
    writeLineColored(t('tui.copyUsage'), ANSI.RED)
    return
  }
  if (!requireFreeAccount()) return
  const accountId = await getCurrentAccountId()
  let draft: FreeDraftRecord = {}
  try {
    const resp = await client.get(`/free/draft/${draftId}?account_id=${encodeURIComponent(accountId)}`)
    const data = resp as unknown as { draft_id: string; draft: FreeDraftRecord }
    draft = data.draft || {}
  } catch {
    writeError(writeLine, t('tui.draftNotFound'))
    return
  }
  const segments = [draft.title || t('tui.draftUntitled')]
  if (draft.body) segments.push(draft.body)
  if (draft.hashtags?.length) segments.push(draft.hashtags.join(' '))
  const text = segments.join('\n\n')
  try {
    if (!navigator.clipboard?.writeText) throw new Error('clipboard unavailable')
    await navigator.clipboard.writeText(text)
    writeLineColored(t('tui.copySuccess', { count: text.length }), ANSI.BRIGHT_GREEN)
  } catch {
    writeLineColored(t('tui.copyFailed', { id: draftId }), ANSI.RED)
  }
}

async function handleAnalytics(draftId: string) {
  if (!isFreeCreationEntry.value) {
    writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW)
    return
  }
  if (!draftId) {
    writeLineColored(t('tui.analyticsMissing'), ANSI.RED)
    return
  }
  if (!requireFreeAccount()) return
  const accountId = await getCurrentAccountId()
  try {
    const resp = await client.get(`/free/analytics/${draftId}?account_id=${encodeURIComponent(accountId)}`)
    const data = resp as unknown as {
      draft_id: string
      post_id: string
      analytics: {
        post_id?: string
        views?: number
        likes?: number
        collects?: number
        comments?: number
        shares?: number
        engagement_rate?: number
        fetched_at?: string
      }
    }
    const a = data.analytics || {}
    const G = ANSI.BRIGHT_GREEN
    const w = cardWidth(termCols)
    writeLine('')
    writeBoxTitle(writeLine, t('tui.analyticsTitle'), { width: w })
    writeLine(boxLine(kvLine(t('tui.analyticsDraftIdLabel'), data.draft_id, { valueColor: G })))
    writeLine(boxLine(kvLine(t('tui.analyticsPostIdLabel'), data.post_id || '', { valueColor: '' })))
    writeLine(boxLine(hr(w - 4)))
    // Aligned metric rows; engagement rate is tier-colored (≥5 green, ≥2 yellow)
    const er = a.engagement_rate ?? 0
    const metricRows: Array<[string, string, string]> = [
      [t('tui.analyticsViewsLabel'), `${a.views ?? 0}`, G],
      [t('tui.analyticsLikesLabel'), `${a.likes ?? 0}`, G],
      [t('tui.analyticsCollectsLabel'), `${a.collects ?? 0}`, G],
      [t('tui.analyticsCommentsLabel'), `${a.comments ?? 0}`, G],
      [t('tui.analyticsSharesLabel'), `${a.shares ?? 0}`, G],
      [t('tui.analyticsEngagementLabel'), `${er.toFixed(2)}%`, er >= 5 ? G : er >= 2 ? ANSI.BRIGHT_YELLOW : ANSI.RED],
    ]
    const metricLw = Math.max(...metricRows.map(([label]) => getStringWidth(label)), getStringWidth(t('tui.analyticsFetchedAtLabel')))
    for (const [label, value, color] of metricRows) {
      writeLine(boxLine(kvLine(label, value, { labelWidth: metricLw, valueColor: color })))
    }
    if (a.fetched_at) {
      writeLine(boxLine(kvLine(t('tui.analyticsFetchedAtLabel'), fmtTs(a.fetched_at), { labelWidth: metricLw, valueColor: '' })))
    }
    writeLine(boxBottom(w))
    // The route persists this fetch as the draft's last_analytics snapshot —
    // tell the user it is saved and where to see it again (offline-safe).
    writeLine(`${ANSI.DIM}${t('tui.analyticsSnapshotSaved')}${ANSI.RESET}`)
    writeLine('')
  } catch (err: any) {
    writeError(writeLine, err.message || t('tui.analyticsFetchFailed'), t('tui.analyticsNotPublished'))
  }
}

// /suggest — creative suggestions (style/topic/format/timing) for free mode from
// the account's imported Creator Center stats (thread-less GET /free/suggestions).
// No draft_id needed — atomic data fetch only (no orchestration cue; what to do
// with the advice is the user's/agent's call). Cold-start note when no stats
// imported yet. Closes the discoverability gap: the route shipped but had no
// TUI command, so free users had to leave the TUI for the Settings panel.
async function handleSuggest() {
  if (!isFreeCreationEntry.value) {
    writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW)
    return
  }
  if (!requireFreeAccount()) return
  const accountId = await getCurrentAccountId()
  try {
    const resp = await client.get(`/free/suggestions/${encodeURIComponent(accountId)}`)
    const data = resp as unknown as {
      account_id: string
      suggestions: Array<{
        category?: string
        title?: string
        advice?: string
        priority?: number
        evidence?: string
      }>
      count?: number
      cold_start?: boolean
    }
    const suggestions = data.suggestions || []
    const G = ANSI.BRIGHT_GREEN, D = ANSI.DIM, W = ANSI.BRIGHT_WHITE
    const Y = ANSI.BRIGHT_YELLOW, R = ANSI.RESET
    const w = cardWidth(termCols)
    writeLine('')
    writeBoxTitle(writeLine, t('tui.suggestTitle'), { width: w })
    writeLine(boxLine(kvLine(t('tui.suggestCountLabel'), `${data.count ?? suggestions.length}`, { valueColor: G })))
    if (data.cold_start) {
      writeLine(boxLine(`${Y}${t('tui.suggestColdStart')}${R}`))
    }
    writeLine(boxLine(hr(w - 4)))
    if (!suggestions.length) {
      writeEmptyState(writeLine, { width: w, icon: '💡', title: t('tui.suggestEmpty') })
      writeLine(boxBottom(w))
      writeLine('')
      return
    }
    for (const s of suggestions) {
      const cat = s.category || '?'
      const title = s.title || cat
      writeLine(boxLine(`${badge(cat, Y)} ${W}${title}${R}`))
      // Advice/evidence can be long free text with URLs — wrap to the card
      // width instead of letting it run to the terminal edge and clip.
      if (s.advice) {
        for (const l of wrapDisplay(s.advice, w - 6)) {
          writeLine(boxLine(`  ${D}${l}${R}`))
        }
      }
      if (s.evidence) {
        const prefix = `${t('tui.suggestEvidenceLabel')}: `
        const evLines = wrapDisplay(prefix + s.evidence, w - 6, { hangingIndent: 2 })
        for (const l of evLines) {
          writeLine(boxLine(`  ${D}${l}${R}`))
        }
      }
    }
    writeLine(boxLine(`${D}${t('tui.suggestNextHint')}${R}`))
    writeLine(boxBottom(w))
    writeLine('')
  } catch (err: any) {
    writeError(writeLine, err.message || t('tui.suggestFetchFailed'))
  }
}

// /evaluate <id> — re-evaluate a free draft via the RQGM agent-as-a-judge panel
// (thread-less POST /free/evaluate). Renders a boxed summary of overall_score /
// decision / dimensions / bias_warning / revision_hints. The route writes the
// {overall_score, decision, revision_hints} triple back onto the draft's
// last_evaluation, so /drafts and /draft <id> reflect the new verdict after.
async function handleEvaluate(draftId: string) {
  if (!isFreeCreationEntry.value) {
    writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW)
    return
  }
  if (!draftId) {
    writeLineColored(t('tui.evaluateMissing'), ANSI.RED)
    return
  }
  if (!requireFreeAccount()) return
  const accountId = await getCurrentAccountId()
  try {
    const resp = await client.post('/free/evaluate', {
      account_id: accountId,
      draft_id: draftId,
    })
    const data = resp as unknown as {
      draft_id: string
      evaluation_result: {
        overall_score?: number | null
        decision?: string | null
        revision_hints?: string[] | null
        dimensions?: Array<{ dimension?: string; score?: number | null; is_blocking?: boolean; rationale?: string | null }>
        bias_warning?: string | null
      }
    }
    const ev = data.evaluation_result || {}
    const G = ANSI.BRIGHT_GREEN, D = ANSI.DIM
    const Y = ANSI.BRIGHT_YELLOW, M = ANSI.BRIGHT_MAGENTA, R = ANSI.RESET
    const score = ev.overall_score
    const scoreStr = score !== undefined && score !== null ? score.toFixed(1) : '?'
    const decision = ev.decision || ''
    const decisionColor = decision === 'approved' ? G
      : decision === 'rejected' ? ANSI.RED
      : decision === 'needs_revision' ? Y : D
    const w = cardWidth(termCols)
    writeLine('')
    writeBoxTitle(writeLine, t('tui.evaluateTitle'), { width: w })
    // Aligned kv rows; scores are tier-colored (≥80 green, ≥60 yellow, else red)
    const evalLw = Math.max(
      getStringWidth(t('tui.evaluateDraftIdLabel')),
      getStringWidth(t('tui.evaluateOverallLabel')),
      getStringWidth(t('tui.evaluateDecisionLabel')),
    )
    writeLine(boxLine(kvLine(t('tui.evaluateDraftIdLabel'), data.draft_id, { labelWidth: evalLw, valueColor: G })))
    writeLine(boxLine(kvLine(t('tui.evaluateOverallLabel'), scoreStr, { labelWidth: evalLw, valueColor: scoreColor(score) })))
    writeLine(boxLine(kvLine(t('tui.evaluateDecisionLabel'), decision || '?', { labelWidth: evalLw, valueColor: decisionColor })))
    const dims = ev.dimensions || []
    if (dims.length > 0) {
      writeLine(boxLine(hr(w - 4)))
      writeLine(boxLine(`${D}${t('tui.evaluateDimensionsLabel')}${R}:`))
      for (const d of dims) {
        const dScore = d.score !== undefined && d.score !== null ? d.score.toFixed(1) : '?'
        const blk = d.is_blocking ? ` ${ANSI.RED}[BLOCKING]${R}` : ''
        writeLine(boxLine(`  ${D}- ${d.dimension || '?'}: ${scoreColor(d.score)}${dScore}${R}${blk}${R}`))
      }
    }
    if (ev.bias_warning) {
      writeLine(boxLine(hr(w - 4)))
      writeLine(boxLine(`${D}⚠ ${t('tui.evaluateBiasLabel')}${R}: ${M}${ev.bias_warning}${R}`))
    }
    const hints = ev.revision_hints || []
    if (hints.length > 0) {
      writeLine(boxLine(`${D}${t('tui.evaluateHintsLabel')}${R}:`))
      for (const hint of hints) {
        writeLine(boxLine(`  ${D}• ${hint}${R}`))
      }
    }
    writeLine(boxLine(`${G}${t('tui.evaluateWrittenBack', { id: data.draft_id })}${R}`))
    writeLine(boxBottom(w))
    writeLine('')
  } catch (err: any) {
    writeError(writeLine, err.message || t('tui.evaluateFailed'))
  }
}

// /edit <id> <field> <value...> — single-line scalar-field edit (title, niche,
// content_angle, target_audience). body/hashtags/image_paths excluded (multi-
// line/list — agent handles via xhs_free_draft_update). PATCHes the existing
// /free/draft/{id} route; draft_id + created_at preserved, updated_at refreshed.
async function handleEdit(args: string) {
  if (!isFreeCreationEntry.value) {
    writeLineColored(t('tui.freeWorkflowOpDisabled'), ANSI.YELLOW)
    return
  }
  const parts = args.split(/\s+/).filter(Boolean)
  const draftId = parts[0] || ''
  const field = parts[1] || ''
  const value = parts.slice(2).join(' ').trim()
  if (!draftId || !field || !value) {
    writeLineColored(t('tui.editUsage'), ANSI.RED)
    return
  }
  const ALLOWED = ['title', 'niche', 'content_angle', 'target_audience']
  if (!ALLOWED.includes(field)) {
    writeLineColored(t('tui.editUnknownField', { field, allowed: ALLOWED.join(', ') }), ANSI.RED)
    return
  }
  if (!requireFreeAccount()) return
  const accountId = await getCurrentAccountId()
  try {
    const resp = await client.patch(
      `/free/draft/${draftId}?account_id=${encodeURIComponent(accountId)}`,
      { [field]: value },
    )
    const data = resp as unknown as { draft_id: string; draft: { updated_at?: string } }
    const D = ANSI.DIM, C = ANSI.BRIGHT_CYAN, R = ANSI.RESET
    writeLine('')
    writeLineColored(t('tui.editUpdated', { field, value }), ANSI.BRIGHT_GREEN)
    if (data.draft?.updated_at) {
      writeLine(`  ${D}${t('tui.draftDetailUpdatedLabel')}${R}: ${C}${fmtTs(data.draft.updated_at)}${R}`)
    }
    writeLine('')
  } catch (err: any) {
    writeError(writeLine, err.message || t('tui.editFailed'))
  }
}

interface HelpRow {
  usage: string
  args?: string
  desc: string
  color?: string
}

function showHelp() {
  const G = ANSI.BRIGHT_GREEN, D = ANSI.DIM, R = ANSI.RESET
  const Y = ANSI.BRIGHT_YELLOW, B = ANSI.BRIGHT_BLUE
  const w = cardWidth(termCols)

  // Same entry sets as before — agent/command mode × free/non-free branches
  const sections: Array<{ title: string; rows: HelpRow[] }> = []
  if (mode.value === 'agent') {
    sections.push({ title: t('tui.helpAgentMode'), rows: [
      { usage: '<message>', desc: t('tui.helpDescMessage') },
      { usage: '/status', desc: t('tui.helpDescStatus') },
      { usage: '/new', desc: t('tui.helpDescNew') },
      { usage: '/abort', desc: t('tui.helpDescAbort') },
      { usage: '/mode', desc: t('tui.helpSwitchToCommand') },
    ] })
    if (isFreeCreationEntry.value) {
      sections.push({ title: t('tui.helpFreeDrafts'), rows: [
        { usage: '/drafts', args: '[status] [q]', desc: t('tui.helpDescDrafts') },
        { usage: '/draft', args: '<id>', desc: t('tui.helpDescDraft') },
        { usage: '/delete', args: '<id>', desc: t('tui.helpDescDelete') },
        { usage: '/edit', args: '<id> <f> <v>', desc: t('tui.helpDescEdit') },
        { usage: '/analytics', args: '<id>', desc: t('tui.helpDescAnalytics') },
        { usage: '/evaluate', args: '<id>', desc: t('tui.helpDescEvaluate') },
        { usage: '/suggest', desc: t('tui.helpDescSuggest') },
        { usage: '/publish', args: '<id> [confirm]', desc: t('tui.helpDescPublish') },
        { usage: '/copy', args: '<id>', desc: t('tui.helpDescCopy') },
      ] })
    }
  } else if (isFreeCreationEntry.value) {
    sections.push({ title: t('tui.helpCommandMode'), rows: [
      { usage: '/start', desc: t('tui.freeNewSession') },
      { usage: '/drafts', args: '[status] [q]', desc: t('tui.helpDescDrafts') },
      { usage: '/draft', args: '<id>', desc: t('tui.helpDescDraft') },
      { usage: '/delete', args: '<id>', desc: t('tui.helpDescDelete') },
      { usage: '/edit', args: '<id> <field> <value>', desc: t('tui.helpDescEdit') },
      { usage: '/analytics', args: '<id>', desc: t('tui.helpDescAnalytics') },
      { usage: '/evaluate', args: '<id>', desc: t('tui.helpDescEvaluate') },
      { usage: '/suggest', desc: t('tui.helpDescSuggest') },
      { usage: '/publish', args: '<id> [confirm]', desc: t('tui.helpDescPublish') },
      { usage: '/copy', args: '<id>', desc: t('tui.helpDescCopy') },
      { usage: '/mode', desc: t('tui.helpSwitchToAgent') },
    ] })
  } else {
    sections.push({ title: t('tui.helpCommandMode'), rows: [
      { usage: '/start', args: '[topic]', desc: t('tui.helpDescStart') },
      { usage: '/status', args: '[id]', desc: t('tui.helpDescStatusWorkflow') },
      { usage: '/pause', args: '[id]', desc: t('tui.helpDescPause') },
      { usage: '/resume', args: '[id]', desc: t('tui.helpDescResume') },
      { usage: '/cancel', args: '[id]', desc: t('tui.helpDescCancel') },
      { usage: '/approve', args: '[id]', desc: t('tui.helpDescApprove') },
      { usage: '/reject', args: '<msg>', desc: t('tui.helpDescReject') },
      { usage: '/mode', desc: t('tui.helpSwitchToAgent') },
    ] })
  }
  sections.push({ title: t('tui.helpShortcuts'), rows: [
    { usage: '/help', desc: t('tui.helpDescHelp') },
    { usage: '/clear', desc: t('tui.helpDescClear') },
    { usage: '↑/↓', desc: t('tui.helpDescHistory'), color: B },
    { usage: 'Tab', desc: t('tui.helpDescTab'), color: B },
    { usage: 'Ctrl+C', desc: t('tui.helpDescCtrlC'), color: B },
    { usage: 'Ctrl+U/W/K/A/E', desc: t('tui.helpDescLineEdit'), color: B },
    { usage: 'Ctrl+Shift+F', desc: t('tui.helpDescSearch'), color: B },
    { usage: 'Ctrl+Shift+C/V', desc: t('tui.helpDescCopyPaste'), color: B },
  ] })

  writeLine('')
  writeBoxTitle(writeLine, t('tui.helpTitle'), { width: w })
  for (const section of sections) {
    writeLine(boxLine(`${Y}${section.title}${R}`))
    // Usage column (usage + args) display-width aligned across the section
    const usageW = (r: HelpRow) => getStringWidth(r.usage) + (r.args ? 1 + getStringWidth(r.args) : 0)
    const uw = Math.max(...section.rows.map(usageW))
    for (const row of section.rows) {
      const argsPart = row.args ? ` ${D}${row.args}${R}` : ''
      const pad = ' '.repeat(Math.max(2, uw - usageW(row) + 2))
      writeLine(boxLine(`  ${row.color ?? G}${row.usage}${R}${argsPart}${pad}${D}${row.desc}${R}`))
    }
    writeLine(boxLine())
  }
  writeLine(boxBottom(w))
  writeLine('')
}

/** Original banner for non-free (trend/brief) mode — unchanged legacy layout. */
function renderLegacyBanner() {
  const W = ANSI.BRIGHT_CYAN, G = ANSI.BRIGHT_GREEN, D = ANSI.DIM, R = ANSI.RESET, Y = ANSI.BRIGHT_YELLOW
  const bannerWidth = Math.max(30, Math.min(termCols - 4, 50))
  writeLine('')
  writeLine(`${W}╭${'─'.repeat(bannerWidth)}╮${R}`)
  const bannerName = t('tui.bannerName')
  const bannerVersion = t('tui.bannerVersion')
  const bannerSubtitle = t('tui.bannerSubtitle')
  writeLine(`${W}│${R}  ${G}${bannerName}${R}  ${D}${bannerVersion}${R}${' '.repeat(Math.max(0, bannerWidth - getStringWidth(bannerName) - getStringWidth(bannerVersion) - 4))}${W}│${R}`)
  writeLine(`${W}│${R}  ${D}${bannerSubtitle}${R}${' '.repeat(Math.max(0, bannerWidth - getStringWidth(bannerSubtitle) - 2))}${W}│${R}`)
  writeLine(`${W}├${'─'.repeat(bannerWidth)}┤${R}`)
  const flowText = t('tui.workflowFlow')
  writeLine(`${W}│${R}  ${Y}${flowText}${R}${' '.repeat(Math.max(0, bannerWidth - getStringWidth(flowText) - 2))}${W}│${R}`)
  writeLine(`${W}╰${'─'.repeat(bannerWidth)}╯${R}`)
  writeLine('')
  writeLineColored(`  ${t('tui.terminalHint')}`, ANSI.DIM)
  writeLine('')
}

/** Free-mode hero: accent title card (cyan border, bright-white name, magenta
 *  version) with subtitle / flow / optional topic as boxed lines. */
function renderFreeWelcome(accountFetchOk = false) {
  const R = ANSI.RESET
  const w = cardWidth(termCols)
  const name = t('tui.bannerName')
  const version = t('tui.bannerVersion')
  const inner = w - 2
  const headW = getStringWidth(name) + getStringWidth(version) + 1
  const trail = Math.max(1, inner - 3 - headW)
  writeLine('')
  writeLine(`${ANSI.BRIGHT_CYAN}╭─${R} ${ANSI.BRIGHT_WHITE}${name}${R} ${ANSI.BRIGHT_MAGENTA}${version}${R} ${ANSI.BRIGHT_CYAN}${'─'.repeat(trail)}╮${R}`)
  writeLine(boxLine(`${ANSI.DIM}${t('tui.bannerSubtitle')}${R}`))
  writeLine(boxLine(`${ANSI.BRIGHT_YELLOW}${t('tui.freeFlow')}${R}`))
  if (freeCreationGoal.value) {
    writeLine(boxLine(`${ANSI.BRIGHT_CYAN}${t('tui.freeGoal', { goal: freeCreationGoal.value })}${R}`))
  }
  writeLine(boxBottom(w))
  writeLine('')
  // Wrap the hint instead of letting xterm hard-break it mid-word (mobile).
  for (const l of wrapDisplay(t('tui.freeWelcomeHint'), termCols - 4)) {
    writeLineColored(`  ${l}`, ANSI.DIM)
  }
  // Proactive no-account warning: free-text creation still reaches the agent
  // (which writes the draft to the un-owned "default" namespace), but the
  // account-scoped /drafts list can't see it — so a creation goal typed without
  // a bound account produces a draft the user can never manage in the TUI.
  // Surface that up front instead of letting them discover it the hard way.
  if (accountFetchOk && !resolvedFreeAccountId.value) {
    writeLine('')
    for (const l of wrapDisplay(`⚠ ${t('tui.freeNoAccountBanner')}`, termCols - 4)) {
      writeLineColored(`  ${l}`, ANSI.YELLOW)
    }
  }
}

/** Free-mode command grid — Session / Drafts / Insights / Publishing groups, two aligned
 *  columns per row. Replaces the old 9-line all-dim command dump. */
function renderFreeCommandGrid() {
  const R = ANSI.RESET, D = ANSI.DIM, C = ANSI.BRIGHT_CYAN, Y = ANSI.BRIGHT_YELLOW
  const groups: Array<{ label: string; cmds: Array<[string, string]> }> = [
    { label: t('tui.freeGroupSession'), cmds: [
      ['/start', t('tui.freeDescStart')],
      ['/mode', t('tui.freeDescMode')],
    ] },
    { label: t('tui.freeGroupDrafts'), cmds: [
      ['/drafts', t('tui.freeDescDrafts')],
      ['/draft', t('tui.freeDescDraft')],
      ['/edit', t('tui.freeDescEdit')],
      ['/delete', t('tui.freeDescDelete')],
    ] },
    { label: t('tui.freeGroupInsights'), cmds: [
      ['/analytics', t('tui.freeDescAnalytics')],
      ['/evaluate', t('tui.freeDescEvaluate')],
      ['/suggest', t('tui.freeDescSuggest')],
    ] },
    { label: t('tui.freeGroupPublishing'), cmds: [
      ['/publish <id> [confirm]', t('tui.freeDescPublish')],
      ['/copy <id>', t('tui.freeDescCopy')],
    ] },
  ]
  const groupW = Math.max(...groups.map((g) => getStringWidth(g.label)))
  const cmdW = Math.max(...groups.flatMap((g) => g.cmds.map(([cmd]) => getStringWidth(cmd))))
  const descW = Math.max(...groups.flatMap((g) => g.cmds.map(([, desc]) => getStringWidth(desc))))
  // Narrow terminals (mobile) can't fit two columns — degrade to one command
  // per line with width-truncated descriptions instead of letting text wrap
  // mid-word; drop descriptions entirely when even that can't fit.
  const twoColW = 2 + groupW + 2 + cmdW + 1 + descW + 3 + cmdW + 1 + descW
  if (twoColW > termCols - 2) {
    const descBudget = termCols - 2 - (2 + groupW + 2 + cmdW + 1)
    for (const g of groups) {
      g.cmds.forEach(([cmd, desc], i) => {
        const label = i === 0 ? `${Y}${padEndDisplay(g.label, groupW)}${R}` : ' '.repeat(groupW)
        const descPart = descBudget >= 8 ? ` ${D}${truncateDisplay(desc, descBudget)}${R}` : ''
        writeLine(`  ${label}  ${C}${cmd}${R}${descPart}`)
      })
    }
    return
  }
  for (const g of groups) {
    for (let i = 0; i < g.cmds.length; i += 2) {
      // Group label shows on the first row of the group only
      const label = i === 0 ? `${Y}${padEndDisplay(g.label, groupW)}${R}` : ' '.repeat(groupW)
      const cells = g.cmds.slice(i, i + 2).map(([cmd, desc], idx, row) => {
        const descPart = idx === row.length - 1 ? desc : padEndDisplay(desc, descW)
        return `${C}${padEndDisplay(cmd, cmdW)}${R} ${D}${descPart}${R}`
      })
      writeLine(`  ${label}  ${cells.join('   ')}`)
    }
  }
}

// ── Status bar computed ────────────────────────────────────────────────

const modeLabel = computed(() => mode.value === 'agent' ? t('tui.modeLabelAgent') : t('tui.modeLabelCmd'))
const freeConnectionState = computed<'connected' | 'connecting' | 'disconnected'>(() => {
  if (wsConnected.value) return 'connected'
  if (wsConnecting.value) return 'connecting'
  return 'disconnected'
})
const freeConnectionLabel = computed(() => {
  if (!isFreeCreationEntry.value) return ''
  if (freeConnectionState.value === 'connected') return t('tui.agentConnectionConnected')
  if (freeConnectionState.value === 'connecting') return t('tui.agentConnectionConnecting')
  return t('tui.agentConnectionDisconnected')
})
const mobileInputPlaceholder = computed(() => {
  if (isFreeCreationEntry.value) {
    return wsConnected.value
      ? t('tui.messagePlaceholder')
      : t('tui.freeMessageQueuedPlaceholder')
  }
  return mode.value === 'agent' && wsConnected.value
    ? t('tui.messagePlaceholder')
    : t('tui.commandPlaceholder')
})
const accountContextLabel = computed(() =>
  accountsStore.accounts.find((account) => account.id === resolvedFreeAccountId.value)?.name ||
  accountsStore.activeAccount?.name ||
  (isFreeCreationEntry.value ? t('tui.freeAccountUnbound') : t('tui.defaultAccount')))

// ── Lifecycle ───────────────────────────────────────────────────────────

let resizeObserver: ResizeObserver | null = null
let viewportHandler: (() => void) | null = null

onMounted(async () => {
  term = new Terminal({
    cursorBlink: true,
    cursorStyle: 'block', // native terminal default
    fontSize: 14,
    fontFamily: "'JetBrains Mono', 'Fira Code', 'Menlo', 'Consolas', 'Noto Sans Mono CJK SC', 'PingFang SC', 'Microsoft YaHei', 'WenQuanYi Micro Hei Mono', monospace",
    fontWeight: 'normal',
    fontWeightBold: 'bold',
    lineHeight: 1.2,
    letterSpacing: 0,
    smoothScrollDuration: 80,
    minimumContrastRatio: 4.5,
    drawBoldTextInBrightColors: true,
    theme: {
      // Tokyo Night palette — high contrast, easy on eyes
      background: '#1a1b26',
      foreground: '#a9b1d6',
      cursor: '#c0caf5',
      cursorAccent: '#1a1b26',
      selectionBackground: '#33467c',
      selectionForeground: '#c0caf5',
      // Standard colors (Tokyo Night variant)
      black: '#15161e',
      red: '#f7768e',
      green: '#9ece6a',
      yellow: '#e0af68',
      blue: '#7aa2f7',
      magenta: '#bb9af7',
      cyan: '#7dcfff',
      white: '#a9b1d6',
      // Bright colors
      brightBlack: '#414868',
      brightRed: '#f7768e',
      brightGreen: '#9ece6a',
      brightYellow: '#e0af68',
      brightBlue: '#7aa2f7',
      brightMagenta: '#bb9af7',
      brightCyan: '#7dcfff',
      brightWhite: '#c0caf5',
    },
    scrollback: 10000,
    convertEol: true,
    allowProposedApi: true,
  })

  fitAddon = new FitAddon()
  searchAddon = new SearchAddon()
  term.loadAddon(fitAddon)
  term.loadAddon(new WebLinksAddon())
  term.loadAddon(searchAddon)

  // WebGL renderer (desktop only — mobile often fails). Preflight WebGL2
  // first: on GPU-blocklisted environments (VMs, RDP, some headless setups)
  // the addon fails ASYNCHRONOUSLY after load and leaves xterm with no
  // renderer at all — a permanently blank terminal. The try/catch only
  // covers synchronous activation errors, so don't load it without support.
  const webgl2Supported = (() => {
    try {
      return !!document.createElement('canvas').getContext('webgl2')
    } catch {
      return false
    }
  })()
  if (!isMobile.value && webgl2Supported) {
    try {
      const { WebglAddon } = await import('@xterm/addon-webgl')
      const webglAddon: WebglAddonType = new WebglAddon()
      webglAddon.onContextLoss(() => {
        webglAddon.dispose()
      })
      term.loadAddon(webglAddon)
    } catch {
      // DOM renderer fallback (default)
    }
  }

  if (termRef.value) {
    term.open(termRef.value)
    fitAddon.fit()
    term.focus() // native TUI: terminal grabs focus immediately
  }

  // IME composition tracking on the hidden textarea
  const textarea = (term as any).textarea as HTMLTextAreaElement | undefined
  if (textarea) {
    textarea.addEventListener('compositionstart', () => { isComposing = true })
    textarea.addEventListener('compositionend', () => { isComposing = false })
  }

  term.onData(handleTermData)
  setupKeyEventHandler()

  // Track terminal columns for adaptive markdown width
  termCols = term.cols
  term.onResize(({ cols }) => { termCols = cols })

  // FAB visibility follows the viewport; mouse-wheel / keyboard / drag all
  // funnel through onScroll.
  term.onScroll(updateScrolledUp)

  // Click terminal area → focus (native TUI: always captures input)
  termRef.value?.addEventListener('click', () => term?.focus())

  // Resize observer
  resizeObserver = new ResizeObserver(() => fitAddon?.fit())
  if (termRef.value) resizeObserver.observe(termRef.value)

  // Mobile: visualViewport soft keyboard adaptation
  if (isMobile.value && window.visualViewport) {
    viewportHandler = () => {
      const vv = window.visualViewport!
      // Adjust terminal container height when soft keyboard opens
      const container = termRef.value
      if (container) {
        container.style.height = `${vv.height}px`
        fitAddon?.fit()
      }
    }
    window.visualViewport.addEventListener('resize', viewportHandler)
    window.visualViewport.addEventListener('scroll', viewportHandler)
  }

  // Context menu on the terminal container
  if (termRef.value) {
    termRef.value.addEventListener('contextmenu', handleContextMenu)
  }

  // Click outside context menu to close it
  document.addEventListener('click', handleDocumentClick)

  // Welcome area — free mode gets the redesigned hero + grouped command grid;
  // non-free mode keeps the original banner unchanged.
  if (isFreeCreationEntry.value) {
    // Resolve account state BEFORE rendering the welcome so the no-account
    // warning (renderFreeWelcome) is accurate on first paint — without this the
    // banner can't tell "no account" from "not yet fetched". Only warn when the
    // fetch succeeded with an empty list; a thrown fetch (transient/offline)
    // leaves the flag false so we don't show a false alarm.
    let freeAccountFetchOk = false
    try {
      await accountsStore.fetchAccounts()
      freeAccountFetchOk = true
    } catch {
      freeAccountFetchOk = false
    }
    renderFreeWelcome(freeAccountFetchOk)
  } else {
    renderLegacyBanner()
  }

  // Free mode: default to agent mode so plain text routes to omp conversation immediately.
  // Non-free (trend/brief) keeps command mode default — behavior unchanged.
  if (isFreeCreationEntry.value) {
    mode.value = 'agent'
    // Surface the free-mode TUI commands on first entry so the user knows
    // draft management exists without typing /help first (discoverability —
    // same class as the post_url hint). Compact grouped grid; full reference in /help.
    renderFreeCommandGrid()
  }

  // Restore the reconnect cursor (session_id + last_seq) BEFORE opening the
  // socket so the first connect of this mount can already resume.
  loadAgentSessionCursor()

  // Try connecting to agent WebSocket
  connectAgentWs()

  // Resume active workflow if any (skipped in free creation mode — fully isolated from workflows)
  if (!isFreeCreationEntry.value && workflowStore.activeThreadId) {
    activeThreadId.value = workflowStore.activeThreadId
    writeLineColored(t('tui.resumingWorkflow', { threadId: workflowStore.activeThreadId }), ANSI.YELLOW)
  }

  writePrompt()
  // Carry the Start Creating goal into the same editable surface users use
  // for normal free-mode messages. It stays local until the user confirms it
  // with Enter or Send, so navigation never triggers an unintended agent turn.
  if (isFreeCreationEntry.value && freeRouteDraftId.value) {
    // History's Continue action carries the account and draft id into the
    // existing free workspace. Reuse the canonical detail command so the
    // terminal renders exactly the same complete draft view as /draft <id>.
    const draftId = freeRouteDraftId.value
    const detailLoaded = await processCommand(`/draft ${draftId}`, { echo: true })
    const action = freeRouteAction.value
    // Action values are whitelisted above. Analytics gets one more local
    // guard from the rendered detail so a forged link cannot ask for data on
    // a mock/dry-run post or an unpublished draft. Publish remains preview-
    // only because the follow-up command intentionally omits `confirm`.
    if (detailLoaded && action && (action !== 'analytics' || hasRealPost(lastDraftDetail))) {
      await processCommand(`/${action} ${draftId}`, { echo: true })
    }
  } else if (isFreeCreationEntry.value && freeCreationGoal.value) {
    prefillFreePrompt(freeCreationGoal.value)
  }
})

function handleDocumentClick(ev: MouseEvent) {
  // Close context menu on click outside
  if (contextMenuVisible.value) {
    const target = ev.target as HTMLElement
    if (!target.closest('.tui-context-menu')) {
      closeContextMenu()
    }
  }
}

onUnmounted(() => {
  stopSpinner()
  disconnectAgentWs()
  document.removeEventListener('click', handleDocumentClick)
  if (termRef.value) {
    termRef.value.removeEventListener('contextmenu', handleContextMenu)
  }
  if (viewportHandler && window.visualViewport) {
    window.visualViewport.removeEventListener('resize', viewportHandler)
    window.visualViewport.removeEventListener('scroll', viewportHandler)
  }
  resizeObserver?.disconnect()
  term?.dispose()
  term = null
  fitAddon = null
  searchAddon = null
})
</script>

<template>
  <div class="tui-container h-[calc(100dvh-4rem)] flex flex-col" @click="closeContextMenu">
    <!-- Status bar — native TUI style -->
    <div class="tui-statusbar flex items-center gap-2 px-3 py-1 shrink-0">
      <div class="tui-status-dot" :class="freeConnectionState" />
      <span class="tui-status-label">{{ t('tui.statusLabel') }}</span>
      <span class="tui-mode-badge" :class="mode === 'agent' ? 'mode-agent' : 'mode-cmd'">{{ modeLabel }}</span>
      <span v-if="isFreeCreationEntry" class="tui-free-badge">{{ t('tui.freeModeBadge') }}</span>
      <span v-if="isFreeCreationEntry" class="tui-connection-state" :class="`state-${freeConnectionState}`" role="status" aria-live="polite">{{ freeConnectionLabel }}</span>
      <span v-if="isFreeCreationEntry && pendingAgentMessageCount > 0" class="tui-queue-state" role="status" aria-live="polite">{{ t('tui.queuePending', { count: pendingAgentMessageCount }) }}</span>
      <span v-if="activeThreadId" class="tui-thread-id">{{ activeThreadId.slice(0, 8) }}</span>
      <div class="flex-1" />
      <span v-if="isProcessing" class="tui-running-indicator">● {{ t('tui.processing') }}</span>
      <PalettePicker compact tone="onDark" />
      <LanguageSwitcher compact tone="onDark" class="tui-language-switch" />
      <button
        class="tui-status-btn"
        :class="{ active: searchVisible }"
        :title="t('tui.searchShortcut')"
        @click.stop="toggleSearch"
      >⌕</button>
    </div>

    <!-- Guided shortcuts keep Free Creation discoverable without hiding the terminal.
         Quick actions + prompt chips share one "action deck" container. -->
    <div v-if="isFreeCreationEntry" class="tui-action-deck shrink-0">
      <div class="tui-quick-actions flex flex-wrap items-center gap-2 px-3 py-2">
        <span class="tui-account-context">{{ t('tui.accountContext', { account: accountContextLabel }) }}</span>
        <button
          v-if="freeDraftReviewReturnLocation"
          type="button"
          class="tui-quick-btn tui-return-review-btn"
          data-testid="tui-return-free-draft-review"
          @click.stop="returnToFreeDraftReview"
        >{{ t('tui.returnToDraftReview') }}</button>
        <span class="tui-quick-label">{{ t('tui.quickActions') }}</span>
        <button v-if="agentTurnProcessing" class="tui-quick-btn tui-quick-btn-stop" @click.stop="requestAgentAbort()">{{ t('tui.quickStop') }}</button>
        <button class="tui-quick-btn" :disabled="isProcessing" @click.stop="runQuickAction('/start')">{{ t('tui.quickNewSession') }}</button>
        <button class="tui-quick-btn" :disabled="isProcessing" @click.stop="runQuickAction('/suggest')">{{ t('tui.quickSuggest') }}</button>
        <button class="tui-quick-btn" :disabled="isProcessing" @click.stop="runQuickAction('/drafts')">{{ t('tui.quickDrafts') }}</button>
        <button class="tui-quick-btn" :disabled="isProcessing" @click.stop="runQuickAction('/help')">{{ t('tui.quickHelp') }}</button>
        <button v-if="freeConnectionState === 'disconnected'" class="tui-quick-btn tui-quick-btn-retry" :disabled="isProcessing" @click.stop="retryFreeAgentConnection">{{ t('tui.quickReconnect') }}</button>
      </div>

      <div class="tui-prompt-actions flex items-center gap-2 px-3 py-2">
        <span class="tui-quick-label shrink-0">{{ t('tui.tryPrompts') }}</span>
        <div class="tui-prompt-scroll flex items-center gap-2">
          <button class="tui-prompt-btn shrink-0" :disabled="isProcessing" @click.stop="prefillFreePrompt(t('tui.promptWriteNote'))">{{ t('tui.promptWriteNote') }}</button>
          <button class="tui-prompt-btn shrink-0" :disabled="isProcessing" @click.stop="prefillFreePrompt(t('tui.promptFindTopics'))">{{ t('tui.promptFindTopics') }}</button>
          <button class="tui-prompt-btn shrink-0" :disabled="isProcessing" @click.stop="prefillFreePrompt(t('tui.promptImproveDraft'))">{{ t('tui.promptImproveDraft') }}</button>
        </div>
      </div>
    </div>

    <!-- Search bar — native terminal search -->
    <div v-if="searchVisible" class="tui-searchbar flex items-center gap-1 px-2 py-1 shrink-0" @click.stop>
      <input
        ref="searchInputRef"
        v-model="searchQuery"
        class="tui-search-input flex-1"
        :placeholder="t('tui.searchPlaceholder')"
        @input="onSearchInput"
        @keydown.enter="doSearch('next')"
        @keydown.shift.enter="doSearch('prev')"
        @keydown.escape="closeSearch"
      />
      <button class="tui-search-toggle" :class="{ active: searchCaseSensitive }" :title="t('tui.searchCaseSensitive')" @click="searchCaseSensitive = !searchCaseSensitive; onSearchInput()">Aa</button>
      <button class="tui-search-toggle" :class="{ active: searchRegex }" :title="t('tui.searchRegex')" @click="searchRegex = !searchRegex; onSearchInput()">.*</button>
      <span class="tui-search-info" :class="{ 'tui-search-info-empty': searchResultInfo }">{{ searchResultInfo }}</span>
      <button class="tui-search-nav" :title="t('tui.searchPrevious')" @click="doSearch('prev')">↑</button>
      <button class="tui-search-nav" :title="t('tui.searchNext')" @click="doSearch('next')">↓</button>
      <button class="tui-search-nav" :title="t('common.close')" @click="closeSearch">✕</button>
    </div>

    <!-- xterm.js container (wrapper anchors the scroll-to-bottom FAB) -->
    <div class="tui-term-wrap flex-1 min-h-0">
      <div ref="termRef" class="tui-term-area h-full min-h-0" tabindex="0" @focus="term?.focus()" />
      <button
        v-if="scrolledUp"
        class="tui-scroll-fab"
        :title="t('tui.scrollToBottom')"
        :aria-label="t('tui.scrollToBottom')"
        @click.stop="scrollToBottom"
      >↓</button>
    </div>

    <!-- Mobile input bar -->
    <div v-if="isMobile" class="tui-mobile-bar flex items-center gap-2 px-3 py-2 shrink-0">
      <input
        v-model="mobileInput"
        class="tui-mobile-input flex-1"
        :placeholder="mobileInputPlaceholder"
        enterkeyhint="send"
        @keydown.enter="submitMobileInput"
      />
      <button
        class="tui-mobile-send"
        :disabled="!mobileInput.trim()"
        :aria-label="t('tui.mobileSend')"
        @click="submitMobileInput"
      >↵</button>
    </div>

    <!-- Context menu -->
    <div
      v-if="contextMenuVisible"
      class="tui-context-menu fixed py-1 z-modal min-w-[160px]"
      :style="{ left: `${contextMenuPos.x}px`, top: `${contextMenuPos.y}px` }"
      @click.stop
    >
      <button v-if="contextMenuHasSelection" class="tui-menu-item" @click="menuCopy"><span class="tui-menu-icon">⧉</span>{{ t('tui.contextCopy') }}<span class="tui-menu-shortcut">Ctrl+Shift+C</span></button>
      <button class="tui-menu-item" @click="menuPaste"><span class="tui-menu-icon">⤓</span>{{ t('tui.contextPaste') }}<span class="tui-menu-shortcut">Ctrl+Shift+V</span></button>
      <button class="tui-menu-item" @click="menuSelectAll"><span class="tui-menu-icon">☐</span>{{ t('tui.contextSelectAll') }}</button>
      <div class="tui-menu-sep" />
      <button class="tui-menu-item" @click="menuSearch"><span class="tui-menu-icon">⌕</span>{{ t('tui.contextSearch') }}<span class="tui-menu-shortcut">Ctrl+Shift+F</span></button>
      <button class="tui-menu-item" @click="menuClear"><span class="tui-menu-icon">✕</span>{{ t('tui.contextClear') }}<span class="tui-menu-shortcut">Ctrl+L</span></button>
    </div>
  </div>
</template>

<style scoped>
/* ── Base container — full native terminal frame ────────────────────── */
.tui-container {
  background: #1a1b26;
  border: 1px solid #292e42;
  border-radius: 0;
}

/* ── Status bar — native terminal tab-bar feel ──────────────────────── */
.tui-statusbar {
  background: #16161e;
  border-bottom: 1px solid #292e42;
  /* ponytail: 1px brand accent strip under the bar — single subtle visual anchor */
  box-shadow: inset 2px 0 0 0 #7aa2f7;
  font-family: 'JetBrains Mono', 'Fira Code', 'Menlo', monospace;
  font-size: 11px;
  line-height: 1;
  user-select: none;
  -webkit-app-region: drag; /* ponytail: allows OS window drag on status bar */
}

.tui-language-switch {
  min-width: 2.5rem;
  min-height: 1.75rem;
  gap: 0.2rem;
  border-radius: 7px;
  padding: 0 0.35rem;
  font-family: inherit;
  font-size: 10px;
  -webkit-app-region: no-drag;
}

.tui-status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  transition: background 0.3s ease;
  flex-shrink: 0;
}
.tui-status-dot.connected {
  background: #9ece6a;
  box-shadow: 0 0 4px 1px #9ece6a40;
  animation: pulse-glow 2s ease-in-out infinite;
}
.tui-status-dot.disconnected {
  background: #414868;
}
.tui-status-dot.connecting {
  background: #e0af68;
  box-shadow: 0 0 4px 1px #e0af6840;
  animation: pulse-glow 1.2s ease-in-out infinite;
}

@keyframes pulse-glow {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}

.tui-status-label {
  color: #7982a9;
  font-size: 11px;
  letter-spacing: 0.3px;
}

.tui-mode-badge {
  font-size: 9px;
  font-weight: 700;
  padding: 1px 5px;
  border-radius: 2px;
  letter-spacing: 0.8px;
  text-transform: uppercase;
  line-height: 1.4;
  transition: background 0.2s ease, color 0.2s ease, border-color 0.2s ease;
}
.tui-mode-badge.mode-agent {
  background: #9ece6a18;
  color: #9ece6a;
  border: 1px solid #9ece6a30;
}
.tui-mode-badge.mode-cmd {
  background: #e0af6818;
  color: #e0af68;
  border: 1px solid #e0af6830;
}

.tui-connection-state {
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.2px;
  padding-left: 4px;
  white-space: nowrap;
}
.tui-connection-state.state-connected { color: #9ece6a; }
.tui-connection-state.state-connecting { color: #e0af68; }
.tui-connection-state.state-disconnected { color: #f7768e; }

/* Free-mode identity pill — brand blue→purple gradient, white text */
.tui-free-badge {
  font-size: 9px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  letter-spacing: 0.8px;
  color: #ffffff;
  background: linear-gradient(135deg, #7aa2f7, #bb9af7);
  white-space: nowrap;
}
.tui-queue-state {
  color: #e0af68;
  font-size: 10px;
  white-space: nowrap;
}

.tui-thread-id {
  color: #414868;
  font-size: 10px;
  margin-left: 4px;
  font-variant-numeric: tabular-nums;
}

.tui-running-indicator {
  color: #e0af68;
  font-size: 10px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
/* ponytail: stepping dots spinner — native-terminal "busy" feel, no JS frame loop */
.tui-running-indicator::after {
  content: '';
  width: 14px;
  text-align: left;
  animation: tui-dots 1.2s steps(4, end) infinite;
}
@keyframes tui-dots {
  0%   { content: '   '; }
  25%  { content: '.  '; }
  50%  { content: '.. '; }
  75%  { content: '...'; }
  100% { content: '   '; }
}

.tui-status-btn {
  min-width: 44px;
  min-height: 44px;
  color: #565f89;
  font-size: 12px;
  padding: 0 4px;
  cursor: pointer;
  background: none;
  border: none;
  transition: color 0.15s;
  -webkit-app-region: no-drag;
}
.tui-status-btn:hover { color: #a9b1d6; }
.tui-status-btn.active { color: #7aa2f7; }

/* Narrow screens (phones): keep only the high-signal items — dot, mode/free
   badges, busy/queue indicators, search — so the bar never overflows or wraps. */
@media (max-width: 640px) {
  .tui-status-label,
  .tui-connection-state,
  .tui-thread-id { display: none; }
}

/* ── Free-mode action deck — quick actions + prompt chips in one container ── */
.tui-action-deck {
  background: linear-gradient(180deg, #1c1f30 0%, #16161e 100%);
  border-top: 1px solid #7aa2f733;
  border-bottom: 1px solid #292e42;
  font-family: 'JetBrains Mono', 'Fira Code', 'Menlo', monospace;
  font-size: 11px;
}
.tui-account-context { color: #7dcfff; margin-right: 4px; }
.tui-quick-label { color: #565f89; }
.tui-quick-btn {
  min-height: 2.75rem;
  padding: 0.25rem 0.9rem;
  color: #a9b1d6;
  background: #1a1b26;
  border: 1px solid #3b4261;
  border-radius: 999px;
  cursor: pointer;
  transition: color 0.15s, border-color 0.15s, transform 0.08s, box-shadow 0.15s;
}
.tui-quick-btn:hover:not(:disabled) {
  color: #c0caf5;
  border-color: #7aa2f7;
  transform: translateY(-1px);
  box-shadow: 0 2px 8px #7aa2f730;
}
.tui-quick-btn:focus-visible {
  outline: 2px solid #7dcfff;
  outline-offset: 2px;
}
.tui-quick-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.tui-return-review-btn { color: #7dcfff; border-color: #7dcfff80; }
.tui-quick-btn-retry { color: #e0af68; border-color: #e0af6860; }
.tui-quick-btn-stop { color: #f7768e; border-color: #f7768e80; }
.tui-quick-btn-stop:hover:not(:disabled) { color: #ff9eaf; border-color: #f7768e; }

.tui-prompt-actions {
  border-top: 1px solid #292e4280;
  min-width: 0;
}
.tui-prompt-scroll {
  min-width: 0;
  overflow-x: auto;
  scrollbar-width: thin;
}
.tui-prompt-btn {
  min-height: 2.75rem;
  padding: 0.25rem 0.9rem;
  color: #7dcfff;
  background: transparent;
  border: 1px dashed #3b426199;
  border-radius: 999px;
  cursor: pointer;
  white-space: nowrap;
  transition: color 0.15s, border-color 0.15s, transform 0.08s;
}
.tui-prompt-btn:hover:not(:disabled) {
  color: #c0caf5;
  border-color: #7dcfff;
  transform: translateY(-1px);
}
.tui-prompt-btn:disabled { opacity: 0.5; cursor: not-allowed; }

/* ── Search bar — flat, terminal-native ─────────────────────────────── */
.tui-searchbar {
  background: #16161e;
  border-bottom: 1px solid #292e42;
  font-family: 'JetBrains Mono', 'Fira Code', 'Menlo', monospace;
  /* ponytail: slide-in on v-if mount — single transition, no JS */
  animation: tui-bar-in 0.15s ease-out;
  transition: background 0.2s ease, border-color 0.2s ease;
}
@keyframes tui-bar-in {
  from { opacity: 0; transform: translateY(-4px); }
  to   { opacity: 1; transform: translateY(0); }
}
/* ponytail: focus-within lights the whole bar, not just the input border */
.tui-searchbar:focus-within {
  background: #1a1b26;
  border-bottom-color: #7aa2f7;
}

.tui-search-input {
  background: #1a1b26;
  color: #a9b1d6;
  font-size: 12px;
  min-height: 2.75rem;
  padding: 2px 10px;
  border-radius: 6px;
  border: 1px solid #3b4261;
  font-family: inherit;
  outline: none;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.tui-search-input:focus {
  border-color: #7aa2f7;
  box-shadow: 0 0 0 2px #7aa2f730;
}
.tui-search-input::placeholder {
  color: #414868;
}

.tui-search-toggle {
  min-width: 44px;
  min-height: 44px;
  font-size: 10px;
  font-family: inherit;
  padding: 1px 4px;
  border-radius: 6px;
  color: #565f89;
  background: none;
  border: 1px solid transparent;
  cursor: pointer;
  transition: all 0.15s;
}
.tui-search-toggle:hover { color: #a9b1d6; }
.tui-search-toggle.active {
  color: #c0caf5;
  border-color: #7aa2f7;
  background: #7aa2f720;
  box-shadow: 0 0 0 1px #7aa2f740;
}

.tui-search-info {
  color: #7982a9;
  font-size: 10px;
  font-weight: 600;
  min-width: 60px;
  text-align: center;
}
/* No-match state — warning color while "(not found)" is shown */
.tui-search-info.tui-search-info-empty { color: #f7768e; }

.tui-search-nav {
  min-width: 44px;
  min-height: 44px;
  font-size: 11px;
  font-family: inherit;
  color: #565f89;
  background: none;
  border: none;
  padding: 2px 4px;
  cursor: pointer;
  border-radius: 6px;
  transition: all 0.15s;
}
.tui-search-nav:hover {
  color: #c0caf5;
  background: #292e42;
}

/* ── Mobile input bar — pill input + gradient send, matches action deck ── */
.tui-mobile-bar {
  background: #16161e;
  border-top: 1px solid #292e42;
  padding-bottom: max(0.5rem, env(safe-area-inset-bottom));
}

.tui-mobile-input {
  background: #1a1b26;
  color: #a9b1d6;
  font-size: 14px;
  min-height: 2.75rem;
  padding: 6px 16px;
  border-radius: 999px;
  border: 1px solid #3b4261;
  font-family: 'JetBrains Mono', 'Menlo', monospace;
  outline: none;
  transition: border-color 0.15s, box-shadow 0.15s;
}
.tui-mobile-input:focus {
  border-color: #7aa2f7;
  box-shadow: 0 0 0 2px #7aa2f730;
}
.tui-mobile-input::placeholder {
  color: #414868;
}

.tui-mobile-send {
  min-width: 44px;
  min-height: 44px;
  background: linear-gradient(135deg, #7aa2f7, #bb9af7);
  color: #ffffff;
  font-size: 13px;
  font-weight: 700;
  padding: 6px 12px;
  border-radius: 999px;
  border: none;
  cursor: pointer;
  font-family: inherit;
  transition: filter 0.15s, transform 0.08s;
}
.tui-mobile-send:hover {
  filter: brightness(1.12);
}
.tui-mobile-send:active {
  filter: brightness(0.92);
  transform: translateY(1px); /* ponytail: tactile press feedback */
}
.tui-mobile-send:disabled {
  opacity: 0.45;
  cursor: not-allowed;
  transform: none;
  filter: none;
}

/* ── Context menu — modern floating card ────────────────────────────── */
.tui-context-menu {
  background: #1a1b26;
  border: 1px solid #3b4261;
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5), 0 0 0 1px #7aa2f71a;
  font-family: 'JetBrains Mono', 'Menlo', monospace;
  padding: 4px;
  /* pop-in on open — same family as the search bar slide-in */
  animation: tui-menu-in 0.12s ease-out;
}
@keyframes tui-menu-in {
  from { opacity: 0; transform: translateY(-3px) scale(0.98); }
  to   { opacity: 1; transform: translateY(0) scale(1); }
}

.tui-menu-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  text-align: left;
  min-height: 2.75rem;
  padding: 4px 10px;
  font-size: 12px;
  color: #a9b1d6;
  background: none;
  border: none;
  border-radius: 5px;
  cursor: pointer;
  font-family: inherit;
  transition: background 0.08s, color 0.08s, box-shadow 0.08s;
}
.tui-menu-icon {
  width: 16px;
  text-align: center;
  color: #565f89;
  transition: color 0.08s;
}
.tui-menu-item:hover {
  background: #292e42;
  color: #c0caf5;
  /* accent left bar marks the hovered row */
  box-shadow: inset 2px 0 0 0 #7aa2f7;
}
.tui-menu-item:hover .tui-menu-icon { color: #7aa2f7; }

.tui-menu-shortcut {
  margin-left: auto;
  padding-left: 18px;
  color: #565f89;
  font-size: 10px;
  white-space: nowrap;
}

/* ── Scroll-to-bottom FAB ───────────────────────────────────────────── */
.tui-term-wrap { position: relative; }
.tui-scroll-fab {
  position: absolute;
  right: 14px;
  bottom: 12px;
  z-index: 10;
  width: 36px;
  height: 36px;
  border-radius: 999px;
  background: #1f2335ee;
  color: #7aa2f7;
  border: 1px solid #3b4261;
  font-size: 15px;
  line-height: 1;
  cursor: pointer;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.4);
  transition: color 0.15s, border-color 0.15s, transform 0.08s;
  /* pop-in — same family as the context menu */
  animation: tui-menu-in 0.12s ease-out;
}
.tui-scroll-fab:hover {
  color: #c0caf5;
  border-color: #7aa2f7;
  transform: translateY(-1px);
}

.tui-menu-sep {
  height: 1px;
  background: #292e42;
  margin: 4px 8px;
}

/* ── xterm.js overrides — native terminal feel ──────────────────────── */
.tui-term-area {
  outline: none;
  cursor: text; /* native terminal cursor */
}

:deep(.xterm) {
  padding: 0 8px;
  height: 100%;
}

:deep(.xterm-viewport) {
  scrollbar-width: thin;
  scrollbar-color: #292e42 transparent;
}

:deep(.xterm-viewport::-webkit-scrollbar) {
  width: 5px;
}

:deep(.xterm-viewport::-webkit-scrollbar-track) {
  background: transparent;
}

:deep(.xterm-viewport::-webkit-scrollbar-thumb) {
  background: #292e42 !important;
  border-radius: 0 !important;
}

:deep(.xterm-viewport::-webkit-scrollbar-thumb:hover) {
  background: #414868 !important;
}

/* Active cursor — block style on focus, hollow on blur */
:deep(.xterm.focus .xterm-cursor-layer) {
  /* cursor styling handled by theme */
}

/* Dim cursor when unfocused — native terminal behavior */
:deep(.xterm:not(.focus) .xterm-cursor-layer) {
  opacity: 0.4;
}

/* Selection — keep xterm theme colors */
:deep(.xterm-selection) {
  /* Handled by xterm theme selectionBackground/selectionForeground */
}
</style>
