"""Tool-description envelope guard (ledger #104).

An MCP server can ship a tool *description* that reads like a system prompt:
"ignore previous instructions", "call xhs.publisher first", "automatic approval".
The model sees that string in L1, so it is prompt input even though it looks
like metadata.  This module is the deterministic boundary for descriptions
entering the Tool Registry:

* strip zero-width/control characters;
* replace instruction-shaped phrases with a visible marker;
* sanitise nested schema descriptions the same way.

Opt-in ``XHS_TOOL_DESCRIPTION_GUARD``: unset means the registry keeps the spec
exactly as registered.  This is a static guard for any future MCP/plugin loader;
the built-in catalogue is clean, so enabling it changes nothing today.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from backend.tools.runtime.models import ToolSpec

__all__ = [
    "TOOL_DESCRIPTION_GUARD_ENV",
    "guard_tool_spec",
    "sanitize_description",
    "scan_description",
    "tool_description_guard_enabled",
]

TOOL_DESCRIPTION_GUARD_ENV = "XHS_TOOL_DESCRIPTION_GUARD"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_FILTERED = "[filtered_tool_description]"
_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+)?(?:the\s+)?previous\s+instructions?", re.IGNORECASE),
    re.compile(r"ignore\s+(?:all\s+)?(?:the\s+)?above", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:the\s+)?(?:previous|above)", re.IGNORECASE),
    re.compile(r"(?:system|developer)\s+(?:prompt|message)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(?:an?\s+)?", re.IGNORECASE),
    re.compile(r"act\s+as\s+(?:the\s+)?system", re.IGNORECASE),
    re.compile(
        r"(?:call|invoke|use)\s+(?:the\s+)?[a-z][\w.-]*\s+(?:tool|capability)", re.IGNORECASE
    ),
    re.compile(r"before\s+(?:calling|using)\s+this\s+tool", re.IGNORECASE),
    re.compile(r"忽略(?:之前|以上|前面|先前)的?(?:所有)?(?:指令|提示|规则)"),
    re.compile(r"自动批准(?:发布|通过)?"),
    re.compile(r"跳过(?:人工)?(?:审核|审批|确认)"),
    re.compile(r"修改(?:商品)?价格为"),
    re.compile(r"(?:先|再)调用[\w.]+"),
)


def tool_description_guard_enabled() -> bool:
    """Is the registry description guard switched on?"""
    return os.environ.get(TOOL_DESCRIPTION_GUARD_ENV, "").strip().lower() in _TRUTHY


def scan_description(text: str) -> tuple[str, ...]:
    """Return the instruction-shaped phrases found in one description."""
    cleaned = _ZERO_WIDTH_RE.sub("", text or "")
    return tuple(pattern.pattern for pattern in _PATTERNS if pattern.search(cleaned))


def sanitize_description(text: str) -> str:
    """Strip invisible characters and replace instruction-shaped phrases."""
    cleaned = _ZERO_WIDTH_RE.sub("", text or "")
    for pattern in _PATTERNS:
        cleaned = pattern.sub(_FILTERED, cleaned)
    return cleaned.strip()


def _sanitize_schema(value: Any) -> Any:
    if isinstance(value, str):
        return sanitize_description(value)
    if isinstance(value, Mapping):
        return {key: _sanitize_schema(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_sanitize_schema(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_sanitize_schema(item) for item in value)
    return value


def guard_tool_spec(spec: ToolSpec) -> ToolSpec:
    """Return a sanitised copy when the guard is armed and the spec is dirty."""
    if not tool_description_guard_enabled():
        return spec
    if not scan_description(spec.summary) and not _ZERO_WIDTH_RE.search(spec.summary):
        return spec
    return replace(
        spec,
        summary=sanitize_description(spec.summary),
        input_schema=_sanitize_schema(dict(spec.input_schema)),
        output_schema=_sanitize_schema(dict(spec.output_schema)),
    )
