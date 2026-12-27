"""Capture Inbox distillation and read-only EvidenceProposal projection (M1-2).

All external capture sources (url, rss, conversation, code) are strictly
downgraded to ``TrustClass.EXTERNAL_DOCUMENT`` with ``verified=False``.
Distillation produces a structured knowledge card and a read-only
``EvidenceProposal`` — it never mutates ``PersonalModel`` / ``CreatorModel``
(preserving ADR-0001, ADR-0002, ADR-0005, and ADR-0006).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from backend.context.models import ContextItem, PromptLayer, TrustClass
from backend.creator_agent.models import Evidence, EvidenceProposal, EvidenceSource
from backend.db.captures import (
    CaptureItem,
    CapturePrivacy,
    CaptureSourceKind,
    CaptureStatus,
    get_capture_item,
    insert_capture_item,
    list_capture_items,
    new_capture_id,
    update_capture_item,
)
from backend.db.personal_identity import ensure_personal_identity_for_owner

__all__ = [
    "EXTERNAL_SOURCE_KINDS",
    "capture_to_context_item",
    "capture_to_evidence_proposal",
    "create_capture",
    "distill_capture",
    "distill_pending_captures",
    "list_capture_proposals",
    "register_capture_digest_handler",
]

EXTERNAL_SOURCE_KINDS: frozenset[CaptureSourceKind] = frozenset(
    {
        CaptureSourceKind.URL,
        CaptureSourceKind.RSS,
        CaptureSourceKind.CONVERSATION,
        CaptureSourceKind.CODE,
        CaptureSourceKind.VAULT,
    }
)

_DEFAULT_EXTERNAL_TTL_SECONDS = 7 * 24 * 3600
_DEFAULT_NOTE_TTL_SECONDS = 30 * 24 * 3600
_SENTENCE_SPLIT_RE = re.compile(r"[。！？!?；;\n]+")
_HASHTAG_RE = re.compile(r"#([\w\u4e00-\u9fff-]{2,24})")
_CONTRAST_MARKERS = ("但是", "不过", "然而", "相反", "警惕", "不要", "避免", "but ", "however ")
_FRAME_MARKERS = ("步骤", "原则", "公式", "框架", "清单", "法", "模型", "framework", "checklist")


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _resolve_trust_class(source_kind: CaptureSourceKind) -> TrustClass:
    if source_kind in EXTERNAL_SOURCE_KINDS:
        return TrustClass.EXTERNAL_DOCUMENT
    return TrustClass.MEMORY


def _default_ttl(source_kind: CaptureSourceKind) -> int:
    if source_kind in EXTERNAL_SOURCE_KINDS:
        return _DEFAULT_EXTERNAL_TTL_SECONDS
    return _DEFAULT_NOTE_TTL_SECONDS


async def create_capture(
    *,
    owner_user_id: str,
    content: str,
    source_kind: CaptureSourceKind = CaptureSourceKind.NOTE,
    title: str = "",
    source_ref: str = "",
    tags: Sequence[str] = (),
    privacy_level: CapturePrivacy = CapturePrivacy.PRIVATE,
    account_id: str = "",
    person_id: str = "",
    ttl_seconds: int | None = None,
) -> CaptureItem:
    """Create a new CaptureItem with deterministic provenance defaults."""
    owner = (owner_user_id or "").strip()
    body = (content or "").strip()
    if not owner or not body:
        raise ValueError("owner_user_id and content are required")
    resolved_person_id = person_id.strip()
    if not resolved_person_id:
        identity = await ensure_personal_identity_for_owner(owner)
        resolved_person_id = identity.person_id

    trust_class = _resolve_trust_class(source_kind)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]
    clean_tags = list(dict.fromkeys(str(t).strip() for t in tags if str(t).strip()))
    if not clean_tags:
        clean_tags = list(dict.fromkeys(_HASHTAG_RE.findall(body)))[:8]

    resolved_title = title.strip()
    if not resolved_title:
        first_line = body.splitlines()[0].strip()
        resolved_title = first_line[:80]

    now = _now_iso()
    item = CaptureItem(
        capture_id=new_capture_id(),
        person_id=resolved_person_id,
        owner_user_id=owner,
        account_id=account_id.strip(),
        source_kind=source_kind,
        title=resolved_title,
        content=body,
        source_ref=source_ref.strip() or f"capture://{source_kind.value}/{digest}",
        tags=clean_tags,
        privacy_level=privacy_level,
        trust_class=trust_class.value,
        verified=False,  # Always unverified until explicit creator promotion.
        source_version=f"sha256:{digest}",
        ttl_seconds=_default_ttl(source_kind) if ttl_seconds is None else max(0, ttl_seconds),
        status=CaptureStatus.INBOX,
        created_at=now,
        updated_at=now,
    )
    return await insert_capture_item(item)


def build_distilled_card(item: CaptureItem) -> dict[str, Any]:
    """Deterministically extract structured thinking units from raw capture text."""
    chunks = [c.strip() for c in _SENTENCE_SPLIT_RE.split(item.content) if len(c.strip()) >= 4]
    thesis = chunks[0][:240] if chunks else item.title[:240]
    key_points = [c[:200] for c in chunks[:5]]
    counter_examples = [
        c[:200] for c in chunks if any(marker in c.lower() for marker in _CONTRAST_MARKERS)
    ][:3]
    reusable_frames = [
        c[:200] for c in chunks if any(marker in c.lower() for marker in _FRAME_MARKERS)
    ][:3]
    suggested_tags = list(dict.fromkeys([*item.tags, *_HASHTAG_RE.findall(item.content)]))[:10]
    return {
        "thesis": thesis,
        "key_points": key_points,
        "counter_examples": counter_examples,
        "reusable_frames": reusable_frames,
        "suggested_tags": suggested_tags,
        "distilled_at": _now_iso(),
        "provenance": {
            "capture_id": item.capture_id,
            "source_kind": item.source_kind.value,
            "source_ref": item.source_ref,
            "trust_class": item.trust_class,
            "verified": item.verified,
            "source_version": item.source_version,
            "ttl_seconds": item.ttl_seconds,
        },
    }


def capture_to_evidence_proposal(item: CaptureItem) -> EvidenceProposal:
    """Project a CaptureItem into a strictly read-only EvidenceProposal."""
    card = item.distilled_card or build_distilled_card(item)
    is_external = item.source_kind in EXTERNAL_SOURCE_KINDS
    confidence = 0.45 if is_external else 0.6
    if item.verified:
        confidence = min(0.85, confidence + 0.2)
    claim = str(card.get("thesis") or item.title or item.content[:200])[:500]
    evidence = Evidence(
        evidence_id=f"ev_cap_{item.capture_id}"[:128],
        source_kind=EvidenceSource.CREATOR_CONTENT,
        source_ref=f"capture://{item.source_kind.value}/{item.capture_id}",
        claim=claim,
        observed_at=item.updated_at or item.created_at or _now_iso(),
        confidence=confidence,
    )
    digest = hashlib.sha256(f"{item.capture_id}|{item.source_version}".encode()).hexdigest()[:16]
    return EvidenceProposal(
        proposal_id=f"capprop_{digest}",
        evidence=evidence,
        draft_preference=None,
    )


def capture_to_context_item(item: CaptureItem) -> ContextItem:
    """Convert a CaptureItem into a provenance-tagged L5 ContextItem."""
    parsed_trust = (
        TrustClass.EXTERNAL_DOCUMENT
        if item.source_kind in EXTERNAL_SOURCE_KINDS
        else TrustClass(item.trust_class)
        if item.trust_class in {t.value for t in TrustClass}
        else TrustClass.UNSPECIFIED
    )
    parsed_ts: datetime | None = None
    if item.updated_at:
        try:
            parsed_ts = datetime.fromisoformat(item.updated_at.replace("Z", "+00:00"))
        except ValueError:
            parsed_ts = None
    card = item.distilled_card
    thesis = card.get("thesis") if isinstance(card, dict) else None
    body = str(thesis) if thesis else item.content
    return ContextItem(
        body=body,
        source=f"capture:{item.source_kind.value}:{item.capture_id}",
        timestamp=parsed_ts,
        confidence=0.5 if parsed_trust is TrustClass.EXTERNAL_DOCUMENT else 0.7,
        scope=PromptLayer.L5_OBSERVATION.value,
        priority=0,
        trust_class=parsed_trust,
        verified=False if parsed_trust is TrustClass.EXTERNAL_DOCUMENT else item.verified,
        ttl_seconds=item.ttl_seconds,
        source_version=item.source_version,
    )


async def distill_capture(
    capture_id: str,
    *,
    owner_user_id: str,
) -> tuple[CaptureItem, EvidenceProposal] | None:
    """Distill one capture into a knowledge card and return a read-only proposal."""
    existing = await get_capture_item(capture_id, owner_user_id=owner_user_id)
    if existing is None:
        return None
    card = build_distilled_card(existing)
    merged_tags = list(dict.fromkeys([*existing.tags, *card["suggested_tags"]]))[:20]
    updated = await update_capture_item(
        capture_id,
        owner_user_id=owner_user_id,
        tags=merged_tags,
        status=CaptureStatus.DISTILLED,
        distilled_card=card,
    )
    if updated is None:
        return None
    return updated, capture_to_evidence_proposal(updated)


async def list_capture_proposals(
    owner_user_id: str,
    *,
    limit: int = 50,
) -> list[EvidenceProposal]:
    """Return read-only EvidenceProposals derived from distilled captures."""
    items = await list_capture_items(
        owner_user_id,
        status=CaptureStatus.DISTILLED,
        limit=limit,
    )
    return [capture_to_evidence_proposal(it) for it in items]


async def distill_pending_captures(
    owner_user_id: str,
    *,
    limit: int = 50,
) -> dict[str, Any]:
    """Deterministically distill up to ``limit`` inbox captures for one owner."""
    owner = (owner_user_id or "").strip()
    if not owner:
        raise ValueError("owner_user_id is required")
    bounded = max(1, min(200, int(limit)))
    items = await list_capture_items(owner, status=CaptureStatus.INBOX, limit=bounded)
    capture_ids: list[str] = []
    proposal_ids: list[str] = []
    for item in items:
        result = await distill_capture(item.capture_id, owner_user_id=owner)
        if result is None:
            continue
        updated, proposal = result
        capture_ids.append(updated.capture_id)
        proposal_ids.append(proposal.proposal_id)
    return {
        "distilled": len(capture_ids),
        "capture_ids": capture_ids,
        "proposal_ids": proposal_ids,
        "scanned": len(items),
        "limited": len(items) >= bounded,
    }


def register_capture_digest_handler(service: Any) -> None:
    """Register the ``JobKind.CAPTURE_DIGEST`` handler on a SchedulerService."""
    from backend.scheduler.models import JobKind

    async def _handle(job: Any) -> dict[str, Any]:
        raw_limit = job.payload.get("limit", 50) if isinstance(job.payload, dict) else 50
        try:
            limit = int(raw_limit)
        except (TypeError, ValueError):
            limit = 50
        return await distill_pending_captures(job.owner_user_id, limit=limit)

    service.register_handler(JobKind.CAPTURE_DIGEST, _handle)
