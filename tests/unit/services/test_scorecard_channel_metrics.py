"""Tests for channel metric snapshots feeding the Growth Scorecard (M17)."""

from __future__ import annotations

import pytest

from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import channel_metrics as cm_db
from backend.db import creator_agent as ca_repo_db
from backend.db import growth_scorecard as gs_db
from backend.db import personal_identity as pi_db
from backend.scheduler import store as sched_store
from backend.services.growth_scorecard import compute_growth_scorecard


def _reset_all() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()
    sched_store._reset_memory_store()
    gs_db._reset_memory_store()
    ca_repo_db._reset_memory_store()
    cm_db._reset_memory_store()


async def test_scorecard_uses_latest_synced_metrics_when_no_distribution_runs() -> None:
    _reset_all()
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    own = await pi_db.bind_channel(
        identity.person_id, "alice", platform="own_site", account_ref="blog", display_name="Blog"
    )
    xhs = await pi_db.bind_channel(
        identity.person_id, "alice", platform="xhs", account_ref="acc", display_name="XHS"
    )
    # Two snapshots for own_site: only the newest one counts; old history must not
    # inflate totals. XHS has an honest empty snapshot (no data).
    await cm_db.insert_metric_snapshot(
        cm_db.ChannelMetricSnapshot(
            owner_user_id="alice",
            person_id=identity.person_id,
            channel_id=own.channel_id,
            platform="own_site",
            has_data=True,
            impressions=100,
            engagements=5,
            captured_at="2026-12-26T00:00:00+00:00",
        )
    )
    await cm_db.insert_metric_snapshot(
        cm_db.ChannelMetricSnapshot(
            owner_user_id="alice",
            person_id=identity.person_id,
            channel_id=own.channel_id,
            platform="own_site",
            has_data=True,
            impressions=200,
            engagements=20,
            captured_at="2026-12-27T00:00:00+00:00",
        )
    )
    await cm_db.insert_metric_snapshot(
        cm_db.ChannelMetricSnapshot(
            owner_user_id="alice",
            person_id=identity.person_id,
            channel_id=xhs.channel_id,
            platform="xhs",
            has_data=False,
            captured_at="2026-12-27T00:00:00+00:00",
        )
    )

    card = await compute_growth_scorecard(owner_user_id="alice", period_days=7)
    reach = card.dimensions["cross_channel_reach"]
    assert reach.has_data is True
    assert reach.sample_count == 2  # latest snapshot per channel (2 channels)
    assert reach.metrics["metric_snapshots"] == 2
    assert reach.metrics["metrics_with_data"] == 1
    assert reach.metrics["synced_impressions"] == 200
    assert reach.metrics["synced_engagements"] == 20
    assert reach.metrics["engagement_rate"] == 0.1
    assert reach.metrics["active_platforms"] == ["own_site"]
    assert reach.metrics["bound_channels"] == 2
    # breadth (1/3 * 0.5) + engagement signal (min(1, 0.1/0.08) * 0.5) = 0.6667
    assert reach.value == pytest.approx(66.67)


async def test_scorecard_run_formula_unchanged_and_metrics_only_absent_when_empty() -> None:
    _reset_all()
    identity = await pi_db.ensure_personal_identity_for_owner("alice")
    await pi_db.bind_channel(
        identity.person_id, "alice", platform="own_site", account_ref="blog", display_name="Blog"
    )
    # A snapshot with has_data=False must keep the dimension in honest empty state.
    card = await compute_growth_scorecard(owner_user_id="alice", period_days=7)
    reach = card.dimensions["cross_channel_reach"]
    assert reach.has_data is False
    assert reach.value is None
    assert reach.empty_reason == "no_canonical_assets_or_distributions"

    # A has_data snapshot without impressions yields honest breadth-only signal.
    await cm_db.insert_metric_snapshot(
        cm_db.ChannelMetricSnapshot(
            owner_user_id="alice",
            person_id=identity.person_id,
            channel_id="ch_site",
            platform="own_site",
            has_data=True,
            impressions=None,
            engagements=None,
        )
    )
    card2 = await compute_growth_scorecard(owner_user_id="alice", period_days=7)
    reach2 = card2.dimensions["cross_channel_reach"]
    assert reach2.has_data is True
    assert reach2.metrics["metrics_with_data"] == 1
    assert reach2.metrics["synced_impressions"] == 0
    assert reach2.metrics["engagement_rate"] is None
    assert reach2.value == pytest.approx(33.33)
