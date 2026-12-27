# XHS Growth Agent

AI-assisted content operations for Xiaohongshu (小红书 / RedNote), built as a Kernel-centric multi-agent runtime with a human approval boundary. LangGraph executes the task graph; system responsibilities (state, context, tools, scheduling, decisions) live in deterministic kernel layers underneath.

[English](./README.md) | [简体中文](./README.zh-CN.md)

[![Live showcase](https://img.shields.io/badge/live-showcase-df463d)](https://xhs.jameryw.dev/)
[![License](https://img.shields.io/badge/license-MIT-22c55e)](./LICENSE)

> From trend discovery to a reviewable, publish-ready note — with the evidence, decisions, and outputs kept visible.

## Why it exists

XHS Growth Agent turns a growth brief into a repeatable content workflow. It combines research, positioning, copywriting, visual direction, quality checks, publishing, analytics, and engagement into one resumable run instead of a collection of disconnected prompts.

The product is designed for creators, operators, and teams who need to:

- turn a trend or brief into a clear content angle;
- produce a complete note package — title, body, hashtags, and visual direction;
- keep a person in control before anything is published;
- compare workflow history and performance across accounts; and
- reuse the same workflow from the web UI, CLI, API, or terminal extension.

## Live product showcase

The public deployment has two read-only surfaces for inspecting the product before signing in:

- [Open the public Showcase](https://xhs.jameryw.dev/) — browse approved sample cases and their final outputs.
- [Open the sample Workflow Replay](https://xhs.jameryw.dev/replay/case_c35a6559d23fd17cd832?from=%2F) — step through the evidence chain from trend discovery to content review.

The `Start creating` entry point is an authenticated workspace. The public pages demonstrate the product and its outputs; creating, running, reviewing, or publishing your own workflow requires login and configured credentials.

Both public surfaces and the signed-in workspace now share the **Harbor & Honey** Atelier palette: sea-salt porcelain paper, crisp harbor-blue actions and soft blue / sea-glass / honey light in light mode, and clear harbor-blue surfaces with sky-blue highlights and honey-gold secondary actions in dark mode. Fine ink text and serif display typography lead; warm terracotta is reserved for alerts. The public Showcase layers four drifting translucent color fields (coral, saffron, teal, plum), a slowly moving fine grain and faint **static** concentric contour rings beneath its cards; the signed-in Start page brings the same four-color ambient drift onto its workspace canvas. Motion remains part of the language — editorial entrance reveals, calm ambient drift, capability-strip marquee, button sheen, card elevation, and pointer spotlighting — implemented with compositor-friendly `transform` / `opacity` animation that pauses decorative loops offscreen and degrades cleanly under `prefers-reduced-motion`. The interface switches between Simplified Chinese and English on every route, including public pages and the terminal workspace. The interface now uses a bespoke **Harbor Glyphs** icon system and a new twin-sail Harbor Mark (including the favicon), replacing the generic rocket/book placeholders. Four complete palettes are selectable live from the palette button in every header: Harbor Blue · Honey Gold (default), Cedar Green · Apricot, Camellia Red · Champagne, and Obsidian Teal · Mint. Each works in light and dark, is saved per device and follows the same bilingual interface. See the [frontend README](./frontend/README.md) for tokens, motion rules, locale coverage, and measured performance.

### Product tour at a glance

<p align="center">
  <img src="docs/assets/readme/product-tour-overview.png" alt="Four-panel XHS Growth Agent product tour covering Showcase, Workflow Replay, Start Creating, and Analytics" width="100%">
</p>

| Area | Live entry | Access | Demonstrates |
| --- | --- | --- | --- |
| Public Showcase | [`/`](https://xhs.jameryw.dev/) | No login | Explore a six-stage interactive workflow tour, three illustrated creation modes and a public reading guide; browse approved cases and inspect final outputs. |
| Workflow Replay | [`/replay/:caseId`](https://xhs.jameryw.dev/replay/case_c35a6559d23fd17cd832?from=%2F) | No login | Follow the evidence chain from trend discovery to review. |
| Start Creating | `/start` | Login required | Choose a path, set the account and goal, then enter the matching workspace. |
| Analytics | `/analytics` | Login required | Switch account scope, filter time windows, and inspect growth insights. |

Start with the overview, then use the detailed panels to inspect each surface. Every image uses a complete feature region with an explicit boundary, so the README stays readable at a glance.

### Showcase landing page

<p align="center">
  <img src="docs/assets/readme/live-home.png" alt="Framed Public XHS Growth Agent Showcase hero panel" width="100%">
</p>

*Captured from the live public deployment on 2026-12-27 in its default dark theme. The homepage offers only a dark/light toggle (no follow-system state), pairs the editorial serif hero and pearl-blush dossier card with the aurora-ink atmosphere, switches between Chinese and English from the header, and pauses the capability rail on hover/offscreen.*

Below the hero, the Showcase is also a product tour in its own right:

1. **Interactive workflow theatre** — six tabs (Trend scouting, Strategy & planning, Copy & visual co-creation, Human review, Publishing with a trail, Analytics that feed back) reveal the key input, stage output and human decision for each phase. Click or use arrow / Home / End keys; each stage carries its own accent colour.
2. **Three creation modes, illustrated** — Trend discovery, Brand brief and Free creation each have a CSS-drawn miniature (pulsing signal bars, a checked brief sheet, an agent terminal with a blinking cursor), with visible tags for what that path delivers.
3. **Public reading guide** — four expandable answers explain where public cases come from, what a process replay shows, what guests can explore, and why a case is not a promise of typical results.

The landing page keeps its dark/light binary control, and all new copy is available in Chinese and English. The **Feature tour** and **Featured cases** links in the desktop nav jump straight to the expanded content.

<p align="center">
  <img src="docs/assets/readme/showcase-workflow-tour.png" alt="Six-stage interactive workflow feature tour on the live Showcase" width="100%">
</p>

*Live Showcase: six stage tabs with per-stage accent colours, keyboard support and input / output / human-decision cards.*

<p align="center">
  <img src="docs/assets/readme/showcase-feature-gallery.png" alt="Three illustrated creation modes on the live Showcase" width="100%">
</p>

*Live Showcase: Trend discovery, Brand brief and Free creation feature cards with CSS-drawn illustrations and pulsing/typing micro-motion.*

![Four selectable palette schemes, light and dark](./docs/assets/readme/color-schemes.png)

![Harbor Glyphs custom icon set and twin-sail brand mark](./docs/assets/readme/harbor-icons.png)

### Workflow Replay

<p align="center">
  <img src="docs/assets/readme/live-replay.png" alt="Framed Public XHS Growth Agent Workflow Replay introduction panel" width="100%">
</p>

*Captured from the live public deployment on 2026-12-27 in the dark theme. The replay keeps key decisions and generated outputs inspectable in the same pearl-ivory / aubergine-ink Atelier language, with language and theme controls in the header.*

The public sample demonstrates:

1. Trend discovery and audience insight.
2. Strategy planning and topic positioning.
3. Content creation with a title, long-form body, and visual direction.
4. Content review with key takeaways, hashtags, image count, and a color palette.

### Authenticated workspace feature panels

The signed-in workspace adds account-scoped creation and growth operations on top of the public case viewer. The workspace panels below are captured on 2026-12-27 with deterministic local QA fixtures, starting from the homepage's default dark theme — account names, KPI values, posts, and drafts are fictional sample data, and no private workspace data is shipped. Each image shows a complete Atelier interface region in its current visual language.

<p align="center">
  <img src="docs/assets/readme/authenticated-create.png" alt="Framed redacted authenticated Start Creating panel showing three creation modes and quick entry points" width="100%">
</p>

*Start Creating: choose Trend Discovery, Commercial Brief, or Free Creation. Selecting Free Creation reveals the guided goal composer before entering the Agent workspace.*

<p align="center">
  <img src="docs/assets/readme/authenticated-analytics.png" alt="Framed redacted authenticated Analytics panels showing account scope, time filters, KPI cards, and growth insights" width="100%">
</p>

*Analytics: switch account scope, select a time window, inspect KPI cards and growth insights, and continue into topic, chart, post-level, and CSV-export views.*

### Free Creation path

Free Creation now starts with a guided hand-off instead of dropping the user into an empty terminal:

1. Choose the target XHS account on Start Creating.
2. Describe a goal, rough idea, or existing draft, or fill the field from an example prompt.
3. Enter the Agent workspace with that goal prefilled in the editable prompt. Nothing is sent until the user confirms.
4. Continue the account-scoped loop through conversation, `/drafts`, `/evaluate`, `/analytics`, revision, and publishing.

The goal and account selection travel together, so free-mode drafts and follow-up insights stay attached to the creator account the user chose.

After publishing, `/analytics <id>` saves an engagement snapshot onto the draft — the latest views/likes/collects stay visible in `/draft <id>` and in the History page's Free drafts tab without re-fetching from XHS. Repeated fetches build a small trend series (last 10 captures); the draft detail card and the History badge both show how views moved since the previous check.

### Authenticated workspace tour

After sign-in, the workspace is account-scoped and covers creation, review, analytics, and account operations:

| Surface | What you can do |
| --- | --- |
| Start Creating | Choose Trend Discovery, Commercial Brief, or Free Creation; select an account; and, for Free Creation, carry an editable goal into the Agent workspace. |
| Dashboard | Follow a live workflow, inspect phase outputs, recover the next action, and resume an interrupted run. |
| Review | Compare the generated note package, submit approval/rejection/revision feedback, and keep the publish boundary explicit. |
| Analytics | Switch accounts, choose 24-hour/7-day/30-day windows, inspect KPI cards, growth insights, hot topics, charts, post-level tables, and export CSV. |
| Evaluation | Review post-publish performance, RQGM content-review trends, sample confidence, quality dimensions, and evaluated workflows. |
| History | Browse account-scoped workflow history, switch between accounts without changing workspace context, and resume or replay prior runs. |
| Settings | Manage console users, XHS accounts, QR/browser login state, creator-center data binding, global model/Ripple/vector configuration, and public-page experience monitoring. |
| Help Center | Read FAQs, open keyboard shortcuts, and submit product feedback. |

The inventory above reflects the signed-in workspace verified against the current routes and fixture-backed visual QA on 2026-12-26. Account names, private metrics, post text, and workflow records vary by deployment and are intentionally not checked into this repository; the public Showcase/Replay images are live captures and the workspace panels above use local fixtures as shareable evidence assets.

### From input to output

With the relevant integrations enabled, a run moves from the following inputs through workspace steps to inspectable outputs:

| Input or signal | Workspace step | Output to inspect |
| --- | --- | --- |
| Free Creation goal | Start Creating → Agent workspace | Editable prompt, selected account, and an explicit send decision |
| Trend or growth brief | Start Creating | Account, topic, vertical, and readiness state |
| Research signals | Trend Scout + Content Strategist | Evidence, audience insight, positioning, and timing |
| Draft direction | Copywriter + Visual Designer | Title, body, hashtags, CTA, and visual plan |
| Human decision | Review | Approval, rejection, or revision feedback before publishing |
| Approved package | Quality Evaluation + Publisher | Quality result, publish request, and optional experiment/scheduling hooks |
| Performance feedback | Analytics + Engagement | KPIs, topic patterns, post-level results, and signals for the next run |

## Product capabilities

| Capability | What it does | Where it appears |
| --- | --- | --- |
| Trend scouting | Finds hot topics, keywords, audience signals, and competitor patterns. | Trend Scout, public Replay |
| Content strategy | Converts a trend or brief into an angle, audience, timing, and growth hypothesis. | Content Strategist, Dashboard |
| Copywriting | Generates titles, body copy, hashtags, CTAs, and revision variants. | Copywriter, Review |
| Visual direction | Recommends cover concepts, layouts, palettes, styles, and image prompts from XHS patterns. | Visual Designer, Review |
| Human review | Pauses at a review gate so a person can approve, reject, or request a revision. | Review workspace |
| Quality evaluation | Adds an AI quality check after human approval and routes weak drafts back for revision. | Evaluation, workflow graph |
| Publishing | Connects approved content to the XHS publisher, with A/B variant and scheduling hooks. | Publisher tools, API |
| Analytics | Reads performance, costs, engagement, and content patterns to inform the next run. | Analytics, Analyst |
| Engagement | Supports comment replies and direct-message workflows through the selected account session. | Engagement tools |
| Account operations | Keeps account context, browser sessions, and history scoped to the selected creator account. | Settings, account controls |
| Creator Agent decision core | Turns creator identity, judgement policies, and evidence into reproducible personalized decisions, relationship memory, and reviewable learning signals. | `/api/creator-agent`, [design notes](docs/creator-agent.md) |
| Long-term memory | Optional hy-memory engine that recalls account profile (chat scene) and operational experience (working scene) across sessions, with best-effort write-back from the Analyst; lite (vector-only) or pro (LLM extraction) modes, disabled by default, never breaks the main chain. | Analyst, Content Strategist, [integration notes](docs/hy-memory.md) |

### The end-to-end workflow

```text
Trend / brief
    ↓
Trend Scout → Content Strategist → Copywriter + Visual Designer
                                      ↓
                              Review Gate (human)
                                      ↓
                              Quality Evaluation
                              ↙               ↘
                         Revise              Publish
                                             ↓
                                  Analytics + Engagement
```

Runs are resumable and expose status, intermediate results, review decisions, and performance logs. The review gate is deliberate: the agent can prepare and evaluate content, but the publishing boundary remains visible and controllable. Publishing runs through a deterministic policy engine and human confirmation before the Tool Gateway executes it, and every execution returns an immutable receipt.

**Compliance defaults (safe-by-default):** fake HTTP signing is removed (`signature_unavailable` instead of silent empty results); anti-detect camouflage (stealth / webdriver hide) is hard-deleted; publish eligibility is decided by deterministic per-failure-mode judgers + audit (`publish_eligibility`), not LLM self-scores; `AUTO_APPROVE_LOW_RISK` and `auto_publish` cannot both be on; DMs are inbound-only by default with daily caps; a deterministic lexicon scan runs before the LLM evaluator; commercial brief runs require disclosure confirmation. Details: [docs/security.md](./docs/security.md).

## Web workspace

The Vue 3 frontend is organized around creation, review, growth, and account operations:

| Surface | Route | Purpose |
| --- | --- | --- |
| Public Showcase | `/` | Browse approved cases and inspect final outputs without login. |
| Public Workflow Replay | `/replay/:caseId` | Replay key decisions and evidence for a public case. |
| Start Creating | `/start` | Choose Trend Discovery, Commercial Brief, or Free Creation; configure account/topic/vertical, or carry a Free Creation goal into the Agent workspace. Requires login. |
| Dashboard | `/dashboard/:threadId?` | Follow live status, progress, phase output, recovery, and the next action. |
| Review | `/review/:threadId?` | Preview, approve, reject, or revise content before publishing. |
| Analytics | `/analytics` | Review account-scoped KPIs, time windows, growth insights, hot topics, charts, post tables, and CSV export. |
| Evaluation | `/evaluation` | Inspect post-publish performance, RQGM review trends, sample confidence, and workflow quality results. |
| History | `/history` | Switch account scope, filter, inspect, resume, and replay workflows; `?tab=free-drafts` opens Free drafts with engagement snapshots and a detail drawer. |
| Settings | `/settings?tab=…` | Manage console users, XHS accounts/browser login state, creator-center data, system configuration, public-page experience telemetry, safety gates, ledger maturity, and the read-only acceptance signoff board. |
| Help Center | `/help` | Find FAQs, keyboard shortcuts, onboarding help, and feedback entry points. |
| Free Creation TUI | `/tui?mode=free` | Use a terminal-style creation workspace with draft and help shortcuts. |

The public Showcase and Replay are safe-to-browse entry points. The private workspace, account sessions, provider keys, and publishing actions remain behind authentication and local configuration.

### Frontend experience and performance

- **One Atelier visual language** — `.studio-card`, `.studio-btn`, `.studio-field`, `.studio-chip`, `.studio-eyebrow` and related primitives in `frontend/src/styles/atelier.css` cover public pages, creation, dashboard, review, history, analytics, evaluation, settings, and help. Tailwind's stock color scales and `white`/`black` are remapped onto the pearl/aubergine Atelier scales in `tailwind.config.js`; the legacy dark-mode remap in `main.css` has also been converted to matching equivalents so old child nodes no longer leak navy or indigo blocks in dark mode. `#app` is transparent so the fixed pearl-paper mesh shows above `html/body` while negative z-index keeps it behind content (do not add `isolation` to `.app-shell`, which would trap the mobile tab bar beneath teleported scrims).
- **Paper atmosphere** — Showcase and the signed-in Start page use a pearl-blush ivory / aubergine-ink paper base with four soft animated color fields — coral, saffron, teal and plum — drifting over 22–32 s with modest `translate3d`, opacity and ≤1.04 scale changes; the public canvas also carries a 28 s slow grain translate and faint **static** concentric contour rings (never spinning sunbursts). Inside the dark editorial heroes, a second cluster of four aurora glows (coral + gold + pine + plum, 20–30 s) shifts color across the main panels themselves, and cards carry a fine inset top highlight for tactile depth. On fine-pointer desktops, `v-pointer-glow` adds one rAF-throttled, compositor-translated multi-color pearl that softly follows the cursor within each Hero and fades on leave; coarse pointers, touch and reduced-motion install no listeners. All of it uses `transform` / `opacity` only, adding life and color without saturated brown washes; mobile and reduced-motion keep the four-color static layers but stop all drift and glow loops. Other workspace routes receive a quieter four-field ambient wash behind their cards, plus a tone-coloured header index and pointer-reactive light on Dashboard and creation mode cards; mobile and reduced-motion keep the static wash with no drift.
- **Workspace ambience** — every workspace `PageHeader` carries a soft halo in its own semantic tone that drifts gently over 26 s; the halo pauses offscreen via `v-motion-pause` and stays static on mobile/reduced-motion. The dashboard hero pairs its tone-tinted main aura with a complementary 24 s teal/plum glow, so dense pages inherit colour and motion without adding layers behind their reading content.
- **Homepage theme** — both homepage surfaces (public Showcase `/` and signed-in Start `/start`) offer only dark/light switching and default to dark when no explicit light/dark choice exists; a stored `system` preference is promoted to explicit dark on these routes. Other pages retain the three-state light → dark → system control. The early boot script in `index.html` applies dark before first paint, and the choice persists through `xhs-theme-mode`.
- **Motion system** — hero lines rise in sequence, ambient glow drifts, the Showcase capability rail runs as a seamless transform marquee on desktop (native horizontal scroll on mobile/reduced motion; pauses on hover/offscreen), primary buttons carry a clipped sheen sweep, cards raise with an opacity-faded shadow layer, the Showcase pointer spotlight moves a fixed radial sprite with `translate3d`, below-fold marketing cards use one-shot `v-reveal`, and active workflow nodes pulse. Every continuous effect is `transform`/`opacity`; no large `filter: blur()`, `backdrop-filter`, animated gradients, or box-shadow transitions are used.
- **Motion accessibility** — `v-motion-pause` pauses ambient loops when their owner leaves the viewport; all keyframes have `prefers-reduced-motion: reduce` fallbacks; `v-reveal` skips hidden states, `v-spotlight` stays inert for coarse pointers/reduced motion, and `AnimatedCounter` jumps to its final value.
- **Rendering guardrails** — async Navbar reserves `.app-sidebar-slot` before paint (Home/Dashboard CLS `0`); route chunks load on user intent (TUI is warmed only when Free Creation is chosen); offscreen cards, charts, insights, and `.content-card-surface` use `content-visibility: auto`; decorative motion is kept out of replay's evidence panels.
- **Production-preview measurements (2026-12-26, 1440×1000 headless Chromium, fixture data)**:

| Page | Average scroll | Max hover frame gap | Theme toggle (light→dark / dark→light) | CLS |
| --- | ---: | ---: | ---: | ---: |
| Public Showcase | 165.0 FPS | 18.2 ms | — | 0 |
| Start Creating | 165.0 FPS | 24.1 ms | 31.0 / 15.2 ms | 0 |
| Dashboard | 165.0 FPS | 6.3 ms | 24.3 / 12.2 ms | 0 |
| History | 165.1 FPS | 13.4 ms | 17.0 / 12.2 ms | 0.003 |
| Analytics | 166.1 FPS | 6.7 ms | 37.4 / 23.4 ms | 0.002 |
| Review (complete expanded fixture) | 121.0 FPS | — | 18.2 / 12.2 ms | 0.003 |

  Headless timings vary with host load; repeat samples before calling a regression. Detailed methodology and commands live in the [frontend README](./frontend/README.md).

- **Deployment** — `scripts/deploy.sh deploy` builds the host frontend; for frontend-only changes the existing backend image is reused and `xhs-growth` / `ripple-service` are not restarted (the dist directory is a bind mount read by Nginx). This keeps releases zero-downtime and avoids stale Ripple IP bindings.

## Architecture

### Runtime

- **Backend:** Python 3.11+, FastAPI, LangGraph, Pydantic, Typer, Uvicorn
- **Frontend:** Vue 3, Vite, Pinia, Vue Router, Tailwind CSS (Atelier tokens + remapped palette), vue-i18n, ECharts, xterm.js
- **Persistence:** SQLite/in-memory checkpoints for development; PostgreSQL and Redis for production deployments. Workflow telemetry lives in the `workflow_events` table and durable scheduling in execution leases, not in the checkpoint.
- **Browser automation:** Playwright with per-account browser/CDP session support
- **Optional prediction engine:** Ripple CAS, connected through an HTTP integration
- **Optional long-term memory:** [hy-memory](./docs/hy-memory.md), disabled by default; recalls account profile and operational experience across sessions, and degrades to empty results on engine failure so a run never breaks. Chat-scene facts land in the vector store while working-scene traces land in the SDK's separate coding store — `list_memories` covers the vector store only.

### Kernel layers

LangGraph executes the task graph; the system responsibilities live in deterministic kernel layers underneath:

| Layer | Location | Responsibility |
| --- | --- | --- |
| RuntimeState / Artifact / Event tiers | `backend/state/` | Small bounded checkpoint; large bodies in the artifact store; telemetry in the event store; one hydration seam for all read surfaces |
| Context Compiler | `backend/context/` | recall → rerank → dedup → freshness → token budget → compile; L0–L5 stable prompt layers |
| Tool Runtime | `backend/tools/runtime/` | Agents declare capabilities; timeout, retry, permission, rate limit, error, and tracing enforced at the gateway |
| Durable Scheduler | `backend/db/execution_leases.py`, `backend/api/routes/_takeover.py` | Lease acquire/heartbeat/commit/expiry with safe takeover after restarts |
| Decision / Action | `backend/creator_agent/policy.py`, `backend/agents/nodes/publish_gate.py` | PublishIntent → deterministic policy → human confirm → executor → immutable receipt |

Design notes: [architecture conventions](./docs/architecture-conventions.md), [task-graph planning](./docs/planning.md), [context-compiler baseline](./docs/context-compiler-baseline.md), [tool runtime](./docs/tool-runtime.md), [execution plane](./docs/execution-plane.md), [publish-action protocol](./docs/publish-action-protocol.md), [outcome learning](./docs/outcome-learning.md).

### Agent and tool layers

| Agent | Representative tools | Output |
| --- | --- | --- |
| `trend_scout` | `xhs_trending`, `keyword_monitor`, `competitor_analyzer` | Trend and audience signals |
| `content_strategist` | `topic_scorer`, `timing_optimizer`, `ripple_predict` | Angle, timing, and positioning |
| `copywriter` | `hashtag_researcher`, `title_generator` | Note copy and variants |
| `visual_designer` | `image_prompt_generator`, `layout_recommender` | Cover and visual plan |
| `review_gate` | Human-in-the-loop interrupt | Approval or revision feedback |
| `publisher` | `xhs_publisher`, `ab_test_manager`, `post_scheduler` | Policy-gated publish: intent → deterministic policy → human confirm → gateway execution + immutable receipt |
| `analyst` | `analytics_reader`, `pattern_detector`, `report_generator` | Performance insights |
| `engagement` | `comment_replier`, `dm_handler` | Account engagement actions |

### Model routing

Task-specific routing lets each stage use the provider best suited to the job. Providers are configured through environment variables and can be changed without rewriting the workflow. Current defaults (see `backend/config/models.py`) use MiMo V2.6 Flash for general work and DeepSeek V4 Flash for specialized lightweight tasks and transient-failure backup:

| Task | Default route in the project |
| --- | --- |
| Routing, scouting, strategy, writing, visual planning, analysis, publishing, engagement, content analysis, version generation, brief analysis, shooting plans, evaluation | `mimo-v2.6-flash` |
| Polish (`TaskType.POLISH`), mock generation (`TaskType.MOCK_GEN`), viral matching (`TaskType.VIRAL_MATCHING`) | `deepseek-v4-flash` |

If a MiMo call exhausts retries on a rate-limit, server, network, or timeout error, the router fails over to `deepseek-v4-flash`. Authentication and invalid-request errors do not fail over. Set both `XIAOMIMIMO_API_KEY` and `DEEPSEEK_API_KEY` to enable the primary and backup providers.

## Installation

```bash
git clone https://github.com/JameryW/XhsGrowthAgent.git
cd XhsGrowthAgent

pip install -e ".[dev,browser]"
playwright install
```

Copy the example environment file and add at least one LLM provider key:

```bash
cp .env.example .env
```

### Provider configuration

| Variable | Purpose | Required |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | Anthropic models | At least one provider key |
| `OPENAI_API_KEY` | OpenAI models | At least one provider key |
| `DEEPSEEK_API_KEY` | DeepSeek routing and scouting | Optional if another route is configured |
| `DASHSCOPE_API_KEY` | Alibaba/Qwen publishing route | Optional if another route is configured |
| `RIPPLE_BASE_URL` | Ripple CAS service URL | Optional |
| `RIPPLE_API_TOKEN` | Ripple CAS token | Optional |
| `HYMEMORY_ENABLED` | hy-memory long-term memory engine | Optional (off by default; see [integration notes](docs/hy-memory.md)) |
| `POSTGRES_URI` | Production checkpoint/database connection | Production |
| `REDIS_URI` | Production cache and coordination | Production |

See [docs/configuration.md](./docs/configuration.md) for the full environment reference and [docs/security.md](./docs/security.md) for secret and account-session guidance.

## Quick start

### Run the workflow from the CLI

```bash
# Validate the workflow without calling external APIs
xhs-growth run --dry-run

# Start with a specific account and phase
xhs-growth run --account-id my_account --phase scouting

# Inspect a workflow and resume an interrupted run
xhs-growth status <thread_id>
xhs-growth resume <thread_id>
```

### Start the web/API server

```bash
xhs-growth serve --port 8000
```

For frontend development:

```bash
cd frontend
npm install
npm run dev

# Production build and checks
npm run build
npm run type-check
npm run test:run
npm run i18n:check
```

Fixture-backed visual and performance audits (run against a `vite preview` build):

```bash
node scripts/visual-qa.mjs --base http://127.0.0.1:4174 --pages showcase,home,dashboard,review --themes light,dark --viewport desktop --tag local
node scripts/perf-audit.mjs --base http://127.0.0.1:4174 --tag local --pages showcase,home,dashboard,history,analytics,review
```

### Python API

```python
from backend.graph.builder import compile_graph_dev

graph = await compile_graph_dev()
config = {"configurable": {"thread_id": "demo-thread"}}

result = await graph.ainvoke(
    {"phase": "scouting", "account_id": "my_account"},
    config,
)
```

For HTTP endpoints, request and response examples, review submission, analytics, and health checks, see [docs/api-reference.md](./docs/api-reference.md).

## Ripple CAS integration

The project integrates with the forked [JameryW/Ripple](https://github.com/JameryW/Ripple) service for content-prediction signals. The fork adds provider abstractions, top-level `provider_insights`, per-phase timeouts, and `job.timed_out` events used by this project.

Supported operations include health and ping checks, simulation submission/status, compact logs, output JSON, report generation, event streams, and cancellation.

```bash
git clone https://github.com/JameryW/Ripple.git
cd Ripple
podman build -t ripple-service:local -f deploy/docker/Dockerfile .
podman run -d --name ripple-service \
  -p 127.0.0.1:8080:8080 \
  -e RIPPLE_API_TOKEN=your_token \
  localhost/ripple-service:local

RIPPLE_BASE_URL=http://127.0.0.1:8080
RIPPLE_API_TOKEN=your_token
RIPPLE_ENABLED=true
```

## oh-my-pi extension

The optional [oh-my-pi](https://github.com/can1357/oh-my-pi) extension exposes the workflow from a terminal agent:

```bash
cd backend/omp/extensions/xhsagent-ext
npm install
export XHS_AGENT_API_BASE=http://localhost:8000
```

Use `/xhs [topic]` to start a workflow and `/xhs-review` to review pending content. The extension also provides start, status, pause, resume, cancel, approve, and reject tools.

## Visual recommendation engine

The visual layer uses data-driven recommendations. It extracts patterns from XHS posts, stores scene-level data with expiry, and recommends layouts and styles by content type, compatibility, popularity, palette, and trend score.

Supported scene families include food, travel, fashion, beauty, lifestyle, fitness, and home decor. The recommendation models live in `backend/services/visual_analysis.py` and are consumed by the visual designer workflow through `backend/tools/content/`.

## Testing and development

```bash
# Backend
pytest
ruff check .
ruff format --check .
mypy backend

# Frontend
cd frontend
npm run test:run
npm run type-check
npm run i18n:check
npm run build
```

The hy-memory integration ships 40 unit tests (bridge + agent wiring, off by default — no engine needed) plus a 63-assertion end-to-end functional suite validated against the real hy-memory 2.0.1 SDK; setup and known engine behaviors are covered in the [integration notes](./docs/hy-memory.md).

Further guides:

- [Architecture conventions](./docs/architecture-conventions.md)
- [Task-graph planning](./docs/planning.md)
- [Context-compiler baseline](./docs/context-compiler-baseline.md)
- [Tool runtime](./docs/tool-runtime.md)
- [Outcome learning](./docs/outcome-learning.md)
- [Publish-action protocol](./docs/publish-action-protocol.md)
- [Testing guide](./docs/testing-guide.md)
- [Frontend UX and interaction conventions](./docs/frontend-ux-optimization.md)
- [Frontend README: Atelier design system, motion and performance](./frontend/README.md)
- [Deployment](./docs/deployment.md)
- [Execution plane: leases, takeover, boundary](./docs/execution-plane.md)
- [Agent OS upgrade: gap analysis and roadmap](./docs/agent-os-upgrade-2026q4.md)
- [AI-Era Personal Growth Engine: architecture upgrade roadmap (ZH)](./docs/personal-growth-engine-roadmap.md)
- [Hy-memory integration](./docs/hy-memory.md)
- [Configuration](./docs/configuration.md)
- [API reference](./docs/api-reference.md)
- [Security](./docs/security.md)
- [Contributing](./CONTRIBUTING.md)

## License

MIT License — see [LICENSE](./LICENSE).
