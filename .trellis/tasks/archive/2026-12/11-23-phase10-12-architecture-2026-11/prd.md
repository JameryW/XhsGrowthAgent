# 第 10–12 期决策与验证契约升级

## 背景

架构演进台账在完成第 1–9 期（方案 #1–#54）的代码落地后，第 10–12 期给出方案 #55–#72：

- 第 10 期（#55–#60）：JevAct 单次前向概率决策门、风险感知有条件润色、Playwright 轨迹复用、SIRIS 仿真敏感度判别、不可用回复拦截、四周落地路线图。
- 第 11 期（#61–#66）：VeriHarness 争议/共识声明核查、Interlock 类型化完成图、Mosaic 多会话调度、ScopeMem 有界记忆修正、REWIND 单卡回退重采样、Sauron 有界联合核验。
- 第 12 期（#67–#72）：HarnessPro 帕累托自演进、PoS 显式信念状态、COPE 行动-预测协同、MMSearch-OPD 多模态深搜、Cost-Aware Abstention 主动弃权、OneBid 自然流转付费助推。

本期沿用第 3–9 期的做法：把方案收敛为可测试、确定性、无网络/无 LLM 调用的服务契约。默认工作流拓扑、模型路由、发布/私信行为保持不变；由后续节点显式 opt-in 接线。

## 目标

1. 新增三个契约模块：
   - `backend/services/decision_contracts.py`：方案 #55–#60。
   - `backend/services/verification_contracts.py`：方案 #61–#66。
   - `backend/services/optimization_contracts.py`：方案 #67–#72。
2. 为每个模块新增单元测试，覆盖正常、边界与阻断路径，不依赖真实账号、数据库、浏览器或外部 API。
3. 更新 `README.zh-CN.md` 的“第 10–12 期：决策与验证契约”表，标出纯契约与未默认接线边界。
4. 更新 `.trellis/spec/backend/directory-structure.md` 的 services 模块清单。
5. 不修改默认模型路由、图拓扑、发布/私信执行路径与现有环境变量语义。

## 非目标

- 不实现真实 Playwright 选择器重放、LLM logprob 调用、Ripple 在线校准、聚光/薯条 API 投放或 PostgreSQL 查询。
- 不引入新依赖、不新增数据库表、不改变 API 响应。
- 不默认启用任何实验性质量/安全门；契约由调用方显式接入。

## 方案映射

### `decision_contracts.py`（第 10 期）

| 方案 | 契约 |
| --- | --- |
| #55 JevDecisionGate | `PolicyQuestion`、`QuestionLogprob`、`ChecklistItem`、`DecisionGateReport`、`evaluate_question_logprobs()`、`evaluate_handoff_checklist()`、`jev_decision_gate()` |
| #56 RiskAwarePolishGate | `PolishStage`、`PolishDecision`、`evaluate_stage0_skip()`、`evaluate_polish_acceptance()`、`risk_aware_polish_gate()` |
| #57 UITraceTemplateReplayer | `UITraceStep`、`UITraceTemplate`、`TraceReplayDecision`、`TraceReplayPlan`、`replay_ui_trace()` |
| #58 SimDecisionSensitivityGate | `SimCandidate`、`SensitivityReport`、`perturb_utility()`、`sim_decision_sensitivity_gate()` |
| #59 UnusableReplyFilter | `ActionClaim`、`ToolReceipt`、`UnusableReplyReport`、`extract_action_claims()`、`filter_unusable_reply()` |
| #60 四周路线图 | `RolloutWeek`、`PHASE10_ROLLOUT`、`build_rollout_plan()` |

### `verification_contracts.py`（第 11 期）

| 方案 | 契约 |
| --- | --- |
| #61 VeriHarnessAuditor | `Claim`、`ClaimDispute`、`VerificationReport`、`extract_numeric_claims()`、`audit_variant_claims()` |
| #62 TypedCompletionGraph | `CompletionIssue`、`CompletionGraphReport`、`assert_typed_completion()` |
| #63 MosaicSessionScheduler | `SessionType`、`SessionStats`、`SessionProposal`、`SessionDecision`、`MosaicSessionScheduler` |
| #64 ScopedMemoryReviser | `ScopedRevisionResult`、`scoped_revision()` |
| #65 CardRewindSampler | `CardSample`、`CardRewindPlan`、`detect_card_rewind()` |
| #66 BoundedJointVerifier | `MetricClaim`、`QueryBatch`、`JointVerificationResult`、`build_bounded_query_batches()`、`verify_metric_claims()` |

### `optimization_contracts.py`（第 12 期）

| 方案 | 契约 |
| --- | --- |
| #67 ParetoHarnessEvolver | `HarnessVariant`、`HarnessPreset`、`pareto_frontier()`、`select_harness_presets()` |
| #68 ExplicitBeliefSentinel | `CustomerBeliefState`、`BeliefTrapReport`、`update_belief_state()`、`detect_belief_trapping()`、`recovery_actions()` |
| #69 ActForecastCoEvolver | `ForecastRecord`、`forecast_surprise()`、`co_evolve_forecasts()` |
| #70 MultimodalDeepScout | `ScoutNote`、`DeepScoutPlan`、`plan_multimodal_deep_scout()` |
| #71 CostAwareAbstentionRouter | `CostMatrix`、`AbstentionDecision`、`abstention_threshold()`、`route_with_abstention()` |
| #72 OrganicToPaidBoostAdvisor | `BoostInputs`、`BoostRecommendation`、`recommend_boost()` |

## 关键设计约束

1. **纯确定性**：模块只使用标准库；不导入 LangGraph、FastAPI、数据库、Playwright、LLM 客户端；不发起网络请求。
2. **输入容错**：外部数据用 `Mapping[str, Any]` / `Iterable` 接收；缺字段、空值、负数有稳定默认；概率/分数统一裁剪到 `[0, 1]`。
3. **可审计**：每个结果 dataclass 提供 `as_dict()`，浮点字段 `round()` 稳定输出，便于写入 `workflow_events`。
4. **Jev 概率语义**：仅接受 `log P(Yes)` / `log P(No)`，用 softmax 归一化；`violation_confidence >= threshold` 视为阻断。无 logprob 时返回 `unknown` 而不是猜测。
5. **润色语义**：Stage 0 满足 `plad_human_prob >= 0.82`、无违禁词、结构完整时 `skip`；Stage 1 仅在 `human_prob` 提升至少 0.03 且不丢语义 ID 时 `accept`，否则 `revert`。
6. **轨迹复用语义**：已知选择器且证据命中 -> `reuse`；有槽位且后置回读一致 -> `rewrite`；未知模态弹窗/选择器失配 -> `reject` 单步并要求 VLM 排障，不阻断后续已确认步骤。
7. **完成图语义**：`图 k`/`左滑`/`置顶评论` 等跨组件引用必须由对应图片或下游副作用实现；商单披露、A/B、置顶评论等决策必须有 realization effect。
8. **记忆修正语义**：先保留首轮观点中已满足硬约束的字段（`locked_fields`），仅允许历史记忆填充缺失字段；覆盖已锁定字段记为 `rejected_fields`。
9. **私信信念语义**：`verified_slots` 只接受明确值；冲突写 `conflicts`；连续 2 轮同一缺口未解决 / 缺口数不降 / 重复己否决方案触发 `belief_trap`。
10. **弃权语义**：`tau = C_abstain / (C_abstain + C_error)`；`p_error < tau` 自动放行，否则转人工；同时返回两侧期望损失便于审计。

## 验收标准

- [ ] 新增 3 个模块，`__all__` 完整，公共函数均有参数/返回类型。
- [ ] 新增 3 个测试文件：`tests/unit/services/test_decision_contracts.py`、`test_verification_contracts.py`、`test_optimization_contracts.py`，每个至少 9 个测试（含正常/边界/阻断）。
- [ ] `pytest -q tests/unit/services/test_decision_contracts.py tests/unit/services/test_verification_contracts.py tests/unit/services/test_optimization_contracts.py` 全绿。
- [ ] `pytest -q tests/unit/services` 与既有 review/publish 相关单测全绿。
- [ ] `ruff check .`、`ruff format --check backend tests`、`mypy --python-version 3.12 backend` 全绿。
- [ ] `README.zh-CN.md` 新增第 10–12 期契约表，明确默认行为未变。
- [ ] 无新依赖、无默认模型/图拓扑/发布/私信行为变更。

## 风险与回滚

- 三个模块为纯新增文件，不改既有导入链，风险低。
- 本期不做运行时接线；若后续接入发现语义不合适，可直接删除调用方 import，无需迁移数据。
- 若 `mypy` 对新增模块报错，优先收紧类型而不是 `# type: ignore`。
