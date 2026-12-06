"""Two-hop DM funnel — production seam (ledger #43-48 anti-diversion).

``interaction_contracts.build_two_hop_reply`` strips external contact details
(phone/email/URL/WeChat) and appends the in-app two-hop guidance: "more detail
in the second pinned image, send me this keyword in DM".  That keeps the
conversation on Xiaohongshu instead of leaking it to an off-platform channel.

This module is the production caller for ``dm_handler``.  Opt-in
``XHS_DM_TWO_HOP``: unset means the reply is sent exactly as the operator wrote
it, no key is added to the payload, and the default DM behaviour is unchanged.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from backend.services.interaction_contracts import build_two_hop_reply, contains_external_contact

logger = logging.getLogger("xhs_growth.services.dm_two_hop")

__all__ = [
    "DM_TWO_HOP_ENV",
    "TwoHopReport",
    "apply_dm_two_hop",
    "dm_two_hop_enabled",
]

DM_TWO_HOP_ENV = "XHS_DM_TWO_HOP"

_TRUTHY = frozenset({"1", "true", "yes", "on"})


@dataclass(frozen=True)
class TwoHopReport:
    """One two-hop rewrite decision, kept out of the tool result when off."""

    checked: bool
    applied: bool
    reply: str
    keyword: str = "档期"
    had_external_contact: bool = False

    def as_dict(self) -> dict[str, object]:
        return {
            "checked": self.checked,
            "applied": self.applied,
            "keyword": self.keyword,
            "had_external_contact": self.had_external_contact,
        }


def dm_two_hop_enabled() -> bool:
    """Is the in-app two-hop DM funnel switched on?"""
    return os.environ.get(DM_TWO_HOP_ENV, "").strip().lower() in _TRUTHY


def apply_dm_two_hop(reply: str, *, keyword: str = "档期") -> TwoHopReport:
    """Rewrite one outbound DM into the two-hop funnel (no-op when empty)."""
    original = str(reply or "").strip()
    if not dm_two_hop_enabled():
        return TwoHopReport(checked=False, applied=False, reply=original)
    token = str(keyword or "").strip() or "档期"
    if not original:
        return TwoHopReport(checked=True, applied=False, reply="", keyword=token)
    had_contact = contains_external_contact(original)
    rewritten = build_two_hop_reply(original, token)
    if had_contact:
        logger.warning("two-hop DM rewrite stripped an external contact from the reply")
    return TwoHopReport(
        checked=True,
        applied=True,
        reply=rewritten,
        keyword=token,
        had_external_contact=had_contact,
    )
