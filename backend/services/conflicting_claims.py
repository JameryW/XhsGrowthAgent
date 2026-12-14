"""Preserve conflicting evidence across the scout→strategist handoff (ledger #105).

A multi-source scout can see two pages disagree on a deposit, price, opening
hours or altitude.  The failure mode is not the disagreement — it is the
handoff quietly keeping one number.  This module detects the narrow,
deterministic subset where a policy/fact keyword carries a number (or a
free/paid marker) in more than one source, and returns the claims side by side.

Opt-in ``XHS_CONFLICT_CLAIMS``: unset means no scan and no state key.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping
from typing import Any

__all__ = [
    "CONFLICT_CLAIMS_ENV",
    "conflict_claims_enabled",
    "detect_conflicting_claims",
    "format_conflicts",
]

CONFLICT_CLAIMS_ENV = "XHS_CONFLICT_CLAIMS"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_KEYWORDS = (
    "押金",
    "价格",
    "门票",
    "费用",
    "租金",
    "人均",
    "开放时间",
    "限行",
    "海拔",
    "车程",
    "耗时",
)
_UNITS = ("元", "块", "天", "小时", "公里", "km", "米", "人", "次", "折", "%")
_CLAIM_RE = re.compile(
    r"(" + "|".join(_KEYWORDS) + r")"
    r"[^，。；;,.!?！？\n]{0,12}?"
    r"(\d+(?:\.\d+)?)\s*(" + "|".join(_UNITS) + r")?"
)
_FREE_RE = re.compile(r"(免押金|无需押金|押金全免|免门票|免费入场)")
_FREE_KEYWORD = {
    "免押金": "押金",
    "无需押金": "押金",
    "押金全免": "押金",
    "免门票": "门票",
    "免费入场": "门票",
}


def conflict_claims_enabled() -> bool:
    """Is the conflicting-claims handoff scan switched on?"""
    return os.environ.get(CONFLICT_CLAIMS_ENV, "").strip().lower() in _TRUTHY


def _text(value: object) -> str:
    return str(value or "").strip()


def _collect_sources(data: Mapping[str, Any]) -> list[tuple[str, str]]:
    sources: list[tuple[str, str]] = []
    hot = data.get("hot_topics")
    if isinstance(hot, list):
        for index, item in enumerate(hot[:15]):
            if isinstance(item, Mapping):
                text = _text(item.get("topic"))
                if text:
                    sources.append((f"xhs.hot_topics[{index}]", text))
    web = data.get("web_search")
    results = web.get("results") if isinstance(web, Mapping) else None
    if isinstance(results, list):
        for index, item in enumerate(results[:5]):
            if not isinstance(item, Mapping):
                continue
            label = _text(item.get("url")) or f"web_search[{index}]"
            text = " ".join(
                _text(item.get(key))
                for key in ("title", "snippet", "content")
                if _text(item.get(key))
            )
            if text:
                sources.append((label, text[:2000]))
    sources.extend(_flatten(data.get("competitor_analysis"), "competitor_analysis"))
    return sources


def _flatten(value: Any, label: str, *, depth: int = 0) -> list[tuple[str, str]]:
    if depth > 4:
        return []
    if isinstance(value, str):
        text = value.strip()
        return [(label, text[:2000])] if text else []
    if isinstance(value, Mapping):
        out: list[tuple[str, str]] = []
        for key, item in value.items():
            out.extend(_flatten(item, f"{label}.{key}", depth=depth + 1))
        return out
    if isinstance(value, (list, tuple)):
        out = []
        for index, item in enumerate(value):
            out.extend(_flatten(item, f"{label}[{index}]", depth=depth + 1))
        return out
    return []


def _claims_from(source: str, text: str) -> list[dict[str, Any]]:
    claims: list[dict[str, Any]] = []
    for match in _CLAIM_RE.finditer(text):
        keyword, value, unit = match.group(1), match.group(2), match.group(3) or ""
        claims.append(
            {
                "keyword": keyword,
                "value": value,
                "unit": unit,
                "source": source,
                "snippet": text[max(0, match.start() - 20) : match.end() + 20].strip(),
            }
        )
    for match in _FREE_RE.finditer(text):
        keyword = _FREE_KEYWORD[match.group(1)]
        claims.append(
            {
                "keyword": keyword,
                "value": "免",
                "unit": "",
                "source": source,
                "snippet": text[max(0, match.start() - 20) : match.end() + 20].strip(),
            }
        )
    return claims


def detect_conflicting_claims(
    data: Mapping[str, Any],
    *,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Return keywords whose numeric/free claim differs across sources."""
    by_keyword: dict[str, list[dict[str, Any]]] = {}
    for source, text in _collect_sources(data):
        for claim in _claims_from(source, text):
            by_keyword.setdefault(claim["keyword"], []).append(claim)
    conflicts: list[dict[str, Any]] = []
    for keyword, claims in by_keyword.items():
        if len(claims) < 2:
            continue
        by_source: dict[str, dict[str, Any]] = {}
        for claim in claims:
            by_source.setdefault(claim["source"], claim)
        if len(by_source) < 2:
            continue
        if len({claim["value"] for claim in by_source.values()}) < 2:
            continue
        conflicts.append(
            {
                "keyword": keyword,
                "claims": list(by_source.values())[:6],
                "reason": f"{keyword}在不同来源中给出不同值，禁止静默取一。",
            }
        )
        if len(conflicts) >= limit:
            break
    return conflicts


def format_conflicts(conflicts: Iterable[Mapping[str, Any]]) -> str:
    """Render the handoff block the strategist prompt appends."""
    lines = ["## 冲突证据（不得静默取一）"]
    for conflict in conflicts:
        keyword = _text(conflict.get("keyword"))
        if not keyword:
            continue
        parts = []
        for claim in conflict.get("claims") or []:
            if not isinstance(claim, Mapping):
                continue
            value = f"{claim.get('value', '')}{claim.get('unit', '')}"
            snippet = _text(claim.get("snippet"))
            parts.append(f"{claim.get('source', '?')} 说「{value}」（{snippet}）")
        lines.append(f"- {keyword}：" + "；".join(parts))
    lines.append("请显式裁决或保留分歧，不要只写其中一个值。")
    return "\n".join(lines)
