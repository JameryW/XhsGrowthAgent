# 第 13–15 期演化与韧性契约升级

## 背景

架构演进台账已完成第 1–12 期（方案 #1–#72）的代码落地。第 13–15 期给出方案 #73–#90，聚焦三条互相独立的工程主线：

- 第 13 期（#73–#78）：Creator Agent 三路瓶颈诊断、前置依赖保护实验、跨度自适应信用分配、pCVR 特征桥、三阶段评测级联、跨模型共享概念瓶颈。
- 第 14 期（#79–#84）：控制函数残差因果层、摘要信念熵门、限流高压降级、工具异常重规划、文件化工作区快照、动作蜕变混沌门禁。
- 第 15 期（#85–#90）：压缩后规则重锚、需求驱动模块化 Harness 补丁、剩余收益早停、四通道双画像、评论区多方心智推理、社区文化检索增强评判。

本期沿用前几期的落地方式：把方案沉淀为**纯 stdlib、确定性、可单测的契约模块**，不接入默认工作流，不改变模型路由、发布路径、私信边界或前端行为。后续如需生产接线，再按模块单独评审。

## 交付模块

### 1. `backend/services/evolution_contracts.py`（#73–#78）

- `BottleneckBranch`：`ARTIFACT` / `HARNESS` / `MODEL_ROUTING`。
- `MetaWorkflowEvolver`：根据封面/排期瑕疵、系统性要素缺口、模型重试率诊断瓶颈分支；记录胜败经验为元级原则。
- `DecisionNode` / `PrerequisiteDAGExperimenter`：声明 `requires_decisions` 与 `supplies_properties`；拒绝缺少前置依赖的实验组；检测未知依赖与环；按四元组记录实验结果。
- `TrajectoryStep` / `CreditAssignment` / `assign_horizon_credit`：在 `q_value < best_of_n_q * (1 - tolerance)` 的首个下游步骤截断多步回报，并用校准预测值保护上游优质步骤。
- `QueryFormerPcvrBridge`：静态特征与账号/赛道双序列的 H=4 多视图跨注意力打分，输出 `p_collect`、`p_lead`、注意力权重。
- `EvalCase` / `TinyEvalCascade`：Stage 1 零违规、Stage 2 五个高区分度锚点不低于基线、Stage 3 全量终审；返回实际执行阶段与预计调用节省。
- `CONCEPT_DIMENSIONS` / `SharedConceptBottleneck`：16 个共享概念维，拆分共享分与模型私有残差，输出可对齐的解释向量。

### 2. `backend/services/resilience_contracts.py`（#79–#84）

- `ControlFunctionCausalEstimator`：第一阶段用工具变量拟合 treatment，第二阶段用控制函数残差估计因果效应；不把原始工具变量直接当预测特征。
- `BeliefProbe` / `BeliefEntropySummaryGate`：对 3 个锚点探针的答案分布计算归一化熵；超过阈值拒绝覆盖旧摘要，返回重摘要原因。
- `ToolEvent` / `StressDecision` / `evaluate_stress_window`：按 5 分钟滑动窗口统计 429/超时占比；`lambda_hat > 0.15` 时切换降级模式并关闭 Reflexion。
- `REPLAN_ROUTES` / `plan_tool_recovery`：对 `xhs_trending`、`ripple_predict`、`xhs_publisher` 等结构性失败返回能力替代序列，而不是原地重试。
- `WorkspaceState` / `build_bounded_context` / `render_workspace_state`：活跃草稿、约束、TODO、竞品摘要与最近 K 轮对话的紧凑快照；支持 Markdown 往返。
- `ChaosConfig` / `MetamorphicCase` / `run_metamorphic_chaos` / `pass_power_k`：按 `R(k, epsilon, lambda)` 注入确定性扰动，以业务终态等价而非文本相似度判定 pass^k。

### 3. `backend/services/alignment_contracts.py`（#85–#90）

- `ComplianceRule` / `CompactionPlan` / `plan_compaction_anchor`：合规红线进入不可压缩前缀；压缩后生成 `active_rules_reanchor` 尾部块。
- `HarnessModule` / `RequirementIssue` / `HarnessPatch` / `evaluate_harness_patch`：一次只允许改一个模块，且须解决需求、回退路径无退化、净增 Token ≤ 0。
- `GainCtrlEarlyStopper`：基于最近得分差与剩余预算估计期望正增益，低于阈值时早停。
- `ProfileChannels` / `DualProfile` / `accept_profile_update`：四通道同质性打分与“至少一个通道覆盖下一次真实互动”的验收门。
- `ThreadParticipant` / `AffToMThreadState` / `compose_afftom_reply`：提问者、质疑者、围观潜客三方心智状态与“共情→硬标准→轻钩子”回复顺序。
- `CulturalHint` / `retrieve_cultural_hints` / `cultural_judge_score` / `quality_framing_score`：社区语境提示检索、评判校准，以及低价噱头惩罚与质量差异化奖励。

## 约束

- 纯标准库；不得导入 LangGraph、FastAPI、数据库、Playwright 或任何 LLM 客户端。
- 输入使用 `Mapping` / `Iterable` / `Sequence`，不修改调用方对象。
- 所有公开函数声明参数与返回类型；使用 `StrEnum` 而非 `Enum`。
- 浮点结果统一 `round(..., 4)`；空输入、未知键、缺失字段必须有稳定行为或显式 `ValueError`。
- 模块退出面通过 `__all__` 显式声明。
- 不改变默认工作流、模型路由、发布/私信/审核路径、SSE 或前端。

## 验收

- 三个模块各自具备完整 `__all__` 与至少 9 项单测，覆盖正常、边界、拒绝/降级路径。
- 新增测试通过；`pytest tests/unit/services`、现有 review/publish 测试绿。
- `ruff check .`、`ruff format --check backend tests`、`mypy --python-version 3.12 backend` 通过。
- `README.zh-CN.md` 增加 `### 第 13–15 期：演化与韧性契约` 表格；`.trellis/spec/backend/directory-structure.md` 服务树更新。
- `task.py validate` 通过；提交前给出一次性 commit plan 并经用户确认。
