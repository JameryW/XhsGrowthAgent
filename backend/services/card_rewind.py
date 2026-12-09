"""Per-card visual rewind audit — production seam (ledger #65).

``verification_contracts.detect_card_rewind`` flags the first card whose
uncertainty or compliance evidence jumps.  The visual designer already has the
carousel prompts, and the compliance lexicon can score each prompt, so this
seam runs the contract after generation and annotates the plan.

Opt-in ``XHS_CARD_REWIND``: unset means the visual plan keeps its exact shape.
The annotation is advisory — it does not delete a card, call the LLM again, or
block publishing; a human/pipeline can use ``suspicious_cards`` to regenerate.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from backend.services.compliance.lexicon import scan_text
from backend.services.verification_contracts import CardRewindPlan, detect_card_rewind

logger = logging.getLogger("xhs_growth.services.card_rewind")

__all__ = [
    "CARD_REWIND_ENV",
    "CardRewindReport",
    "annotate_card_rewind",
    "card_rewind_enabled",
]

CARD_REWIND_ENV = "XHS_CARD_REWIND"

_TRUTHY = frozenset({"1", "true", "yes", "on"})


@dataclass(frozen=True)
class CardRewindReport:
    """One carousel audit, flattened for the visual-plan payload."""

    checked: bool
    plan: CardRewindPlan | None = None
    cards: int = 0

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"checked": self.checked, "cards": self.cards}
        if self.plan is not None:
            payload.update(self.plan.as_dict())
        return payload


def card_rewind_enabled() -> bool:
    """Is the per-card rewind audit switched on?"""
    return os.environ.get(CARD_REWIND_ENV, "").strip().lower() in _TRUTHY


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def annotate_card_rewind(
    visual_plan: Mapping[str, Any] | None,
    *,
    niche: str = "",
) -> CardRewindReport:
    """Score each carousel prompt and detect the first suspicious card."""
    if not card_rewind_enabled():
        return CardRewindReport(checked=False)
    plan = _mapping(visual_plan)
    prompts = plan.get("carousel_prompts") or plan.get("image_prompts") or []
    if not isinstance(prompts, (list, tuple)):
        prompts = []
    samples: list[dict[str, Any]] = []
    for index, prompt in enumerate(prompts, start=1):
        text = str(prompt or "").strip()
        hits = scan_text(text, niche=niche).hits if text else []
        samples.append(
            {
                "index": index,
                "text": text,
                # The plan does not expose a per-card uncertainty signal; zero
                # keeps the contract's entropy branch neutral instead of
                # inventing a score.
                "entropy": 0.0,
                "banned_hits": len(hits),
                "entity_complete": bool(text),
            }
        )
    result = detect_card_rewind(samples)
    if result.action != "accept":
        logger.info("card rewind: action=%s cards=%s", result.action, list(result.suspicious_cards))
    return CardRewindReport(checked=True, plan=result, cards=len(samples))
