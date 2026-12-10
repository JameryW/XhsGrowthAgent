"""Long-article layout plan — read-only review seam (ledger #??).

``visibility_contracts.plan_long_article`` chooses standard vs long-article
mode and splits the body into render sections.  The review page has the final
body before it is approved, so this seam attaches the plan to the pending
review payload (and the publish summary) for the operator to see how the note
will be paginated.

Opt-in ``XHS_LONG_ARTICLE``: unset means the review payload keeps its exact
shape.  The plan is advisory; the publisher still sends the full body.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from backend.services.visibility_contracts import LongArticlePlan, plan_long_article

logger = logging.getLogger("xhs_growth.services.long_article")

__all__ = [
    "LONG_ARTICLE_ENV",
    "LongArticleReport",
    "evaluate_long_article",
    "long_article_enabled",
]

LONG_ARTICLE_ENV = "XHS_LONG_ARTICLE"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
_THRESHOLD = 800
_SECTION_CHARS = 400


@dataclass(frozen=True)
class LongArticleReport:
    """One layout plan, flattened for the review payload."""

    checked: bool
    plan: LongArticlePlan | None = None

    def as_dict(self) -> dict[str, Any]:
        if self.plan is None:
            return {"checked": self.checked}
        return {"checked": self.checked, **self.plan.as_dict()}


def long_article_enabled() -> bool:
    """Is the long-article review plan switched on?"""
    return os.environ.get(LONG_ARTICLE_ENV, "").strip().lower() in _TRUTHY


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _poi(state: Mapping[str, Any]) -> str:
    brief = _mapping(state.get("brief_content"))
    for key in ("poi", "address", "location"):
        text = str(brief.get(key) or "").strip()
        if text:
            return text
    return ""


def evaluate_long_article(state: Mapping[str, Any] | None) -> LongArticleReport:
    """Build the standard/long-article plan from the current copy body."""
    if not long_article_enabled():
        return LongArticleReport(checked=False)
    data = state if isinstance(state, Mapping) else {}
    copy = _mapping(data.get("copy_content"))
    body = str(copy.get("body_text") or copy.get("body") or "").strip()
    plan = plan_long_article(
        body,
        threshold=_THRESHOLD,
        section_chars=_SECTION_CHARS,
        poi=_poi(data),
    )
    if plan.mode == "long_article":
        logger.info(
            "long-article plan: %d chars -> %d sections", plan.total_chars, plan.render_pages
        )
    return LongArticleReport(checked=True, plan=plan)
