# 第 25 期：工具负载预算（TRACER 投影）

## 背景

台账第 7 期方案 #46（TRACER 按工具上下文保留率 + 边缘投影）与方案 #6 的 P2 部分，在
`backend/services/interaction_contracts.py` 里已有契约实现（`RetentionContract`、
`ToolProjection`、`project_tool_output`），但**从未被生产接线**：全仓 grep 只有测试在用它。

接线时发现两个真实缺口（不是风格问题）：

1. **契约键与能力 id 永不匹配**。`RETENTION_CONTRACTS` 的键是 `xhs_trending` /
   `competitor_analyzer` / `keyword_monitor` / `ripple_predict` / `analytics_reader`，而
   Tool Gateway 用的是能力 id `xhs.trending` / `xhs.competitor_analyzer` /
   `xhs.keyword_monitor` / `ripple.predict_spread`。若直接按能力名查表，永远查不到，
   投影会静默退化成"全量透传"。另外 `analytics_reader` 今天没有任何对应能力。
2. **负载形状不止 mapping**。`xhs.trending` / `xhs.competitor_analyzer` 返回的是
   `list[dict]`（`backend/agents/trend_scout.py:122,155`），而 `project_tool_output`
   只接受 `Mapping`。对 list 逐行裁剪会改变行数与行内字段语义，属于丢数据，不做。

## 目标

在 Tool Gateway 单点接线上"工具负载预算"：

- **默认关闭，逐字节不变**：开关不设时网关不计算、不新增 `ToolResult` 字段、不加 trace 键。
- **`report` 档（只测不裁）**：成功调用后计算投影报告（原始字符 / 投影字符 / 保留率 /
  会丢弃的键），写进 `ToolResult.projection` 与 trace 事件。`value` 原样返回 —— 这一档
  回答"这台部署的工具层到底浪费了多少上下文"，即台账 #46 引用的 27% 保留率是否成立。
- **`trim` 档（真实裁剪，可选）**：在 `report` 基础上，仅对**有契约且形状为 mapping** 的
  结果把 `value` 换成投影负载，同时把完整负载放进 `ToolResult.full_value`（调用方可取回）；
  list / 标量形状只测不裁。

## 交付物

1. 新模块 `backend/services/tool_budget.py`（纯 stdlib + 既有契约）：
   - `TOOL_BUDGET_ENV = "XHS_TOOL_BUDGET"`；`budget_mode()` 解析 `""`/`off` → `off`，
     `report`（及 `1`/`true`/`yes`/`on`）→ `report`，`trim` → `trim`，未知值按 `off` 并 warning。
   - `CAPABILITY_CONTRACTS` 能力 id → `RETENTION_CONTRACTS` 键的显式别名表（缺口 1 的修复）。
   - `contract_for(capability)`、`payload_shape(value)`（mapping/list/scalar）。
   - `ProjectionReport`（checked/mode/capability/contract/shape/original_chars/
     projected_chars/retention_ratio/dropped_keys/trimmed）+ `as_dict()`。
   - `project_capability(capability, value, *, mode)` → `(report, value_to_return)`；
     mapping+契约走 `project_tool_output`，list/标量只计测；`trim` 仅对 mapping 生效。
2. `backend/tools/runtime/models.py`：`ToolResult` 增加两个**加法**字段
   `projection: Mapping[str, Any] = Field(default_factory=dict)`、
   `full_value: Any | None = None`（仅 trim 时填）。
3. `backend/tools/runtime/gateway.py`：成功分支在 `sanitize_external_payload` 之后、`_finish`
   之前调用投影；`degraded` 仍按**投影前**的值判定；trace 事件在开关开启时补
   `projection`（档位）、`payload_chars`、`projected_chars`、`retention_ratio`、
   `projection_applied`、`projection_dropped`。
4. 测试：
   - `tests/unit/services/test_tool_budget.py`（≥12）：开关解析、别名映射、形状判定、
     mapping 投影与保留率、list 只测不裁、无契约只测、trim 生效并保留 `full_value`、
     report 不裁剪、`analytics_reader` 无能力说明。
   - `tests/unit/tools/runtime/test_gateway_budget.py`（≥6）：关闭时 `value`/事件逐字节不变、
     report 档 `value` 不变且事件带保留率、trim 档 `value` 变投影且 `full_value` 保留全量、
     degraded 语义不因裁剪改变、list 结果不被裁剪、无契约能力不被裁剪。
5. 文档：README.zh-CN 第 25 期表 + `.env.example` + `scripts/deploy.sh` + spec services 树。

## 约束

- 不新依赖、不调模型、不发网络、不改能力实现、不改任何 call site。
- 关闭时行为与今天逐字节一致（含 trace 事件键集合）。
- 现有 `tests/unit/tools/runtime/test_gateway.py` 全绿（它断言 `result.value` 与单个事件键）。
