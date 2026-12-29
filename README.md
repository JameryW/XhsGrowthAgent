# Personal Growth OS

**The AI-era personal growth operating system.** Capture what you learn, distill your own thinking, adapt one canonical idea natively across 8 mainstream channels — Xiaohongshu, X, Hongguo Short Drama, Douyin, Bilibili, Zhihu, Weibo and WeChat Official Account — grow trusted reader relationships, and compound what matters with a deterministic kernel, human approval, and portable data sovereignty.

[English](./README.md) | [简体中文](./README.zh-CN.md)

[![Live showcase](https://img.shields.io/badge/live-showcase-df463d)](https://pgos.jameryw.dev/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab)](./pyproject.toml)
[![Vue 3](https://img.shields.io/badge/frontend-Vue%203-42b883)](./frontend/package.json)
[![License](https://img.shields.io/badge/license-MIT-22c55e)](./LICENSE)

> Formerly **XHS Growth Agent / 小红书增长引擎**. The repository is now [`JameryW/PersonalGrowthOS`](https://github.com/JameryW/PersonalGrowthOS); the product has grown from a single-platform content workflow into a cross-channel operating system for personal cognition, expression, audience relationships, and compounding growth.

![Personal Growth OS — the AI-era personal growth operating system](./docs/assets/brand/personal-growth-os-banner.svg)

## Why Personal Growth OS

Most creator tools optimize one platform feed at a time. Your thinking is scattered across notes and chats, your best ideas are rewritten from scratch for every channel, your audience relationships live inside someone else's algorithm, and the data you create is not yours to carry.

Personal Growth OS takes the opposite position: **the person is the root, channels are adapters, and growth is something you own.**

It connects six planes into one sovereign loop:

```text
Capture → Distill → Evidence → CanonicalAsset → Native multi-channel
   ↑                                                   ↓
Adaptive learning ← 4D Scorecard ← Compounding ← Audience & Digital Twin
```

The loop only learns when you approve it. External material is never silently promoted into your beliefs, every publish or outreach action crosses a human boundary, and your archive can leave with you.

## Six growth planes

| Plane | What it does | Core building blocks |
| --- | --- | --- |
| **1 · Sovereign Personal Core** | Turns inputs into durable personal judgement instead of disposable notes. | `PersonalIdentity`, Capture Inbox, deterministic distillation, knowledge cards, read-only `EvidenceProposal`s, append-only `PersonalModel` revisions, human-approved `proposal_adoption`, capture → `CanonicalAsset` |
| **2 · Multi-Channel Studio** | Lets one canonical idea become native work on each channel rather than a copy-paste cross-post. | Channel plugin SPI, write-isolated derived artifacts, 8 primary mainstream channels (`x`, `xhs`, `hongguo`, `douyin`, `bilibili`, `zhihu`, `weibo`, `wechat_mp`) each with a dedicated platform mark, plus 8 compatibility adapters for advanced local-export/knowledge workflows |
| **3 · Audience & Digital Twin** | Turns one-off attention into trusted relationships and a grounded public voice. | `RelationshipMemory`, `ActionIntent` with pending human confirmation, grounded Digital Twin answers with evidence citations or honest refusal |
| **4 · Trusted Execution Kernel** | Makes automation safe to leave running. | LangGraph checkpoints as the single recovery authority, deterministic scheduler (`PUBLISH`, `PERIODIC_REVIEW`, `CAPTURE_DIGEST`, `METRICS_SYNC`), lease expiry and takeover, quota pause/retry, shared `EffectLedger`, approved-only scheduling, automatic `UNKNOWN` reconciliation |
| **5 · Compounding Learning** | Measures what compounds instead of what merely goes viral. | 4D Growth Scorecard with honest empty states, latest-per-channel synced metrics, periodic reviews, offline 4-gate evaluation, explicit opt-in `GrowthBudgetPolicy` Adaptive Harness variant |
| **6 · Data Sovereignty & Open Ecosystem** | Keeps your growth portable and open to other AI tools. | SHA-256 verified Portable Archive export and incremental idempotent restore, channel/person erasure, 9-tool MCP Server, native JSON-RPC and SSE transports, outbound MCP client sandbox, trusted service-token owner delegation |

### Multi-channel matrix

One read-only `CanonicalAsset` fans out into platform-native drafts through the same compliance, human-approval, and `EffectLedger` boundaries. Live publishing is only claimed where a real connector exists:

| Channel | Native adaptation | Delivery path |
| --- | --- | --- |
| **X (Twitter)** | 280-weighted-character thread (CJK/emoji = 2, URL = 23), reply chaining | **X API v2 live publish** with an OAuth 2.0 user-context token (`X_OAUTH2_ACCESS_TOKEN` or binding `access_token_env`); local export fallback |
| **Xiaohongshu** | ≤20-character headline, carousel note, tags | Existing human-gated CreatorAgent / ToolGateway browser workflow; generic adapter dry-run |
| **Hongguo Short Drama (红果短剧)** | 9:16 vertical production kit: episode hooks and cliffhangers, 90-second target, 100+ character synopsis, AI-disclosure and upload checklist | Local Markdown + JSON digest bundle for manual upload to the Hongguo creator platform |
| **Douyin** | 9:16 short-video script with scene timings, caption, cover text, hashtags | Local export bundle |
| **Bilibili** | ≤80-character title, chapters with timestamps, description, script, tags | Local export bundle |
| **Zhihu** | Question, conclusion-first long-form answer, argument outline, boundaries, topics | Local export bundle |
| **Weibo** | Microblog with native `#topic#` markers and ≤2000-character sections | Local export bundle |
| **WeChat Official Account** | Native article headers and digest layout | Format package |

The eight mainstream channels are the focus of the public Showcase, README and primary bind picker, each with its own platform mark. All 16 registered adapters remain available through `GET /api/channels/adapters`: the eight compatibility adapters (`own_site`, `newsletter`, `jike`, `podcast`, `video`, `notion`, `obsidian`, `github`) are kept for existing bindings, local exports and knowledge workflows, but are no longer part of the public channel matrix. X bindings can choose live API v2 publishing or local export; the five newer editorial platforms (Hongguo Short Drama, Douyin, Bilibili, Zhihu, and Weibo) deliberately export local bundles because this repository does not hold public write credentials for them.

### The 4D Growth Scorecard

| Dimension | Weight | What it asks |
| --- | ---: | --- |
| Cognitive compounding | 30% | Is captured knowledge becoming distilled, adopted judgement? |
| Cross-channel reach | 25% | Is one canonical idea reaching the right channels with real metrics? |
| Relationship trust | 25% | Are reader relationships and confirmed interactions deepening? |
| Personal leverage ROI | 20% | Is the system producing more leverage with less repeated effort? |

A dimension with no backing observations reports `has_data=false` and an empty reason — never a fabricated score. When no dimension has data, the composite score is `null`. Channel metrics are read from the newest snapshot per channel, so historical syncs cannot inflate results.

### What the kernel guarantees

- **Deterministic where it matters.** Scheduling, policy decisions, effects, scorecard arithmetic, archive verification, and publication gates are deterministic code, not model judgement.
- **Human approval is a boundary.** `PersonalModel` only learns through append-only revisions from approved evidence; publish and outreach actions stop at an explicit human decision.
- **External input is treated as untrusted.** Captures from web/RSS/MCP sources are marked `external_document` with `verified=false`; knowledge-vault imports are hash-deduplicated and remain unverified evidence until adopted.
- **Side effects have receipts.** Publishing runs through policy checks, pre-claim in the shared `EffectLedger`, and reconciliation; an `UNKNOWN` outcome is never mistaken for failure.
- **You can leave.** Export a checksum-verified archive, preview a restore without writing, restore incrementally, or erase by channel or person.

## Product tour and live surfaces

- **Public Showcase:** [https://pgos.jameryw.dev/](https://pgos.jameryw.dev/) — no login required. Explore the upgraded hero narrative, the **six growth planes**, the **8-channel mainstream matrix with platform marks**, a **five-panel workspace gallery** (dashboard, review, analytics, channel governance and history, captured with fictional demo data), the interactive six-stage workflow theatre, illustrated creation modes, approved public cases, process replays, and **six expandable showcase samples** with native deliverables across X, Hongguo Short Drama, Douyin, Bilibili, Zhihu and Weibo.
- **Sample Workflow Replay:** [https://pgos.jameryw.dev/replay/case_c35a6559d23fd17cd832?from=%2F](https://pgos.jameryw.dev/replay/case_c35a6559d23fd17cd832?from=%2F)
- **Signed-in workspace:** start at `/start` and continue into `/brain`, `/audience`, `/analytics`, `/review`, `/settings`, and `/tui`.

The public page is the product introduction; private accounts, drafts, metrics, provider keys, and publishing controls remain behind authentication and local configuration.

## Surfaces

### Web cockpit

| Surface | Route | Purpose |
| --- | --- | --- |
| Public Showcase | `/` | Product narrative, six growth planes, workflow tour, approved cases |
| Public Replay | `/replay/:publicId` | Inspect the evidence chain and decisions behind an approved public case |
| Start / Today | `/start` | Start creation or follow today's personal pulse |
| Identity & Brain | `/brain` | PersonalModel, revisions, Capture Inbox, evidence proposals, adoption |
| Audience & Digital Twin | `/audience` | Relationship memory, grounded questions, ActionIntent confirmation |
| Multi-Channel Studio & Review | `/review` | Canonical assets, channel variants, human review and publish gates |
| Compounding Analytics | `/analytics` | 4D Growth Scorecard, synced channel metrics, trends, periodic reviews |
| Evaluation | `/evaluation` | Offline eval gate, workflow quality, review archives |
| Settings | `/settings` | Identity, channel bindings, erasure, archive restore, MCP, safety gates |
| Terminal workspace | `/tui` | Agent-style free creation with draft, evaluation, and analytics shortcuts |

Supporting routes include `/dashboard/:threadId?`, `/history`, `/help`, and `/login`.

### CLI (`pgos`)

The primary command is `pgos`. The legacy `xhs-growth` command remains installed as a compatible alias.

```bash
# Start the API/web server and inspect configuration
pgos serve --port 8000
pgos config
pgos version

# Run the content workflow
pgos run --dry-run
pgos run --account-id my_account --phase scouting

# Capture an idea, then inspect the personal growth cockpit
pgos capture "输入决定输出质量；只收藏不蒸馏没有复利。" --source url --tags growth,ai --owner local --distill
pgos scorecard --owner local --period-days 30 --json
pgos reviews --owner local
pgos generate-review --owner local --period-days 7
pgos adaptive-harness

# Portable data: export, preview a restore, then apply explicitly
pgos archive-export --owner local -o archive.json
pgos archive-restore archive.json --owner local
pgos archive-restore archive.json --owner local --apply
```

### oh-my-pi terminal extension

The `xhsagent-ext` extension keeps its name for compatibility and exposes the operating system inside the terminal agent:

- workflow tools plus `/xhs` and `/xhs-review`;
- capture tools plus `/xhs-capture`;
- growth cockpit tools: `xhs_growth_scorecard`, `xhs_growth_reviews`, `xhs_growth_generate_review`, `xhs_adaptive_harness`;
- the `/xhs-growth` command.

Calls use the shared API client and support `XHS_SERVICE_TOKEN` plus the `XHS_OWNER_USER_ID` owner-delegation header.

### MCP gateway

The MCP Server exposes **9 tools: 7 read-only + 2 intent-level**. It never writes directly to `PersonalModel`.

- Read: `get_personal_model`, `search_evidence`, `list_canonical_assets`, `ask_digital_twin`, `list_captures`, `get_growth_scorecard`, `list_periodic_reviews`.
- Intent: `submit_capture`, `propose_action_intent` (returns a pending-confirmation intent, not a side effect).

Transports: `POST /api/mcp` (JSON-RPC 2.0) and `GET /api/mcp/sse` + `POST /api/mcp/messages`. Outbound MCP servers are allowlisted through `XHS_MCP_SERVERS_JSON` and run with untrusted-input boundaries.

## Architecture

```text
┌─────────────────────────────────────────────────────────────────────┐
│ Public Showcase · Web Cockpit · CLI (pgos) · omp TUI · MCP / REST   │
├─────────────────────────────────────────────────────────────────────┤
│ Personal Growth Kernel                                             │
│ PersonalIdentity · Capture Inbox · Evidence · PersonalModel        │
│ CanonicalAsset · Channel plugins · Audience · Digital Twin         │
│ Deterministic Scheduler · EffectLedger · Scorecard · Archive       │
├─────────────────────────────────────────────────────────────────────┤
│ LangGraph content workflow + deterministic policy/human gates      │
│ Trend → Strategy → Copy/Visual → Review → Evaluation → Publish      │
├─────────────────────────────────────────────────────────────────────┤
│ Persistence: SQLite/in-memory (dev) · PostgreSQL + Redis (prod)     │
└─────────────────────────────────────────────────────────────────────┘
```

**Runtime stack**

- **Backend:** Python 3.11+, FastAPI, LangGraph, Pydantic, Typer, Uvicorn. The API title is `Personal Growth OS` and the package distribution is `personal-growth-os`.
- **Frontend:** Vue 3, Vite, Pinia, Vue Router, Tailwind CSS, `vue-i18n`, ECharts, xterm.js, with a bilingual Chinese/English interface and light/dark plus selectable palette themes.
- **Persistence:** SQLite or in-memory checkpoints for development; PostgreSQL and Redis for production. Workflow trace events live in `workflow_events`; durable scheduling lives in execution leases rather than the checkpoint.
- **Automation:** Playwright with per-account browser sessions for channels that need a real browser; deterministic adapters for own-site, newsletter, local knowledge bundles, and more.
- **Optional integrations:** Ripple CAS for content spread prediction; hy-memory for optional long-term memory; external MCP servers for outbound tool access.

**Design guarantees:** the LangGraph checkpoint is the recovery authority; deterministic kernel layers own state, context, tools, scheduling, policy, and decisions; long content stays in artifact stores; API/data schemas and env-var prefixes remain compatible with the former name.

Design documents: [architecture conventions](./docs/architecture-conventions.md) · [personal growth roadmap](./docs/personal-growth-engine-roadmap.md) · [creator agent](./docs/creator-agent.md) · [execution plane](./docs/execution-plane.md) · [API reference](./docs/api-reference.md) · [security](./docs/security.md) · [configuration](./docs/configuration.md) · [ADR-0028: product and repository repositioning](./docs/adr/0028-product-and-repository-repositioning.md).

## Quick start

```bash
git clone https://github.com/JameryW/PersonalGrowthOS.git
cd PersonalGrowthOS

python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS / Linux:     source .venv/bin/activate
pip install -e ".[dev,browser]"
playwright install

cp .env.example .env
```

Configure at least one LLM provider route in `.env` (for example `MAGPIE_API_KEY` / `MAGPIE_BASE_URL`, or the provider keys your deployment uses), then start the server:

```bash
pgos serve --port 8000
```

Open `http://127.0.0.1:8000` for the web app and `http://127.0.0.1:8000/docs` for the OpenAPI explorer.

Frontend development:

```bash
cd frontend
npm install
npm run dev
```

Common checks:

```bash
# Backend
.venv/Scripts/python.exe -m pytest -q --ignore=tests/acceptance
.venv/Scripts/python.exe -m ruff check backend tests scripts
.venv/Scripts/python.exe -m ruff format --check backend tests scripts

# Frontend
cd frontend
npm run type-check
npm run i18n:check
npm run test:run
npm run build

# omp extension
cd ../backend/omp/extensions/xhsagent-ext
npx tsc --noEmit
```

### Key environment variables

| Variable | Purpose |
| --- | --- |
| `MAGPIE_API_KEY`, `MAGPIE_BASE_URL` | LLM gateway used by the default model route |
| `POSTGRES_URI`, `REDIS_URI` | Production persistence and coordination |
| `XHS_PUBLIC_ID_SECRET` | Optional HMAC secret for stable public case ids |
| `XHS_SERVICE_TOKEN`, `XHS_OWNER_USER_ID` | Trusted service-to-service authentication and owner delegation for omp/MCP callers |
| `XHS_SCHEDULER_TICK_SECONDS` | Scheduler loop interval; `<= 0` disables the background loop |
| `XHS_MCP_SERVERS_JSON` | Allowlisted outbound MCP server configuration |
| `XHS_HARNESS_POLICY`, `XHS_ADAPTIVE_HARNESS` | Optional harness policy injection and explicit Adaptive Harness opt-in |
| `X_OAUTH2_ACCESS_TOKEN` | X API v2 OAuth 2.0 user-context token for live thread publishing (`tweet.read` + `tweet.write`); an app-only bearer token cannot post |
| `X_API_BASE_URL` | Optional X API v2 base URL override (default `https://api.x.com/2`) |
| `RIPPLE_BASE_URL`, `RIPPLE_API_TOKEN` | Optional Ripple CAS prediction engine |

See [docs/configuration.md](./docs/configuration.md) and [.env.example](./.env.example) for the complete reference.

## Compatibility and migration

The repository and product were renamed without breaking the running system:

- **GitHub:** `JameryW/XhsGrowthAgent` → [`JameryW/PersonalGrowthOS`](https://github.com/JameryW/PersonalGrowthOS); old links redirect.
- **Product:** XHS Growth Agent / 小红书增长引擎 → **Personal Growth OS / 个人增长操作系统**.
- **Python package:** `xhs-growth-engine` → `personal-growth-os`.
- **Frontend package:** `xhs-growth-frontend` → `personal-growth-os-frontend`.
- **CLI:** primary entry point `pgos`; `xhs-growth` remains a working alias for every command.
- **Stable internal contracts:** existing API routes and response envelopes, database schemas, archive formats, `XHS_*` environment variables, `xhs_*` MCP/omp tool names, and the `xhsagent-ext` extension directory keep working.
- **Public domain:** the primary domain is [pgos.jameryw.dev](https://pgos.jameryw.dev/); the legacy [xhs.jameryw.dev](https://xhs.jameryw.dev/) permanently redirects (301) to the new domain while preserving paths and query strings.

Existing data does not require a migration. The local checkout directory name is not significant and may remain unchanged.

## Contributing and license

Contributions are welcome — see [CONTRIBUTING.md](./CONTRIBUTING.md). For contribution workflow, testing, and architecture expectations, start with [docs/testing-guide.md](./docs/testing-guide.md) and [docs/architecture-conventions.md](./docs/architecture-conventions.md).

MIT License — see [LICENSE](./LICENSE).
