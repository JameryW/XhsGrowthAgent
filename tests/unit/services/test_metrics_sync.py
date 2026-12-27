"""Tests for METRICS_SYNC reconciliation and channel metric snapshots (M11)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from backend.channels import ChannelMetrics
from backend.channels.protocol import ChannelDraft
from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import channel_metrics as cm_db
from backend.db import creator_agent as ca_repo_db
from backend.db import growth_scorecard as gs_db
from backend.db import personal_identity as pi_db
from backend.scheduler import JobKind, JobStatus
from backend.scheduler import runtime as sched_runtime
from backend.scheduler import store as sched_store
from backend.services.canonical_asset_service import (
    adapt_asset_parallel,
    create_canonical_asset,
)
from backend.services.effect_ledger_runtime import (
    get_shared_effect_ledger,
    reset_shared_effect_store,
)
from backend.services.metrics_sync import (
    reconcile_unknown_runs,
    sync_owner_metrics,
)
from backend.state.effects import EffectStatus, compute_channel_effect_key


@pytest.fixture(autouse=True)
def _clean_state() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()
    sched_store._reset_memory_store()
    gs_db._reset_memory_store()
    ca_repo_db._reset_memory_store()
    cm_db._reset_memory_store()
    reset_shared_effect_store()
    sched_runtime.reset_runtime_service()


async def _seed_unknown_run(tmp_path, *, write_artifact: bool):
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    binding = await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="own_site",
        account_ref="blog",
        display_name="Blog",
        config={"export_dir": str(tmp_path)},
    )
    asset = await create_canonical_asset(owner_user_id="alice", thesis="Unknown effect recovery")
    run = (await adapt_asset_parallel(asset, [binding]))[0]
    effect_key = compute_channel_effect_key(
        run.person_id,
        run.channel_id,
        "publish",
        f"{run.asset_id}:v{asset.version}:{run.run_id}",
    )
    if write_artifact:
        from backend.channels import get_default_channel_registry

        draft = ChannelDraft.model_validate(run.draft)
        result = (
            await get_default_channel_registry()
            .require("own_site")
            .publish_asset(
                draft,
                effect_key,
                run.channel_id,
                config=binding.config,
            )
        )
        assert result.status == "confirmed"
    ledger = get_shared_effect_ledger()
    await ledger.begin(
        effect_key,
        tool_name="channel.own_site.publish",
        person_id=run.person_id,
        channel_id=run.channel_id,
        effect_kind="publish",
    )
    await ledger.mark(effect_key, EffectStatus.UNKNOWN, error="simulated lost response")
    await ca_db.update_distribution_run(
        run.run_id,
        owner_user_id="alice",
        status="unknown",
        effect_key=effect_key,
    )
    return binding, run, effect_key


async def test_reconcile_unknown_run_confirms_from_artifact_and_ledger(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binding, run, effect_key = await _seed_unknown_run(tmp_path, write_artifact=True)
    from backend.channels import get_default_channel_registry

    adapter = get_default_channel_registry().require("own_site")

    async def fake_metrics(_binding_id: str, cursor: str | None = None) -> ChannelMetrics:
        return ChannelMetrics(
            platform="own_site",
            binding_id=binding.channel_id,
            has_data=True,
            impressions=120,
            engagements=15,
            saves_or_shares=5,
            conversions=2,
            cursor=cursor,
            raw={"source": "test"},
        )

    monkeypatch.setattr(adapter, "sync_metrics", fake_metrics)

    summary = await sync_owner_metrics("alice", limit=20)
    assert summary["runs_scanned"] == 1
    assert summary["reconciled_confirmed"] == 1
    assert summary["reconciled_failed"] == 0
    assert summary["still_unknown"] == 0
    assert summary["bindings_scanned"] == 1
    assert summary["bindings_synced"] == 1
    assert summary["metrics_with_data"] == 1
    assert summary["errors"] == []
    assert len(summary["snapshot_ids"]) == 1

    stored_run = await ca_db.get_distribution_run(run.run_id, owner_user_id="alice")
    assert stored_run is not None and stored_run.status == "published"
    record = await get_shared_effect_ledger().get(effect_key)
    assert record is not None and record.status is EffectStatus.CONFIRMED

    snapshots = await cm_db.list_metric_snapshots("alice", limit=20)
    assert len(snapshots) == 1
    snapshot = snapshots[0]
    assert snapshot.channel_id == binding.channel_id
    assert snapshot.platform == "own_site"
    assert snapshot.has_data is True
    assert snapshot.impressions == 120
    assert snapshot.engagements == 15
    assert snapshot.saves_or_shares == 5
    assert snapshot.conversions == 2
    assert snapshot.raw == {"source": "test"}
    assert snapshot.person_id == run.person_id


async def test_reconcile_unknown_run_without_artifact_marks_failed(tmp_path) -> None:
    _binding, run, effect_key = await _seed_unknown_run(tmp_path, write_artifact=False)
    summary = await reconcile_unknown_runs("alice", limit=20)
    assert summary["runs_scanned"] == 1
    assert summary["reconciled_failed"] == 1
    assert summary["reconciled_confirmed"] == 0
    assert summary["still_unknown"] == 0
    stored_run = await ca_db.get_distribution_run(run.run_id, owner_user_id="alice")
    assert stored_run is not None and stored_run.status == "failed"
    record = await get_shared_effect_ledger().get(effect_key)
    assert record is not None and record.status is EffectStatus.FAILED


async def test_runtime_registers_metrics_sync_and_auto_enqueues_daily(tmp_path) -> None:
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="own_site",
        account_ref="blog",
        display_name="Blog",
        config={"export_dir": str(tmp_path)},
    )
    service = sched_runtime.get_runtime_service()
    assert "metrics_sync" in service._handlers
    assert "publish" in service._handlers
    assert "periodic_review" in service._handlers
    assert "capture_digest" in service._handlers

    now = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)
    first = await sched_runtime.run_once(now=now)
    assert first["enqueued"] == 3  # weekly + monthly review + daily metrics sync
    assert first["processed"] == 3
    jobs = await sched_store.list_jobs(identity.owner_user_id)
    metrics_job = next(job for job in jobs if job.idempotency_key == "auto_metrics_sync:2026-12-28")
    assert metrics_job.kind is JobKind.METRICS_SYNC
    assert metrics_job.status is JobStatus.COMPLETED
    assert metrics_job.result["bindings_scanned"] == 1
    assert metrics_job.result["bindings_synced"] == 1
    snapshots = await cm_db.list_metric_snapshots("alice", limit=20)
    assert len(snapshots) == 1
    assert snapshots[0].has_data is False
    assert snapshots[0].impressions is None

    second = await sched_runtime.run_once(now=now)
    assert second["enqueued"] == 0
    assert second["processed"] == 0
    assert len(await cm_db.list_metric_snapshots("alice", limit=20)) == 1
