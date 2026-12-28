# Personal Growth OS（个人增长操作系统）

**AI 时代的个人增长操作系统。** 捕获你所学，蒸馏你自己的思考，把一份思想母本原生适配到 **16 个渠道**——从 小红书、X 到 红果短剧、抖音、哔哩哔哩、知乎、微博——经营值得信任的读者关系，并让真正重要的事情产生复利——以确定性内核、人工审批边界与可携带的数据主权为底座。

[English](./README.md) | [简体中文](./README.zh-CN.md)

[![在线产品介绍页](https://img.shields.io/badge/live-showcase-df463d)](https://pgos.jameryw.dev/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab)](./pyproject.toml)
[![Vue 3](https://img.shields.io/badge/frontend-Vue%203-42b883)](./frontend/package.json)
[![License](https://img.shields.io/badge/license-MIT-22c55e)](./LICENSE)

> 前身为 **小红书增长引擎 / XHS Growth Agent**。仓库现已更名为 [`JameryW/PersonalGrowthOS`](https://github.com/JameryW/PersonalGrowthOS)，产品也从单平台内容工作流，升级为覆盖个人认知、跨渠道表达、受众关系与复利增长的跨渠道增长操作系统。

![Personal Growth OS — AI 时代的个人增长操作系统](./docs/assets/brand/personal-growth-os-banner.svg)

## 为什么需要 Personal Growth OS

多数创作者工具一次只为一个平台的信息流服务。你的思考散落在笔记和聊天里，最好的想法每到一个渠道都要重写，读者关系沉淀在别人的算法中，而你创造的数据并不真正属于你。

Personal Growth OS 的立场相反：**个人是根，渠道是适配器，增长由你掌握。**

它把六个平面连接成一个主权闭环：

```text
捕获 → 蒸馏 → 证据 → 思想母本 → 多渠道原生表达
  ↑                                      ↓
自适应学习 ← 四维计分卡 ← 复利沉淀 ← 受众与数字分身
```

这个闭环只在**你批准**时才学习。外部材料不会被悄悄提升为你的信念，每一次发布或触达都要跨过人工闸门，你的档案可以随时带走。

## 六大增长平面

| 平面 | 它解决什么 | 核心构件 |
| --- | --- | --- |
| **1 · 个人主权认知核** | 把输入变成可复用的个人判断，而不是一次性笔记。 | `PersonalIdentity`、Capture Inbox、确定性蒸馏、知识卡、只读 `EvidenceProposal`、只增不改的 `PersonalModel` revision、人工确认的 `proposal_adoption`、捕获 → `CanonicalAsset` |
| **2 · 多渠道工坊** | 让同一份母本在每个渠道成为原生内容，而不是复制粘贴群发。 | 渠道插件 SPI、写隔离的派生 Artifact、16 个已注册渠道插件：`x`、`xhs`、`hongguo`、`douyin`、`bilibili`、`zhihu`、`weibo`、`own_site`、`newsletter`、`wechat_mp`、`jike`、`podcast`、`video`、`notion`、`obsidian`、`github` |
| **3 · 受众与数字分身** | 把一次性注意力变成可积累的信任关系与有据的公共表达。 | `RelationshipMemory`、待人工确认的 `ActionIntent`、带证据引用或诚实拒答的数字分身 |
| **4 · 可信执行内核** | 让自动化可以放心长期运行。 | 以 LangGraph checkpoint 为唯一恢复权威；确定性调度器（`PUBLISH`、`PERIODIC_REVIEW`、`CAPTURE_DIGEST`、`METRICS_SYNC`）、租约过期回收与接管、配额暂停重试、共享 `EffectLedger`、仅批准后可排期发布、`UNKNOWN` 自动对账 |
| **5 · 复利学习闭环** | 衡量真正会积累的东西，而不只是流量。 | 四维 Growth Scorecard 与诚实空态、每渠道最新指标快照、周期复盘、离线四门禁评测、显式 opt-in 的 `GrowthBudgetPolicy` 受控 Adaptive Harness 变体 |
| **6 · 数据主权与开放生态** | 让你的增长可携带，也能连接其他 AI 工具。 | SHA-256 校验的 Portable Archive 导出与增量幂等恢复、按渠道/主体擦除、9 工具 MCP Server、原生 JSON-RPC 与 SSE 传输、出站 MCP Client 沙盒、可信服务令牌 owner 委托 |

### 多渠道矩阵

同一份只读 `CanonicalAsset` 经过统一的合规、人工批准与 `EffectLedger` 边界，派生为各平台原生草稿。只有真实存在连接器的平台才声称线上发布：

| 渠道 | 原生适配 | 交付路径 |
| --- | --- | --- |
| **X（Twitter）** | 280 权重字符线程（CJK/emoji 计 2，URL 计 23），回复串联 | **X API v2 真实发布**：OAuth 2.0 用户上下文令牌（`X_OAUTH2_ACCESS_TOKEN` 或绑定 `access_token_env`）；无令牌可回退本地导出 |
| **小红书** | 20 字内标题、图文笔记、标签 | 既有 CreatorAgent / ToolGateway 人工闸门浏览器工作流；通用适配器演练发布 |
| **红果短剧** | 9:16 竖屏短剧生产包：分集钩子与悬念、单集约 90 秒目标、100 字以上简介、AI 标注与上线核对清单 | 本地 Markdown + JSON 摘要导出包，人工上传红果创作者平台 |
| **抖音** | 9:16 短视频口播脚本、镜头时间、发布文案、封面文字、话题 | 本地导出包 |
| **哔哩哔哩** | 80 字符内标题、章节时间戳、简介、口播脚本、标签 | 本地导出包 |
| **知乎** | 问题、结论先行的长文回答、论证大纲、适用边界、话题 | 本地导出包 |
| **微博** | 原生 `#话题#` 标记、2000 字内分段正文 | 本地导出包 |
| **自有站点 / Newsletter** | Frontmatter Markdown 文章 / 邮件通讯 | 本地导出包 |
| **微信公众号 / 即刻** | 原生文章小标题版式 / 500 字内短洞察 | 格式包 |
| **播客 / 短视频** | 含章节的单集包 / 多镜头分镜脚本 | 本地导出包 |
| **Notion / Obsidian / GitHub** | 知识卡 / Vault 笔记 / 仓库归档笔记 | 本地导出包 + 知识导入 |

全部 16 个适配器可通过 `GET /api/channels/adapters` 查询。X 绑定可选择 X API v2 实发或本地导出；新增的红果短剧、抖音、哔哩哔哩、知乎与微博刻意只做本地导出包，因为本仓库不持有这些平台的公开写凭据。

### 四维 Growth Scorecard

| 维度 | 权重 | 它回答的问题 |
| --- | ---: | --- |
| 认知复利（Cognitive Compounding） | 30% | 捕获的知识是否正在变成被蒸馏、被采纳的个人判断？ |
| 跨端触达（Cross-Channel Reach） | 25% | 一份母本是否到达了合适的渠道并产生真实指标？ |
| 关系信任（Relationship Trust） | 25% | 读者关系与已确认互动是否在加深？ |
| 个人杠杆 ROI（Personal Leverage ROI） | 20% | 系统是否用更少的重复劳动产生更大的杠杆？ |

没有任何数据支撑的维度会返回 `has_data=false` 和空态原因，绝不编造分数；所有维度都没有数据时，综合分为 `null`。渠道指标只取每个渠道的最新快照，历史同步不会重复累计、虚增结果。

### 内核的确定性保证

- **该确定的就绝不让模型猜。** 调度、策略裁决、副作用记录、计分算术、档案校验和发布闸门都由确定性代码负责。
- **人工审批是边界。** `PersonalModel` 只通过经批准证据产生的只增不改 revision 学习；发布与外发触达都停在明确的人工确认之前。
- **外部输入默认不可信。** 来自网页、RSS、MCP 的捕获会被标记为 `external_document` 且 `verified=false`；知识库导入（Notion / Obsidian / GitHub 本地 Markdown）按内容哈希去重，在人工采纳前仍只是未核验证据。
- **副作用有收据。** 发布经过策略检查、共享 `EffectLedger` 预占与对账；`UNKNOWN` 永远不会被当成 `FAILED`。
- **你随时可以离开。** 导出经 SHA-256 校验的可携带档案，先 dry-run 预览再增量幂等恢复，或按渠道/个人彻底擦除。

## 产品导览与在线入口

- **公开产品介绍页（Showcase）：** [https://pgos.jameryw.dev/](https://pgos.jameryw.dev/) — 无需登录。查看全新首页叙事、**六大增长平面**、**16 渠道矩阵**、可交互的六阶段工作流剧场、插画式创作模式、经授权的公开案例与流程回放，以及 **6 个可展开的多渠道原生交付样例**（X、红果短剧、抖音、哔哩哔哩、知乎、微博）。
- **示例工作流回放：** [https://pgos.jameryw.dev/replay/case_c35a6559d23fd17cd832?from=%2F](https://pgos.jameryw.dev/replay/case_c35a6559d23fd17cd832?from=%2F)
- **登录后工作区：** 从 `/start` 出发，进入 `/brain`、`/audience`、`/analytics`、`/review`、`/settings` 与 `/tui`。

公开页承担产品介绍职能；真实账号、草稿、指标、模型密钥与发布控制始终位于登录和本地配置之后。

## 多端入口

### Web 驾驶舱

| 入口 | 路由 | 用途 |
| --- | --- | --- |
| 公开产品介绍页 | `/` | 产品叙事、六大增长平面、工作流剧场、公开案例 |
| 公开流程回放 | `/replay/:publicId` | 查看经授权的公开案例背后的证据链与关键决策 |
| 开始 / 今日脉冲 | `/start` | 发起创作或查看今日个人增长态势 |
| 身份与大脑 | `/brain` | PersonalModel、revision 历史、Capture Inbox、证据提案与人工采纳 |
| 受众与数字分身 | `/audience` | 关系记忆、有据问答、ActionIntent 人工确认 |
| 多渠道工坊与审核 | `/review` | 思想母本、渠道变体、人工审核与发布闸门 |
| 复利分析 | `/analytics` | 四维 Growth Scorecard、同步渠道指标、趋势与周期复盘 |
| 评测 | `/evaluation` | 离线门禁评测、工作流质量与周期复盘存档 |
| 设置与治理 | `/settings` | 身份、渠道绑定、擦除、档案恢复、MCP 与安全门禁 |
| 终端工作区 | `/tui` | 智能体式自由创作，支持草稿、评测与分析快捷指令 |

辅助路由还包括 `/dashboard/:threadId?`、`/history`、`/help` 与 `/login`。

### CLI（`pgos`）

主命令为 `pgos`，同时保留 `xhs-growth` 作为完全兼容的旧别名。

```bash
# 启动 API / Web 服务并检查配置
pgos serve --port 8000
pgos config
pgos version

# 运行内容工作流
pgos run --dry-run
pgos run --account-id my_account --phase scouting

# 捕获一条想法，查看个人增长驾驶舱
pgos capture "输入决定输出质量；只收藏不蒸馏没有复利。" --source url --tags growth,ai --owner local --distill
pgos scorecard --owner local --period-days 30 --json
pgos reviews --owner local
pgos generate-review --owner local --period-days 7
pgos adaptive-harness

# 可携带数据：导出、dry-run 预览、再显式写入
pgos archive-export --owner local -o archive.json
pgos archive-restore archive.json --owner local
pgos archive-restore archive.json --owner local --apply
```

### oh-my-pi 终端扩展

`xhsagent-ext` 目录名为了兼容保持不变，在终端智能体中提供整套增长读面：

- 工作流工具，以及 `/xhs`、`/xhs-review`；
- 捕获工具与 `/xhs-capture`；
- 增长驾驶舱工具：`xhs_growth_scorecard`、`xhs_growth_reviews`、`xhs_growth_generate_review`、`xhs_adaptive_harness`；
- `/xhs-growth` 命令。

调用复用共享 API Client，支持 `XHS_SERVICE_TOKEN` 与 `XHS_OWNER_USER_ID` owner 委托。

### MCP 网关

MCP Server 共暴露 **9 个工具：7 个只读 + 2 个意图级**，绝不直接写入 `PersonalModel`：

- 只读：`get_personal_model`、`search_evidence`、`list_canonical_assets`、`ask_digital_twin`、`list_captures`、`get_growth_scorecard`、`list_periodic_reviews`；
- 意图：`submit_capture`、`propose_action_intent`（只返回待人工确认的意图，不产生副作用）。

传输层提供 `POST /api/mcp`（JSON-RPC 2.0）与 `GET /api/mcp/sse`、`POST /api/mcp/messages`。出站 MCP Server 通过 `XHS_MCP_SERVERS_JSON` 白名单配置，并运行在不可信输入隔离边界内。

## 架构

```text
┌─────────────────────────────────────────────────────────────────────┐
│ 公开 Showcase · Web 驾驶舱 · CLI (pgos) · omp TUI · MCP / REST      │
├─────────────────────────────────────────────────────────────────────┤
│ 个人增长内核                                                        │
│ PersonalIdentity · Capture Inbox · Evidence · PersonalModel        │
│ CanonicalAsset · 渠道插件 · Audience · Digital Twin                 │
│ 确定性调度器 · EffectLedger · Scorecard · Archive                   │
├─────────────────────────────────────────────────────────────────────┤
│ LangGraph 内容工作流 + 确定性策略与人工闸门                         │
│ 趋势 → 策略 → 文案/视觉 → 人工审核 → 质量评测 → 发布                │
├─────────────────────────────────────────────────────────────────────┤
│ 持久化：SQLite / 内存（开发） · PostgreSQL + Redis（生产）          │
└─────────────────────────────────────────────────────────────────────┘
```

- **后端：** Python 3.11+、FastAPI、LangGraph、Pydantic、Typer、Uvicorn；FastAPI 标题为 `Personal Growth OS`，Python 发行包名为 `personal-growth-os`。
- **前端：** Vue 3、Vite、Pinia、Vue Router、Tailwind CSS、`vue-i18n`、ECharts、xterm.js；中英双语界面，支持明暗模式与多套可切换配色。
- **持久化：** 开发环境使用 SQLite 或内存 checkpoint，生产环境使用 PostgreSQL 与 Redis；工作流遥测写入 `workflow_events`，持久化调度状态存于执行租约而不是 checkpoint。
- **自动化：** Playwright 管理按账号隔离的浏览器会话；own-site、newsletter、本地知识包等渠道使用确定性适配器。
- **可选集成：** Ripple CAS 提供内容扩散预测；hy-memory 提供可选长期记忆；外部 MCP Server 提供出站工具能力。

**设计不变量：** LangGraph checkpoint 是唯一恢复权威；状态、上下文、工具、调度、策略与决策由确定性内核层掌握；长内容留在 artifact store；API 与数据结构、`XHS_*` 环境变量前缀、`xhs_*` 工具名与旧版保持兼容。

延伸阅读：[架构规范](./docs/architecture-conventions.md) · [个人增长引擎升级路线图](./docs/personal-growth-engine-roadmap.md) · [Creator Agent 设计](./docs/creator-agent.md) · [执行平面](./docs/execution-plane.md) · [API 参考](./docs/api-reference.md) · [安全](./docs/security.md) · [配置](./docs/configuration.md) · [ADR-0028：产品与仓库定位升级](./docs/adr/0028-product-and-repository-repositioning.md)。

## 快速开始

```bash
git clone https://github.com/JameryW/PersonalGrowthOS.git
cd PersonalGrowthOS

python -m venv .venv
# Windows PowerShell：.\.venv\Scripts\Activate.ps1
# macOS / Linux：     source .venv/bin/activate
pip install -e ".[dev,browser]"
playwright install

cp .env.example .env
```

在 `.env` 中至少配置一条可用的 LLM 路由（例如 `MAGPIE_API_KEY` / `MAGPIE_BASE_URL`，或你的部署所使用的服务商密钥），然后启动：

```bash
pgos serve --port 8000
```

浏览器打开 `http://127.0.0.1:8000` 使用 Web 界面，打开 `http://127.0.0.1:8000/docs` 查看 OpenAPI 文档。

前端开发：

```bash
cd frontend
npm install
npm run dev
```

常用校验：

```bash
# 后端
.venv/Scripts/python.exe -m pytest -q --ignore=tests/acceptance
.venv/Scripts/python.exe -m ruff check backend tests scripts
.venv/Scripts/python.exe -m ruff format --check backend tests scripts

# 前端
cd frontend
npm run type-check
npm run i18n:check
npm run test:run
npm run build

# omp 扩展
cd ../backend/omp/extensions/xhsagent-ext
npx tsc --noEmit
```

### 关键环境变量

| 变量 | 用途 |
| --- | --- |
| `MAGPIE_API_KEY`、`MAGPIE_BASE_URL` | 默认模型路由使用的 LLM 网关 |
| `POSTGRES_URI`、`REDIS_URI` | 生产环境持久化与协调 |
| `XHS_PUBLIC_ID_SECRET` | 可选：用于生成稳定公开案例 ID 的 HMAC 密钥 |
| `XHS_SERVICE_TOKEN`、`XHS_OWNER_USER_ID` | omp / MCP 调用的可信服务认证与 owner 委托 |
| `XHS_SCHEDULER_TICK_SECONDS` | 后台调度循环间隔；`<= 0` 关闭循环 |
| `XHS_MCP_SERVERS_JSON` | 白名单化出站 MCP Server 配置 |
| `XHS_HARNESS_POLICY`、`XHS_ADAPTIVE_HARNESS` | 可选 Harness 策略注入与显式 Adaptive Harness opt-in |
| `X_OAUTH2_ACCESS_TOKEN` | X API v2 OAuth 2.0 用户上下文令牌，用于线程实发（`tweet.read` + `tweet.write`）；app-only bearer 不能发帖 |
| `X_API_BASE_URL` | 可选 X API v2 基址覆盖（默认 `https://api.x.com/2`） |
| `RIPPLE_BASE_URL`、`RIPPLE_API_TOKEN` | 可选 Ripple CAS 预测引擎 |

完整说明见 [docs/configuration.md](./docs/configuration.md) 与 [.env.example](./.env.example)。

## 兼容与迁移

本次更名不破坏现有运行：

- **GitHub 仓库：** `JameryW/XhsGrowthAgent` → [`JameryW/PersonalGrowthOS`](https://github.com/JameryW/PersonalGrowthOS)，旧链接会自动跳转。
- **产品名称：** 小红书增长引擎 / XHS Growth Agent → **Personal Growth OS / 个人增长操作系统**。
- **Python 包：** `xhs-growth-engine` → `personal-growth-os`。
- **前端包：** `xhs-growth-frontend` → `personal-growth-os-frontend`。
- **CLI：** 主入口 `pgos`；`xhs-growth` 保留为所有命令可用的兼容别名。
- **稳定契约：** 既有 API 路由与响应结构、数据库 schema、档案格式、`XHS_*` 环境变量、`xhs_*` MCP / omp 工具名、`xhsagent-ext` 扩展目录继续有效。
- **公开域名：** 主域名为 [pgos.jameryw.dev](https://pgos.jameryw.dev/)；旧域名 [xhs.jameryw.dev](https://xhs.jameryw.dev/) 永久 301 跳转到新域名，并保留路径与查询参数。

现有数据不需要迁移；本地工作目录名称没有语义影响，可以保持不变。

## 贡献与许可

欢迎参与贡献，请阅读 [CONTRIBUTING.md](./CONTRIBUTING.md)。开始之前可先查看 [docs/testing-guide.md](./docs/testing-guide.md) 与 [docs/architecture-conventions.md](./docs/architecture-conventions.md)。

MIT License — 见 [LICENSE](./LICENSE)。
