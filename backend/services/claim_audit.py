"""VeriHarness consensus-claim challenge — production seam (ledger #61).

The deterministic contract lives in
:func:`backend.services.verification_contracts.audit_variant_claims`: it
extracts numeric/factual claims from every variant, adjudicates cross-variant
disputes against evidence, and flags the dangerous shape — **every variant
agrees on a value and nothing in the evidence supports it**.  This module is the
production caller.

Two seams consume it:

``version_generator``
    After A/B/C generation, the audit report is written to state
    (``claim_audit``) so the review/API surfaces can show which repeated claim
    has no supporting material.

``publish_gate``
    Before the irreversible publish.  A human-confirmed publish keeps its
    normal confirmation (the human is the challenge resolver and sees the
    report); an **unattended** ``auto_publish`` run — where no human sees the
    challenge — is refused with ``claim_challenge_unresolved``.  A dry run is
    never refused: nothing leaves the machine.

Evidence is the material the run actually received: the brief text and its
structured facts, imported blogger notes, trend/competitor titles and the
content plan's topic/key points.  Generated copy is never evidence for itself.

Opt-in: ``XHS_CLAIM_AUDIT`` unset means the report is unchecked and both seams
add no keys and no refusal, keeping the default paths byte-identical.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from backend.services.verification_contracts import (
    ClaimDispute,
    VerificationReport,
    audit_variant_claims,
)

logger = logging.getLogger("xhs_growth.services.claim_audit")

__all__ = [
    "CLAIM_AUDIT_ENV",
    "ClaimAuditReport",
    "claim_audit_enabled",
    "collect_claim_evidence",
    "evaluate_variant_claims",
]

#: Opt-in switch for both production seams.  Unset/empty = not run at all.
CLAIM_AUDIT_ENV = "XHS_CLAIM_AUDIT"

_TRUTHY = frozenset({"1", "true", "yes", "on"})

#: Ledger #61 targets price/policy claims, not incidental numbers ("7 天行程").
#: A sentence is in scope only when it carries one of these commercial/policy
#: markers; the audit then extracts the numeric claim from that sentence.
_CLAIM_SCOPE_RE = re.compile(
    r"(元|块|万|价格|报价|预算|押金|费用|政策|规定|规则|提前|须|必须|禁止|"
    r"限[额制]|折扣|优惠|免费|含|不包|包邮|退|订金|全款)"
)
_SENTENCE_RE = re.compile(r"(?<=[。！？!?；;\n])")

#: Brief fields that carry customer-supplied facts (and therefore evidence).
_BRIEF_FIELDS = (
    "raw_text",
    "brand_name",
    "product_name",
    "content_direction",
    "target_audience",
    "shooting_requirements",
)
#: Brief list fields flattened into evidence text.
_BRIEF_LIST_FIELDS = (
    "product_specs",
    "selling_points",
    "required_keywords",
    "required_hashtags",
    "optional_hashtags",
    "notes",
)


@dataclass(frozen=True)
class ClaimAuditReport:
    """One consensus-claim audit, flattened for state/API payloads."""

    checked: bool
    blocked: bool
    variant_count: int = 0
    evidence_count: int = 0
    unverified_claims: tuple[str, ...] = ()
    consensus_unsupported: tuple[str, ...] = ()
    disputed: tuple[ClaimDispute, ...] = ()
    report: VerificationReport | None = None

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "checked": self.checked,
            "blocked": self.blocked,
            "variant_count": self.variant_count,
            "evidence_count": self.evidence_count,
            "unverified_claims": list(self.unverified_claims),
            "consensus_unsupported": list(self.consensus_unsupported),
            "disputed": [item.as_dict() for item in self.disputed],
        }
        return payload


def claim_audit_enabled() -> bool:
    """Is the consensus-claim challenge switched on?"""
    return os.environ.get(CLAIM_AUDIT_ENV, "").strip().lower() in _TRUTHY


def _flatten_text(value: Any, out: list[str]) -> None:
    if isinstance(value, str):
        text = value.strip()
        if text:
            out.append(text)
        return
    if isinstance(value, Mapping):
        for key in ("text", "content", "value"):
            if key in value:
                _flatten_text(value[key], out)
        return
    if isinstance(value, Iterable) and not isinstance(value, (bytes, bytearray)):
        for item in value:
            _flatten_text(item, out)


def collect_claim_evidence(state: Mapping[str, Any] | None) -> tuple[str, ...]:
    """Return the run's own source material as audit evidence text pieces."""
    data: Mapping[str, Any] = state if isinstance(state, Mapping) else {}
    pieces: list[str] = []
    seen: set[str] = set()

    def add(value: Any) -> None:
        collected: list[str] = []
        _flatten_text(value, collected)
        for text in collected:
            if text not in seen:
                seen.add(text)
                pieces.append(text)

    brief = data.get("brief_content") or {}
    if isinstance(brief, Mapping):
        for key in _BRIEF_FIELDS:
            add(brief.get(key))
        for key in _BRIEF_LIST_FIELDS:
            add(brief.get(key))

    notes = data.get("blogger_notes") or ()
    if isinstance(notes, Iterable) and not isinstance(notes, (str, bytes, bytearray)):
        for note in notes:
            if isinstance(note, Mapping):
                add(note.get("title"))
                add(note.get("body"))
                add(note.get("hashtags"))

    trend = data.get("trend_data") or {}
    if isinstance(trend, Mapping):
        for topic in trend.get("hot_topics") or ():
            if isinstance(topic, Mapping):
                add(topic.get("topic"))
                add(topic.get("related_keywords"))
            else:
                add(topic)
        for keyword in trend.get("trending_keywords") or ():
            add(keyword)
        for post in trend.get("competitor_posts") or ():
            if isinstance(post, Mapping):
                add(post.get("title"))
                add(post.get("content") or post.get("body"))

    # ``content_plan`` is deliberately absent: its key points come from the
    # strategist model, so accepting them would let generated text be evidence
    # for a generated claim.  ``brief_content`` / imported notes / scraped trend
    # rows are the material the run actually received.
    return tuple(pieces)


def _scoped_text(text: str) -> str:
    """Keep only price/policy sentences; incidental numbers are not claims."""
    sentences = _SENTENCE_RE.split(text or "")
    kept = [sentence for sentence in sentences if _CLAIM_SCOPE_RE.search(sentence)]
    return "\n".join(kept)


def _variant_texts(
    variants: Iterable[Any] | None,
) -> tuple[list[dict[str, str]], int]:
    """Normalise variants to scoped ``{"text": ...}`` mappings, title included."""
    normalised: list[dict[str, str]] = []
    count = 0
    for variant in variants or ():
        if isinstance(variant, Mapping):
            title = str(variant.get("title") or "").strip()
            body = str(variant.get("body") or variant.get("text") or "").strip()
            text = "\n".join(part for part in (title, body) if part)
        else:
            text = str(variant).strip()
        count += 1
        normalised.append({"text": _scoped_text(text)})
    return normalised, count


def evaluate_variant_claims(
    state: Mapping[str, Any] | None,
    *,
    variants: Iterable[Any] | None = None,
    evidence: Iterable[Any] | None = None,
) -> ClaimAuditReport:
    """Audit cross-variant claims against the run's own evidence."""
    if not claim_audit_enabled():
        return ClaimAuditReport(checked=False, blocked=False)

    data: Mapping[str, Any] = state if isinstance(state, Mapping) else {}
    explicit_variants = variants is not None
    source_variants = variants if explicit_variants else data.get("content_versions")
    texts, variant_count = _variant_texts(source_variants)
    if not texts and not explicit_variants:
        # Legacy/single-version runs have no ``content_versions`` row; the
        # selected copy is then the only thing a claim can come from.  Auditing
        # it as a one-variant set is the conservative reading — the contract
        # still only blocks when the value has no evidence.  An explicit empty
        # variant set (generation produced none) is not backfilled: the old copy
        # is not this round's output.
        copy = data.get("copy_content") or {}
        if isinstance(copy, Mapping) and (copy.get("selected_title") or copy.get("body_text")):
            texts, variant_count = _variant_texts(
                [
                    {
                        "title": str(copy.get("selected_title") or ""),
                        "body": str(copy.get("body_text") or ""),
                    }
                ]
            )

    source_evidence = list(evidence) if evidence is not None else list(collect_claim_evidence(data))
    report = audit_variant_claims(texts, source_evidence)
    if report.blocked:
        logger.warning(
            "claim audit: %d unsupported claim(s) (%s)",
            len(report.unverified_claims),
            ", ".join(report.unverified_claims),
        )
    return ClaimAuditReport(
        checked=True,
        blocked=report.blocked,
        variant_count=variant_count,
        evidence_count=len(source_evidence),
        unverified_claims=report.unverified_claims,
        consensus_unsupported=report.consensus_unsupported,
        disputed=report.disputed,
        report=report,
    )
