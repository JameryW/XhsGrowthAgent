# 第 16–17 期记忆与监督契约升级

## 背景

架构演进台账已完成第 1–15 期（方案 #1–#90）的代码落地。第 16–17 期为台账收官批次，给出方案 #91–#102，覆盖两条主线：

- 第 16 期（#91–#96）：PEARL 定向选择性遗忘、Pulse 执行期流式记忆哨兵、ReMind 递归复合线索召回、反预设隐私环阻断、抗自条件化分叉隔离、EPIC 偏好索引与视觉锚定四维评测。
- 第 17 期（#97–#102）：AOI 监督负担指数与排练工程、APA 跨期摊销提问、PreCoMem 三态候诊室、EvoMemState 三层状态、VeriForge 混合主动审稿、5 层内核成熟度计分卡。

本批仍按前几期方式落地为**纯 stdlib、确定性、可单测的契约模块**，不接入默认工作流，不改变模型路由、发布路径、私信边界或前端行为。

第 17 期红队审查的三条约束必须在契约层显式体现，不能因为"写了模块"就默认放开生产：

- #91 PEARL 属 Tier-3 规模门控池（累计笔记 ≥ 150 篇或入站私信 ≥ 500 组后才解封）；本批只交付数学与数据结构，生产解锁由调用方判断。
- #92 流式记忆**不新增独立记忆 Agent**（红队裁为延后）；契约只提供"静默 / 非阻塞补充 / 提交前拦截"的确定性判定函数。
- #100 EvoMemState 只提供三层状态结构与推理态编译，不引入需要 RL 训练的状态策略；#80 类额外探针开销不进入本批。

## 交付模块

### 1. `backend/services/memory_contracts.py`（#91–#96）

- `PearlGramState` / `SelectiveForgetResult`：维护候选策略特征的 Gram 信息矩阵；`observe()` 累积置信度，`register_residual()` 仅在惊奇残差超阈值的方向上反向衰减，其余方向保持置信；返回被衰减维度与 `detection_delay=1`。
- `StreamingMemoryAction`（`SILENCE` / `SUPPLEMENT` / `PRE_COMMIT_INTERVENTION`）/ `StreamingMemoryDecision` / `evaluate_stream_event`：按"账号禁区冲突 → 提交前拦截、可用补充素材 → 非阻塞补充、其余 → 静默"的确定性优先级判定，区分 `TOPIC_GRAPH` 与 `PROJECT_VALUE` 两类记忆。
- `RecallCandidate` / `RecallHop` / `CompoundRecallResult` / `remind_compound_recall`：最多 3 跳；每跳把已选条目中的实体词并入线索再重排剩余候选；`required_slots` 全覆盖或候选耗尽时自终止，并记录终止原因。
- `SensitiveAttribute` / `PresuppositionFinding` / `PresuppositionReport` / `scan_presuppositions` / `build_presupposition_safe_reply`：扫描外发私信中"未在本轮提及却被预设"的敏感属性，命中即剔除对应分句并标记 `blocked`，同轮已提及或已授权标签放行。
- `ForkMessage` / `ForkContext` / `isolate_fork_context`：剥离失败尝试正文与报错日志，仅保留干净素材、最多 3 条单行负向约束与统计字段，用于关键决策点低噪声重采样。
- `PreferenceEntry` / `EpicPreferenceIndex` / `TrajectoryMetrics` / `VisualTrajectoryScore` / `evaluate_visual_trajectory`：偏好对齐精炼指令索引（估算常驻字节与检索延迟）；GPC / CIS / IT / TC 四维评分，并在存在视觉锚点时修正"纯文本打平"的判定。

### 2. `backend/services/supervision_contracts.py`（#97–#102）

- `AoiInputs` / `compute_aoi` / `RehearsalResult` / `rehearsal_gate`：AOI = 交付价值 /（API 成本 + 人工分钟 × 权重）；排练一致率 ≥ 95% 且样本 ≥ 20 才允许提升自动化委派等级。
- `PreferenceQuestion` / `amortized_voi` / `select_questions`：`Amortized_VOI = Σ P(reuse) × ΔUtility − friction`；默认单次会话最多 1 个可复用提问，低杠杆提问直接淘汰。
- `Belief` / `ConsolidationAction` / `ConsolidationDecision` / `effective_surprisal` / `PreCoMemConsolidator`：双阈值把观测路由到 `MAINTAIN` / `PROFILE`（候诊室）/ `CORRECT`；候诊假设需 ≥ 2 次独立印证或 ≥ 2 周才晋升。
- `PersistentFact` / `RelationalState` / `ReasoningState` / `EvoMemoryBundle` / `compile_reasoning_state`：按有效期与适用范围过滤持久事实，输出 3 行推理态（激活、屏蔽、关联提示）。
- `KnowledgeGap` / `SourceCard` / `GapHighlight` / `detect_knowledge_gaps` / `insert_source_card`：行内缺口高亮 + 源锚定卡片插入，插入只追加事实句、不改写已有措辞。
- `LayerMetrics` / `MaturityScorecard` / `evaluate_maturity`：按 README 5 层内核统计已落地方案、门禁指标与差距，输出总体比率与下一步动作。

## 约束

- 纯标准库；不得导入 LangGraph、FastAPI、数据库、Playwright 或任何 LLM 客户端。
- 输入使用 `Mapping` / `Iterable` / `Sequence`，不修改调用方对象。
- 所有公开函数声明参数与返回类型；使用 `StrEnum` 而非 `Enum`。
- 浮点结果统一 `round(..., 4)`；空输入、未知键、缺失字段必须有稳定行为或显式 `ValueError`。
- 模块退出面通过 `__all__` 显式声明。
- 不改变默认工作流、模型路由、发布/私信/审核路径、SSE 或前端。

## 验收

- 两个模块各自具备完整 `__all__` 与至少 12 项单测，覆盖正常、边界、拒绝/降级路径。
- 新增测试通过；`pytest tests/unit/services`、现有 review/publish 测试绿。
- `ruff check .`、`ruff format --check backend tests`、`mypy --python-version 3.12 backend` 通过。
- `README.zh-CN.md` 增加 `### 第 16–17 期：记忆与监督契约` 表格；`.trellis/spec/backend/directory-structure.md` 服务树更新。
- `task.py validate` 通过；提交前给出一次性 commit plan 并经用户确认。
