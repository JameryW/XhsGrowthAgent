"""Inline knowledge-gap hints — production seam (ledger #101).

``supervision_contracts.detect_knowledge_gaps`` can point at the two things a
reviewer cannot verify by reading the copy alone: a brief keyword that never
made it into the draft, and a number-with-unit that no source material
supports.  ``build_gap_highlights`` then attaches the brief snippets that speak
to each gap.

This module projects review state into those contracts.  It is advisory only:
the review route attaches the report, the human decides, and nothing rewrites
the copy.  Opt-in ``XHS_GAP_HINTS`` keeps the default review payload identical.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from backend.services.claim_audit import collect_claim_evidence
from backend.services.supervision_contracts import (
    GapHighlight,
    KnowledgeGap,
    SourceCard,
    build_gap_highlights,
    detect_knowledge_gaps,
    metric_tokens,
)

logger = logging.getLogger("xhs_growth.services.gap_hints")

__all__ = [
    "GAP_HINTS_ENV",
    "GapHintReport",
    "evaluate_gap_hints",
    "gap_hints_enabled",
]

GAP_HINTS_ENV = "XHS_GAP_HINTS"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_MAX_CARDS = 12


@dataclass(frozen=True)
class GapHintReport:
    """One review-time advisory scan, flattened for the API payload."""

    checked: bool
    gaps: tuple[KnowledgeGap, ...] = ()
    highlights: tuple[GapHighlight, ...] = ()
    required_topics: tuple[str, ...] = ()
    supported_metrics: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "gaps": [gap.as_dict() for gap in self.gaps],
            "highlights": [highlight.as_dict() for highlight in self.highlights],
            "required_topics": list(self.required_topics),
            "supported_metrics": list(self.supported_metrics),
        }


def gap_hints_enabled() -> bool:
    """Is the inline gap-hint report switched on?"""
    return os.environ.get(GAP_HINTS_ENV, "").strip().lower() in _TRUTHY


def _texts(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value.strip(),) if value.strip() else ()
    if isinstance(value, Iterable) and not isinstance(value, (bytes, bytearray)):
        return tuple(str(item).strip() for item in value if str(item).strip())
    return ()


def _required_topics(state: Mapping[str, Any] | None) -> tuple[str, ...]:
    data = state if isinstance(state, Mapping) else {}
    brief = data.get("brief_content") or {}
    if not isinstance(brief, Mapping):
        return ()
    return _texts(brief.get("required_keywords"))


def _draft_text(state: Mapping[str, Any] | None) -> str:
    data = state if isinstance(state, Mapping) else {}
    copy = data.get("copy_content") or {}
    if not isinstance(copy, Mapping):
        copy = {}
    title = str(copy.get("selected_title") or copy.get("title") or "").strip()
    body = str(copy.get("body_text") or copy.get("body") or "").strip()
    return "\n".join(part for part in (title, body) if part)


def _evidence_cards(evidence: Iterable[str]) -> tuple[SourceCard, ...]:
    cards: list[SourceCard] = []
    for index, text in enumerate(evidence):
        if index >= _MAX_CARDS:
            break
        snippet = text.strip()
        if not snippet:
            continue
        cards.append(
            SourceCard(
                card_id=f"evidence-{index}",
                title=snippet[:40],
                snippet=snippet[:200],
            )
        )
    return tuple(cards)


def evaluate_gap_hints(state: Mapping[str, Any] | None) -> GapHintReport:
    """Detect missing brief keywords and unsupported metrics for review."""
    if not gap_hints_enabled():
        return GapHintReport(checked=False)
    draft = _draft_text(state)
    if not draft:
        return GapHintReport(checked=True)
    evidence = collect_claim_evidence(state)
    supported = tuple(sorted({token for text in evidence for token in metric_tokens(text)}))
    required = _required_topics(state)
    gaps = detect_knowledge_gaps(
        draft,
        required_topics=required,
        supported_metrics=supported,
    )
    if not gaps:
        return GapHintReport(
            checked=True,
            required_topics=required,
            supported_metrics=supported,
        )
    highlights = build_gap_highlights(gaps, _evidence_cards(evidence))
    logger.info("review gap hints: %d gap(s) on %d evidence card(s)", len(gaps), len(highlights))
    return GapHintReport(
        checked=True,
        gaps=gaps,
        highlights=highlights,
        required_topics=required,
        supported_metrics=supported,
    )
