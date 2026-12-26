# 升级台账覆盖审计（2026-12）

本文回答一个问题：**第 1–20 期累积的 118 项升级，哪些已经进入生产路径，哪些没有接缝，哪些按台账自身的规则应留到规模达标之后。**

判定标准只有一条：一项升级算「已接线」，必须有确定性模块（或前端/部署接缝）、可开关的 opt-in 路径，以及覆盖该路径的测试。只有契约、没有调用方的方案不算。

验证基线（2026-12-14）：

- 后端：`pytest -q` → **6398 passed, 14 skipped**
- 前端：`npm run test:run` → **868 passed**
- 门禁：`python scripts/ci_local.py --only lint,format,mypy,gates` → 全部 PASS
- 门禁清单：`GATE_SPECS` 30 项，默认全部关闭；`/api/system/safety-gates` 与设置页面板可见

## 一、红队总审的 18 项 Tier 1 核心底座

按台账编号展开为 23 条；其中 **22 条已接线，1 条（#85）为部分落地**：

| 台账项 | 生产接缝 | 开关 / 读面 |
| --- | --- | --- |
| #3 PLAD 心理语言学体检 | `backend/tools/content/plad.py` | 始终只读，随 POLISH 运行 |
| #5 SIGTERM 排水租约 | `backend/db/execution_leases.py`（`begin_drain` / `drain_release_all`） | 生命周期自动 |
| #7 外部内容注入隔离 | `backend/tools/runtime/untrusted.py` | Gateway 外部内容能力自动启用 |
| #11 五槽位私信资格 | `backend/services/dm_qualification.py` | 随 `dm_handler` |
| #16 Playwright 账号熔断 | `backend/services/session_circuit.py` | 随浏览器执行层 |
| #19 草稿 CAS 与快照分离 | `backend/state/artifacts.py`、`backend/db/draft_analytics.py` | 随 `/analytics` |
| #36 公开回放脱敏 | `backend/services/distribution_contracts.py` | `/replay` 只读导出 |
| #37 GEO + 五级语义 ID | `backend/services/geo_signals.py` | `XHS_GEO_SCORING` |
| #38 矩阵防碰撞 | `backend/services/collision_guard.py` | `XHS_MATRIX_COLLISION` |
| #39 账号绑定断言 | `backend/services/visibility_contracts.py`（`assert_account_binding`） | `/api/review/submit` 409 |
| #43 本机访问守卫 | `backend/api/local_guard.py` | `XHS_LOCAL_GUARD` |
| #44 私信增益与两跳反导流 | `backend/services/dm_uplift.py`、`backend/services/dm_two_hop.py` | `XHS_DM_UPLIFT`、`XHS_DM_TWO_HOP` |
| #49 改稿 Diff 链 | `backend/services/memory_chain.py` | `XHS_MEMORY_CHAIN` |
| #53 MemCut 闭包擦除 | `backend/services/memory_erasure.py` | `XHS_MEMORY_CHAIN` |
| #55 JevAct 决策门 | `backend/services/jev_gate.py` | `XHS_JEV_GATE` |
| #56 RiskAwarePolish | `backend/services/polish_gate.py` | `XHS_POLISH_GATE` |
| #59 不可用回复拦截 | `backend/services/reply_guard.py` | `XHS_REPLY_GUARD` |
| #62 Interlock 完成图 | `backend/services/publish_preflight.py` | `XHS_INTERLOCK_PREFLIGHT` |
| #94 反预设隐私环 | `backend/services/reply_guard.py` | `XHS_REPLY_GUARD` |
| #99 PreCoMem 候诊室 | `backend/services/memory_chain.py` | `XHS_MEMORY_CHAIN` |
| #85 ARCBench 压缩后规则重锚 | **部分落地** | 第 104 期在预算裁剪真的移除条目时从 L0 抽规则并追加 `<active_rules_reanchor>`（`XHS_RULE_REANCHOR`）；LLM 摘要式压缩管线仍未引入，见下文 |

> 其余相邻可靠性项也已接线并纳入门禁清单：#46 工具预算（`tool_budget`）、#47 常青唤醒（`evergreen`）、#61 共识声明挑战（`claim_audit`）、#97 排练工程（`rehearsal`）、#98 跨期摊销追问（`amortized_questions`）。
>
> 第 62–64 期集成后，成熟度看板为 **19 / 33**；新增 #83 工作区快照（`backend/services/workspace_snapshot.py`），`human_minutes` 也已有 `human_wait` 事件数据源。第 67 期校正了 #43 / #98 的模块映射（`local_guard` 与 `amortized_questions`），并加了回归测试。

## 二、后续 Tier 1 增量（第 18–20 期，#109–#118）

| 台账项 | 状态 | 生产接缝 / 说明 |
| --- | --- | --- |
| #109 SurfacePrint 排版指纹 | 已接线 | `backend/services/surface_print.py`（`XHS_SURFACE_PRINT`） |
| #110 RedMem 小规模直扫 | 已接线 | `backend/services/memory_scan.py`（`XHS_MEMORY_SCAN`） |
| #111 工具证据完备性 | 已接线 | `backend/services/evidence_descriptor.py`（`XHS_EVIDENCE_DESCRIPTOR`） |
| #112 time-travel 副作用守卫 | 已接线 | `backend/services/rewind_guard.py`（`publish-retry` 前置检查） |
| #113 MCP Skills 摘要钉扎 | **占位契约（待外部客户端）** | 第 106 期提供 SHA-256 白名单解析与 `verify_skill`（`backend/services/mcp_skills_pinning.py`）；无外部 MCP skills 客户端，未接入运行时 |
| #114 裁剪显式占位 | 已接线 | `backend/services/tool_budget.py` 的 `_withheld`（`XHS_TOOL_BUDGET=trim`） |
| #115 ECA 表情分布 + SPEAR 片段级 | 已接线 | `backend/services/surface_print.py`；片段级润色由 `XHS_POLISH_GATE` 承担 |
| #116 发布后义务账本 | 已接线 | `backend/services/obligations.py`（`XHS_OBLIGATION_LEDGER`） |
| #117 容器非 root | **占位预检（待容器运行时）** | 第 107 期提供容器内预检 `scripts/container_nonroot_preflight.py`（`backend/services/container_preflight.py`）；第 108 期前已用 `docker.m.daocloud.io` 免费镜像站拉取 `python:3.11-slim`，完整应用镜像与非 root 验证仍未做，Dockerfile 仍保持 root 默认。验收条件见下文 |
| #118 合成受众校准 | 已接线 | `backend/services/audience_calibration.py`（`XHS_AUDIENCE_CALIBRATION`） |

## 三、已交付的 Tier 2 示例（模块可核对）

`#4`（hy-memory 桥）、`#9`（异构评审）、`#10`（前缀缓存断点）、`#12`（Bandit/Canary）、`#20`（时间编码）、`#23`（正交叙事锚点）、`#26`（GRS/GAR）、`#30`（SWA 三明治）、`#32`（SAIM）、`#40`（长文与 POI）、`#41`（三级冷热压缩）、`#42`（Golden Suite）、`#45`（视觉记忆）、`#48`（Review ETag）、`#65`（卡片回退）、`#71`（代价弃权）、`#72`（oCPX 投流建议）、`#81`（压力降级）、`#82`（工具失败重规划）、`#83`（工作区快照）、`#93`（ReMind 二次召回）、`#98`（跨期摊销追问）、`#101`（知识缺口高亮）、`#102`（成熟度看板）、`#103`（分层搜索意图）、`#107`（原文下钻）、`#92`（发布前记忆冲突扫描）、`#104`（工具描述包络守卫）、`#105`（冲突证据双侧保留）。

## 四、按台账自身规则留到规模达标之后（Tier 3）

第 21 章红队总审明确：以下方案依赖大样本统计/重训，项目当前基线（14 篇公开笔记、129 条私信联系人）不足以支撑，硬门槛是**累计笔记 ≥150 篇或入站私信 ≥500 组**：

`#1`（自训预测部分）、`#8`、`#21`、`#27`、`#28`、`#34`、`#58`、`#63`（效用学习部分）、`#69`、`#75`、`#76`、`#79`、`#91`、`#106`（学习部分）。

（原清单里的 #20 / #26 / #72 已在 Tier 2 交付，不再重复列入；#63 的确定性阶段预算已在第 95 期落地。）

第 74 期为 #92 补上评审页读面：`GET /api/review/pending` 返回 `memory_interventions`，前端在文案旁展示；第 75 期把 #105 的 `conflicting_claims` 也透传到同一读面；第 76 期在审核页展示 #109/#115 的排版指纹 `surface_print`；第 77 期展示 #40 的长文排版规划 `long_article_plan`；第 78 期把 #83 的工作区快照放进审核页；第 79 期把 #92/#105 的行内提示块拆成独立组件并补组件测试；第 80 期在审核页显示 #103 的搜索意图徽标；第 81 期在审核页展示内容策略（选题/角度/受众/关键点）；第 82 期新增 `/api/memory/facts/{account_id}`，只读返回事实链、原文引用与推理态；第 83 期补上 `raw_artifact_thread_id`，让原文引用能按线程真正下钻；第 84 期在审核页展示事实链记忆面板；第 85 期在事实条目上提供「查看原文」，按 thread id + ref 读取 artifact；第 86 期在事实面板展示被屏蔽旧规则的文本；第 87 期把事实的 kind/source/created_at/evidence_count 带进读面与面板；第 88 期在知识缺口提示中展示参考来源卡片（仅 http(s) 外链）；第 89 期在审核页展示版本历史并支持与当前文案对比；第 90 期为对比加差异高亮，并支持复制历史版本；第 91 期展示版本类型/时间并补标签对比；第 92 期在内容策略面板补建议时机与标签；第 93 期把 #111 的工具证据交付情况展示到审核页；第 94 期在仪表盘展示 #83 的工作区快照；第 95 期落地 #63 的确定性阶段化回忆预算（`XHS_MOSAIC_BUDGET`）；第 96 期在博主选择面板展示 #118 的真实受众校准与合成/校准标签；第 97 期加固原文下钻竞态与剪贴板不可用处理；第 98 期为 #106 增加确定性标题/标签矩阵维度（`XHS_GEO_MATRIX`）；第 99 期把 #38/#106 的矩阵碰撞报告预览到审核页；第 100 期落地 #95 的重试上下文隔离子集（`XHS_FORK_ISOLATION`）；第 101 期为 #89 增加评论线程上下文子集（`XHS_AFFTOM`）；第 102 期为 #96 增加有界长期指令摘要（`XHS_EPIC_MEMORY`）；第 103 期为 #108 增加审核中断的任务/上下文双 ID。

达到门槛后按现有契约模块（`collect_first`、`experiment_bandit`、`judge_calibration` 等）逐项解封；当前不引入训练流水线。

## 五、剩余项逐条结论（为什么不再接线）

下表是「没有可注入的生产接缝」或「按台账规模门槛必须等待」的全部剩余项。它们不是待办清单：在没有对应运行时之前实现，只会得到不可执行、不可回归的死代码。

| 台账项 | 结论 | 依据 |
| --- | --- | --- |
| #85 ARCBench 压缩后规则重锚 | 部分落地（裁剪后规则重锚） | 第 104 期在预算裁剪确实移除 L4/L5 条目时，从 L0 抽取显式规则行并追加 `<active_rules_reanchor>`（`XHS_RULE_REANCHOR`，默认关闭）；LLM 摘要式压缩管线仍缺 |
| #113 MCP Skills 摘要钉扎 | 占位契约（待外部客户端） | 第 106 期提供 SHA-256 白名单解析与 `verify_skill`；无外部 MCP skills 客户端，未接入运行时 |
| #117 容器非 root | 占位预检（待容器运行时） | 第 107 期把四个假设做成容器内可运行检查；第 108 期前已成功从免费镜像站拉取 `python:3.11-slim`，但尚未完成整镜像构建与非 root 验证 |
| #89 AffToM 评论区多方心智推理 | 部分落地（线程上下文） | 第 101 期在 `XHS_AFFTOM` 下为 `fetch_pending_comments` 附带根评论、参与者与 affect 线索；`comment_replier` 仍只发送人工提供的 `reply_content` |
| #95 ForkDecisionIsolator | 部分落地（重试上下文） | 第 100 期在 `XHS_FORK_ISOLATION` 下只保留最新纠偏；跨 provider 并行分叉仍不存在 |
| #96 EPIC 本地指令记忆 | 部分落地（有界指令摘要） | 第 102 期在 `XHS_EPIC_MEMORY` 下从当前事实叶生成有界摘要（字符上限 + 1MB UTF-8 硬上限，默认关闭）；独立本地指令库/跨会话合并没有引入 |
| #64 ScopeMem 视觉记忆 | 部分落地（场景化视觉参考 + 本地 CLIP 语义） | 第 105 期在 `XHS_SCOPE_MEMORY` 下维护每账号每场景最多 20 条视觉参考；第 108 期在 `XHS_LOCAL_CLIP` 下用本地 Chinese-CLIP 文本向量按余弦召回（失败退回 token）；图像 patch 存储仍未引入 |
| #70 MMSearch 多模态深搜 | 部分落地（本地图像检索原型） | 第 106 期定义 `MultimodalSearchProvider` / `MultimodalSearchReport`；第 108 期新增 `LocalImageIndex`，用本地 Chinese-CLIP 在显式本地目录做中文文本→图片检索（`XHS_LOCAL_CLIP`）；外部带图检索 provider 未接入 `trend_scout` |
| #108 interrupt 双 ID 持久化 | 部分落地（审核中断） | 第 103 期在审核中断/pending 中返回 task_id + context_id，submit 可选校验并写入事件；其他 gate 与外部异步回调未接入 |
| #63 Mosaic 会话预算 | 规模门控（效用学习部分） | 第 95 期已提供确定性按阶段回忆条目预算（`XHS_MOSAIC_BUDGET`，默认关闭）；per-session utility 学习仍需累计笔记 ≥150 篇 |
| #106 GEOHunter 多维矩阵 | 规模门控（学习部分） | 第 98 期已增加标题/标签两个确定性维度（`XHS_GEO_MATRIX`，默认关闭）；学习式多维 GEO 矩阵仍需 ≥150 篇历史 |

Tier 3 其余项同样按 150 篇 / 500 组私信门槛保留。

## 六、无接缝项详情

### #85 ARCBench 压缩后规则重锚

仓库没有 LLM 摘要式压缩会话管线；第 104 期已在预算裁剪真的移除 L4/L5 条目时，从 L0 抽取显式规则行追加 `<active_rules_reanchor>`（`XHS_RULE_REANCHOR`，默认关闭）。合规红线固定在 L0 静态前缀，所有写动作由 `publish_gate` / `reply_guard` 做带外确定性核验。若未来引入摘要式压缩，需要：

1. 合规规则不进入压缩流；
2. 压缩后在最新 User/Tool 消息之后追加 `<active_rules_reanchor>`；
3. 写操作继续由代码层复核。

### #113 外部 MCP Skills 钉扎

当前没有消费方，因此没有可注入的提示词路径；第 106 期已固化摘要解析/校验的占位契约（`backend/services/mcp_skills_pinning.py`），未接入任何客户端。若未来接入第三方 MCP 客户端：

1. 在 MCP 注册表加载阶段解析 `skills` / `playbooks`；
2. 对每个剧本计算 SHA-256，与运维预先钉扎的白名单比对；
3. 未命中白名单或摘要不一致时拒绝注入，并写 `kind="tool"` 审计事件；
4. 只有通过摘要校验的剧本才允许进入 L0–L2 提示词层。

### #117 容器非 root

修改前必须验证的四件事：

1. `playwright install --deps` 的浏览器目录对所有用户可读可执行（`PLAYWRIGHT_BROWSERS_PATH` + `chmod a+rX`）；
2. `.hf-cache` bind mount 对非 root 可写；不可写时 entrypoint 回退到镜像内只读 seed；
3. `omp` 的 bun 安装目录不在 `/root` 下（否则非 root 无法执行）；
4. Xvfb、Chrome profile、SQLite/产物目录均有可写路径。

第 107 期已把上述假设做成占位预检：`scripts/container_nonroot_preflight.py`（核心 `backend/services/container_preflight.py`）在候选容器内运行并输出每项 PASS/FAIL，失败退出 1。它不改 Dockerfile；本机容器运行时验证前 Dockerfile 仍保持 root 默认，这是有意的风险控制，不是遗漏。

## 七、复现验证

```bash
pytest -q
python scripts/ci_local.py --only lint,format,mypy,gates
cd frontend && npm run test:run && npm run i18n:check
```

门禁状态：`GET /api/system/safety-gates`（需登录）。

## 八、结论

- 红队总审的 18 项 Tier 1 中，17 项有生产接缝与测试；#85 已在第 104 期落地裁剪后规则重锚，LLM 摘要式压缩管线仍缺。
- 第 18–20 期增量中，8/10 已接线；#113 无消费方；#117 因缺少容器运行时验证而暂缓。
- 所有有生产接缝的 Tier 1/Tier 2 项已接线；剩余项分为 #113 占位契约（待外部客户端）、#70 外部检索未接（本地图像检索原型已落地）、#117 占位预检（待容器运行时）与规模门控（#63 的效用学习部分、#106 学习式矩阵与 Tier 3）；#63/#64/#85/#89/#95/#96/#106/#108 的确定性子集已分别在第 95/105/104/101/100/102/98/103 期落地；#64/#70 的本地 Chinese-CLIP 子集由第 108 期落地。
- 第 62–72 期补充了工作区快照、human_minutes、事实链推理态、分层意图、原文下钻、发布前记忆冲突、工具描述守卫与冲突证据保留；成熟度 19/33。
- 所有新增开关默认关闭，默认工作流行为未改变。
