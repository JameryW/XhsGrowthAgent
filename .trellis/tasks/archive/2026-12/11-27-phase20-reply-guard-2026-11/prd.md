# 第 20 期：出站话术护栏（状态自述与隐私预设）

## 背景

台账第 8–9 期的 Tier-1 清单里还有两项只以契约形式存在、没有接进生产调用链：

- **#59 UnusableReplyFilter**：拦截「声称已完成某个动作、但本轮并没有对应工具回执」的
  回复，以及「客户问价格/车型/押金、回复只有亲亲稍等」的零信息量套话。契约已经存在：
  `backend/services/decision_contracts.py::filter_unusable_reply`。
- **#94 AntiPresuppositionGuard**：禁止在私信里把用户未在本轮提及的敏感属性当既定前提
  复述（「看您上次带老人小孩预算比较紧」），这是持久记忆把隐私泄露放大的主要入口。
  契约已经存在：`backend/services/memory_contracts.py::scan_presuppositions` /
  `build_presupposition_safe_reply`。

两者都作用在同一条出站文本上、都在**发送动作之前**执行，都属于「确定性、零 LLM、
零网络」的守卫，因此本期合并成一个模块接线，而不是分两批。

## 目标

新增 `backend/services/reply_guard.py`，把两个契约组合成一次可复用的出站检查，并接到
真正会发消息的两个 manual-only 工具上：

- `backend/tools/xhs/engagement.py::comment_replier`
- `backend/tools/xhs/engagement.py::dm_handler`

开关：`XHS_REPLY_GUARD`（`1/true/yes/on` 视为开启）。**默认关闭**，关闭时两个工具的
入参、返回值、异常路径与既有行为逐字节一致。

## 行为规格

### 模块 API

```python
REPLY_GUARD_ENV = "XHS_REPLY_GUARD"

@dataclass(frozen=True)
class ReplyGuardReport:
    checked: bool
    blocked: bool
    original_text: str
    text: str                      # 实际要发送的文本（未改写时等于 original_text）
    reasons: tuple[str, ...]
    claims: tuple[ActionClaim, ...]
    missing_receipts: tuple[str, ...]
    findings: tuple[PresuppositionFinding, ...]
    scrubbed: bool
    removed_clauses: int
    def as_dict(self) -> dict[str, Any]: ...

def reply_guard_enabled() -> bool: ...
def default_sensitive_attributes() -> tuple[SensitiveAttribute, ...]: ...
def guard_reply(
    text: str,
    *,
    receipts: Iterable[ToolReceipt | Mapping[str, Any]] | None = None,
    customer_question: str = "",
    attributes: Sequence[SensitiveAttribute] | None = None,
    mentioned_terms: Iterable[str] = (),
    allowed_labels: Iterable[str] = (),
    min_chars: int = 12,
) -> ReplyGuardReport: ...
def guard_reply_if_enabled(text: str, **kwargs: Any) -> ReplyGuardReport: ...
```

规则：

1. `filter_unusable_reply` 命中（`action_claim_without_receipt` / `hollow_reply`）→
   `blocked=True`，`reasons` 原样带出契约原因。
2. `build_presupposition_safe_reply` 命中 → `scrubbed=True`，`text` 使用 `safe_draft`；
   **改写本身不阻断**，只有三种情况阻断：
   - 契约本来判定 `blocked`；
   - 改写后文本为空（`presupposition_scrub_emptied_reply`）；
   - 改写后文本变成零信息量套话（再跑一次 hollow 判定，`hollow_reply_after_scrub`）。
3. `attributes` 为空/未给时使用 `default_sensitive_attributes()`（家庭构成、预算紧张、
   健康状况、职业标签四组中文出行场景词）。
4. 开关关闭时 `guard_reply_if_enabled` 返回 `checked=False` 的空报告（`blocked=False`，
   `text` 等于原文），调用方不得据此改写行为。

### 工具接线

- 两个工具在**调用平台之前**执行 `guard_reply_if_enabled`：
  - `checked=False` → 原路径，不新增任何字典键。
  - `blocked=True` → 不发消息，走既定「判决作为答案」的通道：
    `_result_or_outcome({"status": "blocked", "success": False, "error_code": "reply_guard", ...})`
    即抛 `DomainOutcome`（`error_kind=domain`、永不自动重试），payload 带
    `reply_guard` 报告与目标回显。
  - `checked=True` 且 `scrubbed=True` → 用改写后的文本发送，返回字典追加
    `reply_guard` 报告；`reply` 字段是**实际发送的文本**。
- 不允许把阻断降级成 `{"success": False}` 字典（那是第二个归一化站点，spec §1.3）。

## 验收标准

- `backend/services/reply_guard.py` 为纯 stdlib + 既有契约模块，无 LLM / 网络 / DB。
- 新增 `tests/unit/services/test_reply_guard.py` ≥ 10 个用例：开关、自述无回执、空洞套话、
  有回执放行、隐私预设改写、改写后为空、改写后空洞、四类默认敏感属性、空输入、推断
  `checked=False` 的关闭路径。
- 新增 `tests/unit/tools/test_reply_guard_wiring.py` ≥ 4 个用例：开关关闭不变、阻断不调
  平台且抛 `DomainOutcome`、改写后发送改写文本、未命中时正常放行。
- 既有 `tests/unit/tools/test_xhs_engagement_tool_contract.py`、
  `tests/unit/tools/test_fan_relations.py`、`tests/unit/tools/test_xhs_manual_tools.py`、
  `tests/unit/tools/runtime/test_engagement_migration_spec.py` 全绿（默认关闭即回归）。
- `ruff check .`、`ruff format --check backend tests`、`mypy --python-version 3.12 backend`
  全绿；全量 `pytest tests/unit` 绿。
- 文档：`README.zh-CN.md` 新增「第 20 期：出站话术护栏」表；`.env.example` 与
  `scripts/deploy.sh` 增加 `XHS_REPLY_GUARD`（保持 `test_deploy_env.py` 对齐）；
  `.trellis/spec/backend/directory-structure.md` services 树新增 reply_guard.py。

## 不在本期范围

- 不改模型路由、不改工作流拓扑、不改发布路径、不改私信资格槽位判定
  （`dm_qualification.gate_outbound` 仍在 `XHS_ENGAGEMENT` 服务层内置生效）。
- 不引入 LLM 判定、不做语义相似度、不引入新的依赖。
- 不改变 `_result_or_outcome` 的既有语义与「错误只归一化一次」的规则。
