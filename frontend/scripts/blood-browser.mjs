/**
 * Launch Blood Browser for the headless frontend QA scripts.
 *
 * playwright-core stays as the DevTools protocol client; the browser process is
 * Blood Browser (https://github.com/context-dot-dev/blood-browser), not Chrome.
 *
 * Environment:
 *   BLOOD_BROWSER_CDP_URL        attach to an existing `blood-browser serve --cdp`
 *                                (use a ws:// URL when the server has a token)
 *   BLOOD_BROWSER_BIN            Unix/macOS executable path override
 *   BLOOD_BROWSER_WSL_DISTRO     WSL distro to use on Windows (default: system default)
 *   BLOOD_BROWSER_WSL_BIN        Linux executable path inside WSL
 *   BLOOD_BROWSER_START_TIMEOUT_MS  startup wait (default 30000)
 *   BLOOD_BROWSER_PAGE_MEMORY_MB per-page memory budget (768-1536, default 1536)
 *
 * The native Windows CLI cannot serve CDP yet, so Windows runs the Linux binary
 * inside WSL automatically. Blood Browser reads system fonts through fontconfig:
 * make sure CJK fonts are installed (`fc-list :lang=zh` must list them), or
 * screenshots will contain empty glyph boxes.
 */
import { spawn, spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import { createServer } from 'node:net'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

const IS_WINDOWS = process.platform === 'win32'
const __dirname = dirname(fileURLToPath(import.meta.url))
const START_TIMEOUT_MS = Number(process.env.BLOOD_BROWSER_START_TIMEOUT_MS || 30000)
const PAGE_MEMORY_MB = process.env.BLOOD_BROWSER_PAGE_MEMORY_MB || '1536'

const INSTALL_HINT = IS_WINDOWS
  ? 'Install Blood Browser in WSL:\n' +
    '  wsl -- bash -lc \'curl -fsSL https://raw.githubusercontent.com/context-dot-dev/blood-browser/main/install.sh | sh\'\n' +
    'Or start `blood-browser serve --cdp --port 9222` yourself and set BLOOD_BROWSER_CDP_URL=http://127.0.0.1:9222.'
  : 'Install Blood Browser (https://github.com/context-dot-dev/blood-browser):\n' +
    '  npm install  (provides frontend/node_modules/.bin/blood-browser)\n' +
    'or: curl -fsSL https://raw.githubusercontent.com/context-dot-dev/blood-browser/main/install.sh | sh'

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

function wslArgs() {
  const distro = process.env.BLOOD_BROWSER_WSL_DISTRO
  return distro ? ['-d', distro] : []
}

/** Find the Linux Blood Browser executable inside WSL. */
function resolveWslBinary() {
  if (process.env.BLOOD_BROWSER_WSL_BIN) return process.env.BLOOD_BROWSER_WSL_BIN
  const probe = spawnSync(
    'wsl.exe',
    [
      ...wslArgs(),
      '--',
      'bash',
      '-lc',
      'if command -v blood-browser >/dev/null 2>&1; then command -v blood-browser; ' +
        'elif [ -x "$HOME/.local/bin/blood-browser" ]; then printf "%s" "$HOME/.local/bin/blood-browser"; ' +
        'else exit 127; fi',
    ],
    { encoding: 'utf8', timeout: 20000, windowsHide: true },
  )
  const resolved = (probe.stdout || '')
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .pop()
  if (probe.status !== 0 || !resolved) {
    throw new Error(
      `Blood Browser was not found in WSL${probe.stderr ? `: ${probe.stderr.trim()}` : ''}.\n${INSTALL_HINT}`,
    )
  }
  return resolved
}

/** Find the native Blood Browser executable on Unix-like systems. */
function resolveLocalBinary() {
  const explicit = process.env.BLOOD_BROWSER_BIN
  if (explicit) {
    if (!existsSync(explicit)) {
      throw new Error(`BLOOD_BROWSER_BIN does not exist: ${explicit}\n${INSTALL_HINT}`)
    }
    return explicit
  }
  const bundled = join(__dirname, '..', 'node_modules', '.bin', 'blood-browser')
  if (existsSync(bundled)) {
    const probe = spawnSync(bundled, ['version'], {
      encoding: 'utf8',
      timeout: 10000,
      windowsHide: true,
    })
    if (probe.status === 0) return bundled
    throw new Error(
      `Blood Browser at ${bundled} failed to run: ${(probe.stderr || probe.stdout || probe.error?.message || '').trim()}`,
    )
  }
  const probe = spawnSync('blood-browser', ['version'], {
    encoding: 'utf8',
    timeout: 10000,
    windowsHide: true,
  })
  if (probe.status === 0) return 'blood-browser'
  throw new Error(
    `Blood Browser CLI was not found${probe.error ? ` (${probe.error.message})` : ''}.\n${INSTALL_HINT}`,
  )
}

function freePort() {
  return new Promise((resolvePort, reject) => {
    const server = createServer()
    server.unref()
    server.once('error', reject)
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address()
      server.close((error) => (error ? reject(error) : resolvePort(port)))
    })
  })
}

async function waitForCdp(child, port, logs) {
  const url = `http://127.0.0.1:${port}/json/version`
  const deadline = Date.now() + START_TIMEOUT_MS
  while (Date.now() < deadline) {
    if (child.pid == null || child.exitCode !== null) {
      throw new Error(
        `Blood Browser exited before its CDP server was ready (exit ${child.exitCode}).\n${logs()}`,
      )
    }
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(1500) })
      if (response.ok) return `http://127.0.0.1:${port}`
    } catch {
      // Not listening yet; keep polling until the deadline.
    }
    await sleep(150)
  }
  throw new Error(
    `Blood Browser CDP server did not start on port ${port} within ${START_TIMEOUT_MS}ms.\n${logs()}`,
  )
}

/**
 * Connect to Blood Browser and return `{ browser, cdpUrl, managed, close }`.
 * Always await `close()` in a finally block: it disconnects and stops the
 * server this helper spawned (an external server is left running).
 */
export async function launchBloodBrowser() {
  let child = null
  let browser = null
  let logs = ''
  let closing = null
  let exitHook = null

  const collect = (chunk) => {
    logs = (logs + chunk.toString()).slice(-6000)
  }

  const killChild = () => {
    if (!child || child.exitCode !== null) return
    if (IS_WINDOWS) {
      // wsl.exe is the Windows-side parent; /t takes its helper processes too.
      spawnSync('taskkill', ['/pid', String(child.pid), '/t', '/f'], {
        stdio: 'ignore',
        windowsHide: true,
      })
    } else {
      child.kill('SIGTERM')
    }
  }

  async function close() {
    if (closing) return closing
    closing = (async () => {
      if (browser) {
        try {
          await browser.close()
        } catch {
          // The connection may already be gone after a failed run.
        }
      }
      if (child && child.exitCode === null) {
        killChild()
        for (let i = 0; i < 40 && child.exitCode === null; i += 1) await sleep(50)
        if (child.exitCode === null) {
          try {
            child.kill('SIGKILL')
          } catch {
            // Already gone.
          }
        }
      }
      if (exitHook) process.off('exit', exitHook)
    })()
    return closing
  }

  try {
    const externalUrl = process.env.BLOOD_BROWSER_CDP_URL
    if (externalUrl) {
      browser = await chromium.connectOverCDP(externalUrl)
      return { browser, cdpUrl: externalUrl, managed: false, close }
    }

    const port = await freePort()
    let command
    let args
    if (IS_WINDOWS) {
      const wslBin = resolveWslBinary()
      command = 'wsl.exe'
      args = [
        ...wslArgs(),
        '--exec',
        wslBin,
        'serve',
        '--cdp',
        '--port',
        String(port),
        `--page-memory-mb=${PAGE_MEMORY_MB}`,
      ]
    } else {
      const bin = resolveLocalBinary()
      command = bin
      args = ['serve', '--cdp', '--port', String(port), `--page-memory-mb=${PAGE_MEMORY_MB}`]
    }

    child = spawn(command, args, {
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    })
    child.stdout.on('data', collect)
    child.stderr.on('data', collect)
    child.once('error', (error) => {
      logs += `\nspawn error: ${error.message}`
    })
    exitHook = killChild
    process.once('exit', exitHook)

    const cdpUrl = await waitForCdp(child, port, () => logs)
    try {
      browser = await chromium.connectOverCDP(cdpUrl)
    } catch (error) {
      throw new Error(
        `Playwright could not connect to Blood Browser at ${cdpUrl}: ${error.message}\n${logs}`,
      )
    }
    return { browser, cdpUrl, managed: true, close }
  } catch (error) {
    await close()
    if (error instanceof Error && logs && !error.message.includes(logs.trim())) {
      error.message = `${error.message}\n${logs}`
    }
    throw error
  }
}
