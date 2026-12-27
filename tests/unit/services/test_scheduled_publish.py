"""Tests for approved, EffectLedger-guarded scheduled publishing (M10)."""

from __future__ import annotations

import pytest

from backend.db import canonical_assets as ca_db
from backend.db import personal_identity as pi_db
from backend.scheduler import JobKind, JobStatus, QuotaPolicy
from backend.scheduler import store as sched_store
from backend.services.canonical_asset_service import (
    adapt_asset_parallel,
    approve_distribution_run,
    create_canonical_asset,
)
from backend.services.effect_ledger_runtime import (
    get_shared_effect_ledger,
    reset_shared_effect_store,
)
from backend.state.effects import EffectStatus


@pytest.fixture(autouse=True)
def _clean_state() -> None:
    ca_db._reset_memory_store()
    pi_db._reset_memory_store()
    sched_store._reset_memory_store()
    reset_shared_effect_store()
    from backend.scheduler.runtime import reset_runtime_service

    reset_runtime_service()


async def _seed_run(tmp_path, *, approve: bool):
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    binding = await pi_db.bind_channel(
        identity.person_id,
        "alice",
        platform="own_site",
        account_ref="blog",
        display_name="Blog",
        config={"export_dir": str(tmp_path)},
    )
    asset = await create_canonical_asset(owner_user_id="alice", thesis="Scheduled publish")
    runs = await adapt_asset_parallel(asset, [binding])
    run = runs[0]
    assert run.status == "draft"
    if approve:
        approved = await approve_distribution_run(
            run.run_id, owner_user_id="alice", approved=True, review_note="ok"
        )
        assert approved is not None and approved.status == "approved"
    return binding, asset, run


async def test_publish_handler_requires_approval_and_prevents_duplicate_side_effects(
    tmp_path,
) -> None:
    from backend.scheduler.runtime import get_runtime_service

    binding, asset, run = await _seed_run(tmp_path, approve=False)
    service = get_runtime_service()
    assert "publish" in service._handlers
    await service.set_quota(
        QuotaPolicy(
            person_id=run.person_id,
            owner_user_id="alice",
            channel_cooldown_seconds=0,
            daily_publish_limit=10,
            daily_llm_budget_usd=10.0,
        )
    )

    def _enqueue(run_id: str, key: str):
        return service.enqueue(
            person_id=run.person_id,
            owner_user_id="alice",
            kind=JobKind.PUBLISH,
            idempotency_key=key,
            channel_id=binding.channel_id,
            payload={"run_id": run_id},
        )

    # Unapproved run: the job fails and no artifact is produced.
    await _enqueue(run.run_id, "unapproved-job")
    first = await service.tick("alice")
    assert len(first) == 1 and first[0].status is JobStatus.FAILED
    assert "approval required" in first[0].last_error
    stored = await ca_db.get_distribution_run(run.run_id, owner_user_id="alice")
    assert stored is not None and stored.status == "draft"
    assert list(tmp_path.iterdir()) == []

    approved = await approve_distribution_run(run.run_id, owner_user_id="alice", approved=True)
    assert approved is not None

    await _enqueue(run.run_id, "approved-job")
    second = await service.tick("alice")
    assert len(second) == 1 and second[0].status is JobStatus.COMPLETED
    assert second[0].result["status"] == "published"
    stored = await ca_db.get_distribution_run(run.run_id, owner_user_id="alice")
    assert stored is not None and stored.status == "published"
    assert stored.effect_key
    artifact = tmp_path / f"{stored.effect_key}.md"
    assert artifact.is_file()
    assert artifact.with_suffix(".json").is_file()
    content = artifact.read_text(encoding="utf-8")
    ledger = get_shared_effect_ledger()
    record = await ledger.get(stored.effect_key)
    assert record is not None and record.status is EffectStatus.CONFIRMED
    assert record.person_id == run.person_id and record.channel_id == binding.channel_id

    # A fresh job for the same run hits the ledger guard: failed, no second write.
    await _enqueue(run.run_id, "duplicate-job")
    third = await service.tick("alice")
    assert len(third) == 1 and third[0].status is JobStatus.FAILED
    assert "effect" in third[0].last_error.lower()
    artifact_after = tmp_path / f"{stored.effect_key}.md"
    assert artifact_after.read_text(encoding="utf-8") == content
    assert sorted(path.suffix for path in tmp_path.iterdir()) == [".json", ".md"]
    record_after = await ledger.get(stored.effect_key)
    assert record_after is not None and record_after.status is EffectStatus.CONFIRMED


async def test_publish_job_validation_errors_are_isolated(tmp_path) -> None:
    from backend.scheduler.runtime import get_runtime_service

    binding, _asset, run = await _seed_run(tmp_path, approve=True)
    service = get_runtime_service()

    await service.enqueue(
        person_id=run.person_id,
        owner_user_id="alice",
        kind=JobKind.PUBLISH,
        idempotency_key="missing-run-id",
        channel_id=binding.channel_id,
        payload={},
    )
    await service.enqueue(
        person_id=run.person_id,
        owner_user_id="alice",
        kind=JobKind.PUBLISH,
        idempotency_key="unknown-run-id",
        channel_id=binding.channel_id,
        payload={"run_id": "run_missing"},
    )
    await service.enqueue(
        person_id=run.person_id,
        owner_user_id="alice",
        kind=JobKind.PUBLISH,
        idempotency_key="wrong-channel",
        channel_id="ch_other",
        payload={"run_id": run.run_id},
    )
    processed = await service.tick("alice")
    assert len(processed) == 3
    assert all(job.status is JobStatus.FAILED for job in processed)
    errors = [job.last_error for job in processed]
    assert any("requires payload.run_id" in err for err in errors)
    assert any("not found for owner" in err for err in errors)
    assert any("does not belong to job channel" in err for err in errors)
    stored = await ca_db.get_distribution_run(run.run_id, owner_user_id="alice")
    assert stored is not None and stored.status == "approved"
