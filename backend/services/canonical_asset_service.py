"""CanonicalAsset orchestration & artifact-isolated parallel adaptation (M2-3).

Enforces ADR-0009 (EffectLedger pre-claim + reconcile before retrying UNKNOWN)
and ADR-0010 (frozen read-only CanonicalAsset, strictly isolated per-channel
draft write artifacts).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, Literal

from backend.channels.protocol import CanonicalAsset, ChannelDraft
from backend.channels.registry import ChannelRegistry, get_default_channel_registry
from backend.db.canonical_assets import (
    ChannelDistributionRun,
    get_canonical_asset,
    get_distribution_run,
    insert_canonical_asset,
    insert_distribution_run,
    new_asset_id,
    new_run_id,
    update_distribution_run,
)
from backend.db.personal_identity import ChannelBindingRow, ensure_personal_identity_for_owner
from backend.state.effects import (
    EffectLedger,
    EffectStatus,
    compute_channel_effect_key,
)

__all__ = [
    "DistributionApprovalRequiredError",
    "DistributionComplianceBlockedError",
    "adapt_asset_parallel",
    "approve_distribution_run",
    "create_canonical_asset",
    "publish_distribution_run",
    "reconcile_distribution_run",
]


class DistributionApprovalRequiredError(PermissionError):
    """Publishing a channel run requires explicit human approval first."""


class DistributionComplianceBlockedError(ValueError):
    """Publishing is blocked because compliance check failed."""


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


async def create_canonical_asset(
    *,
    owner_user_id: str,
    thesis: str,
    structured_body: Mapping[str, Any] | None = None,
    visual_concepts: Sequence[Mapping[str, Any]] = (),
    source_capture_ids: Sequence[str] = (),
    evidence_ids: Sequence[str] = (),
    model_revision: int = 1,
    audience_intent: str = "",
    sensitivity: str = "public",
    account_id: str = "",
    person_id: str = "",
) -> CanonicalAsset:
    owner = (owner_user_id or "").strip()
    core = (thesis or "").strip()
    if not owner or not core:
        raise ValueError("owner_user_id and thesis are required")
    resolved_person_id = person_id.strip()
    if not resolved_person_id:
        identity = await ensure_personal_identity_for_owner(owner)
        resolved_person_id = identity.person_id

    norm_sens = sensitivity if sensitivity in {"public", "unlisted", "private"} else "public"
    now = _now_iso()
    asset = CanonicalAsset(
        asset_id=new_asset_id(),
        person_id=resolved_person_id,
        owner_user_id=owner,
        account_id=account_id.strip(),
        source_capture_ids=tuple(str(x) for x in source_capture_ids if str(x).strip()),
        evidence_ids=tuple(str(x) for x in evidence_ids if str(x).strip()),
        model_revision=max(1, int(model_revision)),
        thesis=core,
        structured_body=dict(structured_body or {}),
        visual_concepts=tuple(dict(v) for v in visual_concepts),
        audience_intent=audience_intent.strip(),
        sensitivity=norm_sens,  # type: ignore[arg-type]
        version=1,
        created_at=now,
        updated_at=now,
    )
    return await insert_canonical_asset(asset)


async def _adapt_one_channel(
    frozen_asset: CanonicalAsset,
    binding: ChannelBindingRow,
    *,
    registry: ChannelRegistry,
    context: Mapping[str, Any],
) -> ChannelDistributionRun:
    started = time.perf_counter()
    adapter = registry.require(binding.platform)
    draft = await adapter.adapt_preview(
        frozen_asset.model_copy(deep=True),
        binding.channel_id,
        dict(context),
    )
    compliance = await adapter.check_compliance(draft, binding.channel_id)
    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    effect_key = compute_channel_effect_key(
        frozen_asset.person_id,
        binding.channel_id,
        "publish",
        f"{frozen_asset.asset_id}:v{frozen_asset.version}",
    )
    now = _now_iso()
    run = ChannelDistributionRun(
        run_id=new_run_id(),
        asset_id=frozen_asset.asset_id,
        person_id=frozen_asset.person_id,
        owner_user_id=frozen_asset.owner_user_id,
        channel_id=binding.channel_id,
        platform=binding.platform,
        draft=draft.model_dump(mode="json"),
        compliance=compliance.model_dump(mode="json"),
        effect_key=effect_key,
        status="draft",
        latency_ms=latency_ms,
        created_at=now,
        updated_at=now,
    )
    return await insert_distribution_run(run)


async def adapt_asset_parallel(
    asset: CanonicalAsset,
    bindings: Sequence[ChannelBindingRow],
    *,
    registry: ChannelRegistry | None = None,
    context: Mapping[str, Any] | None = None,
) -> list[ChannelDistributionRun]:
    """Adapt one frozen CanonicalAsset across channels concurrently with write isolation."""
    if not bindings:
        return []
    reg = registry or get_default_channel_registry()
    ctx = dict(context or {})
    frozen_asset = asset.model_copy(deep=True)
    tasks = [
        _adapt_one_channel(frozen_asset, binding, registry=reg, context=ctx)
        for binding in bindings
    ]
    return list(await asyncio.gather(*tasks))


async def approve_distribution_run(
    run_id: str,
    *,
    owner_user_id: str,
    approved: bool = True,
    review_note: str = "",
) -> ChannelDistributionRun | None:
    """Explicit human review gate required before any channel publish."""
    run = await get_distribution_run(run_id, owner_user_id=owner_user_id)
    if run is None:
        return None
    if approved and run.compliance.get("allowed") is False:
        raise DistributionComplianceBlockedError(
            f"distribution run {run_id!r} failed compliance and cannot be approved"
        )
    return await update_distribution_run(
        run_id,
        owner_user_id=owner_user_id,
        status="approved" if approved else "rejected",
        review_note=review_note.strip(),
    )


async def publish_distribution_run(
    run_id: str,
    *,
    owner_user_id: str,
    effect_ledger: EffectLedger,
    registry: ChannelRegistry | None = None,
    binding_config: Mapping[str, Any] | None = None,
    dry_run: bool = False,
) -> ChannelDistributionRun | None:
    """Publish an approved distribution run guarded by unified EffectLedger pre-claim."""
    run = await get_distribution_run(run_id, owner_user_id=owner_user_id)
    if run is None:
        return None
    if run.status not in {"approved", "published", "unknown"}:
        raise DistributionApprovalRequiredError(
            f"distribution run {run_id!r} has status {run.status!r}; human approval required"
        )
    if run.compliance.get("allowed") is False:
        raise DistributionComplianceBlockedError(
            f"distribution run {run_id!r} failed compliance check"
        )

    asset = await get_canonical_asset(run.asset_id, owner_user_id=owner_user_id)
    asset_ver = asset.version if asset is not None else 1
    effect_key = run.effect_key or compute_channel_effect_key(
        run.person_id,
        run.channel_id,
        "publish",
        f"{run.asset_id}:v{asset_ver}:{run.run_id}",
    )

    draft = ChannelDraft.model_validate(run.draft)
    # Pre-claim BEFORE invoking the channel adapter (raises EffectBlockedError on duplicate).
    await effect_ledger.begin(
        effect_key,
        tool_name=f"channel.{run.platform}.publish",
        task_id=run.asset_id,
        step_id=run.run_id,
        request_digest=draft.content_digest,
        person_id=run.person_id,
        channel_id=run.channel_id,
        effect_kind="publish",
    )
    if run.status in {"published", "unknown"}:
        raise DistributionApprovalRequiredError(
            f"distribution run {run_id!r} was already attempted ({run.status!r})"
        )

    reg = registry or get_default_channel_registry()
    adapter = reg.require(run.platform)
    try:
        result = await adapter.publish_asset(
            draft,
            effect_key,
            run.channel_id,
            config=binding_config,
            dry_run=dry_run,
        )
    except Exception as exc:
        # Lost response / crash ambiguity -> UNKNOWN (never FAILED!).
        await effect_ledger.mark(effect_key, EffectStatus.UNKNOWN, error=str(exc))
        return await update_distribution_run(
            run_id,
            owner_user_id=owner_user_id,
            status="unknown",
            effect_key=effect_key,
            publish_result={"status": "unknown", "error": str(exc)},
        )

    ledger_status = (
        EffectStatus.CONFIRMED
        if result.status == "confirmed"
        else EffectStatus.FAILED
        if result.status == "failed"
        else EffectStatus.UNKNOWN
    )
    await effect_ledger.mark(
        effect_key,
        ledger_status,
        result_ref=result.external_id or result.artifact_path,
        error=result.error,
    )
    run_status: Literal["published", "failed", "unknown"] = (
        "published"
        if result.status == "confirmed"
        else "failed"
        if result.status == "failed"
        else "unknown"
    )
    return await update_distribution_run(
        run_id,
        owner_user_id=owner_user_id,
        status=run_status,
        effect_key=effect_key,
        publish_result=result.model_dump(mode="json"),
    )


async def reconcile_distribution_run(
    run_id: str,
    *,
    owner_user_id: str,
    effect_ledger: EffectLedger,
    registry: ChannelRegistry | None = None,
    binding_config: Mapping[str, Any] | None = None,
) -> ChannelDistributionRun | None:
    """Reconcile an UNKNOWN channel distribution effect against the adapter."""
    run = await get_distribution_run(run_id, owner_user_id=owner_user_id)
    if run is None or not run.effect_key:
        return None
    record = await effect_ledger.get(run.effect_key)
    if record is not None and record.status is EffectStatus.UNKNOWN:
        await effect_ledger.mark(run.effect_key, EffectStatus.RECONCILING)

    draft = ChannelDraft.model_validate(run.draft)
    reg = registry or get_default_channel_registry()
    adapter = reg.require(run.platform)
    outcome = await adapter.reconcile_effect(
        run.effect_key,
        run.channel_id,
        config=binding_config,
        expected_digest=draft.content_digest,
    )
    target_status = (
        EffectStatus.CONFIRMED
        if outcome.status == "confirmed"
        else EffectStatus.FAILED
        if outcome.status == "failed"
        else EffectStatus.UNKNOWN
    )
    if record is not None and record.status in {EffectStatus.UNKNOWN, EffectStatus.RECONCILING}:
        await effect_ledger.mark(
            run.effect_key,
            target_status,
            result_ref=outcome.external_id,
            error="" if target_status is EffectStatus.CONFIRMED else outcome.detail,
        )
    run_status: Literal["published", "failed", "unknown"] = (
        "published"
        if outcome.status == "confirmed"
        else "failed"
        if outcome.status == "failed"
        else "unknown"
    )
    return await update_distribution_run(
        run_id,
        owner_user_id=owner_user_id,
        status=run_status,
        publish_result=outcome.model_dump(mode="json"),
    )
