"""Amortized clarification questions for vague briefs (ledger #98).

APA (arXiv:2610.31107) shows that asking every unknown preference is worse than
asking the right few: only the questions whose value is reused across future
tasks pay for the interruption.  ``brief_analyzer`` already generates a list of
clarification questions; this module keeps the high-leverage ones:

* reusable fields (audience / style / budget / content direction) are preferred
  over one-off fields (a specific shoot date);
* at most two questions survive one round;
* if every question is one-off, one is still kept — a vague brief needs *some*
  clarification, just not an interrogation.

Opt-in ``XHS_AMORTIZED_QUESTIONS``: unset means the clarification list keeps its
exact shape and order.  This module never calls a model and never drops the
``resolved`` flag.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from typing import Any

from backend.services.supervision_contracts import PreferenceQuestion, select_questions

__all__ = [
    "AMORTIZED_QUESTIONS_ENV",
    "MAX_QUESTIONS",
    "amortized_questions_enabled",
    "prioritize_questions",
]

AMORTIZED_QUESTIONS_ENV = "XHS_AMORTIZED_QUESTIONS"

#: One clarification round asks at most this many questions.
MAX_QUESTIONS = 2

_TRUTHY = frozenset({"1", "true", "yes", "on"})

#: Fields whose answer keeps paying off in later briefs.  English keys are what
#: the prompt asks for; the aliases catch the occasional Chinese label.
_REUSABLE_FIELDS = frozenset(
    {
        "target_audience",
        "audience",
        "style_requirements",
        "style",
        "brand_tone",
        "tone",
        "budget",
        "budget_range",
        "content_direction",
        "selling_points",
        "required_keywords",
    }
)
_FIELD_ALIASES = {
    "目标受众": "target_audience",
    "受众": "audience",
    "风格要求": "style_requirements",
    "风格": "style",
    "品牌调性": "brand_tone",
    "预算": "budget",
    "内容方向": "content_direction",
    "卖点": "selling_points",
    "必提关键词": "required_keywords",
}


def amortized_questions_enabled() -> bool:
    """Is the amortized-question filter switched on?"""
    return os.environ.get(AMORTIZED_QUESTIONS_ENV, "").strip().lower() in _TRUTHY


def _field_of(question: Mapping[str, Any], index: int) -> str:
    raw = str(question.get("field") or question.get("question") or f"q{index}").strip()
    return _FIELD_ALIASES.get(raw, raw.lower())


def prioritize_questions(
    questions: Sequence[Any],
    *,
    max_questions: int = MAX_QUESTIONS,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return ``(selected, deferred)``, preserving the original question order.

    ``selected`` items carry an advisory ``amortized_voi``; ``deferred`` items
    are unchanged.  Off, or at/below the cap, everything is selected.
    """
    rows = [dict(item) for item in questions if isinstance(item, Mapping)]
    if not amortized_questions_enabled() or len(rows) <= max(1, max_questions):
        return rows, []

    specs: list[PreferenceQuestion] = []
    for index, row in enumerate(rows):
        field = _field_of(row, index)
        reusable = field in _REUSABLE_FIELDS
        specs.append(
            PreferenceQuestion(
                question_id=str(index),
                target_preference=field,
                reuse_probability=0.75 if reusable else 0.15,
                utility_gain=1.0,
                friction_cost=0.35,
                reusable_across_weeks=reusable,
            )
        )
    scored = select_questions(
        specs,
        future_tasks=4,
        max_questions=max(1, max_questions),
        min_voi=0.0,
        top_ratio=1.0,
    )
    voi = {item.question.question_id: item.amortized_voi for item in scored}
    accepted = {item.question.question_id for item in scored if item.accepted}
    if not accepted:
        # Every question is one-off.  Keep the highest-VOI one: asking nothing
        # is not an option for a low-confidence brief.
        best = max(voi, key=lambda key: (voi[key], -int(key)))
        accepted = {best}

    selected: list[dict[str, Any]] = []
    deferred: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        key = str(index)
        if key in accepted:
            selected.append({**row, "amortized_voi": voi.get(key, 0.0)})
        else:
            deferred.append(row)
    return selected, deferred
