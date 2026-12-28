# Configuration Reference

本文档说明 Personal Growth OS 的所有配置选项。

## 环境变量

### LLM Provider Keys

| 变量 | 必填 | 说明 | 默认值 |
|------|------|------|--------|
| `ANTHROPIC_API_KEY` | 是 | Anthropic Claude API key | 无 |
| `OPENAI_API_KEY` | 是 | OpenAI GPT API key | 无 |
| `DEEPSEEK_API_KEY` | 是 | DeepSeek API key | 无 |
| `DASHSCOPE_API_KEY` | 否 | 阿里云 Qwen API key | 无 |

### 小红书浏览器登录

| 变量 | 必填 | 说明 | 注意 |
|------|------|------|------|
| `XHS_USE_BROWSER` | 否 | 启用浏览器/CDP 发布流程 | 生产发布建议启用 |
| `XHS_CHROME_PROFILES_DIR` | 否 | 小红书账号浏览器 profile 目录 | 默认使用项目内 `.chrome-profiles` |
| `XHS_CDP_BASE_PORT` | 否 | 账号浏览器 CDP 起始端口 | 默认 `9222` |

### 数据库

| 变量 | 必填 | 说明 | 默认值 |
|------|------|------|--------|
| `POSTGRES_URI` | 生产必填 | PostgreSQL 连接字符串 | 无（开发模式用内存） |
| `REDIS_URI` | 生产必填 | Redis 连接字符串 | 无（开发模式不使用） |

### 创作者中心数据导入

| 变量 | 必填 | 说明 | 默认值 |
|------|------|------|--------|
| `CREATOR_STATS_SYNC_INTERVAL_HOURS` | 否 | 后台定时导入基准间隔（实际执行间隔在 0.65–1.75× 间按三角分布取值，峰值 1×）；仅导入当前激活账号，设为 `0` 可关闭 | `24` |
| `CREATOR_STATS_SKIP_DAY_CHANCE` | 否 | 反风控：每轮以该概率整天跳过同步（按星期加权）；`0` 从不跳过 | `0.25` |
| `CREATOR_STATS_STARTUP_DELAY_MIN_SECONDS` / `CREATOR_STATS_STARTUP_DELAY_MAX_SECONDS` | 否 | 反风控：服务启动/重启后首次同步前的随机延迟（秒）；设为 `0` 恢复启动即跑 | `600` / `2400` |
| `CREATOR_STATS_ACTIVE_WINDOW_START_HOUR` / `CREATOR_STATS_ACTIVE_WINDOW_END_HOUR` | 否 | 反风控：每日同步时刻限制在中国本地时间（UTC+8）窗口内，深夜不爬 | `9` / `22` |
| `CREATOR_STATS_LIGHT_RUN_CHANCE` | 否 | 反风控：每轮以该概率只抓概览+笔记列表（不深入创作者中心详情）；`0` 关闭 | `0.35` |
| `CREATOR_STATS_ENRICH_SKIP_CHANCE` | 否 | 反风控：深入轮内逐篇以该概率跳过创作者中心详情；`0` 关闭 | `0.30` |
| `CREATOR_STATS_HOME_ENTRY_CHANCE` | 否 | 反风控：先打开创作者主页再进数据页的概率 | `0.55` |
| `CREATOR_STATS_PAGE_STOP_CHANCE` | 否 | 反风控：列表翻页提前停止概率 | `0.28` |
| `CREATOR_STATS_DASHBOARD_BROWSE_CHANCE` | 否 | 反风控：数据页先点日期 Tab 再进笔记管理的概率 | `0.30` |
| `CREATOR_STATS_MAX_LIST_PAGES` | 否 | 反风控：单次同步最多翻几页笔记列表（硬上限） | `5` |
| `CREATOR_STATS_MAX_DETAIL_VISITS` | 否 | 反风控：单次同步最多打开几篇笔记详情页 | `4` |
| `CREATOR_STATS_MAX_BODY_VISITS` | 否 | 已废弃，仅保留旧配置兼容；任何值均被忽略，创作者中心同步永久不访问公开笔记页 | `0` |
| `CREATOR_STATS_SCHEDULED_FORCE_LIGHT` | 否 | 定时同步强制轻量轮（只概览+列表，不点详情）；`0` 关闭强制模式，但仍受普通轻量概率控制 | `1` |
| `CREATOR_STATS_DEEP_EVERY_N_RUNS` | 否 | 自动同步默认只抓概览+笔记列表；未设置或设为 `0` 时永远轻量，只有显式设置正整数 N 才在连续 N 次轻量后开启一次深入轮 | `0` |
| `CREATOR_STATS_MIN_REFRESH_HOURS` | 否 | 账号数据仍在该小时内视为新鲜，跳过浏览器同步；`0` 关闭 | `18` |
| `CREATOR_STATS_SAFE_MODE` | 否 | `1` 时进一步收紧：更高轻量概率、更少翻页/详情、更慢节奏 | `0` |
| `CREATOR_STATS_DETAIL_CIRCUIT_FAILURES` | 否 | 反风控：创作者中心详情连续失败几次后熔断本轮深入 | `2` |
| `CREATOR_STATS_BODY_EMPTY_CIRCUIT` | 否 | 已废弃，仅保留旧配置兼容；公开正文抓取已永久移除 | `3` |
| `CREATOR_STATS_SESSION_WIND_DOWN_MIN_S` / `CREATOR_STATS_SESSION_WIND_DOWN_MAX_S` | 否 | 抓取结束后关页前随机停留（秒） | `3` / `12` |
| `CREATOR_STATS_ENRICH_RECENT_DAYS` | 否 | 增量同步：发布距今不超过该天数的笔记总是重新访问详情页 | `3` |
| `CREATOR_STATS_BODY_LOOKBACK_DAYS` | 否 | 已废弃，仅保留旧配置兼容；不再决定任何浏览行为 | `14` |
| `CREATOR_STATS_REQUEST_DELAY_MIN_S` / `CREATOR_STATS_REQUEST_DELAY_MAX_S` | 否 | 单次同步内逐篇页面访问之间的随机间隔（秒） | `3.5` / `10.0` |
| `CREATOR_STATS_LONG_PAUSE_CHANCE` | 否 | 反风控：长停顿概率（走神/切任务） | `0.12` |
| `CREATOR_STATS_LONG_PAUSE_MIN_S` / `CREATOR_STATS_LONG_PAUSE_MAX_S` | 否 | 反风控：长停顿区间（秒） | `20` / `60` |
| `CREATOR_STATS_SYNC_COOLDOWN_MINUTES` | 否 | 反风控：距上次成功同步不足该分钟数时跳过（含手动）；`0` 关闭 | `45` |
| `CREATOR_STATS_AUTH_FAIL_COOLDOWN_MINUTES` | 否 | 反风控：鉴权失败后禁止再同步的分钟数；`0` 关闭 | `120` |
| `CREATOR_STATS_INFRA_RETRY_MINUTES` | 否 | CDP 不可用时仅重试探活，不等待完整同步周期；不会打开浏览器页面 | `30` |
| `CREATOR_STATS_PAGE_BUDGET_RETRY_MINUTES` | 否 | 打开页面过多时的短重试间隔；不会触发新的抓取 | `15` |
| `CREATOR_STATS_CDP_BUSY_RETRY_MINUTES` | 否 | 其他 CDP 操作占用会话时的短重试间隔 | `10` |
| `XHS_QR_LOGIN_COOLDOWN_SECONDS` | 否 | 反风控：同一账号两次扫码启动的最小间隔（秒）；短时间反复弹码易触发登录风控；`0` 关闭 | `900` |
| `XHS_QR_RISK_BLOCK_SECONDS` | 否 | 反风控：检测到 300012/安全限制后禁止再次扫码的秒数；前端同步禁用按钮；`0` 关闭 | `3600` |

Creator statistics imports are permanently confined to the Creator Center
overview, list, and Creator Center detail metric APIs. The transport never
navigates to `www.xiaohongshu.com/explore/<note>`; the legacy
`CREATOR_STATS_MAX_BODY_VISITS`, `CREATOR_STATS_BODY_LOOKBACK_DAYS`, and
`CREATOR_STATS_BODY_EMPTY_CIRCUIT` settings are accepted only for deployment
compatibility and cannot re-enable public-note browsing. `body_text` already
present in a Creator Center payload is preserved as-is.

此外，连续同步失败会自动退避降频：第二次连续失败起，下次运行间隔按 1.5–2.5× 随机放大（固定倍数也是可预测的退避节律），成功一次即复位。抓取过程中还会在页面间产生随机鼠标轨迹、滚动列表时偶尔回滚上一屏，且每轮的深入预算按详情预算基准随机缩放 0.35–0.75×，避免"全程无指针活动""只往下滚""时长聚类"等机器特征。单账号手动同步仍遵守新鲜窗口；`sync-all` 有批量冷却，扫码登录后的首次同步才会强制刷新；定时同步也会跳过窗口内的数据。

**PostgreSQL URI 格式:**
```
postgresql://user:password@host:5432/database?sslmode=require
```

**Redis URI 格式:**
```
redis://:password@host:6379/0
```

### Ripple CAS 模拟引擎

| 变量 | 必填 | 说明 | 默认值 |
|------|------|------|--------|
| `RIPPLE_BASE_URL` | 否 | Ripple 服务地址 | `http://127.0.0.1:8081` |
| `RIPPLE_API_TOKEN` | 否 | Ripple API token | 无 |
| `RIPPLE_ENABLED` | 否 | 是否启用 Ripple | `true` |

### 多渠道发布（X / 红果短剧 / 抖音 / 哔哩哔哩 / 知乎 / 微博）

渠道绑定通过 `POST /api/personal/channels` 创建。公开展示与主绑定入口聚焦 8 个主流渠道：`xhs`、`x`、`hongguo`、`douyin`、`bilibili`、`zhihu`、`weibo`、`wechat_mp`；API 同时保留 `own_site`、`newsletter`、`jike`、`podcast`、`video`、`notion`、`obsidian`、`github` 作为兼容适配器（共 16 个注册）。非 X 平台将原生草稿导出到 `config.export_dir`（Markdown + JSON 摘要伴生文件），不持有公开写接口，真实发布仍由对应平台创作者后台完成。

| 变量 | 必填 | 说明 | 默认值 |
| --- | --- | --- | --- |
| `X_OAUTH2_ACCESS_TOKEN` | 否 | X API v2 OAuth 2.0 **用户上下文**访问令牌（`tweet.read` + `tweet.write`），用于 `XChannelAdapter` 实际发布；app-only bearer token 不能发帖 | 空 |
| `X_API_BASE_URL` | 否 | X API v2 基址覆盖，用于企业代理或受控网关 | `https://api.x.com/2` |

- X 绑定：`config` 可使用 `access_token_env` 指定读取令牌的环境变量名（默认 `X_OAUTH2_ACCESS_TOKEN`），或直接使用 `access_token`/`oauth2_access_token`（API 与归档序列化会脱敏）；配置 `export_dir` 且没有令牌时自动回退为本地线程导出包。
- 红果短剧/抖音/哔哩哔哩/知乎/微博绑定：需要 `config.export_dir` 作为导出目录；不配置 `export_dir` 时真实发布返回 `failed: export_dir not configured`，不会伪造成功。
- 渠道绑定里的 token/secret 字段不会通过 `/api/personal/channels` 或 Portable Archive 原样返回；请通过环境变量或受控密钥注入。

---

## 配置文件

### settings.py 字段说明

```python
class Settings(BaseSettings):
    # LLM Configuration
    model_env: str = "prod"
    """运行环境: prod | dev | test"""
    
    anthropic_api_key: str = ""
    """Anthropic API key - 用于 Claude 模型"""
    
    openai_api_key: str = ""
    """OpenAI API key - 用于 GPT-4o"""
    
    deepseek_api_key: str = ""
    """DeepSeek API key - 用于 routing/scouting 任务"""
    
    # XHS Platform
    xhs_cookie: str = ""
    """小红书 cookie - 用于 API 认证"""
    
    xhs_user_id: str = ""
    """小红书用户 ID"""
    
    # Database
    postgres_uri: str = ""
    """PostgreSQL URI - 生产模式状态持久化"""
    
    redis_uri: str = ""
    """Redis URI - 生产模式缓存"""
    
    # Ripple
    ripple_base_url: str = "http://127.0.0.1:8081"
    """Ripple CAS 服务地址"""
    
    ripple_api_token: str = ""
    """Ripple API 认证 token"""
    
    ripple_enabled: bool = True
    """是否启用 Ripple 传播预测"""
```

---

## 模型路由配置

### TaskType → Model 映射

| TaskType | Model | Provider | 用途 |
|----------|-------|----------|------|
| 全部 `TaskType` | magpie-deepseek-v4.1-flash | Magpie | 统一网关；上游模型与故障切换由 magpie 负责 |

所有生产模型调用统一经 `MAGPIE_API_KEY` / `MAGPIE_BASE_URL` 出网，不再按任务切换 MiMo/DeepSeek。`routing_overrides` 仅供本地测试与基准脚本显式注入。Ripple 模拟有独立的 LLM 配置，不受此路由影响。

### 模型参数默认值

```python
class ModelConfig:
    temperature: float = 0.7  # 创意任务默认
    max_tokens: int = 4096    # 最大输出长度
    timeout: int = 60         # API 超时（秒）
```

**生产路由:**
- `magpie-deepseek-v4.1-flash`: 全部 TaskType 的统一入口，上游模型与故障切换由 magpie 负责；temperature 使用模型默认值，PTGS 仅在文案生成时按评估结果显式覆盖。

---

## 开发 vs 生产配置

### 开发模式 (默认)

| 配置项 | 值 |
|--------|-----|
| 检查点 | MemorySaver（内存） |
| 中断节点 | `review_gate`（人工审核） |
| 数据库 | 不使用 PostgreSQL/Redis |
| Ripple | 本地 mock |

### 生产模式

| 配置项 | 值 |
|--------|-----|
| 检查点 | AsyncPostgresSaver |
| 中断节点 | `review_gate` |
| 数据库 | PostgreSQL + Redis |
| Ripple | 外部服务 |

**切换方式:**
```python
# 开发
graph = compile_graph_dev()

# 生产
graph = await compile_graph_prod(POSTGRES_URI)
```

---

## 场景分析缓存

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `SCENE_ANALYSIS_EXPIRY_DAYS` | 场景数据过期天数 | 7 |
| `SCENE_MIN_SAMPLES` | 最小样本数才开始缓存 | 10 |

---

## Hy Memory 长期记忆（可选，默认关闭）

hy-memory（腾讯混元双系统认知记忆，`hy-memory==2.0.1`）作为可选增强层接入。**默认关闭**：`HYMEMORY_ENABLED=false` 时集成是 no-op——不建 client、不发请求、不 import SDK，主链路行为与未集成一致。安装：`pip install -e ".[memory-hy]"`。设计契约、降级语义与测试覆盖见 [hy-memory 集成说明](./hy-memory.md)。

| 变量 | 必填 | 说明 | 默认值 |
|------|------|------|--------|
| `HYMEMORY_ENABLED` | 否 | 总开关。false 时零 SDK 调用，行为与集成前一致 | `false` |
| `HYMEMORY_MODE` | 否 | 运行档位：`lite`（原始记忆+向量检索，零 LLM 调用）/ `pro`（LLM 抽取+冲突调和）/ `ultra`（+System 2 图式归纳，需图存储） | `lite` |
| `HYMEMORY_LLM_API_KEY` / `HYMEMORY_LLM_BASE_URL` / `HYMEMORY_LLM_MODEL` | pro/ultra 必填 | LLM 端点，任何 OpenAI 兼容服务均可；lite 可留空 | 空 |
| `HYMEMORY_EMBEDDER_API_KEY` / `HYMEMORY_EMBEDDER_BASE_URL` / `HYMEMORY_EMBEDDER_MODEL` | 启用后必填 | Embedder 端点（向量检索必需，所有模式都要） | 空 |
| `HYMEMORY_EMBEDDING_DIMS` | 否 | 向量维度，`0` = 用模型默认维度 | `0` |
| `HYMEMORY_DATA_DIR` | 否 | 数据目录（Chroma 持久化 + SQLite 元数据 + SDK 日志）；空 = SDK 默认 `~/.hy_memory`，容器部署应指向持久卷 | 空 |
| `HYMEMORY_DEFAULT_SCENE` | 否 | 未显式指定场景时的落点：`chat`（账号画像）/ `working`（运营经验）/ `coding` | `chat` |
| `HYMEMORY_DEFAULT_LIMIT` | 否 | 单次召回默认条数（1–50） | `5` |
| `HYMEMORY_SOURCE` | 否 | source 隔离标签，召回时以 `include_sources` 过滤 | `xhs_growth` |

账号隔离自动完成：`account_id` → SDK `user_id`，`workspace_id` → `xhs/<account_id>`。

---

## 配置验证

```bash
# 验证必填变量
python -c "from backend.config.settings import Settings; s = Settings(); print(s.model_env)"

# 验证 LLM 连接
python -c "from backend.models.router import get_model; print(get_model('writing'))"
```
