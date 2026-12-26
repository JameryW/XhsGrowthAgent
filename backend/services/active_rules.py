"""Post-trim active-rule reanchor (ledger #85, deterministic ARCBench subset).

ARCBench reports that a rule fixed in the long prefix loses force after the
context is compacted.  The codebase has no LLM summarisation pass, but the
Context Compiler does trim recalled items under a budget (including the #63
phase budget).  When that trimming actually removes items, this module extracts
the explicit rule lines from L0 and appends a short, tagged reanchor after the
last retained layer.

Opt-in ``XHS_RULE_REANCHOR``: unset means the compiled prompt is byte-identical
to the existing path (no extraction, no extra block).
"""

from __future__ import annotations

import os
import re

__all__ = [
    "RULE_REANCHOR_ENV",
    "extract_active_rules",
    "format_rule_reanchor",
    "rule_reanchor_enabled",
]

RULE_REANCHOR_ENV = "XHS_RULE_REANCHOR"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_RULE_MARKERS = (
    "禁止",
    "不得",
    "不能",
    "必须",
    "务必",
    "不要",
    "严禁",
    "不可",
    "only",
    "must",
    "never",
)
_NUMBERING_RE = re.compile(r"^\d+[.)、]\s*")


def rule_reanchor_enabled() -> bool:
    """Is post-trim rule reanchoring switched on?"""
    return os.environ.get(RULE_REANCHOR_ENV, "").strip().lower() in _TRUTHY


def extract_active_rules(text: str, *, limit: int = 8, max_chars: int = 600) -> tuple[str, ...]:
    """Extract explicit rule lines from L0 within a character budget."""
    rules: list[str] = []
    seen: set[str] = set()
    used = 0
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        line = line.lstrip("#").strip()
        line = line.lstrip("-*• ").strip()
        line = _NUMBERING_RE.sub("", line).strip()
        if len(line) < 4:
            continue
        lowered = line.lower()
        if not any(marker in line or marker in lowered for marker in _RULE_MARKERS):
            continue
        if len(line) > 160:
            line = line[:159] + "…"
        if line in seen:
            continue
        extra = len(line) + (1 if rules else 0)
        if len(rules) >= limit or used + extra > max_chars:
            break
        rules.append(line)
        seen.add(line)
        used += extra
    return tuple(rules)


def format_rule_reanchor(rules: tuple[str, ...]) -> str:
    """Render the tagged reanchor block (empty for no rules)."""
    if not rules:
        return ""
    return (
        "<active_rules_reanchor>\n"
        + "\n".join(f"- {rule}" for rule in rules)
        + "\n</active_rules_reanchor>"
    )
