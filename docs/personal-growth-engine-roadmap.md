# 从「小红书增长引擎」到 Personal Growth OS（个人增长操作系统）架构升级路线图

> **文档定位**：本文档是基于本仓库现有代码与架构记录（`CONTEXT.md`、`docs/agent-os-upgrade-2026q4.md`、`docs/creator-agent.md`、`docs/planning.md`、`docs/outcome-learning.md`、`docs/publish-action-protocol.md` 及 ADR-0001 至 ADR-0007）撰写的演进路线图。
>
> **引用规范**：遵循 `docs/planning.md` 与 `docs/outcome-learning.md` 的防腐烂约定，本文仅引用**模块路径与符号名**，不发布易漂移的行号锚点。

---

## 0. 执行摘要与核心判断

### 0.1 升级本质

这次升级不是「把小红书自动化工具改成多平台群发器」，而是把当前「**平台绑定的内容生产工作流**」升维为以个人长期判断力与认知主权为核心的 **AI 时代个人增长操作系统（Personal Growth OS）**：

- **从平台流量思维 → 个人复利思维**：账号只是可插拔的分发与观测终端；真正跨周期沉淀的是个人的认知主张、证据图谱、表达风格、读者关系与目标进度。
- **从一次性提示词生产 → 持续演化飞轮**：把「日常捕获 → 认知蒸馏 → 一思多端原生表达 → 读者关系与数字分身 → 多目标复利归因」串联成可恢复、可审计、可人工掌舵的长期闭环。
- **从单一工具集 → 开放生态内核**：对内坚守确定性 Agent OS 边界，对外通过标准化 `ChannelAdapter` SPI 与双向 MCP 网关接入个人工作流、知识库与多终端助手。

### 0.2 现状资产盘点（本仓库的高起点）

本仓库已经具备两块业内稀缺的硬核底座，无需推倒重来：

| 已有底座 | 代表模块与文档 | 已有核心能力 |
| --- | --- | --- |
| **确定性 Agent OS 内核** | `docs/agent-os-upgrade-2026q4.md`、`docs/execution-plane.md`、`docs/publish-action-protocol.md`、`backend/state/`、`backend/context/`、`backend/tools/runtime/`、`backend/harness/` | LangGraph checkpoint 状态权威、执行租约与接管边界、五实体（`Task` / `Run` / `Step` / `Attempt` / `Effect`）、六态 `EffectLedger` 与互动幂等账本 `engagement_effects`、`ToolGateway` 与 `audit_tool_catalogue` 静态防漏网、`ContextCompiler`（L0–L5 分层与 provenance 信任加权）、`Memory Promotion Pipeline`、`Outcome Learning` 弱标签闭环 |
| **平台无关的 Creator Agent 决策核心** | `CONTEXT.md`、`docs/creator-agent.md`、`backend/creator_agent/`、ADR-0001 至 ADR-0006 | `creator_id`、`CreatorModel` append-only revision 快照、`EvidenceGraph` 只读溯源投影、`RelationshipMemory`、`LearningSignal` 与人工审阅闸门、`ActionIntent` → `ActionResolution` → `ActionExecutionReceipt` 协议、只读 `EvidenceProposal` |
| **多端交互与设计系统** | `frontend/src/`、`backend/cli/`、`backend/omp/extensions/`、`backend/api/routes/` | Atelier 设计系统（通透中性底与精炼点缀、四套配色、明暗双模、中英双语）、公开 Showcase / Workflow Replay、`omp` 终端扩展（自由创作 TUI）、CLI 与 FastAPI 统一响应包络 |

### 0.3 升级后的核心飞轮公式

```text
个人增长复利 =
  认知输入与实践沉淀（Capture Lake）
  × 个人判断主权（PersonalModel）
  × 一思多端原生表达（CanonicalAsset -> Channels）
  × 读者关系与受控数字分身（RelationshipMemory & Digital Twin）
  × 多目标复利归因（Personal Growth Scorecard）
```

### 0.4 四条不可退让的架构红线（继承 ADR-0001 至 ADR-0007）

1. **确定性内核边界不变**：LangGraph checkpoint 与 artifact store 是恢复与状态的唯一权威，`EventStore` 永远仅作 telemetry（ADR-0007）。不重写执行引擎，不盲目引入 Temporal 等重型外部编排器。
2. **外部副作用零裸奔**：所有跨平台发布、互动触达、日程/邮件/第三方系统写入，必须经由 `ToolGateway` + 统一 `EffectLedger` + 确定性策略判定（`decide_publish_eligibility` 等泛化合规判定器）+ 显式人工确认闸门（ADR-0004）。
3. **个人判断主权不可被流量算法劫持**：任何平台指标、读者反馈、外部捕获材料只能生成只读 `EvidenceProposal` 或 `LearningSignal`，绝不允许静默改写 `PersonalModel`（ADR-0001、ADR-0002、ADR-0005、ADR-0006）。
4. **渐进演进、小红书零退化**：小红书作为 **First-Class Reference Channel（一等基准渠道）**，在升级全过程中完整保留既有工作流、合规基线、公开 Showcase 与 Replay 能力。

---

## 1. 现状差距审计：单平台工具的五大架构天花板

| 维度 | 现状（模块证据） | 天花板问题 | 目标形态 |
| --- | --- | --- | --- |
| **1. 主体与渠道耦合** | `CONTEXT.md` 已定义 `creator_id`，但 `backend/db/accounts.py`、`backend/api/routes/`、前端 `AccountScopeBar.vue` 仍以小红书 `account_id` 为主作用域 | 换平台、开新号或个人跨平台复盘时，无法以「人」为中心汇聚资产与判断 | 以 `PersonalIdentity (person_id)` 为一等主体，1 对多挂载 `ChannelBinding (channel_id, platform, scope)`，无缝兼容现有 `XhsAccount` |
| **2. 缺上游认知沉淀环** | 当前入口仅限 `trend`、`brief`、`free`（`backend/state/modes.py`） | 缺少日常阅读、项目实践、会议对话、灵光乍现的持续捕获与蒸馏，内容仍偏「追热点」而非「表达真实思考」 | 建立统一的 Capture Inbox 与 Knowledge Lake，输出可溯源的 `CaptureItem`、知识卡片与只读 `EvidenceProposal` |
| **3. 单渠道硬编码** | `backend/tools/xhs/`、`backend/services/xhs_credentials.py`、`backend/services/creator_stats/`、`backend/services/compliance/` 与小红书耦合；无开放 MCP 网关 | 新增一个平台需要复制凭据、合规、统计、发布与重试逻辑，无法「一思多端」原生表达 | 抽离 `backend/channels/` 的 `ChannelAdapter` SPI 与 `backend/services/credentials/`；建立 `CanonicalAsset` 派生图与双向 MCP 协议网关 |
| **4. Agent OS 治理层偏薄** | `docs/agent-os-upgrade-2026q4.md` 已记录无跨任务调度与配额治理（`post_scheduler` 仍为 stub）；`docs/planning.md` 指出 `Goal` 尚未贯通全部 `_run_graph_and_persist` 调用点；`backend/models/router.py` 缺少阶段/预算矩阵执行，`backend/models/recovery_policy.py` 的降级/升级动作仍偏观测 | 无法安全承载定时发布、周期复盘、多渠道并发改写、渠道冷却窗与 LLM 成本硬上限 | 引入轻量确定性调度与配额层 `backend/scheduler/`；收口 `Goal` 与有序 `Plan` 校验器；上线 `Model Gateway v2`（`Stage × Risk × Budget`） |
| **5. 学习闭环与驾驶舱错配** | `docs/outcome-learning.md` 弱标签仅覆盖小红书 5 项互动指标；`/api/creator-agent` 已非常完整，但前端缺少对应的个人大脑与关系驾驶舱 | 「只看爆款互动」会诱导迎合算法而非个人长期复利；决策核与关系记忆处于「API 就绪、界面缺席」状态 | 升级四维 **Personal Growth Scorecard**，并在前端以 Atelier 语言上线 `/brain`、`/audience` 与 `Today / Personal Pulse` |

---

## 2. 目标全景架构：六平面个人增长引擎

```mermaid
flowchart TD
  subgraph P6["Plane 6 · 全场景个人增长驾驶舱 (Multi-Surface Cockpit)"]
    WEB["Web Cockpit (Atelier UI): Today / Brain / Studio / Audience / Analytics"]
    TUI["omp TUI / CLI / 移动端快捷捕获"]
    EXT_AI["外部 AI 客户端 (IDE / 助手 via MCP Server)"]
  end

  subgraph P2["Plane 2 · 增长四环飞轮与规划层 (Growth Flywheel & Planning)"]
    LOOPA["Loop A · 认知沉淀环 (Capture -> Distill -> Proposal)"]
    LOOPB["Loop B · 一思多端环 (CanonicalAsset -> Adapt -> Review -> Publish)"]
    LOOPC["Loop C · 关系复利环 (RelationshipMemory -> Digital Twin -> Intent)"]
    LOOPD["Loop D · 周期复盘环 (Outcomes -> Review -> LearningSignal)"]
    PLAN["Goal 编译器 + 有序 DAG Plan + PlanVerifier"]
  end

  subgraph P1["Plane 1 · 个人主权认知核 (Sovereign Personal Core)"]
    ID["PersonalIdentity (person_id) + ChannelBinding (1:N)"]
    PM["PersonalModel (append-only revisions, OKR, 技能树, 判断政策)"]
    EG["EvidenceGraph + Capture Inbox + Knowledge Lake"]
    MEM["Memory Promotion Pipeline + hy-memory"]
  end

  subgraph P3["Plane 3 · 全渠道插件协议与开放生态 (Channel SPI & MCP)"]
    SPI["ChannelAdapter SPI (Tier 0 小红书 / Tier 1 自有阵地与图文 / Tier 2 音视频与知识库)"]
    CRED["ChannelCredential (机制 x 策略 scope，零全局静默回退)"]
    MCP["双向 MCP 网关 (Server 暴露只读与 Intent / Client 降权接入外部源)"]
  end

  subgraph P4["Plane 4 · 确定性执行与可信内核 (Execution & Trust Kernel)"]
    LG["LangGraph Checkpoint + Artifact Store (唯一恢复权威)"]
    GW["ToolGateway + audit_tool_catalogue 静态门禁"]
    LEDGER["泛化 EffectLedger (六态机 + Reconciler SPI)"]
    SCHED["轻量确定性调度与配额层 (队列 / 冷却 / 成本与触达上限)"]
    MGW["Model Gateway v2 (Stage x Risk x Budget + Recovery 执行)"]
    ARCH["数据主权 (Portable Archive 导出 + 彻底清除 erasure)"]
  end

  subgraph P5["Plane 5 · 多目标评测与复合学习 (Evaluation & Learning)"]
    SCORE["四维 Personal Growth Scorecard"]
    EVAL["Voice Fidelity / Grounding / 原生度 / 合规离线门禁"]
    AH["受控 Adaptive Harness (A/B 门禁后开启)"]
  end

  P6 --> P2
  EXT_AI --> MCP
  P2 --> P1
  P2 --> P3
  P2 --> P4
  P3 --> P4
  P4 --> P5
  P5 -->|"只读 EvidenceProposal / LearningSignal (须人工审阅)"| P1
  LOOPD -->|"周/月复盘报告"| P6
```

### Plane 1 · Sovereign Personal Core（个人主权认知核）

- **主体与渠道解耦**：新增 `PersonalIdentity (person_id)` 作为全局数据归属根实体，通过 `ChannelBinding (channel_id, platform, account_ref, scope)` 关联 1 到 N 个外部账号或自有阵地。既有小红书 `XhsAccount` 平滑映射为 `platform = "xhs"` 的基准绑定，外部接口仍兼容旧 `account_id` 查询参数。
- **`PersonalModel`（`CreatorModel` 的超集演进）**：在保留 `identity_summary`、`domains`、`preferences`、`knowledge`、`policies`、`evidence` 及 append-only revision 机制（`backend/creator_agent/revisions.py`、`backend/creator_agent/model_store.py`）的前提下，增补：
  - `values_and_boundaries`：个人价值观、长期不妥协边界、表达禁忌与风险红线；
  - `growth_goals`：阶段性 OKR、目标读者画像、每周/每月创作与复盘节奏；
  - `skill_graph`：核心能力树、代表作索引与主动标注的认知盲区。
- **Capture Inbox & Knowledge Lake**：统一接收来自 Web、CLI、`omp` TUI、MCP Client、RSS、本地 Markdown/Obsidian 的输入，归一化为 `CaptureItem`（原文引用、来源类型、时间、隐私级别、标签）。进入 `ContextCompiler`（`backend/context/compiler.py`）时强制携带 `trust_class`、`source_version` 与 `ttl_seconds`，再经 `Memory Promotion Pipeline`（`backend/memory/promotion.py`）或只读 `EvidenceProposal`（`backend/creator_agent/proposals.py`）等待人工晋升。

### Plane 2 · Growth Flywheel & Planning Plane（增长四环飞轮与规划层）

- **Loop A · 认知沉淀环**：`CaptureItem` → 结构化蒸馏（提取观点、反例、金句、可复用框架、证据链）→ 知识卡片与待审 `EvidenceProposal`。
- **Loop B · 一思多端环**：基于知识卡片或主题目标生成平台无关的 **`CanonicalAsset`（思想母本）** → 经 `ChannelAdapter.adapt_preview` 派生多渠道原生版本（标题结构、篇幅节奏、视觉方案、标签、CTA 各不相同）→ 统一人工审核闸门 → 按渠道策略发布。
- **Loop C · 关系复利环**：跨渠道汇聚 `AudienceMember` 与 `RelationshipMemory` → 面向高意图读者提供受控 **Digital Twin（个人判断分身）** 的问答、选题/方案推荐与决策辅助；凡涉及外发回复、咨询预约、合作推进等副作用，均生成 `pending_confirmation` 状态的 `ActionIntent`，严禁绕过确认直连外发。
- **Loop D · 周期复盘环**：聚合跨渠道结果、目标达成度、`DecisionDataset` 反馈与人工改稿差异（`port_learning`）→ 生成每周/每月《个人增长复盘简报》→ 产出待审 `LearningSignal` 与下周期选题建议，回流 Loop A。
- **规划引擎演进（对齐 `docs/planning.md`）**：
  - 将 `Goal`（`backend/state/goal.py`）收口到全部 `_run_graph_and_persist` 入口，成为每次 run 的唯一意图来源；
  - 为 `Plan`（`backend/graph/plan.py`）增加显式步骤依赖（有向无环顺序），先于任何动态规划探索落地；
  - 落地 `PlanVerifier`，以**可达性 + `TAKEOVER_HAZARDS` + 强制保留 `NEEDS_HUMAN` 发布闸门**作为静态校验红线。

### Plane 3 · Channel SPI & Open Ecosystem Plane（全渠道插件协议与 MCP 生态层）

- **`backend/channels/` 插件抽象层**：定义统一的 `ChannelAdapter` SPI（见 §3.2），包含 6 个标准契约方法与 1 个可选互动契约：
  1. `read_signals`（趋势、热点、受众提问或自有站点搜索信号）
  2. `adapt_preview`（从 `CanonicalAsset` 派生渠道原生草稿与视觉规格预览）
  3. `check_compliance`（调用平台专属合规规则与通用 `lexicon` / 披露判定）
  4. `publish_asset`（经 `ToolGateway` 与 `EffectLedger` 执行发布）
  5. `sync_metrics`（拉取平台表现指标并归一为标准度量模型）
  6. `reconcile_effect`（对 `UNKNOWN` 副作用执行对账确认）
  7. `engage`（可选：评论回复 / 私信 / 邮件回复，遵循独立触达预算与人工确认）
- **凭据与权限泛化**：将 `backend/services/xhs_credentials.py` 演进为 `backend/services/credentials/`，引入通用 `ChannelCredential` 与显式「机制 × 策略」scope（如 `channel:read`、`channel:write`、`channel:outreach`），严格继承「单渠道凭据失效绝不静默回退到全局凭据」铁律。
- **渠道演进梯度**：
  - **Tier 0（基准渠道）**：小红书适配器（零退化封装现有 `backend/tools/xhs/`、`backend/services/creator_stats/`、`backend/services/compliance/`）。
  - **Tier 1（高杠杆与自有阵地优先）**：自有阵地（个人博客 / Markdown / Git 静态站 / Newsletter，规避单平台封号风险）、公众号图文草稿箱、即刻 / X 等短洞察渠道。
  - **Tier 2（多模态与知识双向同步）**：播客/短视频口播稿与分镜包、Notion / Obsidian / GitHub 双向知识捕获与归档适配器。
- **双向 MCP 协议网关（基于 `backend/tools/runtime/`）**：
  - **MCP Server（对外）**：暴露只读认知检索、知识卡片/母本草稿查询、决策建议调用，以及受控的 `CaptureItem` / `ActionIntent` 提交工具（只入待审队列，不直接触发外部写操作），让 IDE、`omp` TUI、移动端语音/对话助手共享同一个个人增长大脑。
  - **MCP Client（对内）**：以插件形式接入外部搜索、RSS、笔记软件、日历与 CRM；所有外部返回强制标记 `trust_class = external_document` 与 `verified = False`，所有工具必须通过 `audit_tool_catalogue` 静态登记门禁。

### Plane 4 · Deterministic Execution & Trust Kernel（确定性执行与可信内核）

- **泛化 `EffectLedger`**：将现有 publish 六态机（`backend/state/effects.py`）与互动账本（`backend/db/engagement_effects.py`）的语义收拢至统一键空间：
  `(person_id, channel_id, effect_kind, idempotency_key)`，保持 `PREPARED → IN_FLIGHT → CONFIRMED / FAILED / UNKNOWN ↔ RECONCILING` 转换规则与 `Reconciler SPI` 一致。
- **轻量确定性调度与配额层（`backend/scheduler/`）**：替换现有的 `post_scheduler` stub，提供：
  - 基于持久化任务表的定时发布队列、周期性认知简报与周/月复盘触发器；
  - 租约互斥（复用 `backend/db/execution_leases.py` 语义，避免双执行）；
  - 渠道冷却窗、每日主动触达上限、并发任务数与每日 LLM 预算硬上限（触顶自动降级或暂停上报，绝不静默超支）。
- **受控 Artifact 级并行子图**：严格以 `backend/services/node_latency.py` 实测数据为开闸依据。在「一思多端」改写阶段，各渠道子图**只读共享** `CanonicalAsset`，**写隔离**到各自的渠道 Artifact 命名空间，从根本上避免 LangGraph state 并发写冲突。
- **Model Gateway v2**：扩展 `backend/models/router.py` 为 `Stage × Risk × Budget` 路由矩阵（如：日常捕获蒸馏用低成本快速模型，核心母本与高风险判断用强推理模型），并将 `backend/models/recovery_policy.py` 中已定义的 `DEGRADE_MODEL` / `ESCALATE_MODEL` 决策正式接入执行路径。
- **数据主权与可迁移性**：扩展 `backend/db/erasure.py`，同时提供两项个人主权底线能力：
  - **一键导出 `Portable Personal Archive`**：Markdown 知识库 + JSONL 决策/指标/捕获流水 + `PersonalModel` 完整 Revision 快照 + 媒体清单；
  - **分级彻底清除**：支持按单个 `channel_id` 解绑清理，或按 `person_id` 全量擦除（含外部可选 `hy-memory` 存储，沿用现有 `complete=false` 诚实报告语义）。

### Plane 5 · Multi-Objective Evaluation & Compounding Learning Plane（多目标评测与复合学习层）

将单一平台互动指标升级为四维 **Personal Growth Scorecard**：

| 维度 | 核心指标 | 数据来源 | 防止的偏差 |
| --- | --- | --- | --- |
| **认知复利** | 原创主张新增数、带证据支撑主张占比、输出反哺 `PersonalModel` 修订数 | `EvidenceGraph`、`PersonalModel` revision 历史、`CaptureItem` | 防止退化为只会洗稿/搬运的流量机器 |
| **跨平台传播** | 各渠道归一化曝光、深度完读/收藏/转发比、跨渠道往自有阵地导流数 | 各 `ChannelAdapter.sync_metrics` | 防止单渠道算法波动误导长期方向 |
| **关系与信任** | 高意图评论/提问数、`DecisionDataset` 采纳与满意率、老读者复访深度 | `RelationshipMemory`、`UserFeedback`、`DecisionDataset` | 防止唯阅读量论、忽视真实信任积累 |
| **个人杠杆与回报** | 单位内容人工耗时、人工改稿 span 压缩趋势（`port_learning`）、单位成果 LLM 成本、商单/咨询/产品转化归因 | `EventStore` 耗时/成本、`port_learning`、人工标记转化事件 | 防止投入产出失衡与无意义自动化堆砌 |

**评测与 Adaptive Harness 护栏**：复用 `scripts/benchmarks/harness_benchmarks.py` 与 `scripts/eval/run_gate.py`，补充四类离线评测语料：个人声音保真度（Voice Fidelity）、事实与证据溯源率（Grounding）、跨平台原生度（Native Fit）、合规零漏检（Safety/Compliance）。只有当离线回归基线稳定且达到样本阈值时，才按 A/B 门禁逐步启用 Adaptive Harness 参数调优。

### Plane 6 · Multi-Surface Personal Cockpit（全场景个人增长驾驶舱）

延续当前 **Atelier 设计系统**（通透中性底 + 精炼点缀 + 4 套配色 + 明暗双模 + 中英双语 + Harbor Glyphs），以渐进路由演进完成驾驶舱升级：

| 现有路由 / 入口 | 目标视图定位 | 核心功能与增量价值 |
| --- | --- | --- |
| `/start` | **Today / Personal Pulse** | 今日目标与 OKR 进度、Capture Inbox 快速收集条、待审 `EvidenceProposal` / `LearningSignal` / 草稿提醒、一键启动创作 |
| 新增 `/brain` | **Identity & Brain** | `PersonalModel` revision 编辑与历史对比（激活现有 `/api/creator-agent`）、`EvidenceGraph` 溯源浏览、知识卡片库与晋升审阅队列 |
| `/dashboard` & `/review` | **Multi-Channel Studio & Review** | 围绕 `CanonicalAsset` 展示多渠道原生派生并排预览、渠道差异检查、合规判定清单与统一人工发布闸门 |
| 新增 `/audience` | **Audience & Digital Twin** | `RelationshipMemory` 档案、`DecisionDataset` 回放、受控 Digital Twin 沙盒问答、待确认 `ActionIntent` 与执行收据 |
| `/analytics` & `/evaluation` | **Compounding Analytics & Review** | 四维 Personal Growth Scorecard、跨渠道对比、人工改稿收敛曲线、每周/每月自动化复盘报告 |
| `/settings` | **Channels & Governance** | 升级为 `PersonalIdentity` 与多渠道 `ChannelBinding` 管理、凭据/范围健康态、调度队列、预算与触达配额、数据导出/清除、MCP 接入管理 |
| `/tui`（`omp`）、CLI、MCP Server | **轻量高频入口** | 专注快速认知捕获、终端自由创作与外部 AI 助手调用，与 Web Cockpit 共享同一内核与权限 boundary |
| `/` 与 `/replay/:publicId` | **Public Portfolio & Proof** | 保留公开 Showcase 与 Replay，后续可扩展为个人公开认知橱窗与「可验证的思考过程」名片 |

---

## 3. 核心领域模型与协议演进

### 3.1 新旧实体映射与零破坏兼容策略

| 现有实体 / 表 | 目标实体 | 演进与兼容策略 |
| --- | --- | --- |
| `XhsAccount`（`backend/db/accounts.py`） | `PersonalIdentity` + `ChannelBinding` | **增量新增**两张表并建立映射列；每个存量 `XhsAccount` 自动幂等生成/绑定默认 `person_id` 与 `platform="xhs"` 的 `ChannelBinding`；现有 `/api/accounts` 与 `account_id` 参数持续兼容 |
| `CreatorModel`（`backend/creator_agent/models.py`） | `PersonalModel` | 保持表结构向后兼容，以 additive JSON 字段增补 `values_and_boundaries`、`growth_goals`、`skill_graph`；缺省值保证旧 revision 快照可读可回放 |
| Workflow run（`backend/db/workflows.py`） | `CanonicalAsset` + `ChannelDistributionRun` | 保留现有小红书 workflow 线程模型；新增 `CanonicalAsset` 作为母本表，`ChannelDistributionRun` 记录母本到某个 `channel_id` 的派生运行与 `thread_id` 关联 |
| `XhsCredential`（`backend/services/xhs_credentials.py`） | `ChannelCredential` | 抽离通用接口与 scope 解析器，保留 `xhs_credentials` 作为小红书适配器实现，绝不改变「账号不可用不回退全局」契约 |
| `publish_id` 账本 + `engagement_effects` | 泛化 `EffectLedger` | 新增 `person_id`、`channel_id`、`effect_kind` 维度（默认回填 `xhs`），保留旧幂等键前缀与只读历史兼容 |
| `evaluator_samples`（`docs/outcome-learning.md`） | 扩展多目标评分记录 | 保留既有 9 维质量与小红书 5 指标弱标签语义；新增独立 `growth_scorecard_snapshots` 存放四维跨渠道指标，不污染历史样本窗口 |

### 3.2 核心协议草案（Python Protocol 风格）

以下为目标 SPI 与核心母本模型的语义契约（实际落地时按 `docs/architecture-conventions.md` 分层拆分）：

```python
from typing import Literal, Protocol, Any

ChannelPlatform = Literal[
    "xhs", "own_site", "newsletter", "wechat_mp", "jike", "x", "podcast", "video", "notion", "obsidian"
]

class CanonicalAsset(Protocol):
    """平台无关的思想母本，是「一思多端」的唯一内容源头。"""
    asset_id: str
    person_id: str
    source_capture_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    model_revision: int
    thesis: str                  # 核心主张（一句话）
    structured_body: dict[str, Any]
    visual_concepts: tuple[dict[str, Any], ...]
    audience_intent: str         # 目标受众与阅读预期
    sensitivity: Literal["public", "unlisted", "private"]
    version: int

class ChannelAdapter(Protocol):
    """所有外部平台与自有阵地必须实现的统一插件协议。"""
    platform: ChannelPlatform
    capabilities: frozenset[str] # read / adapt / compliance / publish / sync / reconcile / engage

    async def read_signals(self, binding_id: str, query: dict[str, Any]) -> list[dict[str, Any]]: ...
    async def adapt_preview(self, asset: CanonicalAsset, binding_id: str, context: dict[str, Any]) -> dict[str, Any]: ...
    async def check_compliance(self, draft: dict[str, Any], binding_id: str) -> dict[str, Any]: ...
    async def publish_asset(self, draft: dict[str, Any], effect_key: str, binding_id: str) -> dict[str, Any]: ...
    async def sync_metrics(self, binding_id: str, cursor: str | None) -> dict[str, Any]: ...
    async def reconcile_effect(self, effect_key: str, binding_id: str) -> dict[str, Any]: ...
```

---

## 4. 分阶段架构升级路线图（M0 → M4）

### M0：主体解耦与内核归一化（激活既有资产）

- **目标**：消除主体与单平台账号的硬耦合，收口 `Goal` 与通用 `EffectLedger` 键空间，并用最小前端界面激活已经完工的 `/api/creator-agent`。
- **关键交付**：
  - 后端：新增 `PersonalIdentity` 与 `ChannelBinding` 表及存量 `XhsAccount` 自动映射；`Goal.compile_initial_state` 逐步覆盖剩余 `_run_graph_and_persist` 调用点；`EffectLedger` 接口引入 `(person_id, channel_id, effect_kind, idempotency_key)` 维度。
  - 前端：上线 `/brain` 首版（`PersonalModel` 只读/修订、`Model Revision` 历史、`LearningSignal` 与 `EvidenceProposal` 审阅队列），沿用 Atelier 设计系统。
  - 文档：补齐 ADR-0008。
- **涉及模块**：`backend/db/accounts.py`、`backend/creator_agent/`、`backend/state/goal.py`、`backend/state/effects.py`、`backend/api/routes/_wf_application.py`、`frontend/src/views/`（新增 `BrainView.vue`）、`frontend/src/router/`。
- **验收门禁（Exit Gate）**：
  - 存量小红书工作流、测试套件、公开 Showcase/Replay 零回归；
  - `docs/planning.md` 中的 `_run_graph_and_persist` 入口已全部通过 `Goal` 编译或显式登记例外；
  - 用户可在 Web 端完成一次「修改 `PersonalModel` → 生成新 revision → 审阅 `LearningSignal`」的完整闭环。
- **本阶段不做**：不接新平台、不做定时调度器、不做 MCP 网关、不做并行子图。

### M1：认知捕获与个人知识复利环

- **目标**：把增长引擎的起点从「追外部热点」前移到「沉淀个人真实认知与实践」。
- **关键交付**：
  - 后端：建立 `CaptureItem` 模型、统一 Capture Inbox API、CLI / `omp` TUI 快速捕获命令；扩展 `PersonalModel`（`values_and_boundaries`、`growth_goals`、`skill_graph`）；打通 `CaptureItem` → 蒸馏任务 → 知识卡片 + 只读 `EvidenceProposal` 管道，所有外部材料在 `ContextCompiler` 中强制 `trust_class` 与 `ttl_seconds` 标注。
  - 前端：`/start` 升级为 **Today / Personal Pulse**（今日目标、快捷捕获栏、待审提案入口、三模式创作启动器）。
- **涉及模块**：`backend/creator_agent/models.py`、`backend/creator_agent/proposals.py`、`backend/memory/promotion.py`、`backend/context/compiler.py`、`backend/cli/`、`backend/omp/extensions/`、`frontend/src/views/Home.vue`、`frontend/src/views/BrainView.vue`。
- **验收门禁（Exit Gate）**：
  - 支持从 Web、CLI、TUI 三端录入 `CaptureItem` 并追溯到 `EvidenceProposal`；
  - 未经人工确认的 `CaptureItem` 无法直接改写 `PersonalModel`（由单测强制断言）；
  - `context_compiler_baseline.py` 漂移校验通过。
- **本阶段不做**：不引入复杂向量图数据库、不做全网自动化爬取、不接第三方发帖副作用。

### M2：渠道 SPI 插件化与「一思多端」原生创作

- **目标**：从单平台小红书系统升级为可插拔的多渠道原生内容引擎，并建立自有阵地以对冲单平台风险。
- **关键交付**：
  - 架构与渠道：新建 `backend/channels/`（`ChannelAdapter` SPI + 注册表）；将现有小红书逻辑封装为 Tier 0 基准适配器；泛化 `backend/services/credentials/`；实现 `CanonicalAsset` 与 `ChannelDistributionRun`；交付首批 2–3 个高杠杆适配器（优先自有阵地 Markdown/Newsletter + 公众号草稿箱或即刻/X 之一）。
  - 执行与调度：上线轻量确定性调度与配额层 `backend/scheduler/`（取代 `post_scheduler` stub），支持定时发布队列、渠道冷却窗与每日上限；在 `node_latency.py` 实测确认多渠道改写成为串行瓶颈后，启用只读母本 + 写隔离 Artifact 的并行改写子图；落地 `Plan` 有序 DAG 与 `PlanVerifier`。
  - 前端：`/dashboard` 与 `/review` 升级支持 `CanonicalAsset` 多渠道派生预览、逐渠道合规检查与统一人工发布闸门；`/settings` 支持 `ChannelBinding` 管理。
  - 文档：补齐 ADR-0009、ADR-0010、ADR-0011。
- **涉及模块**：`backend/channels/`（新增）、`backend/scheduler/`（新增）、`backend/services/credentials/`（新增）、`backend/services/xhs_credentials.py`、`backend/tools/xhs/`、`backend/graph/plan.py`、`backend/services/node_latency.py`、`frontend/src/views/Review.vue`、`frontend/src/views/Dashboard.vue`、`frontend/src/views/Settings.vue`。
- **验收门禁（Exit Gate）**：
  - 一份 `CanonicalAsset` 可同时生成 ≥ 2 个渠道的原生派生稿并各自通过合规判定与人工审核；
  - 模拟崩溃重试时，跨渠道 `EffectLedger` 与 `reconcile_effect` 零重复副作用；
  - `test_catalogue_audit.py` 全绿，不存在未登记的外部写工具；
  - 小红书基准渠道回归全绿。
- **本阶段不做**：不接高风控自动化养号/群发私信、不做无审核全自动多平台群发。

### M3：读者关系复利、个人数字分身与 MCP 开放生态

- **目标**：把一次性公域流量沉淀为长期可信的读者关系，并把个人增长内核开放给个人全套 AI 工具链。
- **关键交付**：
  - 数字分身与关系：基于 `PersonalModel`、`EvidenceGraph` 与 `RelationshipMemory` 构建受控 **Digital Twin** 问答与决策接口（所有回答带证据溯源、不确定时诚实返回 `insufficient_evidence`）；所有外部触达/咨询/合作动作必须产生 `pending_confirmation` `ActionIntent`，确认后执行并落不可变 `ActionExecutionReceipt`。
  - 开放生态：上线双向 MCP 网关 `backend/mcp/`（Server 暴露只读认知/草稿/决策与受控 `ActionIntent` 提交；Client 降权接入外部工具与知识源并纳管 `audit_tool_catalogue`）；扩展 `backend/db/erasure.py` 支持一键导出 `Portable Personal Archive` 与按主体/渠道分级清除。
  - 前端：上线 `/audience` 驾驶舱（读者关系档案、`DecisionDataset`、Digital Twin 沙盒与 `ActionIntent` 审批队列）。
  - 文档：补齐 ADR-0012。
- **涉及模块**：`backend/mcp/`（新增）、`backend/creator_agent/advisor.py`、`backend/creator_agent/execution.py`、`backend/creator_agent/dataset.py`、`backend/db/erasure.py`、`backend/tools/runtime/`、`frontend/src/views/`（新增 `AudienceView.vue`）。
- **验收门禁（Exit Gate）**：
  - MCP Server 可被外部兼容客户端安全调用，且没有任何 MCP 工具能绕过 `ToolGateway` 或人工确认直接产生外发副作用；
  - MCP Client 返回的注入测试文本在 `ContextCompiler` 中被隔离标记为低信任 `external_document`；
  - 一键导出归档可在干净环境中完整校验恢复；
  - 按 `person_id` 彻底清除测试通过（覆盖 DB、artifact、checkpoint 与可选 `hy-memory`）。
- **本阶段不做**：不开放无鉴权公网代理发消息、不做绕过创作者审核的自动承诺或交易。

### M4：多目标复利学习与自适应个人增长 OS

- **目标**：建立超越流量虚荣指标的多目标个人增长反馈环，并在充分离线评测保障下引入精细化路由与受控自适应优化。
- **关键交付**：
  - 指标与复盘：上线四维 **Personal Growth Scorecard**（`growth_scorecard_snapshots`）与基于 `backend/scheduler/` 的自动化每周/每月《个人增长复盘简报》；把复盘洞察转化为待审 `LearningSignal` 与下周期选题建议。
  - 网关与恢复：`Model Gateway v2`（`backend/models/router.py`）上线 `Stage × Risk × Budget` 路由矩阵；正式接线 `backend/models/recovery_policy.py` 的 `DEGRADE_MODEL` / `ESCALATE_MODEL` 自动降级/升级策略与成本预算硬闸门。
  - 评测与自适应：扩充 `scripts/benchmarks/harness_benchmarks.py` 与 `scripts/eval/run_gate.py`，新增 Voice Fidelity、Grounding、多渠道原生度与合规零漏检评测集；达标后按 A/B 门禁开启受控 Adaptive Harness。
  - 前端：升级 `/analytics` 与 `/evaluation` 呈现四维复利看板、人工改稿收敛曲线与周期复盘存档。
  - 文档：补齐 ADR-0013。
- **涉及模块**：`backend/models/router.py`、`backend/models/recovery_policy.py`、`backend/services/creator_stats/`、`scripts/benchmarks/`、`scripts/eval/`、`frontend/src/views/Analytics.vue`、`frontend/src/views/EvaluationView.vue`。
- **验收门禁（Exit Gate）**：
  - 四维 Scorecard 均有真实或确定性可复核数据源，绝不编造空值指标；
  - Model Gateway 降级/升级切换与预算硬上限触发均具备集成测试与事件遥测；
  - 离线评测集在升级前后对比报告绿灯（Voice Fidelity / Grounding 不退化、合规零漏检）。
- **本阶段不做**：不因追求自动进化而放弃人工审核闸门；在没有稳定评测集前绝不开启全自动 prompt/权重改写。

### M5：运行时收口与 Tier 2 全渠道扩展（2026-12-27 续作）

- **目标**：把 M0–M4 已交付的数据模型与服务接入真实运行闭环，补齐 M1/M4 的遗留验收缺口，并按 Plane 3 演进梯度落地 Tier 2 渠道。
- **关键交付**：
  - 调度运行时：`backend/scheduler/runtime.py` 提供进程级共享 `SchedulerService`，生产注册 `PERIODIC_REVIEW` 处理器；按 ISO 周/自然月幂等自动排期 `auto_review:{cadence}:{period}` 任务；`backend/api/app.py` lifespan 启停常驻 tick 循环，`XHS_SCHEDULER_TICK_SECONDS` 控制间隔（空=60s，≤0 关闭循环但保留手动 `/api/scheduler/tick`）。手动 tick 路由复用同一已注册处理器的服务。
  - omp 捕获闭环：`xhsagent-ext` 新增 `xhs_capture` / `xhs_capture_distill` / `xhs_capture_list` / `xhs_capture_proposals` 四个工具与 `/xhs-capture` 命令；在普通与自由创作两种模式下均可用，捕获物仍只入待审队列，不直写 `PersonalModel`。
  - 受控 Adaptive Harness 门禁：`backend/services/adaptive_harness_gate.py` 要求「离线四门禁全通过 + 显式 `XHS_ADAPTIVE_HARNESS=1` opt-in」才返回 `enabled_for_ab`；只授权 `scripts/eval/run_gate.py --variant` 的 A/B 实验，绝不修改默认 `DefaultHarnessPolicy` / 路由 / 发布闸门。API：`GET /api/growth/adaptive-harness`，前端 Growth Scorecard Panel 展示当前门禁状态。
  - Tier 2 渠道：`backend/channels/local_bundle.py` 本地导出基类；新增 `podcast`（口播稿 + 章节 + Show Notes + 时长估算）、`video`（9:16 分镜表 + 口播/画面/时长）、`notion` / `obsidian`（YAML frontmatter 知识卡片 + 来源/证据回溯，Obsidian 含反链）适配器并注册进默认注册表。全部仅写入显式 `export_dir`，Markdown + JSON sidecar 摘要可对账，指标诚实返回 `has_data=false`。
  - 文档：补齐 ADR-0014；`.env.example` 与 `scripts/deploy.sh` 登记两个新环境变量。
- **验收门禁（Exit Gate）**：
  - 常驻循环按周/月幂等生成并执行周期复盘；重跑不重复建任务，手动 tick 能执行已注册的 `periodic_review` 处理器；
  - omp 扩展 `tsc --noEmit` 通过，四个捕获工具与 `/xhs-capture` 均注册且可在自由创作模式使用；
  - Adaptive Harness 门禁仅在「四门禁通过 + 显式 opt-in」时放行，默认保持 `awaiting_opt_in`；
  - Tier 2 本地导出可发布、可摘要对账、合规词表拦截有效，默认注册表暴露全部 9 个平台。

### M6：运行时可靠性与标准 MCP 传输层（2026-12-27 续作）

- **目标**：让 M5 的常驻调度与 M3 的 MCP 网关从「进程内契约」升级为可恢复、可被标准客户端接入、可配置外部工具的运行时。
- **关键交付**：
  - 调度可靠性：`SchedulerService.tick` 先回收租约已过期的 `LEASED` 任务（活跃租约不被抢占），并在同一 pass 重新执行；`ScheduledJob.next_attempt_at` 记录配额暂停后的最早重试时间，`PAUSED_QUOTA` 到期自动重评；`list_queued_owner_ids` 纳入 `PAUSED_QUOTA`，常驻 loop 不再遗漏配额恢复的 owner；`save_job(..., at=...)` 统一使用 tick 时钟保证日配额统计确定性。
  - 标准入站 MCP：新增认证后的原生 JSON-RPC 2.0 `POST /api/mcp`（单条/批量、notification 返回 202、标准 parse/invalid-request 错误、`ping`）与兼容旧客户端的 HTTP+SSE `GET /api/mcp/sse` + `POST /api/mcp/messages`（owner 隔离、有界内存会话 broker）；两种传输复用同一 `PersonalGrowthMcpServer` 与 6 个只读/意图工具边界。
  - 真实出站 MCP Client：新增 `HttpMcpInvoker`（JSON-RPC `tools/call`、超时/响应大小/allowlist 约束、可选 headers）与 `XHS_MCP_SERVERS_JSON` 环境配置（启动时严格校验 JSON 数组/唯一 server_id/http(s) URL）；`GET /api/mcp/client/servers` 与 `POST /api/mcp/client/invoke` 返回包装后的 L5 `external_document`（`verified=false`）观测，不泄露配置中的认证头。
  - omp 扩展的示例 MCP 地址更新为 `/api/mcp/sse`；文档补齐 ADR-0015，`.env.example` 与 `scripts/deploy.sh` 登记 `XHS_MCP_SERVERS_JSON`。
- **验收门禁（Exit Gate）**：
  - 过期租约被回收重跑、活跃租约不被抢占、配额暂停任务在窗口到期后自动恢复且不重复执行；
  - `POST /api/mcp` 通过原生 JSON-RPC 完成 initialize / ping / tools/list / tools/call，notification 与批量请求语义正确；
  - SSE session 跨 owner 发布被拒，`/messages` 将响应送达对应会话；
  - 出站 MCP 仅允许白名单工具，外部返回强制为 `external_document` / `verified=false` / L5；坏配置显式报错。

### M7：认知沉淀审批闭环与自动蒸馏（2026-12-27 续作）

- **目标**：把 Capture Inbox 的「捕获 → 蒸馏 → 只读 EvidenceProposal」与 PersonalModel 的 append-only revision 真正连成人工审批闭环，并让待蒸馏捕获自动沉淀。
- **关键交付**：
  - 提案采纳服务：`backend/services/proposal_adoption.py` 的 `adopt_capture_proposal()` 以 `expected_revision` 乐观锁把已蒸馏捕获的确定性 `EvidenceProposal` 采纳为模型 Evidence（含可选 draft preference），经既有 `CreatorModelStore.save()` 写入新 revision；同证据重复采纳幂等返回 `adopted=false, already_present=true`，不产生多余 revision。
  - 采纳 API：`POST /api/captures/{capture_id}/adopt`（请求体 `{account_id, expected_revision}`），校验账号归属、捕获归属与 distilled 状态，映射 404/409/400 错误。
  - 自动蒸馏：`distill_pending_captures(owner, limit)` 有界蒸馏 inbox 捕获；`CAPTURE_DIGEST` 处理器注册到共享调度运行时，运行时按 UTC 日幂等入队 `auto_capture_digest:{YYYY-MM-DD}`（仅当 owner 仍有 inbox 捕获时）；全程确定性、不调用 LLM、不直接改写模型。
  - 前端 `/brain`：Capture Inbox 对已蒸馏条目新增「采纳为模型证据」按钮（展示采纳中态），BrainView 携带当前 revision 调用采纳 API，处理成功/已采纳/版本冲突并刷新模型、revision、证据与提案。
- **验收门禁（Exit Gate）**：
  - 采纳生成 v+1 revision 且旧 revision 快照保持不变；过期版本返回 409；重复采纳不新增 revision；
  - 未蒸馏捕获不可采纳；跨 owner 不可见；无模型账号返回 404；
  - 定时 run_once 对含 inbox 捕获的 owner 入队并执行一次 CAPTURE_DIGEST，重复运行不重复蒸馏；有界限制正确报告 `limited`。

### M8：可携带个人档案的校验恢复（Archive v2，2026-12-27 续作）

- **目标**：闭合 M3 路线图的「一键导出归档可在干净环境中完整校验恢复」验收门禁，使 Portable Personal Archive 从只读备份升级为可验证、可幂等恢复的数据主权通道。
- **关键交付**：
  - 归档格式 v2：`export_personal_archive` 新增原始 `canonical_assets.jsonl`、`distribution_runs.jsonl`、`periodic_reviews.jsonl`（兼容 v1 的 identity/captures/revisions/decisions/scorecards/Markdown 卡）；`verify_personal_archive` 支持版本 1–2 并拒绝未知版本。
  - 恢复服务：`backend/services/archive_restore.py` 的 `restore_personal_archive(archive, owner_user_id, dry_run=True)` 先校验 SHA-256；在当前 owner 作用域下增量恢复身份/渠道/捕获/母本/分发运行/模型 revision 历史/决策/计分卡快照/周期复盘；已存在条目跳过不覆盖，重复导入不产生重复数据；`distribution_runs` 的旧 `channel_id` 重映射到新绑定渠道 id。
  - 历史 revision 只增不改导入：`DurableCreatorAgentRepository.restore_model_revision` 以 `ON CONFLICT DO NOTHING` 写入缺失快照，并仅在快照更新时推进当前模型指针，保留原始 revision 编号与 source。
  - 恢复 API：`POST /api/personal/archive/restore`（`{archive, dry_run}`，默认 dry-run），成功返回分区恢复/跳过计数、身份动作与 warnings；完整性失败返回 400 `ERROR_VALIDATION`。
  - 前端设置页「数据主权」新增「恢复可携带个人档案」：选择档案 JSON → 干跑预览（各分区待恢复数）→ 明确确认恢复 → 展示恢复摘要与 warnings；全程不导入凭据/登录态。
- **验收门禁（Exit Gate）**：
  - 干净环境（清空内存存储并换 owner）恢复出全部身份、2 个渠道、捕获、母本、分发运行、2 条模型修订、决策、计分卡与周期复盘；旧 owner 与新 owner 的 person_id 不混用；
  - dry-run 不写入任何存储；重复恢复全部计入 skipped_existing 且无重复记录；
  - 篡改任一文件或不支持格式版本在写入前被拒绝；API 与前端入口可用。

### M9：Tier 2 双向知识捕获（本地知识库 → Capture Inbox，2026-12-27 续作）

- **目标**：补齐 Plane 3 Tier 2 的「Notion / Obsidian / GitHub 双向知识捕获与归档适配器」中缺失的读取方向，并补齐 `github` 知识归档渠道。
- **关键交付**：
  - `github` 知识归档平台：`ChannelPlatform` 增加 `"github"`；`KnowledgeVaultAdapter` 支持 github（`github_knowledge_note` + `docs/knowledge/` 归档提示）；默认注册表注册 10 个渠道平台。
  - 有界本地 Markdown 扫描器：`backend/channels/knowledge/reader.py::scan_local_markdown` 只读取显式 `source_dir`，跳过隐藏目录/文件与符号链接，仅接受 `.md`/`.markdown`，上限 200 个文件、单文件 256 KiB 截断，确定性排序，提取首个 H1/文件名标题、可选 frontmatter tags 与 SHA-256 哈希。
  - 读取与捕获降级：`KnowledgeVaultAdapter.read_signals` 从 query 的 `source_dir`/`vault_dir` 读取；新增 `CaptureSourceKind.VAULT` 并纳入 `EXTERNAL_SOURCE_KINDS`，导入条目强制 `external_document`、`verified=false`、7 天 TTL，仍须蒸馏与人工采纳才能影响 PersonalModel。
  - 幂等导入：`backend/services/knowledge_import.py::import_channel_signals` 仅支持 `notion`/`obsidian`/`github`，用 `knowledge://{platform}/{relative_path}#{sha256[:12]}` 去重——重复导入跳过未变文件、文件变更生成新捕获；新增 `POST /api/channels/bindings/{channel_id}/import-knowledge`（owner 隔离 404，非法平台/缺失或无效 `source_dir` 返回 400，`limit` 1–200）。
  - 前端渠道治理：平台选项扩展为 11 个（补充 podcast/video/notion/obsidian/github），绑定表单支持可选 `source_dir`，知识渠道行内新增「导入知识」按钮并展示扫描/导入/跳过计数；文档补齐 ADR-0018。
- **验收门禁（Exit Gate）**：
  - 扫描器只返回显式目录内非隐藏 Markdown，遵守文件数/字节截断；GitHub 适配器产出可合规导出的知识卡片；
  - 导入捕获全部为 `vault` 来源、`external_document`、未核验、7 天 TTL；
  - 重复导入幂等跳过，文件修改产生新哈希捕获；跨 owner 与非法配置被拒绝。

### M10：受控定时发布与共享幂等账本（2026-12-27 续作）

- **目标**：补齐 M2 调度器中只有 `JobKind.PUBLISH` 枚举却无生产处理器的缺口，让人工审批通过的 CanonicalAsset 渠道分发运行可安全排期，并由常驻运行时经统一 `EffectLedger` 执行。
- **关键交付**：
  - 共享账本存储：`backend/services/effect_ledger_runtime.py` 提供进程级 EffectLedger store；渠道 API 路由在有 graph store 时用 graph store、否则用共享 store；`start_scheduler_runtime(app)` 在 lifespan 绑定 graph store、`stop_scheduler_runtime` 清空，保证交互发布与后台调度共享同一幂等账本。
  - 排期 API：`POST /api/channels/runs/{run_id}/schedule`（可选 `run_at` ISO-8601 归一 UTC、`dry_run`、`idempotency_key`）；仅 owner 可见且状态为 `approved` 的 run 可排期（其余 409，合规失败 409，坏时间 400），入队 `JobKind.PUBLISH` 载荷 `{run_id, dry_run}`。
  - 发布处理器：`backend/services/scheduled_publish.py::handle_scheduled_publish` 校验 payload.run_id 与渠道归属，调用既有 `publish_distribution_run`（批准/合规/E​ffectLedger 预占规则不变）；重复投递撞 EffectLedger 直接失败且不产生第二次文件写入。注册进共享 runtime service（与 `PERIODIC_REVIEW`、`CAPTURE_DIGEST` 并列）。
  - 前端工坊：已批准 run 增加「排期发布」按钮，调用排期 API（`dry_run=false`）并提示入队 job id；文档补齐 ADR-0019。
- **验收门禁（Exit Gate）**：
  - 未批准 run 调度被拒/任务失败无产物；批准后排期经 tick 执行完成并生成导出文件，EffectLedger 记录 CONFIRMED 且 run 状态 published；
  - 对同一 run 再排期/重复执行被 EffectLedger 拦截（或配额冷却暂停），不重复写文件；
  - 跨 owner 排期 404、坏时间 400、未来时间任务保持 queued 不提前执行；同 idempotency_key 返回同一 job。

### M11：UNKNOWN 副作用自动对账与渠道指标快照（2026-12-27 续作）

- **目标**：补齐最后一个无生产处理器的 `JobKind.METRICS_SYNC`，让丢失回执的 `UNKNOWN` 分发运行可自动对账，并把 `ChannelAdapter.sync_metrics()` 结果持久化为诚实快照。
- **关键交付**：
  - 指标快照持久化：`backend/db/channel_metrics.py` 定义 `ChannelMetricSnapshot`（snapshot_id/owner/person/channel/platform/has_data/impressions/engagements/saves_or_shares/conversions/cursor/raw/captured_at），内存 + Postgres `channel_metric_snapshots` 表，启动时随 `ensure_personal_growth_tables` 建表；无数据保持 `has_data=false` 与空值，不伪造 0。
  - 确定性同步服务：`backend/services/metrics_sync.py::sync_owner_metrics` 先列出 owner 的 `unknown` 且有 effect_key 的分发运行，经既有 `reconcile_distribution_run` + 共享 EffectLedger 对账（confirmed→published、failed→failed、仍不确定保持 unknown）；再对每个 active 渠道绑定调用 adapter `sync_metrics` 并写入快照；单条错误进入 `errors` 不拖垮整批。
  - 调度处理器与每日自动排期：`register_metrics_sync_handler` 注册 `JobKind.METRICS_SYNC` 到共享运行时；`run_once` 为拥有渠道绑定的 owner 按 UTC 日幂等入队 `auto_metrics_sync:{YYYY-MM-DD}`。至此四种 JobKind 均有生产处理器（PUBLISH/PERIODIC_REVIEW/CAPTURE_DIGEST/METRICS_SYNC）。
  - 读面与手动同步：`GET /api/channels/metrics/snapshots`（owner 隔离、可按 channel_id 过滤）与 `POST /api/channels/metrics/sync`；设置页渠道治理面板新增「同步渠道指标」按钮、最近同步摘要与快照 chip（诚实标注暂无数据）；文档补齐 ADR-0020。
- **验收门禁（Exit Gate）**：
  - UNKNOWN 运行有产物时自动对账为 published（账本 CONFIRMED），无产物时对账为 failed（账本 FAILED）；对账后不重复外部副作用；
  - 渠道指标同步创建快照，`has_data=true` 时保留真实数值，`has_data=false` 时数值为 null；
  - 每日自动入队幂等、重复 run_once 不重复任务；跨 owner 快照不可见。

### M12：Workflow 主体归因贯通（2026-12-27 续作）

- **目标**：把 M0 的 `PersonalIdentity` / `ChannelBinding` 与 `Goal` 可选主体字段真正接入默认 XHS 工作流起点与发布 EffectLedger，完成主体解耦的最后一公里。
- **关键交付**：
  - 起点解析：`backend/api/routes/_wf_application.py::_resolve_goal_subject` 在 `POST /api/workflow/start` 解析当前 owner 的 `PersonalIdentity` 与匹配 `account_ref` 的 `xhs` `ChannelBinding`（不存在则幂等创建），失败时记录 warning 并退回空归因，不阻塞既有启动。
  - State schema：`XHSGrowthState` 新增可选 `person_id: str` / `channel_ids: list[str]`；`Goal(..., person_id=..., channel_ids=...)` 仅在非空时写入初始状态，默认 28 键契约与旧 checkpoint 不变。
  - 发布账本归因：`backend/agents/publisher.py::publish_effect_attribution(state)` 提取主体与首个非空渠道 id，传入 `EffectLedger.begin(...)`；无归因的旧线程写入与原先字节完全一致，有归因的发布账本记录携带 `person_id` / `channel_id`。
  - 文档：补齐 ADR-0021；测试覆盖新启动注入、复用已有 xhs 绑定、身份失败降级、账本归因 helper 与 EffectLedger 落盘。
- **验收门禁（Exit Gate）**：
  - 启动新工作流后初始 state 含当前用户的 `person_id` 与匹配 xhs `channel_id`，并幂等创建/复用 XHS 绑定；
  - 第二次启动复用同一 person/channel id，不重复建绑定；
  - 主体解析失败时启动仍成功且初始状态保持旧 28 键（无 person_id/channel_ids）；
  - 带归因的发布 EffectLedger 记录持久化 `person_id`/`channel_id`，旧状态调用 attribution helper 返回空 dict。

### M13：MCP Server 只读知识面扩展（2026-12-27 续作）

- **目标**：兑现 Plane 3 的「只读认知检索、知识卡片/母本查询、决策建议」外部可访问承诺，把 Capture 知识卡、四维 Scorecard 与周期复盘加入 MCP 读面，同时保持零直写边界。
- **关键交付**：
  - `MCP_SERVER_TOOLS` 由 6 个扩展为 9 个（7 只读 + 2 意图级）：新增 `list_captures`（按 status/source_kind/tag/query/limit 1–100 过滤 owner 范围内的 Captures 与已蒸馏知识卡）、`get_growth_scorecard`（按 period_days 1–365 计算四维诚实计分卡）、`list_periodic_reviews`（limit 1–50 列出周期复盘简报）。
  - 三个新工具均 `access=read_only`、`mutates_external_state=False`，经既有 `_dispatch_tool` owner 作用域分发；非法枚举/参数返回 JSON-RPC -32602；`audit_mcp_server_surface` 仍证明零直写工具。
  - 既有 REST `/api/mcp/tools`、原生 JSON-RPC `POST /api/mcp` 与 HTTP+SSE 传输自动暴露扩展后的 9 个工具；ADR-0022 修订 ADR-0012 的工具数量约定。
  - 文档补齐 ADR-0022；测试更新为 9 工具并新增读面测试（owner 隔离、过滤、空态计分卡、复盘读取、非法参数）。
- **验收门禁（Exit Gate）**：
  - tools/list 返回 9 个工具且包含 3 个新只读工具，surface audit `passed=true`、`direct_write_tools=[]`；
  - `list_captures` 只返回调用 owner 的条目并支持 status/tag/query 过滤，已蒸馏条目携带知识卡；
  - `get_growth_scorecard` 无数据时诚实空态，`list_periodic_reviews` 仅返回 owner 复盘；非法 status 返回 -32602。

### M14：Capture → CanonicalAsset 生成闭环与采纳来源标记（2026-12-27 续作）

- **目标**：打通 Loop A 知识卡 → Loop B 思想母本，并把 Capture 提案采纳写入的 revision 与普通 creator_edit 区分开。
- **关键交付**：
  - 生成服务：`backend/services/capture_to_asset.py::create_canonical_asset_from_capture` 读取 owner 的已蒸馏 Capture，将确定性知识卡的 thesis/key_points/tags 投影为新的 CanonicalAsset（`source_capture_ids=[capture_id]`、隐私级别映射 sensitivity、保留 account_id）；未蒸馏 raise ValueError，缺失/跨 owner 返回 None。
  - API 与前端：新增 `POST /api/captures/{capture_id}/canonical-asset`（404/400 语义）；Capture Inbox 对已蒸馏条目新增「生成思想母本」按钮，调用 API、toast 成功并 emit `asset-created`（含新 asset_id）。
  - Revision 来源：`ModelRevisionSource` 新增 `proposal_adoption`；`CreatorModelStore.save` / repository `save_model` 支持可选 `source`（默认仍为 `creator_edit` 且默认调用不传该参数，保持旧 fake repo 与写入行为不变）；`adopt_capture_proposal` 传入 `PROPOSAL_ADOPTION`。
  - 文档：补齐 ADR-0023；前后端测试覆盖生成、owner 隔离、未蒸馏拒绝、采纳来源与组件按钮。
- **验收门禁（Exit Gate）**：
  - 已蒸馏 Capture 成功生成含来源血缘、关键词/标签与隐私级别的 CanonicalAsset；未蒸馏/跨 owner/缺失按 400/404 处理；
  - 采纳 Capture 提案产生的最新 revision source 为 `proposal_adoption`，旧 revision 仍为 `creator_edit`；
  - 前端按钮调用生成 API 并 emit 新 asset_id，组件测试与 type-check/i18n/build 全绿。

### M15：服务身份 Owner 委托（2026-12-27 续作）

- **目标**：修复 `service:omp` 伪 owner 导致 omp TUI / 服务令牌调用无法落入真实 Web 用户 Capture Inbox、PersonalModel 与 MCP 知识面的集成缺口。
- **关键交付**：
  - 认证依赖：`backend/api/deps.py` 的 `get_current_user` / `get_optional_user` 新增 `X-XHS-Owner-User-Id` 头；仅当 `XHS_SERVICE_TOKEN` 校验通过时生效，返回 `{id: owner, username: owner, service: True, delegated_by: "service:omp"}`；无头保持 `service:omp` 原身份；JWT 用户忽略该头。
  - 安全校验：owner 值上限 128 字符，禁止空白/控制字符与 `service:` 前缀；非法值抛 401 `TokenInvalidError`；委托身份 `id` 为真实 owner，不享受 service owner 绕过，照常受归属隔离约束。
  - 传播链路：新增 `XHS_OWNER_USER_ID` 环境变量（`.env.example` 注释、`scripts/deploy.sh` 透传）；`omp_bridge._execute_xhs_host_tool` 与 omp 扩展 `api_client`（配置 `ownerUserId`）在服务令牌存在时附加该头；空值默认行为不变。
  - 文档：补齐 ADR-0024；测试覆盖合法/非法头、JWT 忽略、委托捕获落入真实 owner 收件箱且跨 owner 404、无头旧身份不变、omp 扩展静态接线。
- **验收门禁（Exit Gate）**：
  - 带服务令牌 + 合法 owner 头的捕获 POST 存储 owner_user_id 为该 owner，并能在该 owner 的 list_captures 中读到；其他委托 owner 访问 404；
  - 非法委托头被 401 拒绝；JWT 请求不受头影响；默认无头仍为 `service:omp`；
  - `XHS_OWNER_USER_ID` 在环境模板与部署透传登记，omp 扩展 tsc 通过。

### M16：受控 Growth-Budget Adaptive Harness 变体（2026-12-27 续作）

- **目标**：为 Plane 5 的 Adaptive Harness 提供一个真实、受限、可经 E2/E3 注入链验证的变体，同时严守「离线四门禁 + 显式 opt-in、默认策略不变」红线。
- **关键交付**：
  - 变体策略：`backend/harness/adaptive.py::GrowthBudgetPolicy` 继承 `DefaultHarnessPolicy`，仅覆盖 8 个阶段（briefing/scouting/planning/creating/reviewing/publishing/analyzing/engaging）的 `context_budget`，全部预算位于 1500–6000 界内；其余阶段返回默认 None，模型路由/工具限额/升级目标继承不变。
  - 显式注入：工厂 `make_growth_budget_policy` 可通过 `XHS_HARNESS_POLICY=backend.harness.adaptive:make_growth_budget_policy` 或 `scripts/eval/run_gate.py --variant backend.harness.adaptive:make_growth_budget_policy` 加载；仅 `load_policy` 校验不会修改进程级当前策略。
  - 门禁联动：`resolve_controlled_adaptive_policy()` 仅在离线四门禁全过且 `XHS_ADAPTIVE_HARNESS=1` 显式 opt-in 时返回 `GrowthBudgetPolicy`，否则 `allowed=false / policy=None`，从不调用 `configure_policy`；新增只读 `GET /api/growth/adaptive-harness/variant` 返回 manifest、gate 决策与 policy_available。
  - 验证：E3 `run_gate.py --variant ... --fail-on-red` 实测 `variant` PASS 且 diff 仅 `context_budgets`；单元测试断言单轴 diff、预算上下界、门禁阻止/放行与全局默认策略不变；文档补齐 ADR-0025。
- **验收门禁（Exit Gate）**：
  - evaluate gate 未通过或未 opt-in 时 `policy_available=false`，通过且 opt-in 时 available=true，且进程 `get_policy()` 仍为 `DefaultHarnessPolicy`；
  - 变体 `describe` 与基线相比只差 `context_budgets`，所有预算在安全范围内；`load_policy(POLICY_SPEC)` 返回 `GrowthBudgetPolicy`；
  - `run_gate.py --variant` 通过并只报告 context_budgets 变化。

### M17：Growth Scorecard 消费渠道指标快照（2026-12-27 续作）

- **目标**：把 M11 持久化的 `ChannelMetricSnapshot` 接入四维 Growth Scorecard 与前端看板，使真实同步指标成为可达维度证据，同时保持旧运行公式与空态诚实性。
- **关键交付**：
  - 计分卡读取：`compute_growth_scorecard` 拉取 owner 最多 200 条快照并按 `channel_id` 取最新一条；仅 `has_data=true` 的计入曝光/互动，历史重复快照不重复累计。
  - 评分规则：有发放运行（distribution runs）时保持原公式 `(breadth*0.5 + approved_or_published_ratio*0.5)*100` 不变并附加 `metric_snapshots/metrics_with_data/synced_impressions/synced_engagements/engagement_rate` 明细；只有指标数据时按 `(breadth*0.5 + min(1, engagement_rate/0.08)*0.5)*100` 计算，缺 impressions 时退化为 `breadth*100`；`has_data=false` 不使空维度变为非空。
  - 前端：`GrowthScorecardPanel` 在 Cross-Channel Reach 卡片显示同步指标 chip（如 `200 synced views · 20 engagements`），en/zh 本地化；测试隔离补齐 `channel_metrics` 内存 store 复位。
  - 文档：补齐 ADR-0026；测试覆盖每渠道取最新、空快照不抬分、无 impressions 的广度分、运行公式不变与前端 chip。
- **验收门禁（Exit Gate）**：
  - 同渠道旧快照不计入，最新快照决定指标；`engagement_rate` 与 score 精确符合公式（示例 200/20 与 1/3 广度 → 66.67）；
  - 仅空快照时 Reach 仍为诚实空态；`has_data` 且无 impressions 时 value=33.33；
  - 前端同步指标 chip 正确渲染，i18n/type-check/build 全绿。

### M18：CLI 与 omp TUI 个人增长驾驶舱读面（2026-12-27 续作）

- **目标**：补齐 Plane 6 高频入口，让 CLI 与 omp TUI 共享同一套 Growth Scorecard / 周期复盘 / Portable Archive / Adaptive Harness 能力，而不只停留在 capture。
- **关键交付**：
  - CLI 命令（`backend/cli/main.py`）：新增 `scorecard`（富文本表格或 `--json`）、`reviews`、`generate-review`、`archive-export`（可 `-o` 写文件并做校验和验证）、`archive-restore`（默认 dry-run，`--apply` 才写入，校验失败 exit 1）、`adaptive-harness`（查看 gate + 变体可用性，不应用策略）。
  - omp TUI 工具（`xhsagent-ext`，全模式注册）：`xhs_growth_scorecard`（含 synced views/engagements 行）、`xhs_growth_reviews`、`xhs_growth_generate_review`、`xhs_adaptive_harness`（GET variant 信息）以及 `/xhs-growth` 命令。
  - 认证与安全：omp 工具复用现有 `api_client`（service token + M15 owner 委托）；CLI 直接调用既有服务层，Archive 恢复保持 dry-run 默认与 SHA-256 校验；Adaptive 保持只读/未应用。
  - 测试与文档：`tests/unit/cli/test_growth_cli.py` 覆盖 scorecard/review/adaptive/archive dry-run→apply→幂等→篡改拒绝；扩展 omp 扩展静态契约测试；补齐 ADR-0027。
- **验收门禁（Exit Gate）**：
  - CLI 所有新命令 exit 0 并输出预期内容/JSON；archive-restore 默认不写、`--apply` 后恢复成功、重复 apply 跳过、篡改 exit 1；
  - omp 扩展新增 4 工具与命令注册/端点正确且 `tsc --noEmit` 通过；
  - 后端全量 pytest 与 ruff 全绿。

---

## 5. 目录与模块演进映射

严格遵守 `docs/architecture-conventions.md` 的单向分层约束（`core` 无业务逻辑、`tools` 无状态且不互调、`services` 编排工具、`agents` 决策与更新状态、`graph` 只定义拓扑）：

```text
backend/
├── core/                  # 基础设施（保持无业务逻辑）
├── state/                 # 扩展 Goal / CanonicalAsset 视图 / 泛化 EffectLedger / 有序 Plan
├── creator_agent/         # 演进为 Personal Core：PersonalModel / EvidenceGraph / Twin / Intent
├── memory/                # CaptureItem 归档 + Memory Promotion + hy-memory（保持默认关闭可选）
├── context/               # ContextCompiler（强制 provenance、trust_class、TTL 与预算门禁）
├── channels/              # [新增 M2] ChannelAdapter SPI、注册表与各平台适配器
│   ├── protocol.py
│   ├── registry.py
│   ├── xhs/               # Tier 0 基准适配器（复用现有 tools/xhs、creator_stats、compliance）
│   ├── own_site/          # Tier 1 自有阵地（Markdown / Newsletter）
│   └── ...                # 后续按 ROI 递增接入公众号 / 即刻 / X / 知识库
├── scheduler/             # [新增 M2] 轻量确定性任务队列、周期复盘触发、冷却与配额治理
├── mcp/                   # [新增 M3] 双向 MCP 网关（Server 只读+Intent / Client 降权纳管）
├── services/
│   ├── credentials/       # [新增 M2] 泛化 ChannelCredential（收编 xhs_credentials.py）
│   ├── compliance/        # 通用底线规则 + 各渠道合规规则插件
│   └── ...
├── tools/runtime/         # ToolGateway + audit_tool_catalogue（覆盖新渠道与 MCP 工具）
├── models/                # Model Gateway v2（Stage x Risk x Budget + Recovery 执行）
├── graph/                 # 主图拓扑、CanonicalAsset 多端并行子图、PlanVerifier
├── db/                    # 新增 PersonalIdentity / ChannelBinding / Capture / Scorecard / Archive
├── api/routes/            # 兼容既有端点，增量开放 /api/personal、/api/captures、/api/channels、/api/scheduler
├── cli/ & omp/            # 扩展快速捕获、个人简报与 MCP 桥接命令
└── ...

frontend/src/
├── views/
│   ├── Home.vue           # M1 升级为 Today / Personal Pulse
│   ├── BrainView.vue      # [新增 M0] Identity & Brain（PersonalModel / Revisions / Proposals）
│   ├── Dashboard.vue      # M2 升级为 Multi-Channel Studio
│   ├── Review.vue         # M2 升级为跨渠道并排预览与统一发布闸门
│   ├── AudienceView.vue   # [新增 M3] Audience & Digital Twin（关系记忆 / ActionIntent / 收据）
│   ├── Analytics.vue      # M4 升级为四维 Compounding Analytics
│   ├── EvaluationView.vue # M4 升级为评测与周期复盘存档
│   └── Settings.vue       # M2/M3 升级为渠道绑定、配额、MCP 与数据主权管理
└── ...
```

---

## 6. 关键架构风险、红线守卫与缓解矩阵

| 风险 | 典型失效模式 | 架构级守卫与缓解措施 |
| --- | --- | --- |
| **平台风控与账号封禁** | 单平台规则变动或自动化触达过频导致账号受损 | 反检测/伪装永不回流；渠道凭据严格隔离不回退；冷却窗与每日主动触达硬上限；优先落地自有阵地（博客/Newsletter）对冲单平台单点风险 |
| **流量指标腐蚀个人判断** | 系统为了迎合短期点赞/爆款率不断偏移个人价值观与表达风格 | 坚守 ADR-0001 / ADR-0002；外部指标与读者反馈只产出待审 `LearningSignal`，绝不自动改写 `PersonalModel`；Scorecard 平衡认知复利与信任关系权重 |
| **外部捕获与 MCP 注入** | 网页/RSS/MCP 工具返回恶意指令诱导模型越权外发或泄漏隐私 | 所有外部内容强制标记 `trust_class = external_document` 与 `verified = False`；`ToolGateway` + `audit_tool_catalogue` 静态门禁拦截未登记写能力；MCP Server 只允许读与提交 `pending_confirmation` Intent |
| **并行与定时调度重复副作用** | 多渠道并发或进程重启导致重复发帖、重复回复 | 扩展后的统一 `EffectLedger` 要求提交前 pre-claim + 租约互斥 + `reconcile_effect` 查证（`UNKNOWN ≠ FAILED`），重试撞账本不撞平台 |
| **一思多端退化为低质洗稿** | 同一段话机械换壳群发多平台，损害个人品牌可信度 | 渠道适配强制走原生结构/语气规范；离线评测纳入 Voice Fidelity 与 Native Fit；发布前保留人工确认闸门 |
| **复杂度失控与维护过载** | 过早引入分布式队列/图数据库/全动态规划导致单人或小团队维护瘫痪 | 严格按 M0→M4 闸门推进；并行化必须由 `node_latency.py` 实测证据触发；不重写执行内核；单进程部署保持开箱可运行 |

---

## 7. 新 ADR 规划清单（衔接既有 ADR-0001 至 ADR-0007）

| 编号 | 建议标题 | 绑定里程碑 | 核心裁决问题 |
| --- | --- | --- | --- |
| **ADR-0008** | `PersonalIdentity` 与 `ChannelBinding` 解耦边界 | M0 | 明确 `person_id` 为数据主权与认知归属根，旧 `account_id` 兼容映射规则 |
| **ADR-0009** | `ChannelAdapter` SPI 与跨渠道 `EffectLedger` / `Reconciler` 协议 | M2 | 规定新渠道接入必须实现的最小契约、幂等键格式与未知态对账义务 |
| **ADR-0010** | `CanonicalAsset` 母本与多端派生写隔离约定 | M2 | 固定「母本只读共享、渠道 Artifact 写隔离」，禁止并行子图直写共享状态 |
| **ADR-0011** | 轻量确定性调度器与租约/配额治理边界 | M2 | 明确为何采用内建持久化队列+租约而非引入外部重型编排引擎，以及预算硬上限行为 |
| **ADR-0012** | 双向 MCP 网关安全边界与静态审计约束 | M3 | 明确 MCP Server 最小权限集、MCP Client 信任降权与 `audit_tool_catalogue` 强约束 |
| **ADR-0013** | 多目标个人增长归因与人工审阅不可绕过准则 | M4 | 固化四维 Scorecard 的权重原则与 Adaptive Harness 的离线评测开闸门槛 |

---

## 8. M0 立即行动项（首批 3 个可执行切片）

以下 3 个切片可直接作为 `.trellis/tasks/` 任务启动，互不阻塞且均保持小红书既有功能零退化：

1. **切片 M0-1：主体与渠道映射层（`PersonalIdentity` + `ChannelBinding`）**
   - 范围：新增 `backend/db/personal_identity.py`（或增量迁移 `backend/db/accounts.py`），定义 `person_id`、`channel_id`、`platform`，对存量 `XhsAccount` 提供幂等回填与兼容读写；补齐 **ADR-0008**。
   - 验收：新增单测覆盖存量兼容、多渠道挂载同一 `person_id`、跨主体越权拒绝；既有账号相关 `pytest` 全绿。
2. **切片 M0-2：`Goal` 编译入口收口与 `EffectLedger` 维度泛化预留**
   - 范围：逐一梳理 `docs/planning.md` 登记的 `_run_graph_and_persist` 调用点，收口至 `Goal.compile_initial_state`（或显式登记豁免理由）；为 `backend/state/effects.py` 的记录结构增加可选 `person_id` / `channel_id` / `effect_kind` 默认维度（旧键零迁移）。
   - 验收：`pytest tests/unit/scripts/test_planning_claims.py` 及 `tests/unit/state/`、`tests/unit/agents/` 发布账本测试全绿。
3. **切片 M0-3：前端 `/brain` 首版（激活 `/api/creator-agent`）**
   - 范围：在 Atelier 设计系统下新增 `frontend/src/views/BrainView.vue` 与路由 `/brain`，对接现有 `GET/PUT /api/creator-agent/model`、`GET /api/creator-agent/model/revisions`、`GET/POST /api/creator-agent/learning-signals` 与 `EvidenceProposal` 只读视图，并补充中英双语 i18n 与组件测试。
   - 验收：`npm run type-check`、`npm run i18n:check`、`npm run test:run`、`npm run build` 全绿；Playwright Visual QA 在明暗双模与四套配色下 `overflow=0 errors=0`。

---

## 9. 架构升级实施状态矩阵（M0–M24）

| 里程碑 | 状态 | 核心交付能力 | 对应 ADR | 主要 API / 前端入口 | 关键校验 |
| --- | --- | --- | --- | --- | --- |
| **M0** | 已完成 | `PersonalIdentity` + `ChannelBinding` 解耦、`EffectLedger`/`Goal` 维度归一化、`/brain` 首版工作台 | ADR-0008 | `/api/personal/*`、`/brain` | 身份与渠道隔离测试、规划不变量全绿 |
| **M1** | 已完成 | Capture Inbox 确定性蒸馏（外源强制降权 `EXTERNAL_DOCUMENT` + `verified=false`）、`PersonalModel` 价值观/目标/技能图谱扩展、CLI `capture`、Today Pulse | — | `/api/captures/*`、`/start`、`/brain` | `context_compiler_baseline.py --compare` 零漂移 |
| **M2** | 已完成 | `ChannelCredential` SPI、`ChannelAdapter` SPI（`xhs`、`own_site`、`wechat_mp`、`jike`、`x`）、`CanonicalAsset` 写隔离并行适配与 `EffectLedger` 预占/对账、有序 DAG `PlanVerifier`、轻量调度器与硬配额上限 | ADR-0009、ADR-0010、ADR-0011 | `/api/channels/*`、`/api/scheduler/*`、`/review`（工坊模式）、`/settings`（渠道治理） | 重复发布拦截、配额熔断、目录审计与静态锚点全绿 |
| **M3** | 已完成 | 有据问答与诚实拒答的数字分身、双向 MCP 网关（6 个只读/意图工具 + 出站 L5 不可信沙盒）、SHA-256 可携带个人档案导出/核验与分级擦除 | ADR-0012 | `/api/creator-agent/digital-twin/ask`、`/api/mcp/*`、`/api/personal/archive/export`、`/audience`、`/settings`（数据主权） | 零直写审计、篡改检测、警告透传诚实性全绿 |
| **M4** | 已完成 | 四维个人增长计分卡（30/25/25/20，诚实空状态）、只读周期复盘与 `PERIODIC_REVIEW` 调度钩子、Model Gateway v2（预算硬限 + 恢复审计链）、零联网四门禁离线评测基准 | ADR-0013 | `/api/growth/*`、`/analytics`、`/evaluation`、`scripts/benchmarks/personal_growth_eval.py` | 4 项硬门禁全 PASS、`adaptive_harness_eligible=true` |
| **M5** | 已完成（2026-12-27 续作） | 调度器常驻自动 loop + `PERIODIC_REVIEW` 生产注册 + 周/月复盘幂等自动排期；omp 捕获工具与 `/xhs-capture`；受控 Adaptive Harness 门禁（离线四门禁 + 显式 opt-in，仅限 A/B variant）；Tier 2 本地渠道包 `podcast` / `video` / `notion` / `obsidian` | ADR-0014 | `backend/scheduler/runtime.py`、`/api/scheduler/tick`、`/api/growth/adaptive-harness`、omp 扩展、`backend/channels/{podcast,video,knowledge}/` | 自动复盘幂等与路由执行测试、门禁 opt-in 测试、Tier 2 导出摘要对账、omp `tsc --noEmit` 全绿 |
| **M6** | 已完成（2026-12-27 续作） | 调度器租约过期回收 + `PAUSED_QUOTA` 到期自动重试 + tick 时钟确定性；标准 MCP 原生 JSON-RPC `POST /api/mcp` 与 HTTP+SSE `/api/mcp/sse`、`/api/mcp/messages`；`HttpMcpInvoker` + `XHS_MCP_SERVERS_JSON` 出站 Client 与 `/api/mcp/client/*` 接口（L5 不可信隔离） | ADR-0015 | `/api/mcp`、`/api/mcp/sse`、`/api/mcp/client/servers`、`/api/mcp/client/invoke`、`backend/mcp/transports.py` | 租约回收/配额恢复测试、原生 JSON-RPC/SSE 测试、allowlist 与不可信观测测试全绿 |
| **M7** | 已完成（2026-12-27 续作） | Capture `EvidenceProposal` 人工确认采纳为 PersonalModel 新 revision（乐观锁 + 幂等）；每日有界自动蒸馏 `CAPTURE_DIGEST` 调度处理器与运行时入队；`/brain` Capture Inbox 采纳按钮与冲突反馈 | ADR-0016 | `POST /api/captures/{id}/adopt`、`backend/services/proposal_adoption.py`、`backend/scheduler/runtime.py`、`frontend/src/components/CaptureInboxPanel.vue`、`frontend/src/views/BrainView.vue` | 采纳 revision/幂等/冲突/越权测试、自动蒸馏幂等与有界测试、前端采纳组件测试与 type-check 全绿 |
| **M8** | 已完成（2026-12-27 续作） | Portable Archive v2：原始母本/分发运行/周期复盘 JSONL + SHA-256 校验；干净环境/新 owner 增量幂等恢复身份、渠道、捕获、母本、运行、模型 revision 历史、决策、计分卡与复盘；`/api/personal/archive/restore` 默认 dry-run；设置页数据主权恢复入口（选择文件→预览→确认） | ADR-0017 | `backend/services/archive_restore.py`、`POST /api/personal/archive/restore`、`backend/db/creator_agent.py::restore_model_revision`、`frontend/src/components/settings/DataSovereigntyPanel.vue` | 干净环境完整恢复/干跑不写/重复导入幂等/篡改与版本拒绝测试、路由测试、前端 type-check/i18n/build 全绿 |
| **M9** | 已完成（2026-12-27 续作） | Tier 2 双向知识捕获：`github` 知识归档适配器（默认注册表 10 平台）；有界本地 Markdown 扫描（隐藏/符号链接跳过、200 文件、256KiB 截断、SHA-256）；`vault` 来源强制外源降级；`import_channel_signals` 幂等导入（未变跳过、变更新捕获）与 `POST /api/channels/bindings/{id}/import-knowledge`；设置页渠道治理导入按钮与 source_dir 配置 | ADR-0018 | `backend/channels/knowledge/reader.py`、`backend/services/knowledge_import.py`、`POST /api/channels/bindings/{id}/import-knowledge`、`frontend/src/components/settings/ChannelsGovernancePanel.vue` | 扫描边界/截断、GitHub 适配、vault 不可信降级、幂等与变更导入、owner 隔离测试全绿 |
| **M10** | 已完成（2026-12-27 续作） | 共享进程级 EffectLedger runtime（API 与后台调度共用，lifespan 绑定/解绑 graph store）；`POST /api/channels/runs/{id}/schedule` 仅批准 run 可排期（ISO run_at/幂等 key）；`scheduled_publish` handler 接入 `JobKind.PUBLISH`，经既有批准/合规/预占守卫执行并拦截重复副作用；工坊新增「排期发布」按钮 | ADR-0019 | `backend/services/effect_ledger_runtime.py`、`backend/services/scheduled_publish.py`、`POST /api/channels/runs/{id}/schedule`、`frontend/src/components/MultiChannelStudioPanel.vue` | 未批准拒绝、审批后调度完成、重复撞账本零副作用、跨 owner/坏时间/未来时间与幂等排期测试全绿 |
| **M11** | 已完成（2026-12-27 续作） | `ChannelMetricSnapshot` 持久化（内存+Postgres）；`METRICS_SYNC` 处理器自动对账 UNKNOWN 分发运行（共享账本 CONFIRMED/FAILED/UNKNOWN）并按 active 渠道绑定写入 `sync_metrics` 诚实快照；每日 `auto_metrics_sync` 幂等排期；`/api/channels/metrics/snapshots` 与 `/metrics/sync`；治理面板同步按钮与快照 chip | ADR-0020 | `backend/db/channel_metrics.py`、`backend/services/metrics_sync.py`、`GET/POST /api/channels/metrics/*`、`frontend/src/components/settings/ChannelsGovernancePanel.vue` | UNKNOWN 对账确认/失败、快照真实/空值、每日幂等入队、owner 隔离测试全绿 |
| **M12** | 已完成（2026-12-27 续作） | `POST /api/workflow/start` 解析 owner `PersonalIdentity` 与 xhs `ChannelBinding`（幂等创建/复用）写入 `Goal.person_id/channel_ids`；`XHSGrowthState` 可选声明主体字段；`publisher` 将 `person_id/channel_id` 写入发布 `EffectLedger.begin`（无归因保持旧记录不变）；解析失败安全降级 | ADR-0021 | `backend/api/routes/_wf_application.py`、`backend/state/schema.py`、`backend/agents/publisher.py` | 启动注入/复用绑定/失败降级测试、attribution helper 与 EffectLedger 落盘测试全绿 |
| **M13** | 已完成（2026-12-27 续作） | MCP Server 扩展为 9 工具（7 只读 + 2 意图级）：新增 `list_captures`（status/source_kind/tag/query/limit 过滤的知识卡读面）、`get_growth_scorecard`（四维计分卡诚实空态）、`list_periodic_reviews`（周期复盘）；全部 owner 作用域、自动经 REST/JSON-RPC/SSE 暴露，仍零直写审计通过 | ADR-0022 | `backend/mcp/server.py`、`/api/mcp/tools`、`POST /api/mcp`、`GET /api/mcp/sse` | 9 工具 surface audit、owner 隔离/过滤/空态/非法参数测试全绿 |
| **M14** | 已完成（2026-12-27 续作） | Capture 知识卡 → `CanonicalAsset` 生成服务与 `POST /api/captures/{id}/canonical-asset`；Capture Inbox「生成思想母本」按钮并 emit asset-created；`ModelRevisionSource.PROPOSAL_ADOPTION` + `save_model(source=...)` 默认路径不变，提案采纳 revision 标记为 proposal_adoption | ADR-0023 | `backend/services/capture_to_asset.py`、`POST /api/captures/{id}/canonical-asset`、`frontend/src/components/CaptureInboxPanel.vue`、`backend/creator_agent/models.py` | 生成 lineage/隐私/未蒸馏拒绝/owner 隔离测试、proposal_adoption 来源测试、前端组件测试全绿 |
| **M15** | 已完成（2026-12-27 续作） | 服务令牌可信 Owner 委托：`X-XHS-Owner-User-Id` 仅对有效 `XHS_SERVICE_TOKEN` 生效（JWT 忽略）；无头保持 `service:omp`；委托身份受普通 owner 隔离；`XHS_OWNER_USER_ID` 经 `.env.example`/deploy 透传到 omp bridge host tools 与 omp 扩展 api_client；非法头 401 | ADR-0024 | `backend/api/deps.py`、`backend/services/omp_bridge.py`、`backend/omp/extensions/xhsagent-ext/src/{config,api_client}.ts` | 委托捕获落真实 owner 收件箱、跨 owner 404、非法头拒绝、JWT 忽略、无头旧身份、omp tsc 测试全绿 |
| **M16** | 已完成（2026-12-27 续作） | 受控 Adaptive Harness 变体：`GrowthBudgetPolicy` 仅调整 8 个阶段的上下文预算（1500–6000 有界），其余决策继承默认；`XHS_HARNESS_POLICY` / `run_gate --variant` 显式注入；`resolve_controlled_adaptive_policy` + 只读 `GET /api/growth/adaptive-harness/variant` 需离线四门禁 + 显式 opt-in，从不改全局默认策略 | ADR-0025 | `backend/harness/adaptive.py`、`GET /api/growth/adaptive-harness/variant`、`scripts/eval/run_gate.py --variant` | 单轴 diff/预算上下界/门禁放行与阻止/默认策略不变测试、E3 gate 实测 PASS 且仅 context_budgets 变化 |
| **M17** | 已完成（2026-12-27 续作） | Growth Scorecard 消费渠道指标快照：每渠道取最新快照、仅 `has_data=true` 计入曝光/互动；有 runs 保持旧公式并附加指标明细，仅指标时按广度+互动率（≤8% 归一）或广度评分；前端 Cross-Channel Reach 卡片显示同步指标 chip | ADR-0026 | `backend/services/growth_scorecard.py`、`frontend/src/components/GrowthScorecardPanel.vue` | 每渠道最新/空快照诚实/无 impressions 退化/公式与前端 chip 测试全绿 |
| **M18** | 已完成（2026-12-27 续作） | CLI 新增 `scorecard`/`reviews`/`generate-review`/`archive-export`/`archive-restore`/`adaptive-harness`（--json、archive dry-run 默认 + --apply）；omp 扩展新增 `xhs_growth_scorecard`、`xhs_growth_reviews`、`xhs_growth_generate_review`、`xhs_adaptive_harness` 与 `/xhs-growth`，复用 api_client 认证/owner 委托 | ADR-0027 | `backend/cli/main.py`、`backend/omp/extensions/xhsagent-ext/src/tools/growth_*.ts`、`backend/omp/extensions/xhsagent-ext/src/tools/adaptive_harness.ts` | CLI 6 命令与 archive 往返/dry-run/篡改测试、omp 静态契约与 tsc 全绿 |
| **M19** | 已完成（2026-12-27 续作） | 产品与仓库全面升级为 Personal Growth OS：GitHub 仓库更名 `PersonalGrowthOS`、Python 包 `personal-growth-os`、前端包 `personal-growth-os-frontend`、CLI 主名 `pgos`（保留 `xhs-growth` 别名）、API 标题更新；中英文 README 重写并新增品牌横幅；公开 Showcase 升级为新定位与「六大增长平面」双语产品介绍区，全局品牌/SEO/登录/引导文案同步 | ADR-0028 | `README.md`、`README.zh-CN.md`、`pyproject.toml`、`backend/cli/main.py`、`frontend/src/views/Showcase.vue`、`frontend/src/locales/*.json`、`docs/assets/brand/personal-growth-os-banner.svg` | 后端/前端全量回归、CLI 与 omp 契约、OpenAPI/引用校验、i18n 对称与生产构建全绿 |
| **M20** | 已完成（2026-12-28 续作） | 公网主域名迁移至 `pgos.jameryw.dev`：Alidns A 记录、VPS 边缘 Nginx 反代与源站 Let's Encrypt ECC 证书/vhost、旧域名 `xhs.jameryw.dev` 301 保留路径/查询跳转；README、中文 README、ADR、部署文档与 GitHub homepage 同步；源站 `/test/xhs` 拉取并部署最新 `main`，线上主页与项目介绍同步为新品牌 | ADR-0029 | `README.md`、`README.zh-CN.md`、`docs/deployment.md`、`docs/adr/0029-public-domain-migration.md`、VPS/源站 Nginx、GitHub repository homepage | DNS 解析、新域 HTTPS 200、旧域 301 保留路径/查询、线上标题与构建资产、健康检查与公开页冒烟全绿 |
| **M21** | 已完成（2026-12-28 续作） | 渠道扩展至 16 个原生平台：新增红果短剧（9:16 短剧生产与上线包、90s/集、100+ 字简介、AI 标注清单）、抖音、哔哩哔哩、知乎、微博原生本地导出包；X 升级为 `XChannelAdapter`：280 权重字符线程（CJK/emoji=2、URL=23）、OAuth 2.0 用户上下文令牌调用 X API v2 `POST /2/tweets` 真发、部分线程/网络异常返回 UNKNOWN 并保留 `external_ids`、无令牌回退本地导出；渠道绑定配置响应脱敏；Showcase 新增 `#channels` 16 渠道矩阵、README/项目说明/GitHub description 全面突出多平台多渠道 | ADR-0030 | `backend/channels/{x,hongguo,editorial}/`、`backend/channels/protocol.py`、`backend/services/credentials/protocol.py`、`backend/db/personal_identity.py`、`frontend/src/views/Showcase.vue`、`frontend/src/locales/*.json`、`README.md`、`README.zh-CN.md` | X 实发/部分失败/本地回退/权重限制与 5 个新平台格式/合规/导出测试、凭证契约与配置脱敏测试、Showcase 16 渠道矩阵与 UI 本地化测试、i18n/type-check/build 全绿 |
| **M22** | 已完成（2026-12-28 续作） | Showcase 新增 6 个可展开的多渠道案例样例（X 线程、红果短剧提案、抖音口播、哔哩哔哩视频资料包、知乎回答、微博清单），分别展示切入角度、结构要点与原生交付物；明确标注为演示样例、非客户实绩或平台背书；保留真实公开案例与回放区块 | — | `frontend/src/views/Showcase.vue`、`frontend/src/locales/{en,zh-CN}.json`、`frontend/tests/components/Showcase.spec.ts`、`README.md`、`README.zh-CN.md` | 6 个样例卡片与 CTA 测试、中英样例文案对称、i18n/type-check/build 全绿、线上截图确认渲染 |
| **M23** | 已完成（2026-12-28 续作） | 展示聚焦 8 个主流渠道（小红书、X、红果短剧、抖音、哔哩哔哩、知乎、微博、微信公众号），公开 Showcase 渠道矩阵、Hero/SEO、README 与 GitHub description 去除小众渠道展示；新增 `PlatformMark.vue` 为 8 个平台绘制专属 SVG 标识并用于渠道矩阵、样例卡片、渠道治理绑定列表与工坊草稿卡片；主绑定下拉仅保留 8 主流平台；8 个兼容适配器保留在后端注册表与 API 中不破坏既有绑定，公开文案明确区分 | ADR-0031 | `frontend/src/components/PlatformMark.vue`、`frontend/src/views/Showcase.vue`、`frontend/src/components/settings/ChannelsGovernancePanel.vue`、`frontend/src/components/MultiChannelStudioPanel.vue`、`frontend/src/locales/*.json`、`README.md`、`README.zh-CN.md` | 8 平台标识渲染与 Showcase 矩阵/样例测试、治理下拉 8 项测试、类型检查/i18n/build 全绿、线上页面与截图确认 |
| **M24** | 已完成（2026-12-29 续作） | Showcase 新增 `#workspace` 工作台实景展区：5 张当前界面截图（工作流仪表盘、内容审核、复利分析、渠道治理、工作流历史），以浏览器窗口边框/路由栏展示并标注「演示数据 / 虚构演示数据」；用 visual-qa 确定性 fixture 截图（补齐 growth 四接口、PersonalIdentity + 8 渠道绑定、MCP 审计/工具、调度器配额/任务、渠道指标快照，0 溢出 0 控制台错误），截图通过 Vite 静态导入输出至 `/assets/`（自动哈希） | — | `frontend/src/assets/showcase/workspace-*.png`、`frontend/src/views/Showcase.vue`、`frontend/src/locales/*.json`、`frontend/scripts/visual-qa.mjs`、`frontend/tests/components/Showcase.spec.ts`、`README.md`、`README.zh-CN.md` | visual-qa 5 页 0 错误/0 未 mock 接口、Showcase 5 张实拍测试、i18n/type-check/build 全绿、线上截图确认 |

### M19 品牌与定位升级（2026-12-27）

架构升级完成后，产品实际能力已覆盖个人认知主权、跨渠道表达、受众关系与四维复利，但仓库名、包元数据、README 与公开产品介绍页仍停留在单平台叙事。M19 以兼容方式完成全站定位升级：

- **仓库与产品**：GitHub 仓库更名为 `JameryW/PersonalGrowthOS`，产品名统一为 **Personal Growth OS / 个人增长操作系统**；定位语为「AI 时代的个人增长操作系统」。
- **元数据**：`pyproject.toml` 发行包改为 `personal-growth-os`，前端包改为 `personal-growth-os-frontend`，FastAPI 标题改为 `Personal Growth OS`；CLI 主命令改为 `pgos`，保留 `xhs-growth` 别名与既有数据/API/环境变量契约。
- **README**：中英文 README 重写为新产品定位，覆盖六大增长平面、四维计分卡、确定性内核保证、四端入口、架构与快速开始，并嵌入品牌横幅。
- **产品介绍页**：公开 Showcase 更新 hero、SEO、页脚与全局品牌，新增双语 `#platform` 六大增长平面区块；中文与英文 key 保持完全对称。
- **兼容承诺**：数据库 schema、API 路由与响应结构、归档格式、`XHS_*` 环境变量、`xhs_*` MCP/omp 工具名、`xhsagent-ext` 目录均不变；旧 GitHub 链接自动跳转，现有数据无需迁移。

验收要求：后端全量 pytest 与 ruff、前端 type-check / i18n check / vitest / build、omp `tsc --noEmit`、文档引用与锚点检查、`pgos --help` 与 `xhs-growth` 别名均通过；仓库远端与本地 `origin/main` 指向 `JameryW/PersonalGrowthOS`。

### M20 公网域名与线上主页同步（2026-12-28）

- **DNS**：在 `jameryw.dev` 的阿里云云解析中添加 `pgos` 的 A 记录指向边缘反代机，TTL 600；切换前已备份整区记录。
- **TLS 与反向代理**：边缘机复用 `*.jameryw.dev` 泛域名 ECC 证书并为 `pgos.jameryw.dev` 新增回源 vhost；源站签发 `pgos.jameryw.dev` 的 Let's Encrypt ECC 证书并新增对应 Nginx vhost（静态 `/assets/`、登录限流、其余请求反代到应用）。
- **旧域兼容**：`xhs.jameryw.dev` 保留 TLS 与 Nginx，永久 301 到 `https://pgos.jameryw.dev`，保留原 path 与 query，旧案例回放和外部链接继续有效。
- **线上同步**：源站 `/test/xhs` 拉取 `main` 并执行 `scripts/deploy.sh deploy`，线上首页展示 Personal Growth OS 新定位、六大增长平面与最新构建资产；GitHub repository homepage 更新为 `https://pgos.jameryw.dev/`。
- **验收**：新域根路径与示例回放 HTTPS 200、旧域 301 指向新域且路径/查询不变、静态资源哈希存在、`/api/system/health` 正常、线上 HTML 标题/描述为新品牌、GitHub homepage 已更新。

### M21 多平台多渠道扩展（2026-12-28）

- **渠道矩阵**：在原有 11 个渠道基础上新增 `hongguo`（红果短剧）、`douyin`（抖音）、`bilibili`（哔哩哔哩）、`zhihu`（知乎）、`weibo`（微博），共 16 个原生渠道；原有渠道契约保持兼容。
- **红果短剧**：输出 9:16 竖屏短剧生产与上线资料包，包含分集钩子/悬念、约 90 秒单集目标、100 字以上简介、AI 内容标注状态与核对清单；提供本地 Markdown + JSON 摘要导出与对账，真实上传仍由创作者在红果后台人工完成。
- **X 实发**：`XChannelAdapter` 使用 280 权重字符（CJK/emoji=2、URL=23）生成线程，支持 OAuth 2.0 用户上下文令牌直连 X API v2 发布；部分线程或网络不确定结果返回 `UNKNOWN` 并记录已创建推文 ID，不回滚为 `FAILED` 以避免重复发布；未配置令牌时可导出本地线程包。
- **其它编辑平台**：抖音/哔哩哔哩/知乎/微博各自的标题、章节、问题、话题标签与长度规则原生适配，统一走本地导出、内容摘要对账与人工审批。
- **安全与展示**：渠道绑定 API 与归档序列化对 token/secret 配置脱敏；`.env.example` 与 `deploy.sh` 增加 X 令牌变量；公开 Showcase 新增 `#channels` 16 渠道矩阵，README、项目说明与 GitHub description 同步突出多平台多渠道。

### M22 展示页案例扩充（2026-12-28）

- **背景**：线上公开案例只有一条已审批工作流，展示页「精选案例」内容偏少。为避免暴露未授权私有工作流，不修改数据库可见性，而是新增明确标注的演示样例展区。
- **六个多渠道样例**：X 线程（知识复利）、红果短剧（《山路来信》三集提案）、抖音（新疆包车口播）、哔哩哔哩（一份母本到 8 个主流渠道的视频资料包）、知乎（川西包车决策回答）、微博（出发清单）。
- **交互与诚实披露**：每个样例使用原生 `<details>` 可展开，展示切入角度、结构要点、原生交付物；区块明示「演示样例，非客户实绩或平台背书」，公开阅读指南同步说明真实公开案例与演示样例的区别。

### M23 渠道展示聚焦与平台标识（2026-12-28）

- **聚焦 8 个主流平台**：公开展示页、README、SEO 与主绑定入口以小红书、X、红果短剧、抖音、哔哩哔哩、知乎、微博、微信公众号为重点，所有 8 个平台各配一枚专属 `PlatformMark`（中英文界面相同）。
- **小众适配器不破坏兼容**：`own_site`、`newsletter`、`jike`、`podcast`、`video`、`notion`、`obsidian`、`github` 从公开渠道矩阵与新建绑定下拉中移除，但保留在后端 `ChannelRegistry`、`/api/channels/adapters` 与既有绑定/归档中，不执行删除迁移。
- **统一使用位置**：平台标识用于公开 Showcase 渠道矩阵、6 个演示样例、渠道治理绑定列表与多渠道工坊运行卡片；治理页的绑定下拉由 16 项精简为 8 项。

### M24 工作台操作页面实景展区（2026-12-29）

- **新增 `#workspace` 展区**：公开展示页加入 5 张当前工作台内部操作页面截图——工作流仪表盘、内容审核、复利分析、渠道治理、工作流历史；每张截图装在带路由栏的浏览器窗口中，并注明「演示数据 / 虚构演示数据」，不包含真实账号信息。
- **截图来源可复现**：使用 `frontend/scripts/visual-qa.mjs` 的确定性 fixture（虚构账号「暖屿生活 LUMI」）通过 Playwright + Chrome 截取 1440×1000 深色界面；为补齐截图向 visual-qa 增加 growth 四接口、PersonalIdentity 与 8 渠道绑定、MCP 工具与审计、调度器配额与任务、渠道指标快照的 fixture。截图经 Vite 静态导入输出到带哈希的 `/assets/`，由生产 Nginx 正常缓存提供。
- **验收**：5 个页面 `overflow=0`、`consoleErrors=0`、无未知 API 路径；Showcase 单测覆盖 5 张图 `/showcase/workspace-*.png`、alt、懒加载与「演示数据」标识；构建产物包含全部图片并已部署到线上展示页。
