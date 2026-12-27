"""Periodic Growth Review synthesis (M4-1).

Generates a snapshot, a structured Markdown brief, next-cycle topic suggestions,
and strictly read-only model suggestions. Never mutates ``CreatorModel``.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from backend.db.captures import CaptureStatus, list_capture_items
from backend.db.creator_agent import get_repository
from backend.db.growth_scorecard import (
    insert_periodic_review,
    insert_scorecard_snapshot,
    new_review_id,
    new_snapshot_id,
)
from backend.db.personal_identity import ensure_personal_identity_for_owner, list_channel_bindings
from backend.scheduler.models import JobKind, ScheduledJob
from backend.scheduler.service import SchedulerService
from backend.services.growth_scorecard import compute_growth_scorecard

__all__ = ["generate_periodic_review", "register_periodic_review_handler"]


async def generate_periodic_review(
    *,
    owner_user_id: str,
    account_ids: Sequence[str] = (),
    period_days: int = 7,
    persist: bool = True,
) -> dict[str, Any]:
    """Generate a review brief from real observations without mutating PersonalModel."""
    owner = (owner_user_id or "").strip()
    if not owner:
        raise ValueError("owner_user_id is required")
    days = max(1, min(365, int(period_days)))
    scorecard = await compute_growth_scorecard(
        owner_user_id=owner, account_ids=account_ids, period_days=days
    )
    created_at = datetime.now(UTC).isoformat()

    snapshot_id = ""
    if persist:
        snap = await insert_scorecard_snapshot(
            {
                "snapshot_id": new_snapshot_id(),
                "person_id": scorecard.person_id,
                "owner_user_id": owner,
                "period_days": days,
                "scorecard": scorecard.model_dump(mode="json"),
                "created_at": created_at,
            }
        )
        snapshot_id = str(snap["snapshot_id"])

    identity = await ensure_personal_identity_for_owner(owner)
    channels = await list_channel_bindings(identity.person_id, owner_user_id=owner)
    target_accounts = list(
        dict.fromkeys(
            [
                *[str(a).strip() for a in account_ids if str(a).strip()],
                *[ch.account_ref for ch in channels if ch.platform == "xhs" and ch.account_ref],
            ]
        )
    )

    captures = await list_capture_items(owner, limit=50)
    undistilled = [c for c in captures if c.status is not CaptureStatus.DISTILLED]
    next_cycle_topics: list[str] = []
    model_suggestions: list[dict[str, Any]] = []

    for cap in [c for c in captures if c.status is CaptureStatus.DISTILLED][:5]:
        if cap.title:
            next_cycle_topics.append(cap.title)

    if undistilled:
        model_suggestions.append(
            {
                "kind": "distill_captures",
                "count": len(undistilled),
                "message": f"Distill {len(undistilled)} pending capture(s) for review.",
            }
        )

    repo = get_repository()
    for aid in target_accounts:
        try:
            model = await repo.get_model(aid)
        except Exception:
            model = None
        if model is not None:
            for goal in model.growth_goals:
                if goal.status == "active" and goal.title:
                    next_cycle_topics.append(f"Goal: {goal.title}")
            for skill in model.skill_graph:
                for spot in skill.blind_spots[:2]:
                    next_cycle_topics.append(f"Skill gap ({skill.name}): {spot}")
        try:
            signals = await repo.list_learning_signals(aid)
            pending = [
                s
                for s in signals
                if getattr(s.status, "value", "") == "pending_creator_review"
            ]
            if pending:
                model_suggestions.append(
                    {
                        "kind": "review_learning_signals",
                        "account_id": aid,
                        "count": len(pending),
                        "message": f"Review {len(pending)} pending learning signal(s) on {aid}.",
                    }
                )
        except Exception:
            pass

    next_cycle_topics = list(dict.fromkeys(next_cycle_topics))[:8]

    lines = [
        f"# Growth Review ({days}d)",
        "",
        f"- Person: `{scorecard.person_id}`",
        (
            f"- Composite Score: **{scorecard.composite_score:.1f}**"
            if scorecard.composite_score is not None
            else "- Composite Score: **No data yet**"
        ),
        f"- Observed Dimensions: {scorecard.observed_dimensions} / 4",
        "",
        "## Dimensions",
        "",
    ]
    for dim in scorecard.dimensions.values():
        if dim.has_data and dim.value is not None:
            lines.append(
                f"- **{dim.key}** ({int(dim.weight * 100)}%): {dim.value:.1f} "
                f"(samples={dim.sample_count})"
            )
        else:
            lines.append(
                f"- **{dim.key}** ({int(dim.weight * 100)}%): no data ({dim.empty_reason})"
            )

    lines.extend(["", "## Next-Cycle Topics", ""])
    if next_cycle_topics:
        lines.extend(f"- {topic}" for topic in next_cycle_topics)
    else:
        lines.append("- No topics suggested yet (add distilled captures or active goals).")

    lines.extend(["", "## Reviewable Suggestions (Read-Only)", ""])
    if model_suggestions:
        lines.extend(f"- {item['message']}" for item in model_suggestions)
    else:
        lines.append("- No pending model suggestions.")

    markdown_brief = "\n".join(lines)
    review_record: dict[str, Any] = {
        "review_id": new_review_id(),
        "snapshot_id": snapshot_id,
        "person_id": scorecard.person_id,
        "owner_user_id": owner,
        "period_days": days,
        "created_at": created_at,
        "scorecard": scorecard.model_dump(mode="json"),
        "next_cycle_topics": next_cycle_topics,
        "model_suggestions": model_suggestions,
        "markdown_brief": markdown_brief,
    }
    if persist:
        review_record = await insert_periodic_review(review_record)
    return review_record


def register_periodic_review_handler(service: SchedulerService) -> None:
    """Register the ``JobKind.PERIODIC_REVIEW`` handler onto a ``SchedulerService``."""

    async def _handle(job: ScheduledJob) -> dict[str, Any]:
        period_days = int(job.payload.get("period_days", 7))
        raw_accounts = job.payload.get("account_ids") or ()
        review = await generate_periodic_review(
            owner_user_id=job.owner_user_id,
            account_ids=[str(a) for a in raw_accounts if str(a).strip()],
            period_days=period_days,
            persist=True,
        )
        return {
            "review_id": review["review_id"],
            "snapshot_id": review["snapshot_id"],
            "composite_score": review["scorecard"]["composite_score"],
        }

    service.register_handler(JobKind.PERIODIC_REVIEW, _handle)
