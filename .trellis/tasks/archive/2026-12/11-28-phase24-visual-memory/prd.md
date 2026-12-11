# 第 24 期：账号视觉记忆（品牌 DNA 与场景反馈）

## 背景

台账第 45 项（RecGroupMemory / 持久视觉记忆）指出：`visual_designer` 每周独立生成
封面与版式，同一账号的色板、标题字重、主视觉主体在周次之间没有任何延续性，粉丝心
智里无法沉淀「视觉锤」。已有契约 `backend/services/interaction_contracts.py` 里的
`SceneVisualMemoryBank`（不可变 `VisualDna` + 可修订 `SceneVisualProfile`）与
`build_visual_directive` 是最小骨架，但从未接入生产链路，也没有持久化与反馈来源。

本期把 #45 做成 Tier-1 生产接线：一个确定性的视觉记忆层，读侧注入
`visual_designer` 的生成上下文并在方案里落地锚点，写侧只在真实数据跑赢/跑输账号
基线时移动场景权重。

## 目标

1. 新增 `backend/services/visual_memory.py`（纯 stdlib + 既有契约，不调用 LLM、不
   访问网络、不改工作流拓扑）。
2. `visual_designer`：开关开启时，把账号视觉锚点与场景偏好注入生成提示，并在产出
   方案后应用锚点（补缺 + 漂移标记，不静默改写设计者审美）。
3. `analyst`：开关开启时，用已有的 `evaluate_outcome_gate` 结果（`collect_ratio` /
   `view_ratio` / `sample_size`）驱动场景权重反馈，无基线或样本不足时不移动权重。
4. 开关默认关闭，关闭时行为与当前逐字节一致（不产生新键、不新增 store 读写）。

## 设计

### 存储（LangGraph BaseStore）

命名空间 `("accounts", account_id, "visual_memory")`：

- key `"dna"`：品牌视觉锚点（主色/辅色/强调色、标题字重比、固定主体词、禁用词）。
- key `"scenes"`：`{scene: {"preferred_layouts": [...], "weight": float}}`。

读失败按「无记忆」降级（debug 日志 + 空），写失败上抛（与 `memory_chain` /
`port` 的既有约定一致）。

### 品牌 DNA 不可变

`ensure_dna` 只在**不存在**时写入：首次运行由设计者实际产出的方案冻结锚点；之后
任何调用都原样返回既有 DNA（不覆盖），保证跨周次视觉连贯。

### 场景解析

`scene_for(niche, content_type)` 把中文垂类映射到既有 `DEFAULT_SCENE_LAYOUTS` 的
七个 key（food/travel/outfit/beauty/fitness/home/lifestyle），读侧与写侧使用同一
函数，避免读写落到不同场景。

### 读侧（visual_designer）

- 首次运行（无 DNA）：提示词里声明「这是本账号首篇，请确立并保持一致」，不指名
  色值，避免用默认色污染第一版设计。
- 已有 DNA：提示词给出固定锚点（色板、字重比、固定主体、禁用元素）与场景偏好
  版式，并要求不得更改。
- 方案落地：`apply_directive` 只在方案缺失时补齐（色板为空 → 用锚点色板；缺
  `title_weight_ratio` → 补锚点值），并把锚点与漂移写入
  `visual_plan["visual_memory"]`；方案与锚点冲突时记录 `drift` 并附
  `revision_hints`，但不静默覆盖设计者选择。

### 写侧（analyst）

`record_scene_feedback_if_enabled(store, account_id, scene, *, collect_ratio,
view_ratio, sample_size)`：仅当（a）开关开启、（b）至少一个比值存在、（c）样本数
≥ 3 时，按
`score = 0.7 * clip(collect_ratio - 1) + 0.3 * clip(view_ratio - 1)` 调用
`SceneVisualMemoryBank.adapt_scene`（权重 0.5–2.0 有界）并持久化。没有基线就不动
权重——小样本下宁可不学。

## 交付物

- `backend/services/visual_memory.py`
- `backend/agents/visual_designer.py`（读侧接线）
- `backend/agents/analyst.py`（写侧接线）
- `tests/unit/services/test_visual_memory.py`（≥12）
- `tests/unit/agents/test_visual_designer_memory.py`（≥3）
- `tests/unit/agents/test_analyst_visual_feedback.py`（≥3）
- `README.zh-CN.md` 第 24 期表格、`.env.example`、`scripts/deploy.sh`、
  `.trellis/spec/backend/directory-structure.md`

## 非目标

- 不引入图像生成、视觉模型调用或 embedding。
- 不改造 `SceneDatabase` / `VisualAnalysisService` 的既有分析缓存。
- 不改 `review_gate` / 发布链路；不做历史回填（首篇即冷启动）。
- 不新增数据表；记忆只落在 BaseStore。

## 验收

- 新增三个测试文件全绿；`tests/unit/{services,agents}` 既有用例不回归。
- `ruff check .`、`ruff format --check backend tests`、`mypy --python-version 3.12
  backend`、`git diff --check` 全绿。
- 开关关闭时：设计者提示与方案无新增键；分析员不读写视觉记忆。
- 端到端：首篇冻结 DNA → 次篇提示含锚点 → 方案缺色板时补齐 → 冲突记漂移 →
  有基线反馈后场景权重变化且有界。
