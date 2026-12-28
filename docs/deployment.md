# 生产部署指南

本文档说明如何将 Personal Growth OS 部署到生产环境。

## 架构概览

```
┌─────────────────────────────────────────────────────┐
│                    Load Balancer                     │
└─────────────────────────────────────────────────────┘
                          │
          ┌───────────────┼───────────────┐
          │               │               │
    ┌─────┴─────┐   ┌─────┴─────┐   ┌─────┴─────┐
    │  API #1   │   │  API #2   │   │  API #3   │
    │ (FastAPI) │   │ (FastAPI) │   │ (FastAPI) │
    └─────┬─────┘   └─────┬─────┘   └─────┬─────┘
          │               │               │
          └───────────────┼───────────────┘
                          │
              ┌───────────┼───────────┐
              │           │           │
        ┌─────┴─────┐ ┌───┴───┐ ┌─────┴─────┐
        │ PostgreSQL│ │ Redis │ │   LLM     │
        │  (State)  │ │(Cache)│ │ Providers │
        └───────────┘ └───────┘ └───────────┘
```

## 公网域名与反向代理（2026-12 起）

- **主域名**：`https://pgos.jameryw.dev/`。`pgos.jameryw.dev` 的 A 记录指向边缘反代机，边缘 Nginx 以回源不带 SNI 的方式代理至源站（源站目录 `/test/xhs`）。
- **旧域名兼容**：`https://xhs.jameryw.dev/` 永久 301 到 `https://pgos.jameryw.dev/`，保留原 path 与 query；旧公开案例、回放和外部链接继续可用。
- **源站 vhost**：源站 Nginx 同时配置 `pgos.jameryw.dev`（Let's Encrypt ECC 证书）；`/assets/` 直接读取 `frontend/dist` 并设置 immutable 缓存，`/api/auth/login` 走限流，其余请求反代到 `127.0.0.1:8889`。
- **应用无硬编码域名**：前端使用相对 API 路径，OG URL 来自 `window.location`；迁移域名不需要改动应用代码，只需同步 DNS、边缘/源站 Nginx、文档与 GitHub repository homepage。
- **发布与验证**：在源站 `/test/xhs` 拉取 `main` 后执行 `scripts/deploy.sh deploy`；仅前端变更时脚本会跳过后端镜像重建。发布后至少验证新域 HTTPS 200、旧域 301（含 path/query）、`/api/system/health`、公开 Showcase 的 HTML 标题与静态资源以及 `/docs` 的 API title。

## 环境要求

### 软件

| 组件 | 版本 | 用途 |
|------|------|------|
| Python | 3.11+ | 后端运行 |
| PostgreSQL | 15+ | 状态持久化 |
| Redis | 7+ | 缓存和会话 |
| Node.js | 18+ | 前端构建 |

### 硬件 (建议)

| 资源 | 最小 | 推荐 |
|------|------|------|
| CPU | 2核 | 4核 |
| 内存 | 4GB | 8GB |
| 存储 | 20GB | 50GB |

## PostgreSQL 配置

### 1. 安装 PostgreSQL

```bash
# Ubuntu/Debian
sudo apt install postgresql postgresql-contrib

# macOS
brew install postgresql@15
```

### 2. 创建数据库

```bash
sudo -u postgres psql
CREATE DATABASE xhs_growth;
CREATE USER xhs_user WITH PASSWORD 'secure_password';
GRANT ALL PRIVILEGES ON DATABASE xhs_growth TO xhs_user;
```

### 3. 连接配置

```bash
# .env
POSTGRES_URI=postgresql://xhs_user:secure_password@localhost:5432/xhs_growth
```

### 4. SSL 连接 (生产)

```bash
POSTGRES_URI=postgresql://xhs_user:secure_password@db-host:5432/xhs_growth?sslmode=require
```

## Redis 配置

### 1. 安装 Redis

```bash
# Ubuntu/Debian
sudo apt install redis-server

# macOS
brew install redis
```

### 2. 配置密码

```bash
# /etc/redis/redis.conf
requirepass your_redis_password
```

### 3. 连接配置

```bash
# .env
REDIS_URI=redis://:your_redis_password@localhost:6379/0
```

## 环境变量设置

### 生产 .env

```bash
# LLM Providers
ANTHROPIC_API_KEY=your_key
OPENAI_API_KEY=your_key
DEEPSEEK_API_KEY=your_key
DASHSCOPE_API_KEY=your_key

# XHS browser login
XHS_USE_BROWSER=true
XHS_CHROME_PROFILES_DIR=/path/to/.chrome-profiles
XHS_CDP_BASE_PORT=9222
# 空闲回收阈值（秒）；reap 只回收无活动 CDP 连接的旧实例
XHS_CHROME_IDLE_TIMEOUT_SECONDS=1800
# 每个账号 Chrome 的磁盘缓存提示上限（MB）；设为 0 使用 Chrome 默认值
XHS_CHROME_DISK_CACHE_SIZE_MB=128
# Chrome 进程树 RSS 告警阈值（MB）；0 关闭，仅在 status 中标记，不会自动处置
XHS_CHROME_MEMORY_WARNING_MB=0
# 默认关闭 crashpad helper 进程以减少每个 Chrome 的进程数；诊断时设为 1
# XHS_CHROME_CRASH_REPORTING=1

# Database
POSTGRES_URI=postgresql://user:pass@host:5432/db?sslmode=require
REDIS_URI=redis://:pass@host:6379/0

# Ripple CAS
RIPPLE_BASE_URL=http://ripple-server:8081
RIPPLE_API_TOKEN=your_token
RIPPLE_ENABLED=true

# API Server
API_HOST=0.0.0.0
API_PORT=8000
```

## Public Showcase 发布治理

公开案例默认保持 `private`。只有明确设置为 `public` 的工作流才会出现在
`GET /api/public/showcase/cases`；`unlisted` 仅允许已知链接访问。生产环境应设置稳定的
`XHS_PUBLIC_ID_SECRET`，不要在部署间变更，否则会使已分享的案例链接失效。

可选配置：

- `XHS_SHOWCASE_PUBLIC_IDS`：逗号分隔的 legacy allowlist，仅用于迁移已审核案例。
- `XHS_PUBLIC_URL_HOSTS`：公开发布链接允许的 host，默认仅允许小红书官方域名。

发布/撤销接口位于 `/api/public/admin/showcase/cases/{public_id}`，需要已认证的控制台用户：
`PUT` 用于设置 `private`、`unlisted` 或 `public`、展示标题/摘要和精选排序，`DELETE` 用于
撤销公开。服务端会记录批准/撤销操作者，并在返回前执行文本、URL、标识和颜色白名单脱敏。
详细只读 DTO、manifest 分页和 checkpoint detail 以 `/openapi.json` 为准。

公共页埋点默认发送到同源的 `/api/public/telemetry`；接收端只保留事件白名单、视口/状态等
分类字段和有界耗时，匿名请求按来源限流，数据保留 30 天且不保存 publicId、账号、正文、URL
或原始错误。若目标环境已有 host adapter，可设置 `VITE_TELEMETRY_ENDPOINT` 覆盖接收地址；
显式设为空值可关闭本地构建埋点。已认证控制台可通过
`GET /api/public/admin/telemetry/summary?days=7` 获取按事件/设备/模式聚合的数量、p50/p75
耗时，并按 `cached` 布尔维度区分缓存命中与网络请求，供 Settings → 公开页体验监控面板接入；
该接口不返回原始事件。面板仅在认证后的 Settings 页面显示，接口请求支持取消、周期切换和失败
重试；缓存回选 p75 只使用 `cached=true` 的聚合行，没有样本时显示暂无数据而不是 0ms。

发布前可运行公共页自动化验收（需要 Chromium 和前端的 `@axe-core/playwright` 依赖）：

```bash
python scripts/acceptance/public_ux_audit.py \
  --base-url http://127.0.0.1:8889 \
  --output /tmp/public-ux-audit.json \
  --screenshot-dir /tmp/public-ux-audit-screenshots
```

脚本会检查真实空态的 private-by-default，并用无敏感 fixture 覆盖 Showcase/Replay 的
320–1440px、中文/英文、明暗主题、正常/减弱动画、横向溢出、阶段键盘导航和 axe
serious/critical；默认 online 只以完整矩阵的 p75 性能门槛判定结果，fixture 结果不能替代真实公开案例的
owner 授权、Lighthouse 或人工视觉验收。

如果目标环境已经有经过 owner 审批的公开案例，可显式使用
`--allow-existing-public` 运行同一套矩阵；报告会保留 `live_public_case_count`，且不会把
这次运行标记为已验证的真实空态。默认不带该参数仍会在出现任何 live 卡片时失败，适合发布前的
空数据库/隔离环境安全门槛。

```bash
python scripts/acceptance/public_ux_audit.py \
  --base-url http://127.0.0.1:8889 \
  --allow-existing-public \
  --max-combinations 4 \
  --output /tmp/public-ux-audit-approved-public.json
```
需要做受限网络抽样时，可在小规模代表性组合上显式启用 Slow 4G 和 Save-Data：

```bash
python scripts/acceptance/public_ux_audit.py \
  --base-url http://127.0.0.1:8889 \
  --network-profile slow-4g \
  --save-data \
  --max-combinations 4 \
  --output /tmp/public-ux-audit-slow-4g.json
```

`--network-profile` 默认是 `online`；受限网络命令用于采样证据。受限网络结果会保留
`performance_budget_failures` 观测值，但不会把 online 的 500/100ms 发布门槛套用到慢网样本；默认
online 全矩阵仍会按 p75 门槛失败。

2026-08-10 当前部署的最新全量证据保存在 `/tmp/public-ux-audit-live-20260810-full-final.json`：
96 个页面组合、serious/critical axe 记录为 0、功能失败为 0、性能预算失败为 0，报告
`passed=true`；暖导航 p75 为 428.95ms，缓存步骤切换 p75 为 22.45ms。运行使用已批准的 1 条
公开案例（`live_empty_state_verified=false`），因此通过的是公开案例矩阵，不是严格空态门槛；
暖导航和缓存切换均各采 3 次并取中位数，报告同时保留原始样本和超预算样本，计时使用浏览器
`performance.now()`。该自动化结果仍不能替代目标环境的发布方人工走查、Lighthouse 或截图归档。

2026-08-10 部署后复核：`postgres-xhs`、`ripple-service`、`xhs-growth` 均运行正常；
`/api/system/health` 已确认 `database=postgres`、`memory_store=postgres`、`ripple_cas=ok`，
Ripple 健康检查延迟约 154ms。部署脚本同时兼容无 DNSName CNI 插件的 rootless Podman，
为 PostgreSQL/Ripple 动态注入容器 hosts 解析，避免启动时回退到 SQLite/MemorySaver。
该运行证据证明当前镜像已完成部署，但仍不能替代目标环境的人工走查、Lighthouse 或截图归档。
部署后复跑报告保存在 `/tmp/public-ux-audit-live-20260810-postdeploy-rerun.json`：同样为 96 个组合、
axe serious/critical=0、功能失败=0、性能预算失败=0、`passed=true`；warm navigation p75 为
495.95ms，缓存步骤切换 p75 为 22.8ms。首次部署后采样的 warm p75=578.15ms 未作为通过依据保留在
`/tmp/public-ux-audit-live-20260810-postdeploy.json`，复跑用于确认宿主时序波动。

## Docker 部署

### docker-compose.yml

```yaml
version: '3.8'

services:
  api:
    build: .
    ports:
      - "8000:8000"
    environment:
      - POSTGRES_URI=postgresql://xhs:password@db:5432/xhs_growth
      - REDIS_URI=redis://:password@redis:6379/0
    depends_on:
      - db
      - redis
    env_file:
      - .env

  frontend:
    build: ./frontend
    ports:
      - "3000:3000"
    depends_on:
      - api

  db:
    image: postgres:15
    environment:
      POSTGRES_DB: xhs_growth
      POSTGRES_USER: xhs
      POSTGRES_PASSWORD: password
    volumes:
      - postgres_data:/var/lib/postgresql/data

  redis:
    image: redis:7
    command: redis-server --requirepass password
    volumes:
      - redis_data:/data

volumes:
  postgres_data:
  redis_data:
```

### 构建和运行

```bash
docker-compose build
docker-compose up -d
```

## CDP 多 profile 部署（多账号发布）

CDP 模式下，发布连接到常驻真实 Chrome（profile 自带扫码登录态），绕过 XHS 反爬。
单账号用 `.chrome-profile/` + 全局 `XHS_CDP_ENDPOINT`；多账号需每账号独立
`--user-data-dir` + 独立 `--remote-debugging-port` 的常驻 Chrome。

### 1. 配置环境变量

在 `.env` 中设置（env-only，不入 system_config）：

```bash
# per-account profile 基础目录（创建账号时自动分配 <dir>/<account_id>）
XHS_CHROME_PROFILES_DIR=/test/xhs/.chrome-profiles
# 起始 port（创建账号时从 base+1 递增找首个未占用 port）
XHS_CDP_BASE_PORT=9222
# 空闲回收阈值（秒）；reap 只回收无活动 CDP 连接的旧实例
XHS_CHROME_IDLE_TIMEOUT_SECONDS=1800
# 每个账号 Chrome 的磁盘缓存提示上限（MB）；设为 0 使用 Chrome 默认值
XHS_CHROME_DISK_CACHE_SIZE_MB=128
# Chrome 进程树 RSS 告警阈值（MB）；0 关闭，仅在 status 中标记，不会自动处置
XHS_CHROME_MEMORY_WARNING_MB=0
# 默认关闭 crashpad helper 进程以减少每个 Chrome 的进程数；诊断时设为 1
# XHS_CHROME_CRASH_REPORTING=1
# Creator Center background import interval (hours; 0 disables the scheduler)
CREATOR_STATS_SYNC_INTERVAL_HOURS=24
# 可选：显式指定 Chrome binary 路径（默认自动探测 google-chrome > google-chrome-stable > chromium）
# XHS_CHROME_BIN=/usr/bin/google-chrome
```

### 2. 安装 Chrome

host 需安装真实 Chrome（非 chromium，反爬指纹基线不同）：

```bash
# RHEL/Alibaba Linux
sudo dnf install -y google-chrome-stable
# 验证
which google-chrome  # /usr/bin/google-chrome
```

### 3. 创建账号并扫码登录

账号创建时自动分配 `chrome_profile_path` + `cdp_port`（写回 accounts 表）。
首次需扫码登录（headed Chrome 开 XHS creator 登录页）：

```bash
# 用 CLI 命令（推荐，与 xhs-growth 风格一致）
xhs-growth login <account_id>
# 或直接调脚本
# python3 -m backend.cli.main login <account_id>
```

打开 headed Chrome 至 `https://creator.xiaohongshu.com/login`，用小红书 App 扫码。
登录态写入该账号的 `user_data_dir`，持久——之后常驻 CDP Chrome 复用，无需再扫码。

### 4. 启动常驻 Chrome（launcher）

launcher 在 **host** 上跑（Chrome 在 host，backend 容器经
`host.containers.internal:<port>` 连接）。读 accounts 表，为每个 active 且
有 `cdp_port` 的账号保活一个 Chrome：

```bash
# 启动/保活（HTTP 探活 + stale SingletonLock 清理 + 启动）
scripts/chrome-profiles.sh start
# 查看状态（每账号 port + alive/dead）
scripts/chrome-profiles.sh status
# 停止所有（按 pidfile SIGTERM，超时 SIGKILL）
scripts/chrome-profiles.sh stop
# 只处理一个账号（start/status/stop/reap/cleanup 都支持，可重复指定）
scripts/chrome-profiles.sh start --account-id <account_id>
# 周期性回收超过阈值且无活动 CDP 连接的 Chrome（默认 1800 秒）
scripts/chrome-profiles.sh reap
# 清理安全缓存：先 dry-run，再显式 --apply；不会删除 Cookies/Local Storage 等登录数据
scripts/chrome-profiles.sh cleanup
scripts/chrome-profiles.sh cleanup --apply
# 枚举可安全关闭的空白页；默认 dry-run。apply 必须明确选择账号，且只关闭一页
scripts/chrome-profiles.sh prune-pages
scripts/chrome-profiles.sh prune-pages --account-id <account_id> --apply
# Chrome 始终以 headed 模式运行——headless 已完全禁止（小红书风控拦截，
# 扫码登录 300012）。launcher CLI 与 XHS_LOGIN_HEADLESS 等开关均已移除；
# 传 --headless 会被脚本直接拒绝。无 DISPLAY 时脚本自动启动 Xvfb 虚拟显示。
```

launcher 逻辑（`backend/services/chrome_launcher.py`，可单测）：
- HTTP-probe `GET /json/version` on `127.0.0.1:<port>` 探活——活则 skip
- 死则检 `<user_data_dir>/SingletonLock`：PID 死则清 SingletonLock/Cookie/Socket，
  PID 活则 skip（不抢同 dir）
- 启 `google-chrome --user-data-dir=<path> --remote-debugging-port=<port>
  --remote-debugging-address=0.0.0.0 --no-first-run --no-default-browser-check &`
  并写 pidfile
- 每个 profile 有独立 OS flock，阻止并发 launcher 在端口尚未就绪时重复启动 Chrome。
- 默认追加 `--disable-crash-reporter`，减少每个实例的 crashpad helper；设置 `XHS_CHROME_CRASH_REPORTING=1` 可恢复。
- 默认追加 `--disk-cache-size=134217728`（128MB）；这是 Chrome 缓存系统的提示上限，设 `XHS_CHROME_DISK_CACHE_SIZE_MB=0` 可恢复默认策略。
- `scripts/chrome-profiles.sh status` 会显示每个 profile 的 `safe_cache`（仅统计可安全清理的白名单缓存目录）；这是观测值，不会修改正在运行的浏览器。
- `status` 还显示由可信 pidfile 归属的 Chrome 子进程数与 RSS 合计；`XHS_CHROME_MEMORY_WARNING_MB` 仅标记超阈值，不会自动重启或清理。RSS 会包含共享页的重复计量，适合看单账号趋势，不等同于整机实际内存。
- `start/status/stop/reap/cleanup` 支持 `--account-id`，日常运维不必触碰全部账号。
- `reap` 以 pidfile 启动年龄为阈值，并检查 CDP 连接；连接状态无法确认时保守跳过。
- `cleanup` 默认 dry-run，`--apply` 只删除 allowlist 中的缓存目录，profile 正在运行或锁状态不明时拒绝清理。
- `prune-pages` 默认仅报告空白 page；`--apply` 必须指定账号、检测不到活跃 CDP 连接、并且只关闭一个二次校验仍为空白的 `about:blank`/新标签页，同时始终保留至少一个 page。

### 5. 容器网络

`--remote-debugging-address=0.0.0.0` 让 host 上的 Chrome 端口对容器可见。
backend 容器经 `host.containers.internal:<port>` 连接（`get_account_cdp_endpoint`
自动解析 host——容器内返 `host.containers.internal`，本地 dev 返 `127.0.0.1`）。
deploy.sh 的 `xhs-net` 网络已支持此解析。

### 6. 部署流程

```bash
# 1. 部署 backend + postgres 容器
scripts/deploy.sh deploy

# 2. host 上启动常驻 Chrome（非容器，Chrome 在 host）
scripts/chrome-profiles.sh start

# 3. 新账号：先扫码登录，再 launcher start 保活
xhs-growth login <new_account_id>
scripts/chrome-profiles.sh start
```

向后兼容：账号无 `cdp_port`（0/null）→ 发布时 fallback 全局
`_resolve_cdp_endpoint`（`XHS_CDP_ENDPOINT` 或 `host.containers.internal:9223`），
不破坏现有单账号 `.chrome-profile/` 模式。

## API 服务器启动

### 使用 Uvicorn

```bash
# 单进程 (开发)
uvicorn backend.api.app:app --reload

# 多进程 (生产)
uvicorn backend.api.app:app \
  --host 0.0.0.0 \
  --port 8000 \
  --workers 4 \
  --proxy-headers
```

### 使用 Gunicorn

```bash
gunicorn backend.api.app:app \
  -k uvicorn.workers.UvicornWorker \
  -w 4 \
  -b 0.0.0.0:8000
```

## 前端部署

### 构建

```bash
cd frontend
npm run build
```

### 部署选项

1. **静态托管**: Nginx/Vercel/Netlify
2. **与 API 同源**: 通过 FastAPI static files

```python
# backend/api/app.py
from fastapi.staticfiles import StaticFiles
app.mount("/", StaticFiles(directory="frontend/dist", html=True), name="static")
```

生产环境（`/test/xhs`）由 Nginx 直接读取 `frontend/dist`，`scripts/deploy.sh deploy` 会把前端构建到宿主机并跳过无变更的后端镜像构建；仅前端更新时不会重启 `xhs-growth` / `ripple-service`，`dist` 作为只读 bind mount 立即生效，发布零中断。不要在前端发布流程里改为“分别重启两个容器”：先重启后端再重启 Ripple 会让后端保留旧 Ripple IP 的 `--add-host` 绑定。完整前端验收命令（含 `visual-qa.mjs`、`perf-audit.mjs`）见 [frontend/README.md](../frontend/README.md)。

## 监控和日志

### Prometheus 指标

```python
from prometheus_fastapi_instrumentator import Instrumentator
Instrumentator().instrument(app).expose(app)
```

### 日志配置

```python
import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/app.log'),
        logging.StreamHandler()
    ]
)
```

## 健康检查

```bash
# API 健康检查
curl http://localhost:8000/health

# PostgreSQL 连接检查
psql -h localhost -U xhs_user -d xhs_growth -c "SELECT 1"

# Redis 连接检查
redis-cli -a password ping
```

### 健康检查字段怎么读（2026-11 起）

- `llm_providers.providers.magpie`：**唯一出网通道**（#756：所有 LLM 调用经 magpie
  网关，直连 DeepSeek 已禁用）。它 `configured=false` 时工作流无法产出内容；旧版本只列
  Anthropic/OpenAI 等直连 key，会误导成"未配置任何 Provider"。
- `database.mode`：checkpointer 类型（postgres/sqlite/memory）。
- `database.app_db`：**应用数据库层**（登录/账号/工作流表用的 Postgres 池）是否就绪。
  `unavailable` 表示这是 graph-only 开发模式：健康整体为 `degraded`，`POST /api/auth/login`
  等接口返回 **503 `ERROR_DB_UNAVAILABLE`**（而不是 500）。
- `search_api`：只剩 Tavily 一项；`DEEPSEEK_API_KEY` 不再参与搜索路由。
- 检查点序列化：`backend/state/checkpoint_serde.py` 显式 allowlist **`backend.state.enums` 全部枚举**（`WorkflowPhase`/`WorkflowMode`/`ContentStatus`/`ContentType`/`Urgency`/`ExecutionMode`），三种 checkpointer（dev SQLite、MemorySaver、prod Postgres）共用。注意 `allowed_msgpack_modules` 会切到 strict 模式：漏登记的枚举会被静默降级为普通字符串并打印 "Blocked deserialization"——所以新增枚举时必须同步这里，单测会钉住全集。
- `creator_stats_scheduler`：启用后**首轮尚未运行**（已排期或按策略跳过）返回
  `ok` + `first_run_pending=true`——新部署不需要等首轮跑完才"健康"；只有"无完成记录
  且未排期"才是 `warning`。

### Windows 上跑 Postgres 路径

uvicorn 在 Windows 无 reload 时会硬编码 `ProactorEventLoop`，而 psycopg 异步拒绝在
Proactor 上运行（`Psycopg cannot use the 'ProactorEventLoop'`），连接池会一直重试并
静默回退 SQLite。`xhs-growth serve` 已处理：默认（`--reload` 关闭）在 Windows 上用显式
`SelectorEventLoop` 驱动 uvicorn；`--reload` 仅供本地开发。

本地没有 Postgres 时，可用 `uvicorn`/容器之外的方式起一个真实的 PostgreSQL 16 做功能
验证（例如 `pip install pgserver`，其 wheel 自带 pgvector 0.6.2），然后：

```bash
POSTGRES_URI='postgresql://postgres:@127.0.0.1:<port>/postgres' \
  xhs-growth serve --host 127.0.0.1 --port 8099
python scripts/functional_smoke.py --base-url http://127.0.0.1:8099 \
  --username admin --password admin123 --start-workflow
```

实测该路径 28 项检查全部通过（含登录、鉴权读、工作流 start/status/pause/resume/cancel/
delete、账号清理）。冒烟脚本对生命周期调用保留 60s 超时 + 一次重试（防御性）。

> 2026-11 补充：早前 start 后 `/status` 偶发 12–58s，已定位为**事件循环被同步代码阻塞**——
> Windows 上 `socket.gethostbyname("host.containers.internal")` 走满 DNS 超时（~12s），以及
> 首次 provider SDK 导入（Windows 冷启动 ~20s，openai 链会拉入 transformers/torch）发生在
> async 节点里；不是 Postgres/checkpoint 慢（直连 SQL 仅 0–16ms、checkpoint 仅 KB）。修复后实测
> `/status` 约 **1.1s**、事件循环卡顿 **0 次**：provider SDK 改为**守护线程后台预加载**（只加载
> 当前路由实际用到的 provider；等待它会把每次启动拖到 40s+，而放后台后服务就绪 graph-only ~5s、Postgres（含建表）~9s），CDP 探测
> 移出事件循环并用 60s TTL 缓存（Chrome 后启动无需重启进程即可恢复）；per-account 的 CDP host
> 解析同样用 60s TTL，避免容器主机晚解析时把地址永久钉在 `127.0.0.1`。

## 部署后功能冒烟（本地/生产通用）

`scripts/functional_smoke.py` 对**正在运行的实例**做 HTTP 级检查（单测都 mock 掉了 app，
抓不到部署级问题：health 报错 provider、服务起来了但 DB 层没初始化、静态壳缺失等）：

```bash
# 基础段：health/公开接口/静态壳/鉴权边界（无需凭据）
python scripts/functional_smoke.py --base-url http://127.0.0.1:8000

# 带控制台凭据：登录 + 鉴权后读接口；--start-workflow 再探测工作流生命周期
python scripts/functional_smoke.py --base-url http://127.0.0.1:8000 \
    --username admin --password "$CONSOLE_PASSWORD" --start-workflow
```

判定语义：

- `PASS` / `FAIL`（有 FAIL 时脚本退出码为 1）；
- `BLOCKED`：部署没有 `POSTGRES_URI`，登录返回 503 `ERROR_DB_UNAVAILABLE`——这是合法的
  graph-only 开发模式，鉴权段跳过而不是误报失败；
- `SKIP`：没给凭据，未测鉴权段。

生产部署（有 Postgres）应看到 `health database: app DB ready`，且登录 + 工作流生命周期全部
`PASS`。本地无 Postgres 时只能得到 graph-only 结果：静态壳/公开接口/鉴权边界通过，鉴权段
`BLOCKED`——要测完整控制台，先按上文启动 PostgreSQL。

该脚本同时钉住几条部署面契约（2026-11 修复）：

- 未匹配的 `/api/*` 路由返回 `404` + ApiResponse 信封（`ERROR_ROUTE_NOT_FOUND`），不再是
  空 body——否则前端会把路由/代理配错当成网络错误；
- `index.html` 引用的 `/assets/*` 必须全部 200；**缺失的资产返回 404**，绝不回退成
  `index.html`（浏览器会把 HTML 当 JS 执行，报错无从定位）；
- 错误方法保持 `405`；`gzip` 与 CORS preflight 生效。

## 备份策略

### PostgreSQL 备份

```bash
# 每日备份
pg_dump xhs_growth > backup_$(date +%Y%m%d).sql

# 定时任务 (cron)
0 2 * * * pg_dump xhs_growth > /backups/xhs_$(date +\%Y\%m\%d).sql
```

### Redis 备份

```bash
# RDB 备份 (redis.conf)
save 60 1000
```

## 故障恢复

### API 重启

```bash
# systemd 服务
sudo systemctl restart xhs-growth-api

# Docker
docker-compose restart api
```

### 数据恢复

```bash
# PostgreSQL 恢复
psql xhs_growth < backup.sql
```

## 安全加固

参见 `docs/security.md`:
- API 认证配置
- CORS 设置
- Rate limiting
- Secrets 管理
