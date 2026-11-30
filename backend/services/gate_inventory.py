"""Read-only inventory of opt-in safety gates.

Every gate in this repo is an environment switch that defaults to *off* so the
default workflow stays byte-identical.  That safety property has a visibility
cost: an operator cannot tell from the running system which guards are armed,
and a guard that is off looks exactly like a guard that never fires.

This module is the single list the system route reads.  It reports only
``enabled`` booleans — never values, tokens or secrets — plus the env name and
the behaviour the gate owns.  It performs no imports of the gate modules, so
the inventory cannot accidentally enable or initialize anything.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

__all__ = [
    "GATE_SPECS",
    "GateSpec",
    "collect_gate_statuses",
    "enabled_gate_count",
]

_TRUTHY = frozenset({"1", "true", "yes", "on"})


@dataclass(frozen=True)
class GateSpec:
    """One opt-in gate: stable key, env switch, owner and user-visible effect."""

    key: str
    env: str
    category: str
    description: str

    def status(self) -> dict[str, Any]:
        value = os.environ.get(self.env, "").strip().lower()
        return {
            "key": self.key,
            "env": self.env,
            "category": self.category,
            "description": self.description,
            "enabled": value in _TRUTHY,
        }


#: Ordered by the workflow boundary the gate protects: publish first.
GATE_SPECS: tuple[GateSpec, ...] = (
    GateSpec(
        "publish_interlock",
        "XHS_INTERLOCK_PREFLIGHT",
        "publish",
        "发布前联锁：账号绑定、目标校验、价格/合规占位符的确定性检查",
    ),
    GateSpec(
        "jev_gate",
        "XHS_JEV_GATE",
        "publish",
        "JevAct 发布/私信交接决策门：用固定问题集把隐私、合规、占位符答案编码为有限 logprobs",
    ),
    GateSpec(
        "claim_audit",
        "XHS_CLAIM_AUDIT",
        "publish",
        "VeriHarness 共识声明挑战：多变体一致但无材料支撑的价格/政策断言拒绝自动发布",
    ),
    GateSpec(
        "matrix_collision",
        "XHS_MATRIX_COLLISION",
        "publish",
        "多账号矩阵防碰撞：72h 内跨账号撞题或复用视觉模板直接拒绝发布",
    ),
    GateSpec(
        "evergreen_revival",
        "XHS_EVERGREEN_REVIVAL",
        "content",
        "常青笔记唤醒：creator-stats 返回 120–180 天高收藏旧帖的只读翻新建议",
    ),
    GateSpec(
        "geo_scoring",
        "XHS_GEO_SCORING",
        "content",
        "GEO-CiteScore：把可引用性与 AI 搜索引用信号并入选题/评审",
    ),
    GateSpec(
        "polish_gate",
        "XHS_POLISH_GATE",
        "content",
        "PLAD 润色闸门：stage-0 跳过后对违规文案做确定性约束块润色",
    ),
    GateSpec(
        "visual_memory",
        "XHS_VISUAL_MEMORY",
        "content",
        "视觉记忆：跨轮复用版式/配色并记录场景反馈",
    ),
    GateSpec(
        "reply_guard",
        "XHS_REPLY_GUARD",
        "dm",
        "私信回复护栏：隐私预设、未证实断言与不可用回复的确定性拦截/擦洗",
    ),
    GateSpec(
        "dm_uplift",
        "XHS_DM_UPLIFT",
        "dm",
        "DM Uplift：按客户阶段分配四象限私信额度并评估回复质量",
    ),
    GateSpec(
        "memory_chain",
        "XHS_MEMORY_CHAIN",
        "memory",
        "记忆链与擦除：source_turn_ids 血缘、闭包擦除与公开回放",
    ),
    GateSpec(
        "tool_budget",
        "XHS_TOOL_BUDGET",
        "runtime",
        "工具输出预算：按保留契约投影长输出，保留审计与完整载荷",
    ),
    GateSpec(
        "stress_governor",
        "XHS_STRESS_GOVERNOR",
        "runtime",
        "压力窗口重试治理：限流/超时占比过高时把重试压到 1 次",
    ),
    GateSpec(
        "heterogeneous_judge",
        "XHS_HETEROGENEOUS_JUDGE",
        "quality",
        "异构评审团：多维评审与会话级偏置校验",
    ),
    GateSpec(
        "saim_enforcement",
        "XHS_SAIM_ENFORCEMENT",
        "quality",
        "SAIM 执行模式：评审结论可阻断发布而不是仅记录",
    ),
    GateSpec(
        "local_guard",
        "XHS_LOCAL_GUARD",
        "security",
        "本机访问守卫：限制仅本机/带 boot token 的请求访问控制面",
    ),
    GateSpec(
        "auto_approve_low_risk",
        "AUTO_APPROVE_LOW_RISK",
        "governance",
        "低风险自动通过：与 auto_publish 互斥的评审自动放行（默认关闭）",
    ),
)


def collect_gate_statuses() -> list[dict[str, Any]]:
    """Return every gate's public status (booleans + env name only)."""
    return [spec.status() for spec in GATE_SPECS]


def enabled_gate_count(statuses: list[dict[str, Any]] | None = None) -> int:
    rows = statuses if statuses is not None else collect_gate_statuses()
    return sum(1 for row in rows if row.get("enabled"))
