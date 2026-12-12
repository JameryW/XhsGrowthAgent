"""Hierarchical search-intent branch for Xiaohongshu notes (ledger #103).

IntentFlow (arXiv:2611.20448) shows that a single relevance score is the wrong
target: the platform reranks by *intent* (decision comparison, route checklist,
pitfall avoidance, price transparency, experience story).  This module is the
zero-model subset: a deterministic keyword classifier plus one prompt line that
tells the writer which structure the intent expects.

Opt-in ``XHS_INTENT_FLOW``: unset means the strategist/copywriter prompts keep
their exact shape and no plan key is added.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum

__all__ = [
    "INTENT_FLOW_ENV",
    "IntentBranch",
    "IntentResult",
    "classify_intent",
    "intent_directive",
    "intent_directive_for_branch",
    "intent_flow_enabled",
]

INTENT_FLOW_ENV = "XHS_INTENT_FLOW"

_TRUTHY = frozenset({"1", "true", "yes", "on"})


class IntentBranch(StrEnum):
    """The five intent shapes the note structure can target."""

    DECISION_COMPARE = "decision_compare"
    ROUTE_CHECKLIST = "route_checklist"
    PITFALL_AVOID = "pitfall_avoid"
    COST_TRANSPARENT = "cost_transparent"
    EXPERIENCE_STORY = "experience_story"
    GENERAL = "general"


@dataclass(frozen=True)
class IntentResult:
    branch: IntentBranch
    confidence: float
    signals: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, object]:
        return {
            "branch": self.branch.value,
            "confidence": round(self.confidence, 3),
            "signals": list(self.signals),
        }


_KEYWORDS: dict[IntentBranch, tuple[str, ...]] = {
    IntentBranch.DECISION_COMPARE: (
        "对比",
        "测评",
        "横评",
        "哪个",
        "怎么选",
        "值不值",
        "区别",
        "vs",
        "选择",
    ),
    IntentBranch.ROUTE_CHECKLIST: (
        "清单",
        "攻略",
        "路线",
        "步骤",
        "流程",
        "必备",
        "合集",
        "指南",
        "行程",
    ),
    IntentBranch.PITFALL_AVOID: (
        "避坑",
        "踩雷",
        "排雷",
        "翻车",
        "别买",
        "注意",
        "教训",
        "坑",
    ),
    IntentBranch.COST_TRANSPARENT: (
        "价格",
        "多少钱",
        "预算",
        "费用",
        "报价",
        "押金",
        "性价比",
        "省钱",
    ),
    IntentBranch.EXPERIENCE_STORY: (
        "体验",
        "分享",
        "日记",
        "亲测",
        "感受",
        "记录",
        "第一次",
        "真实",
    ),
}

_DIRECTIVES: dict[IntentBranch, str] = {
    IntentBranch.DECISION_COMPARE: (
        "搜索意图：决策对比型。首段直接给结论；图 2 放对比表或评分；"
        "标题写清「怎么选 / 哪个更值」，不要只写感受。"
    ),
    IntentBranch.ROUTE_CHECKLIST: (
        "搜索意图：路线清单型。正文给可执行步骤与顺序；尾图做一图流清单，让读者能截图收藏。"
    ),
    IntentBranch.PITFALL_AVOID: (
        "搜索意图：避坑排雷型。先列 3 个真实坑与代价，再给替代方案；不要用恐吓式标题。"
    ),
    IntentBranch.COST_TRANSPARENT: (
        "搜索意图：价格透明型。给价格区间与构成，标明时间/地点口径；"
        "避免「全网最低」这类绝对化承诺。"
    ),
    IntentBranch.EXPERIENCE_STORY: (
        "搜索意图：体验故事型。第一人称细节与情绪起伏优先，结尾留一个轻钩子；结构不必像说明书。"
    ),
}


def intent_flow_enabled() -> bool:
    """Is the deterministic intent branch switched on?"""
    return os.environ.get(INTENT_FLOW_ENV, "").strip().lower() in _TRUTHY


def classify_intent(text: str) -> IntentResult:
    """Pick the strongest keyword branch; ties keep declaration order."""
    lowered = (text or "").lower()
    if not lowered.strip():
        return IntentResult(branch=IntentBranch.GENERAL, confidence=0.0)
    scores: list[tuple[int, IntentBranch, tuple[str, ...]]] = []
    for branch, keywords in _KEYWORDS.items():
        matched = tuple(keyword for keyword in keywords if keyword in lowered)
        if matched:
            scores.append((len(matched), branch, matched))
    if not scores:
        return IntentResult(branch=IntentBranch.GENERAL, confidence=0.0)
    scores.sort(key=lambda row: (-row[0], list(_KEYWORDS).index(row[1])))
    best_score, branch, matched = scores[0]
    total = sum(score for score, _, _ in scores)
    confidence = best_score / total if total else 0.0
    return IntentResult(branch=branch, confidence=confidence, signals=matched)


def intent_directive(result: IntentResult) -> str:
    """One prompt line for the classified branch (empty for ``general``)."""
    return _DIRECTIVES.get(result.branch, "")


def intent_directive_for_branch(value: str) -> str:
    """Look up the directive from a stored branch string (unknown → empty)."""
    try:
        branch = IntentBranch(str(value or "").strip())
    except ValueError:
        return ""
    return _DIRECTIVES.get(branch, "")
