"""4D Personal Growth Scorecard with honest empty states (M4-1).

Weights:
- cognitive_compounding: 0.30
- cross_channel_reach:   0.25
- relationship_trust:    0.25
- personal_leverage_roi: 0.20

Never fabricates observations: any dimension with zero backing rows returns
``has_data=False`` and ``value=None``. When no dimension has observations,
``composite_score`` is ``None``.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from backend.db.canonical_assets import list_canonical_assets, list_distribution_runs
from backend.db.captures import CaptureStatus, list_capture_items
from backend.db.channel_metrics import list_metric_snapshots
from backend.db.creator_agent import get_repository
from backend.db.personal_identity import ensure_personal_identity_for_owner, list_channel_bindings
from backend.scheduler.models import JobStatus
from backend.scheduler.service import SchedulerService
from backend.scheduler.store import list_jobs

__all__ = [
    "SCORECARD_WEIGHTS",
    "DimensionScore",
    "GrowthScorecard",
    "compute_growth_scorecard",
]

SCORECARD_WEIGHTS: dict[str, float] = {
    "cognitive_compounding": 0.30,
    "cross_channel_reach": 0.25,
    "relationship_trust": 0.25,
    "personal_leverage_roi": 0.20,
}


class DimensionScore(BaseModel):
    key: str
    weight: float
    value: float | None = None
    has_data: bool = False
    sample_count: int = 0
    metrics: dict[str, Any] = Field(default_factory=dict)
    empty_reason: str | None = None


class GrowthScorecard(BaseModel):
    person_id: str
    period_days: int
    generated_at: str
    composite_score: float | None = None
    observed_dimensions: int = 0
    dimensions: dict[str, DimensionScore]
    has_any_data: bool = False


def _clamp100(score: float) -> float:
    return round(max(0.0, min(100.0, score)), 2)


async def compute_growth_scorecard(
    *,
    owner_user_id: str,
    account_ids: Sequence[str] = (),
    period_days: int = 7,
) -> GrowthScorecard:
    """Compute the 4D Personal Growth Scorecard from real durable records."""
    owner = (owner_user_id or "").strip()
    if not owner:
        raise ValueError("owner_user_id is required")
    days = max(1, min(365, int(period_days)))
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

    repo = get_repository()
    # ── 1. Cognitive Compounding (30%) ─────────────────────────────────
    captures = await list_capture_items(owner, limit=200)
    distilled_count = sum(1 for c in captures if c.status is CaptureStatus.DISTILLED)
    evidence_count = 0
    knowledge_count = 0
    skill_count = 0
    for aid in target_accounts:
        try:
            model = await repo.get_model(aid)
        except Exception:
            model = None
        if model is not None:
            evidence_count += len(model.evidence)
            knowledge_count += len(model.knowledge)
            skill_count += len(model.skill_graph)

    cog_samples = len(captures) + evidence_count + knowledge_count + skill_count
    if cog_samples == 0:
        cognitive = DimensionScore(
            key="cognitive_compounding",
            weight=SCORECARD_WEIGHTS["cognitive_compounding"],
            empty_reason="no_captures_or_model_evidence",
        )
    else:
        distill_ratio = (distilled_count / len(captures)) if captures else 0.0
        model_richness = min(1.0, (evidence_count + knowledge_count + skill_count) / 10.0)
        cog_val = _clamp100((distill_ratio * 0.5 + model_richness * 0.5) * 100.0)
        cognitive = DimensionScore(
            key="cognitive_compounding",
            weight=SCORECARD_WEIGHTS["cognitive_compounding"],
            value=cog_val,
            has_data=True,
            sample_count=cog_samples,
            metrics={
                "captures_total": len(captures),
                "captures_distilled": distilled_count,
                "evidence_count": evidence_count,
                "knowledge_count": knowledge_count,
                "skill_count": skill_count,
            },
        )

    # ── 2. Cross-Channel Reach (25%) ───────────────────────────────────
    assets = await list_canonical_assets(owner, limit=200)
    runs: list[Any] = []
    for asset in assets:
        runs.extend(await list_distribution_runs(owner, asset_id=asset.asset_id, limit=50))
    snapshots = await list_metric_snapshots(owner, limit=200)
    latest_by_channel: dict[str, Any] = {}
    for snapshot in snapshots:
        if snapshot.channel_id not in latest_by_channel:
            latest_by_channel[snapshot.channel_id] = snapshot
    latest_metrics = list(latest_by_channel.values())
    metric_snapshots = [item for item in latest_metrics if item.has_data]
    synced_impressions = sum(int(item.impressions or 0) for item in metric_snapshots)
    synced_engagements = sum(int(item.engagements or 0) for item in metric_snapshots)
    engagement_rate = (
        round(synced_engagements / synced_impressions, 4) if synced_impressions > 0 else None
    )
    platforms_active = {r.platform for r in runs} | {item.platform for item in metric_snapshots}
    approved_or_published = sum(1 for r in runs if r.status in {"approved", "published"})
    published_count = sum(1 for r in runs if r.status == "published")

    if not assets and not runs and not metric_snapshots:
        reach = DimensionScore(
            key="cross_channel_reach",
            weight=SCORECARD_WEIGHTS["cross_channel_reach"],
            empty_reason="no_canonical_assets_or_distributions",
        )
    else:
        breadth = min(1.0, len(platforms_active) / 3.0) if platforms_active else 0.0
        if runs:
            conversion = approved_or_published / len(runs)
            reach_val = _clamp100((breadth * 0.5 + conversion * 0.5) * 100.0)
        elif engagement_rate is not None:
            engagement_signal = min(1.0, engagement_rate / 0.08)
            reach_val = _clamp100((breadth * 0.5 + engagement_signal * 0.5) * 100.0)
        else:
            reach_val = _clamp100(breadth * 100.0)
        reach = DimensionScore(
            key="cross_channel_reach",
            weight=SCORECARD_WEIGHTS["cross_channel_reach"],
            value=reach_val,
            has_data=True,
            sample_count=len(assets) + len(runs) + len(latest_metrics),
            metrics={
                "canonical_assets": len(assets),
                "distribution_runs": len(runs),
                "published_runs": published_count,
                "active_platforms": sorted(platforms_active),
                "bound_channels": len(channels),
                "metric_snapshots": len(latest_metrics),
                "metrics_with_data": len(metric_snapshots),
                "synced_impressions": synced_impressions,
                "synced_engagements": synced_engagements,
                "engagement_rate": engagement_rate,
            },
        )

    # ── 3. Relationship Trust (25%) ────────────────────────────────────
    decisions: list[Any] = []
    signals: list[Any] = []
    for aid in target_accounts:
        try:
            page = await repo.list_decision_dataset(aid, limit=100)
            decisions.extend(page.items)
        except Exception:
            pass
        try:
            signals.extend(await repo.list_learning_signals(aid))
        except Exception:
            signals.extend(())

    trust_samples = len(decisions) + len(signals)
    if trust_samples == 0:
        trust = DimensionScore(
            key="relationship_trust",
            weight=SCORECARD_WEIGHTS["relationship_trust"],
            empty_reason="no_audience_decisions_or_feedback",
        )
    else:
        avg_cov = (
            sum(float(d.evidence_coverage) for d in decisions) / len(decisions)
            if decisions
            else 0.0
        )
        with_feedback = sum(1 for d in decisions if d.feedback)
        fb_ratio = (with_feedback / len(decisions)) if decisions else 0.0
        trust_val = _clamp100((avg_cov * 0.6 + fb_ratio * 0.4) * 100.0)
        trust = DimensionScore(
            key="relationship_trust",
            weight=SCORECARD_WEIGHTS["relationship_trust"],
            value=trust_val,
            has_data=True,
            sample_count=trust_samples,
            metrics={
                "decision_count": len(decisions),
                "decisions_with_feedback": with_feedback,
                "learning_signals": len(signals),
                "avg_evidence_coverage": round(avg_cov, 4),
            },
        )

    # ── 4. Personal Leverage ROI (20%) ─────────────────────────────────
    jobs = await list_jobs(owner, limit=200)
    completed_jobs = sum(1 for j in jobs if j.status is JobStatus.COMPLETED)
    failed_jobs = sum(1 for j in jobs if j.status is JobStatus.FAILED)
    usage = await SchedulerService().compute_usage(owner)
    spend_count = 1 if usage.llm_spend_today_usd > 0 else 0
    leverage_samples = completed_jobs + published_count + spend_count
    if leverage_samples == 0:
        leverage = DimensionScore(
            key="personal_leverage_roi",
            weight=SCORECARD_WEIGHTS["personal_leverage_roi"],
            empty_reason="no_completed_runs_or_spend",
        )
    else:
        total_terminal = completed_jobs + failed_jobs
        reliability = (completed_jobs / total_terminal) if total_terminal else 1.0
        outputs = completed_jobs + published_count
        spend = usage.llm_spend_today_usd
        efficiency = 1.0 if spend <= 0 else min(1.0, outputs / max(0.5, spend))
        lev_val = _clamp100((reliability * 0.5 + efficiency * 0.5) * 100.0)
        leverage = DimensionScore(
            key="personal_leverage_roi",
            weight=SCORECARD_WEIGHTS["personal_leverage_roi"],
            value=lev_val,
            has_data=True,
            sample_count=outputs,
            metrics={
                "completed_jobs": completed_jobs,
                "failed_jobs": failed_jobs,
                "published_outputs": published_count,
                "llm_spend_today_usd": round(spend, 4),
            },
        )

    dimensions = {
        "cognitive_compounding": cognitive,
        "cross_channel_reach": reach,
        "relationship_trust": trust,
        "personal_leverage_roi": leverage,
    }
    observed = [d for d in dimensions.values() if d.has_data and d.value is not None]
    composite: float | None = None
    if observed:
        weight_sum = sum(d.weight for d in observed)
        composite = _clamp100(sum((d.value or 0.0) * d.weight for d in observed) / weight_sum)

    return GrowthScorecard(
        person_id=identity.person_id,
        period_days=days,
        generated_at=datetime.now(UTC).isoformat(),
        composite_score=composite,
        observed_dimensions=len(observed),
        dimensions=dimensions,
        has_any_data=bool(observed),
    )
