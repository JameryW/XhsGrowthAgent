# 第 7–9 期前沿契约升级

## 背景

`docs/` 之外的架构演进台账（2026-11-23 续编）在完成第 1–6 期代码落地后，第 7–9 期给出方案 #37–#54，聚焦：

- 第 7 期（#37–#42）：GEO 信源抢占、多账号矩阵防碰撞、工作区账号状态隔离、长文/Live-Photo 发布、状态三级冷热压缩、离线合成评测基准。
- 第 8 期（#43–#48）：本地 WebSocket/DNS Rebinding 防御、私信配额因果增益分配、持久视觉记忆库、工具网关上下文压缩、常青笔记林迪翻新、双端审批 ETag。
- 第 9 期（#49–#54）：零 LLM 版本演化 Diff 链、关键错误定点回滚、异构底座 Harness 适配、综合不确定度大纲优选、隐私证据链闭包擦除、MemComposer 动态记忆选编。

这些方案的上游论文/开源项目已在台账中记录。本期不重复调研，只把方案转成可测试、确定性、无网络/无 LLM 调用的服务契约，并按前几期的低风险接线模式接入已有路径。默认工作流拓扑、模型路由、发布行为保持不变。

## 目标

1. 新增三个契约模块，覆盖方案 #37–#54：
   - `backend/services/visibility_contracts.py`：GEO 评分、五级语义 ID、矩阵碰撞、账号绑定、长文/拍摄计划、存储分层、黄金评测集门禁。
   - `backend/services/interaction_contracts.py`：本地请求守卫、私信增益配额、视觉 DNA、工具输出保留契约、常青翻新、审核 ETag/终端决策卡。
   - `backend/services/recovery_contracts.py`：版本 Diff 链、TRAJDEBUG 回滚、Harness 适配与输入完整性、综合不确定度、隐私闭包擦除、MemComposer。
2. 为每个模块新增单元测试（正常、边界、阻断路径），不依赖真实账号、数据库或外部 API。
3. 只做低风险接线：
   - `backend/api/routes/review.py` 接受可选 `expected_account_id` / `expected_review_etag`；不匹配时返回 409，不改变无字段旧客户端的任何行为。
   - 其余契约保持纯函数/内存态，由后续节点按需 opt-in，默认不改变图拓扑与发布行为。
4. 更新 `README.zh-CN.md` 的 2026-11 架构升级章节，新增“第 7–9 期：前沿契约”表，标明模块与接线状态（已接/纯契约）。

## 非目标

- 不实现真实小红书 API 抓取、Playwright 发布、PostgreSQL GC 守护进程、CI 合成数据生成器。
- 不引入新依赖。
- 不修改 `backend/config/models.py` 的 magpie 路由，不改变任何默认模型。
- 不改变 `compile_graph_dev()` 的默认图，不默认启用实验性开关。

## 方案映射

### `visibility_contracts.py`（第 7 期）

| 方案 | 契约 |
| --- | --- |
| #37 GEO-CiteScore + OneSearch SID | `geo_cite_score()`、`rank_geo_keywords()`、`SemanticIdPath`、`build_semantic_id_path()`、`semantic_id_coverage()`、`semantic_id_missing_levels()` |
| #38 跨账号矩阵防碰撞 | `NoteFingerprint`、`CollisionFinding`、`fingerprint_similarity()`、`detect_cross_account_collisions()`、`MatrixFingerprintLedger` |
| #39 工作区账号绑定 | `AccountBindingError`、`assert_account_binding()`、`account_binding_payload()` |
| #40 长文/实况发布 | `ShootingSegment`、`ShootingPlan`、`build_shooting_plan()`、`LongArticlePlan`、`plan_long_article()` |
| #41 三级冷热存储 | `StorageTier`、`StorageTierPlan`、`plan_storage_tier()`、`build_state_compaction_plan()` |
| #42 离线黄金评测 | `GoldenSuiteCase`、`DEFAULT_GOLDEN_CASES`、`build_golden_suite_manifest()`、`evaluate_golden_suite()` |

### `interaction_contracts.py`（第 8 期）

| 方案 | 契约 |
| --- | --- |
| #43 本地请求防劫持 | `LocalRequestDecision`、`is_loopback_host()`、`is_allowed_origin()`、`evaluate_local_request()`、`generate_boot_token()` |
| #44 私信四象限配额 | `DmStratum`、`DmCandidate`、`DmAllocation`、`classify_dm_candidate()`、`allocate_dm_quota()`、`contains_external_contact()`、`build_two_hop_reply()` |
| #45 持久视觉记忆 | `VisualDna`、`SceneVisualProfile`、`SceneVisualMemoryBank`、`build_visual_directive()` |
| #46 工具输出瘦身/级联 | `RetentionContract`、`RETENTION_CONTRACTS`、`project_tool_output()`、`ToolProjection`、`should_escalate()` |
| #47 常青笔记翻新 | `EvergreenCandidate`、`RevivalPlan`、`scan_evergreen_notes()`、`build_revival_plan()` |
| #48 双端审批 ETag | `ReviewVersionETag` 计算、`StaleReviewETagError`、`assert_review_etag()`、`TerminalDecisionCard`、`build_terminal_decision_card()` |

### `recovery_contracts.py`（第 9 期）

| 方案 | 契约 |
| --- | --- |
| #49 零 LLM 版本 Diff 链 | `RevisionEntry`、`FactRevisionChain`、`build_revision_chain()`、`render_revision_diffs()`、`resolve_current_facts()` |
| #50 TRAJDEBUG 定点回滚 | `TrajectoryError`、`RollbackPlan`、`classify_error_lifecycle()`、`locate_critical_error()`、`build_repair_directive()` |
| #51 异构底座 Harness | `ModelFamily`、`HarnessCard`、`select_harness_card()`、`InputIntegrityReport`、`check_input_integrity()` |
| #52 综合不确定度优选 | `OutlineCandidate`、`OutlineScore`、`combined_uncertainty()`、`rank_outlines()`、`select_primary_outline()` |
| #53 隐私闭包擦除 | `MemoryRecord`、`ClosureDeletionResult`、`collect_source_closure()`、`delete_memory_closure()` |
| #54 MemComposer | `MemoryKind`、`MemoryCandidate`、`ComposedMemory`、`compose_memories()` |

## 关键设计约束

1. **纯确定性**：模块只使用标准库；不导入 LangGraph、FastAPI、数据库、LLM 客户端；不发起网络请求。
2. **输入容错**：所有外部数据用 `Mapping[str, Any]`/`Iterable` 接收，缺字段/空值有稳定默认；数值统一裁剪到合法区间。
3. **可审计**：每个结果 dataclass 提供 `as_dict()`，字段使用 `round()` 稳定输出，便于写入 `workflow_events`。
4. **ETag 语义**：`compute_review_etag(thread_id, checkpoint_ns, artifact_sha256)` 使用 `sha256(f"{thread_id}:{checkpoint_ns}:{artifact_sha256}")[:16]`；只有调用方显式提供 `expected_review_etag` 时才校验。
5. **账号绑定语义**：`expected_account_id` 与“本次审核将要发布的目标账号”比较（`publish_options.account_id` 优先，否则 `state.account_id`）；不匹配返回 409 `ERROR_REVIEW_DECISION_INVALID`。
6. **闭包擦除**：`delete_memory_closure()` 按 `source_turn_ids` 交集做传递闭包，返回 `residual_recovery_rate=0.0`；不修改入参，只返回结果。
7. **MemComposer**：固定拓扑顺序 `compliance → persona → scene_pattern → human_diff → other`；按 `utility * relevance / tokens` 取边际密度，低于 `epsilon` 跳过，`max_items` 默认 6，总 token 不超过预算。

## 验收标准

- [ ] 新增 3 个模块，`__all__` 完整，公共函数均有参数/返回类型。
- [ ] 新增 3 个测试文件：`tests/unit/services/test_visibility_contracts.py`、`test_interaction_contracts.py`、`test_recovery_contracts.py`，每个至少 8 个测试（含正常/边界/阻断）。
- [ ] `pytest -q tests/unit/services/test_visibility_contracts.py tests/unit/services/test_interaction_contracts.py tests/unit/services/test_recovery_contracts.py` 全绿。
- [ ] `pytest -q tests/unit/api/test_review_update_copy.py` 与既有 review/publish 相关单测全绿。
- [ ] `ruff check .`、`ruff format --check .`、`mypy backend` 全绿。
- [ ] `README.zh-CN.md` 新增第 7–9 期契约表，默认行为未变说明。
- [ ] 无新依赖、无默认模型/图拓扑/发布行为变更。

## 风险与回滚

- 三个模块为新增文件，不改既有导入链，风险低。
- `review.py` 只新增可选字段和显式校验；旧客户端不传字段时完全保持原行为，回滚只需删除两个字段与对应校验块。
- 若 `mypy backend` 对新增模块报错，优先收紧类型而不是 `# type: ignore`。
