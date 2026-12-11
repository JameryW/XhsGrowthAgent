"""API/CLI entry + analytics tools against the shipped pipeline."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.routes import analytics as analytics_routes
from backend.api.routes import free as free_routes
from backend.db.creator_stats import (
    _reset_memory_store,
    list_note_stats,
    upsert_bundle,
)
from backend.services.creator_stats import pipeline as pipeline_module
from backend.services.creator_stats.pipeline import (
    sync_account_stats,
    sync_all_active_accounts,
    sync_from_fixture,
)
from backend.services.creator_stats.types import AccountStatsOverview, NoteStats, SyncResult
from backend.tools.xhs import analytics as analytics_tools

from .conftest import grant_test_user


@pytest.fixture(autouse=True)
def _clear_mem():
    _reset_memory_store()
    pipeline_module._last_successful_sync_finished_at = None
    pipeline_module._scheduled_light_streak = 0
    yield
    _reset_memory_store()
    pipeline_module._last_successful_sync_finished_at = None
    pipeline_module._scheduled_light_streak = 0


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(analytics_routes.router, prefix="/api/analytics")
    app.include_router(free_routes.router, prefix="/api/free")
    app.state.graph = MagicMock()
    app.state.graph.store = None
    return app


@pytest.mark.asyncio
async def test_fixture_service_path_returns_import_counts():
    result = await sync_from_fixture("api_acc")
    assert result.error is None
    assert result.source == "fixture"
    assert result.notes_imported == 5
    assert result.account_synced is True
    assert result.account_id == "api_acc"
    assert result.analysis is not None
    assert result.analysis.note_count == 5
    assert result.suggestions["trend"]
    assert result.suggestions["brief"]
    assert result.suggestions["free"]


@pytest.mark.asyncio
async def test_batch_sync_uses_only_current_active_account():
    """Only the currently active account is synced, never previous ones."""

    async def sync(account_id: str, **kwargs):
        return SyncResult(account_id=account_id, account_synced=True)

    with (
        patch(
            "backend.db.accounts.get_active_account",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(id="active-1"),
        ),
        patch(
            "backend.db.accounts.get_account_cdp_endpoint",
            new_callable=AsyncMock,
            return_value="http://127.0.0.1:9001",
        ),
        patch(
            "backend.services.creator_stats.pipeline.sync_account_stats",
            new_callable=AsyncMock,
            side_effect=sync,
        ) as sync_mock,
    ):
        result = await sync_all_active_accounts(run_creative_analysis=False)

    assert result["ok"] is True
    assert result["active_accounts"] == 1
    assert result["succeeded"] == 1
    assert [call.args[0] for call in sync_mock.await_args_list] == ["active-1"]


@pytest.mark.asyncio
async def test_batch_sync_returns_already_running_when_postgres_lock_is_busy():
    class _Cursor:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def execute(self, *_args):
            return None

        async def fetchone(self):
            return (False,)

    class _Connection:
        def connection(self):
            return self

        def transaction(self):
            return self

        def cursor(self):
            return _Cursor()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

    class _Pool:
        def connection(self):
            return _Connection()

    with (
        patch("backend.db.pool.is_pool_ready", return_value=True),
        patch("backend.db.pool.get_pool", return_value=_Pool()),
    ):
        result = await sync_all_active_accounts(run_creative_analysis=False)

    assert result["ok"] is False
    assert result["status"] == "already_running"


@pytest.mark.asyncio
async def test_empty_batch_does_not_start_success_cooldown():
    with patch("backend.db.accounts.get_active_account", new_callable=AsyncMock, return_value=None):
        result = await sync_all_active_accounts(run_creative_analysis=False)

    assert result["ok"] is True
    assert result["active_accounts"] == 0
    assert pipeline_module._last_successful_sync_finished_at is None


@pytest.mark.asyncio
async def test_batch_auth_cooldown_is_scoped_to_active_account():
    sync_mock = AsyncMock(return_value=SyncResult(account_id="active-1", account_synced=True))
    p1, p2, p3 = _active_account_patches(sync_mock)

    def check(account_id: str = ""):
        assert account_id == "active-1"
        return None

    with (
        p1,
        p2,
        p3,
        patch(
            "backend.services.xhs_risk_gate.check_sync_auth_cooldown",
            side_effect=check,
        ),
    ):
        result = await sync_all_active_accounts(run_creative_analysis=False)

    assert result["ok"] is True
    assert sync_mock.await_count == 1


@pytest.mark.asyncio
async def test_auth_cooldown_does_not_consume_scheduled_light_streak():
    sync_mock = AsyncMock(return_value=SyncResult(account_id="active-1", account_synced=True))
    p1, p2, p3 = _active_account_patches(sync_mock)
    blocked = SimpleNamespace(
        retry_after_seconds=120,
        message="auth cooldown",
        risk_code="AUTH_EXPIRED",
    )
    pipeline_module._scheduled_light_streak = 0

    with (
        p1,
        p2,
        p3,
        patch(
            "backend.services.xhs_risk_gate.check_sync_auth_cooldown",
            return_value=blocked,
        ),
    ):
        result = await sync_all_active_accounts(
            prefer_light=True,
            run_creative_analysis=False,
        )

    assert result["status"] == "cooldown"
    assert result["active_accounts"] == 1
    assert sync_mock.await_count == 0
    assert pipeline_module._scheduled_light_streak == 0


@pytest.mark.asyncio
async def test_fresh_scheduled_batch_does_not_consume_light_streak():
    sync_mock = AsyncMock(return_value=SyncResult(account_id="active-1", account_synced=True))
    p1, p2, p3 = _active_account_patches(sync_mock)

    with (
        p1,
        p2,
        p3,
        patch(
            "backend.services.xhs_risk_gate.check_sync_auth_cooldown",
            return_value=None,
        ),
        patch.object(
            pipeline_module,
            "_account_freshness_skip",
            new=AsyncMock(return_value=(True, 300)),
        ),
    ):
        result = await sync_all_active_accounts(
            prefer_light=True,
            run_creative_analysis=False,
        )

    assert result["ok"] is True
    assert result["succeeded"] == 1
    assert sync_mock.await_count == 0
    assert pipeline_module._scheduled_light_streak == 0
    assert pipeline_module._last_successful_sync_finished_at is None


@pytest.mark.asyncio
async def test_failed_scheduled_sync_does_not_advance_light_streak(monkeypatch):
    sync_mock = AsyncMock(
        return_value=SyncResult(account_id="active-1", error="temporary fetch failure")
    )
    p1, p2, p3 = _active_account_patches(sync_mock)
    monkeypatch.setenv("CREATOR_STATS_DEEP_EVERY_N_RUNS", "5")

    with (
        p1,
        p2,
        p3,
        patch(
            "backend.services.xhs_risk_gate.check_sync_auth_cooldown",
            return_value=None,
        ),
    ):
        result = await sync_all_active_accounts(
            prefer_light=True,
            run_creative_analysis=False,
        )

    assert result["ok"] is False
    assert result["failed"] == 1
    assert pipeline_module._scheduled_light_streak == 0


@pytest.mark.asyncio
async def test_failed_scheduled_sync_restores_existing_light_streak(monkeypatch):
    """A failed run must not turn an existing cadence count into a new one."""
    sync_mock = AsyncMock(
        return_value=SyncResult(account_id="active-1", error="temporary fetch failure")
    )
    p1, p2, p3 = _active_account_patches(sync_mock)
    monkeypatch.setenv("CREATOR_STATS_DEEP_EVERY_N_RUNS", "5")
    pipeline_module._scheduled_light_streak = 2

    with (
        p1,
        p2,
        p3,
        patch(
            "backend.services.xhs_risk_gate.check_sync_auth_cooldown",
            return_value=None,
        ),
    ):
        result = await sync_all_active_accounts(
            prefer_light=True,
            run_creative_analysis=False,
        )

    assert result["ok"] is False
    assert pipeline_module._scheduled_light_streak == 2
    assert sync_mock.await_args.kwargs["force_light"] is True


def _active_account_patches(sync_mock: AsyncMock):
    return (
        patch(
            "backend.db.accounts.get_active_account",
            new_callable=AsyncMock,
            return_value=SimpleNamespace(id="active-1"),
        ),
        patch(
            "backend.db.accounts.get_account_cdp_endpoint",
            new_callable=AsyncMock,
            return_value="http://127.0.0.1:9001",
        ),
        patch(
            "backend.services.creator_stats.pipeline.sync_account_stats",
            new=sync_mock,
        ),
    )


@pytest.mark.asyncio
async def test_batch_sync_cooldown_skips_second_run_within_window():
    """成功同步后冷却期内再次触发 → status=cooldown，不再爬取。"""
    sync_mock = AsyncMock(return_value=SyncResult(account_id="active-1", account_synced=True))
    p1, p2, p3 = _active_account_patches(sync_mock)
    with p1, p2, p3:
        first = await sync_all_active_accounts(run_creative_analysis=False)
        second = await sync_all_active_accounts(run_creative_analysis=False)

    assert first["ok"] is True
    assert second["ok"] is False
    assert second["status"] == "cooldown"
    assert second["retry_after_seconds"] > 0
    # 第二次没有触发任何账号爬取。
    assert sync_mock.await_count == 1


@pytest.mark.asyncio
async def test_batch_sync_cooldown_disabled_when_zero(monkeypatch):
    """CREATOR_STATS_SYNC_COOLDOWN_MINUTES=0 关闭冷却，连续触发都执行。"""
    monkeypatch.setenv("CREATOR_STATS_SYNC_COOLDOWN_MINUTES", "0")
    sync_mock = AsyncMock(return_value=SyncResult(account_id="active-1", account_synced=True))
    p1, p2, p3 = _active_account_patches(sync_mock)
    with p1, p2, p3:
        first = await sync_all_active_accounts(run_creative_analysis=False)
        second = await sync_all_active_accounts(run_creative_analysis=False)

    assert first["ok"] is True
    assert second["ok"] is True
    assert sync_mock.await_count == 2


def test_scheduled_light_default_stays_list_only_without_deep_cadence(monkeypatch):
    monkeypatch.delenv("CREATOR_STATS_DEEP_EVERY_N_RUNS", raising=False)
    pipeline_module._scheduled_light_streak = 0

    assert pipeline_module._resolve_force_light(prefer_light=True) is True
    assert pipeline_module._scheduled_light_streak == 0


def test_scheduled_light_streak_allows_deep_run_only_when_due(monkeypatch):
    monkeypatch.setenv("CREATOR_STATS_DEEP_EVERY_N_RUNS", "2")
    monkeypatch.setattr(pipeline_module.random, "random", lambda: 0.1)
    pipeline_module._scheduled_light_streak = 0

    assert pipeline_module._resolve_force_light(prefer_light=True) is True
    assert pipeline_module._scheduled_light_streak == 1
    # 0.1 < 0.4 means the due run takes the 40% deep-enrichment branch.
    assert pipeline_module._resolve_force_light(prefer_light=True) is False
    assert pipeline_module._scheduled_light_streak == 0
    assert pipeline_module._resolve_force_light(prefer_light=True) is True


def test_scheduled_force_light_switch_is_respected(monkeypatch):
    monkeypatch.setenv("CREATOR_STATS_SCHEDULED_FORCE_LIGHT", "0")
    pipeline_module._scheduled_light_streak = 0

    assert pipeline_module._resolve_force_light(prefer_light=None) is False
    assert pipeline_module._scheduled_light_streak == 0


def test_batch_sync_endpoint_returns_atomic_batch_summary():
    app = _app()
    client = TestClient(app)
    summary = {
        "ok": True,
        "status": "completed",
        "active_accounts": 1,
        "succeeded": 1,
        "failed": 0,
        "results": [],
    }
    with (
        patch(
            "backend.services.creator_stats.pipeline.sync_all_active_accounts",
            new_callable=AsyncMock,
            return_value=summary,
        ) as sync_all,
        grant_test_user(app),
    ):
        response = client.post(
            "/api/analytics/creator-stats/sync-all",
            json={"period": "7d", "analyze": False},
        )

    assert response.status_code == 200
    assert response.json()["data"] == summary
    sync_all.assert_awaited_once_with(
        store=None,
        period="7d",
        run_creative_analysis=False,
        prefer_light=False,
        skip_freshness_check=True,
    )


@pytest.mark.asyncio
async def test_fixture_service_path_twice_is_consistent():
    r1 = await sync_from_fixture("api_twice")
    r2 = await sync_from_fixture("api_twice")
    assert r1.notes_imported == 5
    assert r1.notes_deleted == 0
    assert r2.notes_updated == 5
    assert r2.notes_deleted == 0


@pytest.mark.asyncio
async def test_sync_from_fixture_deletes_stale_local_notes():
    """Full import path must surface notes_deleted and drop orphan local rows."""
    await upsert_bundle(
        AccountStatsOverview(account_id="api_prune", note_count=1),
        [
            NoteStats(
                note_id="orphan-local",
                account_id="api_prune",
                title="deleted on creator center",
                views=9,
            )
        ],
    )
    result = await sync_from_fixture("api_prune", run_creative_analysis=False)
    assert result.error is None
    assert result.account_synced is True
    assert result.notes_imported == 5
    assert result.notes_deleted == 1
    note_ids = {n.note_id for n in await list_note_stats("api_prune")}
    assert "orphan-local" not in note_ids
    assert len(note_ids) == 5


@pytest.mark.asyncio
async def test_get_creator_stats_after_fixture_service_import():
    await sync_from_fixture("api_get")
    app = _app()
    client = TestClient(app)
    with grant_test_user(app):
        resp = client.get("/api/analytics/creator-stats/api_get")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["account"]["views"] == 128400
    assert data["account"]["creator_user_id"] == "creator_fixture_001"
    assert data["account"]["creator_name"] == "温柔育儿笔记"
    assert data["account"]["red_id"] == "gentle_parenting"
    assert data["account"]["avatar_url"] == "https://example.com/avatar.jpg"
    assert data["account"]["bio"] == "记录轻松、可靠的育儿日常"
    assert data["account"]["creator_role"] == "creator"
    assert data["account"]["zone"] == "上海"
    assert "phone" not in data["account"]
    assert "permissions" not in data["account"]
    assert "real_name_verified" not in data["account"]
    assert data["total"] == 5
    assert data["audience_analysis"]["coverage"] == {
        "sources": False,
        "periods": False,
        "profile": False,
        "notes_with_view_sources": 0,
    }
    ids = {n["note_id"] for n in data["notes"]}
    assert "note_heal_001" in ids
    note = next(n for n in data["notes"] if n["note_id"] == "note_heal_001")
    assert note["likes"] == 3800
    assert note["views"] == 42000


@pytest.mark.asyncio
async def test_get_creator_stats_total_ignores_limit():
    """total must be full note count even when page limit < total."""
    await sync_from_fixture("api_limit")
    app = _app()
    client = TestClient(app)
    with grant_test_user(app):
        resp = client.get("/api/analytics/creator-stats/api_limit?limit=2")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert len(data["notes"]) == 2
    assert data["total"] == 5
    assert data["limit"] == 2
    assert data["snapshot_id"].startswith("snapshot:")
    assert data["engagement_rate_unit"] == "fraction"


@pytest.mark.asyncio
async def test_get_creator_stats_evergreen_switch(monkeypatch):
    """Ledger #47: the revival report is opt-in and adds no key when off."""
    await sync_from_fixture("api_evergreen")
    app = _app()
    client = TestClient(app)

    with grant_test_user(app):
        off = client.get("/api/analytics/creator-stats/api_evergreen")
        monkeypatch.setenv("XHS_EVERGREEN_REVIVAL", "1")
        on = client.get("/api/analytics/creator-stats/api_evergreen")

    assert off.status_code == on.status_code == 200
    assert "evergreen" not in off.json()["data"]
    evergreen = on.json()["data"]["evergreen"]
    assert evergreen["checked"] is True
    assert evergreen["scanned"] == len(on.json()["data"]["notes"])


@pytest.mark.asyncio
async def test_suggestions_endpoint_each_mode():
    await sync_from_fixture("api_sug")
    app = _app()
    client = TestClient(app)
    for mode in ("trend", "brief", "free"):
        with grant_test_user(app):
            resp = client.get(f"/api/analytics/creator-stats/api_sug/suggestions?mode={mode}")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["mode"] == mode
        assert data["count"] > 0
        assert data["cold_start"] is False
        assert any("示例模式" not in s["advice"] for s in data["suggestions"])


@pytest.mark.asyncio
async def test_free_mode_suggestions_route():
    await sync_from_fixture("api_free")
    app = _app()
    client = TestClient(app)
    with grant_test_user(app):
        resp = client.get("/api/free/suggestions/api_free")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["mode"] == "free"
    assert data["count"] > 0
    assert data["cold_start"] is False


def test_cold_start_suggestions_endpoint():
    app = _app()
    client = TestClient(app)
    with grant_test_user(app):
        resp = client.get("/api/analytics/creator-stats/no_data_yet/suggestions?mode=trend")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["cold_start"] is True
    assert data["count"] > 0


@pytest.mark.asyncio
async def test_analytics_reader_reads_imported_note():
    await sync_account_stats("tool_acc", dry_run=True)
    # LangChain @tool wraps coroutine — call .ainvoke or underlying func
    result = await analytics_tools.analytics_reader.ainvoke(
        {"post_id": "note_heal_001", "account_id": "tool_acc"}
    )
    assert result["views"] == 42000
    assert result["likes"] == 3800
    assert result["source"] == "fixture" or result["source"] == "creator_statistics"


@pytest.mark.asyncio
async def test_pattern_detector_not_placeholder_when_data_exists():
    await sync_account_stats("tool_pat", dry_run=True)
    patterns = await analytics_tools.pattern_detector.ainvoke(
        {"time_range": "30d", "account_id": "tool_pat"}
    )
    assert patterns
    assert patterns[0]["pattern"] != "示例模式"
    assert "evidence" in patterns[0]


@pytest.mark.asyncio
async def test_report_generator_includes_fixture_metrics():
    await sync_account_stats("tool_rep", dry_run=True)
    report = await analytics_tools.report_generator.ainvoke(
        {"account_id": "tool_rep", "period": "weekly"}
    )
    assert "tool_rep" in report
    assert "导入笔记" in report
    assert "5" in report
    # Durable style DNA deposited on import should surface in report
    assert "风格DNA" in report or "治愈" in report


@pytest.mark.asyncio
async def test_analytics_reader_strips_account_id_whitespace():
    await sync_account_stats("tool_strip", dry_run=True)
    result = await analytics_tools.analytics_reader.ainvoke(
        {"post_id": "note_heal_001", "account_id": " tool_strip "}
    )
    assert result["views"] == 42000
    assert result.get("source") != "unavailable"


@pytest.mark.asyncio
async def test_free_suggestions_after_import_not_cold_start():
    await sync_account_stats("free_sug_acc", dry_run=True)
    app = _app()
    client = TestClient(app)
    with grant_test_user(app):
        resp = client.get("/api/free/suggestions/free_sug_acc")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["count"] > 0
    assert data.get("cold_start") is False
    assert data["mode"] == "free"


@pytest.mark.asyncio
async def test_get_creator_stats_boost_advisor_switch(monkeypatch):
    """Ledger #72: the boost advisor is opt-in and data-gated."""
    await sync_from_fixture("api_boost")
    app = _app()
    client = TestClient(app)

    with grant_test_user(app):
        off = client.get("/api/analytics/creator-stats/api_boost")
        monkeypatch.setenv("XHS_BOOST_ADVISOR", "1")
        on = client.get("/api/analytics/creator-stats/api_boost")

    assert off.status_code == on.status_code == 200
    assert "boost_advisor" not in off.json()["data"]
    advisor = on.json()["data"]["boost_advisor"]
    assert advisor["checked"] is True
    assert "available" in advisor
