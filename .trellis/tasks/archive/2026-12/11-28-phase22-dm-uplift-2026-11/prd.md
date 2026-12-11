# 第 22 期：私信配额因果增益分配（DMUpliftAllocator）

## 背景

台账第 8 期 #44 / 第 11 期方案 44 指出：小红书私信有硬日配额（代码里是
`XHS_DM_DAILY_LIMIT`，默认 20，由 `backend/services/xhs_risk_gate.py:533`
`check_dm_quota` 在 `backend/services/xhs_engagement.py:448` 的 `send_dm` 内执行），
若按「先到先得」消耗配额，会被闲聊水友（Lost Causes）与无需追问即可成交的铁粉
（Sure Things）吃满，真正需要多轮跟进的犹豫客户（Persuadables）反而排不上。

契约层已经就绪但从未接线：

- `backend/services/interaction_contracts.py:182` `DmCandidate`
- `:227` `classify_dm_candidate` → `DmStratum`（PERSUADABLE / SURE_THING /
  LOST_CAUSE / SLEEPING_DOG）
- `:239` `allocate_dm_quota(candidates, *, daily_quota)` → `DmAllocation`
  （`full_fsm` / `one_shot_card` / `public_reply_only` / `silent_block`）

缺的是两件事：把入站私信的可观测特征（意图、槽位填充度、粉丝阶段、敌意信号）
映射成 `DmCandidate`；以及在真正发送前据此决定「这条私信值不值得花配额」。

## 目标

1. 新增 `backend/services/dm_uplift.py`：确定性先验 + 契约分类。
   - `estimate_candidate(...)`：从消息文本、五槽位资格状态、粉丝阶段、兴趣标签、
     已知报价推导 `intent_score` / `base_conversion` / `intervention_conversion` /
     `is_hostile`。
   - `assess_dm(...)`：返回 `DmAssessment`（候选、`stratum`、建议动作、
     优先级、配额成本、理由）。
   - `plan_dm_batch(...)`：批量入口，直接用 `allocate_dm_quota`。
   - `assess_dm_if_enabled(...)`：开关关闭返回 `None`。
2. 在 `backend/tools/xhs/engagement.py::dm_handler` 接线（opt-in
   `XHS_DM_UPLIFT`，默认关闭）：
   - `SLEEPING_DOG`（敌意/负增益）**不发送**：抛 `DomainOutcome`
     （`error_code=dm_uplift_blocked`），不进浏览器、不耗配额、不写粉丝记忆。
   - `LOST_CAUSE`（低意图闲聊）**不耗私信配额**：同样抛 `DomainOutcome`
     （`error_code=dm_quota_preserved`），payload 提示改用公域评论互动。
   - `PERSUADABLE` / `SURE_THING` 照常发送，结果字典追加 `dm_uplift` 报告
     （含 `stratum` 与建议动作），供操作员决定是否走完整五槽位追问。
3. 开关关闭：`dm_handler` 入参、返回值、异常路径与线前逐字节一致，不新增键。

## 非目标

- 不做真实因果模型训练（新号样本不足；先验表格由契约常量固定，注释写明）。
- 不改 `send_dm` 内的既有配额闸门与 `dm_qualification` 槽位门。
- 不改工作流拓扑、模型路由、SSE、发布路径。
- 不新增网络/LLM 调用；不持久化配额账本（本期只是「发送前分层」）。

## 设计要点

### 先验（可测试、可解释）

`base_conversion` 由粉丝阶段与槽位填充度决定（`new` 0.06 / `returning` 0.14 /
`vip` 0.40 起，每填一个槽位 +0.04，封顶 0.60）；`intent_score` 由问价/档期/预约
等确定性标记与槽位填充率决定；`intervention_conversion = min(0.98, base +
0.35 * intent_gap)`，其中 `intent_gap = max(0, intent - base)`。这四个数只是
契约分类的输入，不是线上转化率声明——注释里必须写清楚这一点。

### 敌意识别

投诉/举报/曝光/骗子/滚/傻 等标记 → `is_hostile=True` → `SLEEPING_DOG`。
宁可漏判（当普通客户回复）也不误伤：只匹配明确的攻击/威胁词，且仍要求
`uplift <= 0` 或 `is_hostile` 才落入 silent_block。

### 拒绝通道

沿用既有「判决作为答案」约定（与 `_reply_guard_blocked` 一致）：抛
`DomainOutcome`，`error_kind=domain`，永不自动重试；payload 带目标回显与
`dm_uplift` 报告。**不**新增 `{"success": False}` 归一化站点。

## 验收标准

- `tests/unit/services/test_dm_uplift.py` ≥ 10 个用例：开关、先验单调性、敌意、
  四象限分类、批量分配（配额耗尽 → defer）、槽位填充影响、确定性。
- `tests/unit/tools/test_dm_uplift_wiring.py` ≥ 4 个用例：开关关闭逐字节一致且
  不出现 `dm_uplift` 键；PERSUADABLE 正常发送并带报告；LOST_CAUSE 抛
  `DomainOutcome(dm_quota_preserved)` 且不进浏览器；SLEEPING_DOG 抛
  `DomainOutcome(dm_uplift_blocked)`。
- 既有 `tests/unit/tools/test_reply_guard_wiring.py`、`test_dm_qualification*`、
  `tests/unit/services/*` 全绿。
- `ruff check .`、`ruff format --check backend tests`、
  `mypy --python-version 3.12 backend`、`pytest tests/unit` 全绿。
- 文档：`README.zh-CN.md` 第 22 期表格、`.env.example` `XHS_DM_UPLIFT`、
  `scripts/deploy.sh` 透传、`.trellis/spec/backend/directory-structure.md`。
