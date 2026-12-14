"""Pre-commit memory conflict scan (ledger #92, deterministic Pulse subset).

Pulse (arXiv:2611.00988) argues that long-horizon personalization cannot only
retrieve memory at the start: preferences and project constraints surface while
the draft is being written, and a pre-commit check is the last cheap moment to
notice a conflict.  This module implements the deterministic core:

* read the current (live) fact chain;
* extract explicit prohibitions such as ``禁止使用荧光绿封面``;
* flag a draft that still contains a prohibited term.

It is *advisory*: the scan never edits copy and never blocks a publish by
itself.  Opt-in ``XHS_PULSE_MEMORY``: unset means no store read, no payload key.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from typing import Any

__all__ = [
    "PULSE_MEMORY_ENV",
    "forbidden_terms",
    "pulse_memory_enabled",
    "scan_draft_for_conflicts",
    "scan_pulse_memory",
]

PULSE_MEMORY_ENV = "XHS_PULSE_MEMORY"

_TRUTHY = frozenset({"1", "true", "yes", "on"})

#: ``禁止/不要/...`` followed by an optional verb and a short noun phrase.
_FORBIDDEN_RE = re.compile(
    r"(?:禁止|不要|不能|避免|禁用|严禁)"
    r"(?:使用|用|提|出现|露出)?"
    r"([^，。；;,.!?！？\s]{2,12})"
)


def pulse_memory_enabled() -> bool:
    """Is the pre-commit memory scan switched on?"""
    return os.environ.get(PULSE_MEMORY_ENV, "").strip().lower() in _TRUTHY


def forbidden_terms(text: str) -> tuple[str, ...]:
    """Extract explicit prohibited terms from one fact's text."""
    terms: list[str] = []
    for match in _FORBIDDEN_RE.finditer(text or ""):
        term = match.group(1).strip()
        if len(term) >= 2 and term not in terms:
            terms.append(term)
    return tuple(terms)


def _draft_text(state: Mapping[str, Any]) -> str:
    copy = state.get("copy_content")
    copy = copy if isinstance(copy, Mapping) else {}
    return "\n".join(
        str(copy.get(key) or "").strip()
        for key in ("selected_title", "body_text", "cta")
        if str(copy.get(key) or "").strip()
    )


def scan_draft_for_conflicts(
    draft: str,
    facts: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Return one intervention per live fact whose prohibition appears in draft."""
    text = draft or ""
    found: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for fact in facts:
        fact_id = str(fact.get("fact_id") or "")
        fact_text = str(fact.get("text") or "")
        for term in forbidden_terms(fact_text):
            key = (fact_id, term)
            if key in seen or term not in text:
                continue
            seen.add(key)
            found.append(
                {
                    "fact_id": fact_id,
                    "fact": fact_text,
                    "matched": term,
                    "severity": "high",
                    "message": f"草稿仍包含已禁止的表达「{term}」，与记忆事实 {fact_id} 冲突。",
                }
            )
    return found


async def scan_pulse_memory(
    state: Mapping[str, Any],
    store: Any,
) -> dict[str, Any]:
    """Scan the current draft against the live fact chain (read-only)."""
    if not pulse_memory_enabled():
        return {"checked": False, "interventions": []}
    account_id = str(state.get("account_id") or "").strip()
    if not account_id or store is None:
        return {"checked": True, "interventions": [], "fact_count": 0}
    from backend.services.memory_chain import (
        current_facts,
        load_fact_records,
    )

    try:
        records = await load_fact_records(store, account_id)
    except Exception as exc:  # pragma: no cover - store boundary is best-effort
        return {
            "checked": True,
            "interventions": [],
            "fact_count": 0,
            "error": f"{type(exc).__name__}: {exc}",
        }
    facts = current_facts(records)
    interventions = scan_draft_for_conflicts(_draft_text(state), facts)
    return {
        "checked": True,
        "interventions": interventions,
        "fact_count": len(facts),
    }
