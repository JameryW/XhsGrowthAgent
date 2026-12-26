"""Bounded local instruction digest (ledger #96, deterministic EPIC subset).

EPIC keeps working instructions locally and bounded instead of replaying an
unbounded history.  This module builds a compact, deterministic digest from the
account's *current* fact leaves:

* highest-evidence, newest facts first;
* whitespace-normalised, single-line facts;
* hard character limit plus a 1 MB UTF-8 safety ceiling;
* an explicit ``另有 N 条未展开`` footer when something did not fit.

Opt-in ``XHS_EPIC_MEMORY``: unset means no digest is built and hy-memory recall
keeps its exact body.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.services.memory_chain import FactRecord

__all__ = [
    "DEFAULT_MAX_CHARS",
    "EPIC_MEMORY_ENV",
    "MAX_BYTES",
    "build_instruction_digest",
    "epic_memory_enabled",
]

EPIC_MEMORY_ENV = "XHS_EPIC_MEMORY"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_HEADER = "## 长期指令（本地有界记忆）"
_MAX_FACT_CHARS = 200
MAX_BYTES = 1_000_000
DEFAULT_MAX_CHARS = 1200


def epic_memory_enabled() -> bool:
    """Is the bounded local-instruction digest switched on?"""
    return os.environ.get(EPIC_MEMORY_ENV, "").strip().lower() in _TRUTHY


def _squash(text: object) -> str:
    value = " ".join(str(text or "").split())
    if len(value) > _MAX_FACT_CHARS:
        return value[: _MAX_FACT_CHARS - 1] + "…"
    return value


def _cap_utf8(text: str, limit: int) -> str:
    data = text.encode("utf-8")
    if len(data) <= limit:
        return text
    return data[:limit].decode("utf-8", "ignore")


def build_instruction_digest(
    records: Sequence[FactRecord],
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> str:
    """Render live facts into one bounded instruction block (empty if none)."""
    from backend.services.memory_chain import current_facts

    facts = current_facts(records)
    if not facts:
        return ""
    ordered = sorted(facts, key=lambda fact: str(fact.get("fact_id") or ""))
    ordered.sort(
        key=lambda fact: (
            int(fact.get("evidence_count") or 1),
            str(fact.get("created_at") or ""),
        ),
        reverse=True,
    )

    limit = max(0, int(max_chars))
    if limit <= len(_HEADER):
        return ""
    lines: list[str] = []
    used = len(_HEADER)
    for fact in ordered:
        line = f"- {_squash(fact.get('text'))}"
        if not line.strip("- "):
            continue
        if used + 1 + len(line) > limit:
            break
        lines.append(line)
        used += 1 + len(line)
    if not lines:
        return ""

    body = _HEADER + "\n" + "\n".join(lines)
    skipped = len(ordered) - len(lines)
    if skipped:
        footer = f"\n（另有 {skipped} 条未展开）"
        if len(body) + len(footer) <= limit:
            body += footer
    return _cap_utf8(body, MAX_BYTES)
