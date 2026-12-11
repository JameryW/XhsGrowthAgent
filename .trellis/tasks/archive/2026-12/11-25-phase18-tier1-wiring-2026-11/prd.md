# 第 18 期：Tier-1 生产接线（本地护栏与润色门）

## 背景

第 1–17 期已把台账 102 项方案全部落为纯确定性契约（`backend/services/*_contracts.py`），
但契约层与生产路径之间仍有一层未接线。按第 17 期红队审查结论，未来最正确的工程动作
是「按 Tier 1 的 18 项清单做外科手术式加固」，而不是继续堆叠新论文概念。

本期只做两处 Tier-1 接线，均为 **opt-in 环境开关**，默认行为与现状逐字节一致：

| 方案 | 红线 | 现状 | 本期动作 |
| --- | --- | --- | --- |
| #43 本地请求护栏（ClawJacked CSWSH / DNS Rebinding） | P0 | `evaluate_local_request` 契约已存在但未接线；`app.add_middleware(CORSMiddleware, allow_origins=["*"])` 无 Host/Origin 校验 | 新增 `backend/api/local_guard.py`，在 `backend/api/app.py` 条件挂载中间件 |
| #56 风险感知润色门（阻断 19.1% C→W 改坏率） | P1 | `risk_aware_polish_gate` 契约已存在但未接线；`copywriter._apply_de_ai_taste` 无条件调用一次 LLM 润色 | 新增 `backend/services/polish_gate.py`，在 copywriter 润色前后做确定性门控 |

## 需求

### 1. `backend/api/local_guard.py`（#43）

- `LOCAL_GUARD_ENV = "XHS_LOCAL_GUARD"`，`LOCAL_GUARD_TOKEN_ENV = "XHS_LOCAL_GUARD_TOKEN_REQUIRED"`；
  两者都按 `1/true/yes/on` 解析，默认关闭。
- `guard_enabled() -> bool`、`token_required() -> bool`。
- `boot_token_path() -> Path`：`XHS_LOCAL_BOOT_TOKEN_PATH` 可覆盖，默认
  `~/.xhs_growth_agent/boot.token`。
- `ensure_boot_token(path=None) -> str`：不存在时生成 64 位十六进制随机令牌并以 0600 权限落盘，
  已存在时复用；`read_boot_token(path=None) -> str` 读不到返回空串（不抛）。
- `evaluate_guard_request(method, host, origin, token, *, websocket=False, allowed_origins=None,
  expected_token="") -> LocalRequestDecision`：包装 `interaction_contracts.evaluate_local_request`，
  仅对状态变更方法（非 GET/HEAD/OPTIONS）与 WebSocket 强制 Origin；GET 缺 Origin 不拦。
- `async def local_guard_middleware(request, call_next)`：命中拒绝时返回
  `JSONResponse(status_code=decision.status_code, content=error(...))`，错误码新增
  `ErrorCode.LOCAL_REQUEST_REJECTED`；放行时原样 `await call_next(request)`。
- `backend/api/app.py` 在 GZip 中间件之后、`error_handler_middleware` 之前按 `guard_enabled()`
  条件注册（关闭时完全不注册，行为不变）。

### 2. `backend/services/polish_gate.py`（#56）

- `POLISH_GATE_ENV = "XHS_POLISH_GATE"`，默认关闭；`polish_gate_enabled() -> bool`。
- `assess_stage(title, body, *, banned_word_count=0) -> StageAssessment`：用
  `backend.tools.content.plad.inspect_text` 计算 `human_prob = 1 - ai_likelihood`。
- `decide_before_polish(assessment, *, required_sections=()) -> PolishDecision`：调用
  `decision_contracts.risk_aware_polish_gate(stage0, plad_human_prob=...)` 的 Stage-0 早停判定。
- `decide_after_polish(stage0, stage1, *, min_gain=0.03) -> PolishDecision`：帕累托非退化采纳，
  PLAD 提升不足 0.03 或语义 ID 丢失则回退保留初稿。
- `backend/agents/copywriter.py::_apply_de_ai_taste`：开关开启时先 `decide_before_polish`，
  返回 `skip` 则直接返回初稿（省 1 次 LLM 调用）；润色后 `decide_after_polish`，
  返回 `revert` 则保留初稿并把 `de_ai_polish_gate` 决策写入返回 dict 供观测。开关关闭时
  走原有路径，逐字节不变。

## 约束

- 默认行为、默认模型路由（magpie `magpie-deepseek-v4.1-flash`）、发布/私信/审核边界不变。
- 不新增第三方依赖；两模块只依赖 stdlib 与既有内部模块。
- 不新增常驻后台任务、不改数据库 Schema。
- 公共函数必须有完整类型标注；不得吞异常。

## 验收

- 新增 `tests/unit/api/test_local_guard.py`（≥8 项）覆盖：开关解析、令牌生成/复用/权限、
  Host 白名单、DNS Rebinding 421、跨站 WebSocket 403、GET 无 Origin 放行、令牌缺失/错误 403、
  中间件放行与拒绝的响应体。
- 新增 `tests/unit/services/test_polish_gate.py`（≥8 项）覆盖：开关解析、`assess_stage` 数值、
  Stage-0 跳过/必须润色分支、润色采纳/回退（增益不足、语义 ID 丢失、内容缺失）、
  `min_gain` 边界。
- 既有 `tests/unit/agents/test_copywriter.py`、`tests/unit/api`、`tests/unit/services` 全绿。
- `ruff check .`、`ruff format --check backend tests`、`mypy --python-version 3.12 backend` 全绿。
- README.zh-CN.md 增补第 18 期接线说明（两个开关、默认关闭、如何开启）。
