# 第 19 期：发布前耦合链路校验（Interlock Preflight）

## 背景

第 1–17 期把台账 102 项方案落为纯确定性契约（`backend/services/*_contracts.py`），第 18 期
按第 17 期红队审查结论开始 Tier-1 生产接线（#43 本地护栏、#56 润色门，均已合入并推送）。
本期继续 Tier-1 接线，取 **#62 Interlock 类型化完成图**：它解决的是「每个节点局部正确但
全链路未闭环」的顽疾 —— `copywriter` 在正文里写了「实测对比表见图 2」，`visual_designer`
只生成 1 张封面图；正文引导「置顶评论领路书」，发布链路却没有任何动作真正去置顶这条评论。
契约 `verification_contracts.assert_typed_completion` 已能判定这些耦合/实现边，
但**从未接入发布路径**，因此这类断裂今天只能靠人工在 `/review` 里肉眼发现。

本期只做一处 Tier-1 接线，**opt-in 环境开关，默认关闭，默认行为与现状逐字节一致**：

| 方案 | 红线 | 现状 | 本期动作 |
| --- | --- | --- | --- |
| #62 Interlock 完成图（耦合边 / 实现边） | P1 | `assert_typed_completion` 契约存在但未接线；`publish_gate_node` 只校验商单披露 | 新增 `backend/services/publish_preflight.py`，在 `publish_gate_node` 入口按开关执行发布前耦合校验 |

## 需求

### 1. `backend/services/publish_preflight.py`

- `PREFLIGHT_ENV = "XHS_INTERLOCK_PREFLIGHT"`，按 `1/true/yes/on` 解析，默认关闭。
- `preflight_enabled() -> bool`。
- `PublishPreflightReport`（frozen dataclass）字段：
  `checked: bool`、`blocked: bool`、`issues: tuple[CompletionIssue, ...]`、`effects: tuple[str, ...]`；
  `as_dict()` 输出 `{"checked", "blocked", "issues": [...], "effects": [...]}`。
- `collect_effects(state: Mapping[str, Any]) -> tuple[str, ...]`：从状态推导「已排期的下游副作用」，
  顺序稳定（按 `commercial_disclosure`、`pinned_comment`、`ab_test`、`schedule` 固定顺序输出）：
  - `commercial_disclosure`：`workflow_mode == "brief"`，或 `brief_content` 非空，或
    `publish_options.disclosure_confirmed is True`，或状态级 `disclosure_confirmed is True`；
  - `pinned_comment`：`copy_content.pinned_comment`/`seed_comment` 非空，或
    `publish_options.pinned_comment` 为真，或 `engagement_actions` 中存在动作类型/名称命中
    「置顶 / pinned / pin_comment」的条目；
  - `ab_test`：`publish_options.ab_test` 为真，或 `content_versions` 长度 ≥ 2；
  - `schedule`：`publish_options.schedule_time`/`scheduled_at` 非空。
- `build_preflight(state) -> PublishPreflightReport`：从状态取
  `copy_content.selected_title`、`copy_content.body_text` + `copy_content.cta`、
  `visual_plan.image_prompts`（作为 carousel 卡面文本）、`copy_content.hashtags`，
  调用 `assert_typed_completion(title=..., body=..., carousel=..., hashtags=..., effects=collect_effects(state))`，
  返回 `checked=True, blocked=report.blocked, issues=report.issues, effects=...`。
- `run_preflight(state) -> PublishPreflightReport`：开关关闭时返回
  `PublishPreflightReport(checked=False, blocked=False, issues=(), effects=())`，不做任何计算。

### 2. `backend/agents/nodes/publish_gate.py` 接线

- 在 `_check_cancelled(state)` 之后、既有「免确认路径 / interrupt 路径」之前执行 `run_preflight(state)`。
- `report.blocked` 为真：直接拒绝发布（不进入 interrupt，也不走 auto_publish 免确认路径），返回
  `publish_confirmation` 带 `decision=PUBLISH_CANCELLED`、`error_code="interlock_incomplete"`、
  `comments` 为前 3 条 issue 的 `edge/source/target/reason` 摘要、`publish_preflight` 全量报告；
  `phase=CANCELLED`、`is_blocking=True`；并写一条 `ACTION_PUBLISH_REFUSED` 审计事件（`gate="publish"`、
  `reason="interlock_incomplete"`）。
- `report.checked` 为真且未阻断：把 `publish_preflight` 报告写入节点返回值（观测用），
  并在 interrupt payload 的 `publish_summary` 里追加 `"interlock": {...}`；
  开关关闭时 payload 与返回值逐字节不变（不出现新键）。

## 约束

- 默认行为、默认模型路由（magpie `magpie-deepseek-v4.1-flash`）、发布/私信/审核边界不变。
- 不新增第三方依赖；新模块只依赖 stdlib 与既有内部模块（`verification_contracts`）。
- 不新增常驻后台任务、不改数据库 Schema、不改前端契约。
- 公共函数必须有完整类型标注；不得吞异常。

## 验收

- 新增 `tests/unit/services/test_publish_preflight.py`（≥10 项）覆盖：开关解析、关闭时零计算、
  `collect_effects` 四种副作用推导、空状态稳定、图卡引用缺失（阿拉伯数字与中文序数）、
  `左滑` 无多图、`置顶评论` 无副作用被阻断与有副作用放行、商单文案缺披露被阻断、
  一致内容不阻断。
- 新增 `tests/unit/agents/nodes/test_publish_gate_interlock.py`（≥4 项）覆盖：开关关闭时
  auto_publish 路径与现状一致（无 `publish_preflight` 键、无 `interlock` 键）；开关开启且存在耦合
  断裂时拒绝发布（`phase=CANCELLED`、`error_code=interlock_incomplete`、审计事件）；
  开关开启且内容一致时正常确认；开关开启且需人工确认时 interrupt payload 带 `interlock`。
- 既有 `tests/unit/agents/nodes/test_publish_gate.py`、`tests/integration/test_publish_gate_flow.py`、
  `tests/unit/api`、`tests/unit/services` 全绿。
- `ruff check .`、`ruff format --check backend tests`、`mypy --python-version 3.12 backend` 全绿。
- `README.zh-CN.md` 增补第 19 期接线说明（开关名、默认关闭、如何开启、被阻断后的处置）；
  `.env.example` 与 `scripts/deploy.sh` 同步该开关。
