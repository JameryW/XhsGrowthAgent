"""API route tests for /api/channels and /api/scheduler (M2)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import channels, scheduler
from backend.db import canonical_assets as ca_db
from backend.db import personal_identity as pi
from backend.scheduler import store as sched_store


@pytest.fixture(autouse=True)
def _clean_stores() -> None:
    ca_db._reset_memory_store()
    pi._reset_memory_store()
    sched_store._reset_memory_store()


def _make_client(user_id: str) -> TestClient:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(channels.router, prefix="/api/channels")
    app.include_router(scheduler.router, prefix="/api/scheduler")
    app.dependency_overrides[get_current_user] = lambda: {"id": user_id, "username": user_id}
    return TestClient(app)


async def test_channels_and_scheduler_routes(tmp_path: Path) -> None:
    identity = await pi.ensure_personal_identity_for_owner("alice")
    await pi.bind_channel(
        identity.person_id,
        "alice",
        platform="own_site",
        account_ref="blog",
        display_name="Blog",
        config={"export_dir": str(tmp_path)},
    )
    await pi.bind_channel(
        identity.person_id,
        "alice",
        platform="xhs",
        account_ref="acc1",
        display_name="XHS",
    )

    alice = _make_client("alice")
    bob = _make_client("bob")

    adapters = alice.get("/api/channels/adapters")
    assert adapters.status_code == 200
    assert {a["platform"] for a in adapters.json()["data"]} >= {
        "xhs",
        "own_site",
        "wechat_mp",
        "x",
        "hongguo",
        "douyin",
        "bilibili",
        "zhihu",
        "weibo",
    }

    created = alice.post(
        "/api/channels/assets",
        json={"thesis": "跨平台原生表达", "structured_body": {"key_points": ["原生结构"]}},
    )
    assert created.status_code == 200
    asset_id = created.json()["data"]["asset_id"]
    assert bob.get(f"/api/channels/assets/{asset_id}").status_code == 404

    adapted = alice.post(f"/api/channels/assets/{asset_id}/adapt", json={})
    assert adapted.status_code == 200
    runs = adapted.json()["data"]
    assert len(runs) == 2

    site_run = next(r for r in runs if r["platform"] == "own_site")
    unapproved = alice.post(
        f"/api/channels/runs/{site_run['run_id']}/publish", json={"dry_run": True}
    )
    assert unapproved.status_code == 409
    approved = alice.post(
        f"/api/channels/runs/{site_run['run_id']}/approve", json={"approved": True}
    )
    assert approved.status_code == 200
    pub = alice.post(f"/api/channels/runs/{site_run['run_id']}/publish", json={"dry_run": True})
    assert pub.status_code == 200
    assert pub.json()["data"]["status"] == "published"

    q = alice.put(
        "/api/scheduler/quotas",
        json={
            "channel_cooldown_seconds": 60,
            "daily_publish_limit": 3,
            "daily_outreach_limit": 10,
            "max_concurrent_jobs": 2,
            "daily_llm_budget_usd": 4.0,
        },
    )
    assert q.status_code == 200
    job = alice.post(
        "/api/scheduler/jobs",
        json={"kind": "metrics_sync", "idempotency_key": "sync-1"},
    )
    assert job.status_code == 200
    assert alice.get("/api/scheduler/jobs").json()["data"][0]["idempotency_key"] == "sync-1"
