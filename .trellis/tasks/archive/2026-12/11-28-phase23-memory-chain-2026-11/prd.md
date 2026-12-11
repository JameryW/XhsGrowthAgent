# 第 23 期：记忆写入链路（改稿 Diff 链与候诊室）

## 背景

台账第 7–9 期（#49）与第 16–17 期（#99）已经把两块记忆契约写成纯函数：

- `backend/services/recovery_contracts.py::build_revision_chain` / `render_revision_diffs` /
  `resolve_current_facts`：事实 + 最近 N 次人工修订 + `supersedes` 折叠；
- `backend/services/supervision_contracts.py::PreCoMemConsolidator` / `effective_surprisal` /
  `promote_hypothesis`：MAINTAIN / PROFILE（候诊室）/ CORRECT 三态路由。

但两者都没有接到真实读写路径上：

1. hy-memory 召回（`backend/memory/hy/recall.py`）只把摘要事实塞进 L4 prompt，
   运营者在 `/review` 里做的逐字改稿（已由 `backend/services/port.py` 学成 old→new 片段）
   并没有挂到被召回的事实下面，`copywriter` 只能看到「摘要」，看不到「人怎么改的」。
2. `analyst` 在复盘时把洞察无条件写进记忆（`_safe_store_insight` → `mm.store_insight`），
   单次数据抖动（偶发限流、蹭到一次性热点）会和真实的长期定位变化一样覆盖旧结论，
   账号策略因此周周震荡。

本期就是这两条断点的最小接线：**读侧挂 Diff 链，写侧加候诊室**，全部确定性、零 LLM、
零网络，开关 `XHS_MEMORY_CHAIN` 默认关闭。

## 目标

1. 新增 `backend/services/memory_chain.py`：
   - 事实链持久化：`FactRecord` + LangGraph `BaseStore`（命名空间
     `("accounts", account_id, "fact_chain")`，单键 `"records"`，与 `port.py` 同形）；
   - `append_fact` / `current_facts`：写入时自动生成 `supersedes` 指针，读取时折叠到当前叶节点；
   - `record_observation`：把一条新观察按 PreCoMem 三态路由（MAINTAIN 记一次佐证 /
     PROFILE 进候诊室 / CORRECT 软替代旧事实），**PROFILE 绝不写进事实链**；
   - `promote_hypotheses`：候诊室假设在「≥2 次佐证 且 ≥2 个自然周」后才晋升为事实；
   - `decorate_memory_texts` + `revision_pairs_from_port_spans`：把 PORT 学到的 old→new
     逐字改稿挂到匹配的事实文本下（零 LLM 装饰器）。
2. 读侧接线：`backend/memory/hy/recall.py` 新增 `decorate_hy_recall`，
   在 `content_strategist` 召回 hy 画像后、拼 prompt 前挂 Diff 链。
3. 写侧接线：`backend/agents/analyst.py` 的 `_safe_store_insight` 在开关打开时先过
   `record_observation`，PROFILE 的洞察只进候诊室、不写长期记忆。
4. 文档：README.zh-CN「第 23 期」表 + 说明、`.env.example`、`scripts/deploy.sh`、
   `.trellis/spec/backend/directory-structure.md`。

## 非目标

- 不引入 LLM 抽取、不做向量相似度（匹配只用确定性 token 重叠）；
- 不改 hy-memory 自身的写入协议、不改 `MemoryManager` 的命名空间语义；
- 不动 `backend/context/` 的编译管线与 L0–L5 分层（#85 仍留契约）；
- 不做事实链的独立存量迁移：没有记录时按空链启动。

## 设计要点

- **事实身份**：`fact_id` 由调用方给定（`insight:<hash>` 或 `persona:<slug>`），
  同一 `fact_id` 的新版本自动 `supersedes` 上一版本；不带 id 的观察与已有事实
  按 token 重叠率匹配（≥0.5 视为同一信念），否则作为新事实建立。
- **为什么 PROFILE 必须不落长期记忆**：候诊室的全部价值在于「不确定的观察不产生
  可执行的策略」，一旦它进了 `insights` 命名空间，下游 `content_strategist`
  就会把它当既有结论用，等于悄悄提升了一个假设的置信度。
- **佐证与周数分开计**：`corroborations` 计同向观察次数，`weeks_observed` 计
  不同 ISO 周数——同一周连发 5 篇同类笔记只能算一次周证据，这正是台账 #99
  要防的「单周噪音被当成长期趋势」。
- **Diff 匹配判据**：`span.old` 归一化后是事实文本子串，或 token 重叠率 ≥0.6；
  不匹配就不挂（宁可少挂，不可把无关改稿贴到人设上）。
- **失败语义**：`load_fact_records` 读失败返回空链（记录只是没有，不是错误）；
  写失败向上抛，由调用方决定是否 best-effort（与 `port.save_port_memory` 一致）。

## 验收标准

- `tests/unit/services/test_memory_chain.py` ≥ 14 条：开关、引导建链、supersedes 折叠、
  MAINTAIN 佐证累加、PROFILE 不落链、CORRECT 替代、晋升门槛（次数/周数双条件）、
  账号命名空间隔离、读失败空链、确定性、Diff 匹配/不匹配/截断。
- `tests/unit/memory/test_hy_recall_chain.py` ≥ 4 条：关闭时返回原对象（逐字节不变）、
  开启时正文追加「旧→新」、无 PORT 记忆不变、DEGRADED/EMPTY 结果不动。
- `tests/unit/agents/test_analyst_memory_chain.py` ≥ 3 条：PROFILE 不写长期记忆且落候诊室、
  MAINTAIN 照常写、关闭时行为不变。
- 既有 hy recall / analyst / memory 测试全绿；`ruff check .`、
  `ruff format --check backend tests`、`mypy --python-version 3.12 backend`、
  `pytest tests/unit` 全绿。
- 默认开关关闭时所有信封、返回值、prompt 逐字节不变。

## 约束（来自台账红队审查）

- 不新增大样本依赖（事实链是记录，不是模型）；
- 每次改动只加一个开关、一个模块，避免把审计面扩大到 `backend/context/` 编译链；
- 提交与推送按既有流程（gh token + `GIT_CONFIG_COUNT` 方式）。
