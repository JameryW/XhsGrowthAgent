"""Typed-completion audit — production seam (ledger #62).

``verification_contracts.assert_typed_completion`` catches a class of note that
reads correctly but cannot be realised: the body says "see image 2" when the
carousel has one image, or says "swipe left" with no carousel.  These are
objective coupling defects, so ``publish_gate`` refuses an unattended real
publish and reports the full graph audit.

Only two issue kinds are blocking:
- ``referenced_card_missing`` (body references image N that does not exist)
- ``left_swipe_without_carousel`` (copy promises a carousel that is not there)

Realisation issues (pinned comment / disclosure effects) are advisory: the
current visual plan does not model every scheduling surface, so they must be
visible without refusing.  Opt-in ``XHS_COMPLETION_AUDIT`` keeps the default
publish path byte-identical.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from backend.services.verification_contracts import (
    CompletionGraphReport,
    CompletionIssue,
    assert_typed_completion,
)

logger = logging.getLogger("xhs_growth.services.completion_audit")

__all__ = [
    "BLOCKING_REASONS",
    "COMPLETION_AUDIT_ENV",
    "CompletionAuditReport",
    "completion_audit_enabled",
    "evaluate_completion",
]

COMPLETION_AUDIT_ENV = "XHS_COMPLETION_AUDIT"

_TRUTHY = frozenset({"1", "true", "yes", "on"})
#: Coupling defects that make the note impossible to realise as written.
BLOCKING_REASONS = frozenset({"referenced_card_missing", "left_swipe_without_carousel"})


@dataclass(frozen=True)
class CompletionAuditReport:
    """One typed-completion audit, flattened for state/API payloads."""

    checked: bool
    blocked: bool
    issues: tuple[CompletionIssue, ...] = ()
    report: CompletionGraphReport | None = None

    @property
    def blocking_issues(self) -> tuple[CompletionIssue, ...]:
        return tuple(issue for issue in self.issues if issue.reason in BLOCKING_REASONS)

    def as_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "blocked": self.blocked,
            "issues": [issue.as_dict() for issue in self.issues],
            "blocking_issues": [issue.as_dict() for issue in self.blocking_issues],
        }


def completion_audit_enabled() -> bool:
    """Is the typed-completion audit switched on?"""
    return os.environ.get(COMPLETION_AUDIT_ENV, "").strip().lower() in _TRUTHY


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _text(value: Any) -> str:
    return str(value or "").strip()


def _carousel(state: Mapping[str, Any]) -> list[Any]:
    visual = _mapping(state.get("visual_plan"))
    for key in ("image_prompts", "carousel_prompts", "carousel_plan"):
        value = visual.get(key)
        if isinstance(value, (list, tuple)) and value:
            return list(value)
    return []


def _effects(state: Mapping[str, Any]) -> list[Any]:
    visual = _mapping(state.get("visual_plan"))
    copy = _mapping(state.get("copy_content"))
    options = _mapping(state.get("publish_options"))
    effects: list[Any] = []
    for source in (visual.get("effects"), copy.get("effects")):
        if isinstance(source, (list, tuple)):
            effects.extend(source)
    if (
        _text(visual.get("pinned_comment"))
        or _text(copy.get("pinned_comment"))
        or _text(copy.get("pinned_comment_text"))
    ):
        effects.append("pinned_comment")
    body = _text(copy.get("body_text"))
    if (
        options.get("disclosure_confirmed") is True
        or "#广告" in body
        or "#合作" in body
        or "蒲公英" in body
    ):
        effects.append("commercial_disclosure")
    return effects


def evaluate_completion(state: Mapping[str, Any] | None) -> CompletionAuditReport:
    """Run the typed-completion graph for the current copy + visual plan."""
    if not completion_audit_enabled():
        return CompletionAuditReport(checked=False, blocked=False)
    data = state if isinstance(state, Mapping) else {}
    copy = _mapping(data.get("copy_content"))
    report = assert_typed_completion(
        title=_text(copy.get("selected_title") or copy.get("title")),
        body=_text(copy.get("body_text") or copy.get("body")),
        carousel=_carousel(data),
        hashtags=copy.get("hashtags") or (),
        decisions=(),
        effects=_effects(data),
    )
    blocking = tuple(issue for issue in report.issues if issue.reason in BLOCKING_REASONS)
    if blocking:
        logger.warning(
            "completion audit: %d blocking issue(s) (%s)",
            len(blocking),
            ", ".join(issue.reason for issue in blocking),
        )
    return CompletionAuditReport(
        checked=True,
        blocked=bool(blocking),
        issues=report.issues,
        report=report,
    )
