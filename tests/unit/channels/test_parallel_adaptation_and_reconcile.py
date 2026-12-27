"""Unit tests for parallel CanonicalAsset write isolation and EffectLedger guards."""

from __future__ import annotations

from pathlib import Path

import pytest
from langgraph.store.memory import InMemoryStore

from backend.channels import get_default_channel_registry
from backend.db import canonical_assets as ca_db
from backend.db import personal_identity as pi
from backend.services.canonical_asset_service import (
    DistributionApprovalRequiredError,
    adapt_asset_parallel,
    approve_distribution_run,
    create_canonical_asset,
    publish_distribution_run,
    reconcile_distribution_run,
)
from backend.state.effects import EffectBlockedError, EffectLedger, EffectStatus


@pytest.fixture(autouse=True)
def _clean_stores() -> None:
    ca_db._reset_memory_store()
    pi._reset_memory_store()


async def test_parallel_adaptation_and_crash_retry_zero_duplicate(tmp_path: Path) -> None:
    identity = await pi.ensure_personal_identity_for_owner("alice")
    b_xhs = await pi.bind_channel(
        identity.person_id, "alice", platform="xhs", account_ref="acc1", display_name="XHS"
    )
    b_site = await pi.bind_channel(
        identity.person_id,
        "alice",
        platform="own_site",
        account_ref="blog",
        display_name="Blog",
        config={"export_dir": str(tmp_path)},
    )
    asset = await create_canonical_asset(
        owner_user_id="alice",
        thesis="一思多端必须写隔离",
        structured_body={"key_points": ["母本只读", "产物隔离"]},
    )

    runs = await adapt_asset_parallel(asset, [b_xhs, b_site])
    assert len(runs) == 2
    assert {r.platform for r in runs} == {"xhs", "own_site"}
    assert len({r.effect_key for r in runs}) == 2

    site_run = next(r for r in runs if r.platform == "own_site")
    ledger = EffectLedger(InMemoryStore())

    # Unapproved run must be rejected.
    with pytest.raises(DistributionApprovalRequiredError):
        await publish_distribution_run(
            site_run.run_id,
            owner_user_id="alice",
            effect_ledger=ledger,
            binding_config=b_site.config,
        )

    approved = await approve_distribution_run(site_run.run_id, owner_user_id="alice")
    assert approved is not None and approved.status == "approved"

    published = await publish_distribution_run(
        site_run.run_id,
        owner_user_id="alice",
        effect_ledger=ledger,
        binding_config=b_site.config,
    )
    assert published is not None and published.status == "published"

    # Second publish attempt hits EffectLedger block (zero duplicate side effect).
    with pytest.raises(EffectBlockedError):
        await publish_distribution_run(
            site_run.run_id,
            owner_user_id="alice",
            effect_ledger=ledger,
            binding_config=b_site.config,
        )

    # Simulate UNKNOWN effect whose artifact is already on disk -> reconcile confirms it.
    ledger2 = EffectLedger(InMemoryStore())
    await ledger2.mark(site_run.effect_key, EffectStatus.UNKNOWN)
    reconciled = await reconcile_distribution_run(
        site_run.run_id,
        owner_user_id="alice",
        effect_ledger=ledger2,
        registry=get_default_channel_registry(),
        binding_config=b_site.config,
    )
    assert reconciled is not None and reconciled.status == "published"
    rec_after = await ledger2.get(site_run.effect_key)
    assert rec_after is not None and rec_after.status is EffectStatus.CONFIRMED
