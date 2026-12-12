"""Tests for POST /api/workflow/publish-retry/{thread_id}.

Locks the eligibility guards (no content / already published / active workflow /
not found) and the background retry write-back (aupdate_state + _db_upsert + events).
"""

from __future__ import annotations

import asyncio
import inspect
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.routes.workflow import router
from backend.services.rewind_guard import RewindVerdict
from backend.state.enums import WorkflowPhase

_RUN_PUBLISH = "backend.api.routes._wf_actions.execute_mainline_publish"
_DB_UPSERT = "backend.api.routes._wf_actions._db_upsert"
_EVENT_BUS = "backend.api.routes._wf_actions.EventBusService"


def _make_graph(values: dict, store=None):
    """A fake compiled graph: aget_state returns a snapshot with .values."""
    graph = MagicMock()
    graph.store = store if store is not None else MagicMock(name="store")
    snapshot = MagicMock()
    snapshot.values = values
    snapshot.next = ()
    snapshot.tasks = ()
    graph.aget_state = AsyncMock(return_value=snapshot)
    graph.aupdate_state = AsyncMock()
    return graph, snapshot


def _values(**overrides) -> dict:
    base = {
        "session_id": "s1",
        "account_id": "acc1",
        "copy_content": {"selected_title": "t", "body_text": "b"},
        "publish_result": {"status": "failed", "post_id": ""},
    }
    base.update(overrides)
    return base


def _capturing_create_task(captured: list[Any]):
    """A ``create_task`` stand-in that records every coroutine handed to it.

    The retry body it receives is driven by the test.  The lease heartbeat
    started *inside* that body is captured too, but this stand-in never
    schedules it — so it has to be closed afterwards (see
    :func:`_drive_and_close`) instead of being left for the garbage collector
    to warn about.
    """

    def fake_create_task(coro, **kw):
        captured.append(coro)
        task = MagicMock()
        task.add_done_callback = MagicMock()
        task.get_name = lambda: kw.get("name", "")
        return task

    return fake_create_task


def _drive_and_close(captured: list[Any]) -> None:
    """Run the captured retry body, then close every coroutine still open."""
    assert captured, "the endpoint must schedule exactly one retry task"
    body, *_ = captured
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(body)
    finally:
        loop.close()
        # The heartbeat coroutine was created but never scheduled by the fake,
        # so closing it is what keeps "never awaited" out of the test output.
        for coro in captured:
            if inspect.iscoroutine(coro):
                coro.close()


@pytest.fixture
def app_and_client():
    graph, _ = _make_graph(_values())
    app = FastAPI()
    app.include_router(router, prefix="/api/workflow")
    app.state.graph = graph
    # Mount the same APIError→envelope middleware the real app uses, so
    # WorkflowNotFoundError surfaces as a JSON error body, not a raised exc.
    from backend.api.middleware import error_handler_middleware

    app.middleware("http")(error_handler_middleware)

    # Private routes require an authenticated user; thread ownership is
    # checked via account_scope → patch the DB lookups (no DB in tests).
    from backend.api.deps import get_current_user
    from backend.db.accounts import AccountRow
    from backend.db.workflows import WorkflowRow

    async def _user() -> dict[str, str]:
        return {"id": "user-test", "username": "tester"}

    app.dependency_overrides[get_current_user] = _user
    owned = AccountRow(id="acc1", name="acc1", is_active=True, owner_user_id="user-test")
    with (
        patch("backend.api.account_scope.get_account", AsyncMock(return_value=owned)),
        patch(
            "backend.db.workflows.get_workflow",
            AsyncMock(return_value=WorkflowRow(thread_id="t", account_id="acc1")),
        ),
    ):
        yield app, TestClient(app), graph


def test_returns_retrying_and_schedules_task(app_and_client):
    """Eligible failed-publish workflow → status=retrying + background task scheduled.

    The background task's write-back is covered by run_publish unit tests + the
    aupdate_state call shape asserted here via a patched create_task that returns
    a fake task whose body we drive.
    """
    app, client, graph = app_and_client
    pr = {"post_id": "p1", "post_url": "u", "status": "published", "published_at": "now"}

    captured_coro: list[Any] = []

    with (
        patch(_RUN_PUBLISH, new_callable=AsyncMock, return_value={"publish_result": pr}),
        patch(_DB_UPSERT, new_callable=AsyncMock),
        patch(_EVENT_BUS) as mock_bus_cls,
        patch(
            "backend.api.routes._wf_actions.asyncio.create_task",
            side_effect=_capturing_create_task(captured_coro),
        ),
    ):
        mock_bus_cls.get_instance.return_value = MagicMock()
        resp = client.post("/api/workflow/publish-retry/thr1")
        body = resp.json()["data"]
        assert body["status"] == "retrying"
        # Drive the captured coroutine body to completion WITHIN the patch scope
        _drive_and_close(captured_coro)

    graph.aupdate_state.assert_awaited()
    # aupdate_state(config, {updates...}, as_node=...) — updates is positional arg[1]
    assert graph.aupdate_state.call_args.args[1]["publish_result"] == pr


def test_confirmed_effect_record_blocks_replay_before_scheduling(app_and_client):
    """A stale state.publish_result cannot override a confirmed effect ledger."""
    app, client, graph = app_and_client
    verdict = RewindVerdict(
        blocked=True,
        reason="prior_publish_confirmed",
        message="幂等账本显示已发布",
        evidence={"publish_id": "p1", "status": "confirmed"},
    )

    with (
        patch(
            "backend.api.routes._wf_actions.evaluate_publish_rewind",
            AsyncMock(return_value=verdict),
        ),
        patch("backend.api.routes._wf_actions.asyncio.create_task") as create,
    ):
        resp = client.post("/api/workflow/publish-retry/thr1")

    data = resp.json()["data"]
    assert data["status"] == "skipped"
    assert data["reason"] == "prior_publish_confirmed"
    assert data["evidence"]["publish_id"] == "p1"
    create.assert_not_called()


def test_publish_success_without_post_id_marks_completed(app_and_client):
    """Real XHS publish redirects to success page with no post_id (regex miss).
    Status=published must still mark workflow completed, not error.
    """
    app, client, graph = app_and_client
    # post_id="" but status="published" — the real-world success shape
    pr = {
        "post_id": "",
        "post_url": "https://creator.xiaohongshu.com/publish/success",
        "status": "published",
    }
    captured: list[Any] = []

    with (
        patch(_RUN_PUBLISH, new_callable=AsyncMock, return_value={"publish_result": pr}),
        patch(_DB_UPSERT, new_callable=AsyncMock) as mock_db,
        patch(_EVENT_BUS) as mock_bus_cls,
        patch(
            "backend.api.routes._wf_actions.asyncio.create_task",
            side_effect=_capturing_create_task(captured),
        ),
    ):
        mock_bus_cls.get_instance.return_value = MagicMock()
        client.post("/api/workflow/publish-retry/thr1")
        _drive_and_close(captured)

    # status="published" → db_upsert called with status="completed", error=None
    call = mock_db.await_args
    assert call.kwargs["status"] == "completed"
    assert call.kwargs["error"] is None
    updates = graph.aupdate_state.call_args.args[1]
    assert updates["phase"] == WorkflowPhase.COMPLETED
    assert updates["error"] is None


def test_failed_retry_writes_terminal_error_state(app_and_client):
    """A failed retry must leave phase=error + error message.

    Without a terminal phase the graph keeps the next node scheduled by
    ``aupdate_state(as_node=...)`` while the retry task has already exited, so
    /status derived stale/orphan even though the DB row said error (observed on
    a real failed retry: publish_result failed, status=stale).
    """
    app, client, graph = app_and_client
    pr = {
        "post_id": "",
        "status": "failed",
        "error": "账号已停用",
        "error_type": "account_inactive",
    }
    captured: list[Any] = []

    with (
        patch(_RUN_PUBLISH, new_callable=AsyncMock, return_value={"publish_result": pr}),
        patch(_DB_UPSERT, new_callable=AsyncMock) as mock_db,
        patch(_EVENT_BUS) as mock_bus_cls,
        patch(
            "backend.api.routes._wf_actions.asyncio.create_task",
            side_effect=_capturing_create_task(captured),
        ),
    ):
        mock_bus_cls.get_instance.return_value = MagicMock()
        client.post("/api/workflow/publish-retry/thr1")
        _drive_and_close(captured)

    updates = graph.aupdate_state.call_args.args[1]
    assert updates["phase"] == WorkflowPhase.ERROR
    assert updates["error"] == "账号已停用"
    call = mock_db.await_args
    assert call.kwargs["status"] == "error"
    assert call.kwargs["phase"] == WorkflowPhase.ERROR.value
    assert call.kwargs["error"] == "账号已停用"


def test_retry_accepts_empty_body_with_json_content_type(app_and_client):
    """POST with Content-Type: application/json and no body must not 500.

    Regression: request.json() raised JSONDecodeError for the empty body, so
    the endpoint answered 500 instead of scheduling the retry.
    """
    app, client, graph = app_and_client
    pr = {"post_id": "p1", "post_url": "u", "status": "failed", "error": "x"}
    captured: list[Any] = []

    with (
        patch(_RUN_PUBLISH, new_callable=AsyncMock, return_value={"publish_result": pr}),
        patch(_DB_UPSERT, new_callable=AsyncMock),
        patch(_EVENT_BUS) as mock_bus_cls,
        patch(
            "backend.api.routes._wf_actions.asyncio.create_task",
            side_effect=_capturing_create_task(captured),
        ),
    ):
        mock_bus_cls.get_instance.return_value = MagicMock()
        resp = client.post(
            "/api/workflow/publish-retry/thr1",
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["data"]["status"] == "retrying"
        _drive_and_close(captured)


def test_rejects_already_published(app_and_client):
    """publish_result.status=published → skipped, no retry task spawned."""
    app, client, graph = app_and_client
    graph.aget_state.return_value.values = _values(
        publish_result={"status": "published", "post_id": "p1"}
    )

    with (
        patch(_RUN_PUBLISH, new_callable=AsyncMock) as mock_rp,
        patch(_DB_UPSERT, new_callable=AsyncMock),
    ):
        resp = client.post("/api/workflow/publish-retry/thr1")

    body = resp.json()["data"]
    assert body["status"] == "skipped"
    assert "已发布" in body["message"] or "重复" in body["message"]
    mock_rp.assert_not_awaited()


def test_rejects_no_content(app_and_client):
    """No copy_content → skipped, no retry."""
    app, client, graph = app_and_client
    graph.aget_state.return_value.values = _values(copy_content={})

    with (
        patch(_RUN_PUBLISH, new_callable=AsyncMock) as mock_rp,
        patch(_DB_UPSERT, new_callable=AsyncMock),
    ):
        resp = client.post("/api/workflow/publish-retry/thr1")

    body = resp.json()["data"]
    assert body["status"] == "skipped"
    mock_rp.assert_not_awaited()


def test_rejects_when_active(app_and_client):
    """Workflow currently running (background task active) → skipped."""
    app, client, graph = app_and_client
    # Plant an active (non-done) task in the registry
    from backend.api.routes import _runner

    fake_task = MagicMock()
    fake_task.done.return_value = False
    _runner._background_tasks["thr1"] = fake_task
    try:
        with (
            patch(_RUN_PUBLISH, new_callable=AsyncMock) as mock_rp,
            patch(_DB_UPSERT, new_callable=AsyncMock),
        ):
            resp = client.post("/api/workflow/publish-retry/thr1")
    finally:
        _runner._background_tasks.pop("thr1", None)

    body = resp.json()["data"]
    assert body["status"] == "skipped"
    mock_rp.assert_not_awaited()


def test_not_found_when_no_state(app_and_client):
    """Empty state (no session_id) → WorkflowNotFoundError (404-ish)."""
    app, client, graph = app_and_client
    graph.aget_state.return_value.values = {}

    with patch(_RUN_PUBLISH, new_callable=AsyncMock):
        resp = client.post("/api/workflow/publish-retry/thr1")

    # WorkflowNotFoundError → error envelope (not success)
    body = resp.json()
    assert body["success"] is False


def test_forced_retry_clears_force_publish_in_checkpoint(app_and_client):
    """P0-W4 (F3) stickiness: the forced retry must hand back cleared
    publish_options so the NEXT publish on this thread is guarded again —
    force_publish is one-shot, not a thread-level permanent bypass."""
    app, client, graph = app_and_client
    pr = {"post_id": "p1", "post_url": "u", "status": "published"}
    run_result = {
        "publish_result": pr,
        "publish_options": {"dry_run": False, "account_id": "acc1", "force_publish": False},
    }
    captured: list[Any] = []

    with (
        patch(_RUN_PUBLISH, new_callable=AsyncMock, return_value=run_result),
        patch(_DB_UPSERT, new_callable=AsyncMock),
        patch(_EVENT_BUS) as mock_bus_cls,
        patch(
            "backend.api.routes._wf_actions.asyncio.create_task",
            side_effect=_capturing_create_task(captured),
        ),
    ):
        mock_bus_cls.get_instance.return_value = MagicMock()
        client.post("/api/workflow/publish-retry/thr1", json={"force": True})
        _drive_and_close(captured)

    updates = graph.aupdate_state.await_args.args[1]
    assert updates["publish_options"]["force_publish"] is False


def test_unknown_publish_without_force_is_refused(app_and_client):
    """P0-W4: an "unknown" publish result cannot be blind-retried — the endpoint
    refuses until reconciliation or an explicit force=true arrives."""
    app, client, graph = app_and_client
    graph.aget_state.return_value.values = _values(publish_result={"status": "unknown"})

    with (
        patch(_RUN_PUBLISH, new_callable=AsyncMock) as mock_rp,
        patch(
            "backend.api.routes._wf_actions.reconcile_unknown_publish",
            new_callable=AsyncMock,
            return_value={"status": "uncertain"},
        ),
    ):
        resp = client.post("/api/workflow/publish-retry/thr1", json={})

    body = resp.json()["data"]
    assert body["status"] == "requires_force"
    assert "force" in body["message"]
    mock_rp.assert_not_awaited()
    # 票 5am: requires_force must not sync publish_result to published
    graph.aupdate_state.assert_not_awaited()


def test_reconciled_syncs_publish_result_to_published(app_and_client):
    """票 5am: gate status=reconciled → aupdate_state publish_result.status=published
    with evidence / result_known, before returning the early success response."""
    app, client, graph = app_and_client
    evidence = {"source": "idempotency", "post_id": "note-42"}
    graph.aget_state.return_value.values = _values(
        publish_result={"status": "unknown", "error": "timeout", "post_id": ""}
    )

    with (
        patch(_RUN_PUBLISH, new_callable=AsyncMock) as mock_rp,
        patch(
            "backend.api.routes._wf_actions.reconcile_unknown_publish",
            new_callable=AsyncMock,
            return_value={"status": "published", "evidence": evidence},
        ),
    ):
        resp = client.post("/api/workflow/publish-retry/thr1", json={})

    body = resp.json()["data"]
    assert body["status"] == "reconciled"
    mock_rp.assert_not_awaited()
    graph.aupdate_state.assert_awaited()
    assert graph.aupdate_state.await_args.kwargs.get("as_node") == "orchestrator"
    updates = graph.aupdate_state.await_args.args[1]
    pr = updates["publish_result"]
    assert pr["status"] == "published"
    assert pr["result_known"] is True
    assert pr["post_id"] == "note-42"
    assert pr["reconcile_evidence"] == evidence
    # prior fields retained
    assert pr["error"] == "timeout"


def test_reconciled_publish_result_sync_failure_still_returns_gate(app_and_client):
    """票 5am: aupdate_state failure is best-effort — API still returns reconciled."""
    app, client, graph = app_and_client
    graph.aget_state.return_value.values = _values(publish_result={"status": "unknown"})
    graph.aupdate_state = AsyncMock(side_effect=RuntimeError("checkpoint write failed"))

    with (
        patch(_RUN_PUBLISH, new_callable=AsyncMock) as mock_rp,
        patch(
            "backend.api.routes._wf_actions.reconcile_unknown_publish",
            new_callable=AsyncMock,
            return_value={
                "status": "published",
                "evidence": {"source": "content_history"},
            },
        ),
    ):
        resp = client.post("/api/workflow/publish-retry/thr1", json={})

    body = resp.json()["data"]
    assert body["status"] == "reconciled"
    mock_rp.assert_not_awaited()
    assert resp.json()["success"] is True
