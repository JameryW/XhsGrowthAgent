"""Tests for PersonalIdentity/ChannelBinding attribution at workflow start (M12)."""

from __future__ import annotations

import contextlib
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.store.memory import InMemoryStore

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import _runner
from backend.api.routes.workflow import router as workflow_router
from backend.db import personal_identity as pi_db

_NICHE_PATH = "backend.services.niche_resolver.resolve_account_niche"
_GRAPH_INPUT_ARG = 3


def _client(graph: Any) -> TestClient:
    app = FastAPI()
    app.include_router(workflow_router, prefix="/api/workflow")
    app.state.graph = graph
    app.middleware("http")(error_handler_middleware)

    async def _user() -> dict[str, str]:
        return {"id": "user-test", "username": "tester"}

    app.dependency_overrides[get_current_user] = _user
    return TestClient(app)


def _graph() -> MagicMock:
    graph = MagicMock()
    graph.store = InMemoryStore()
    graph.aupdate_state = AsyncMock()
    return graph


@contextlib.contextmanager
def _start_env(run_mock: AsyncMock, upsert_mock: AsyncMock):
    niche_res = MagicMock()
    niche_res.niche = "AI"
    niche_res.to_dict = MagicMock(return_value={"source": "inferred"})
    with (
        patch(
            "backend.api.routes._wf_application.resolve_required_account_id",
            new_callable=AsyncMock,
            return_value="acc-1",
        ),
        patch(
            "backend.api.routes._wf_application.require_owned_account",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch("backend.api.routes._wf_application.is_pool_ready", return_value=False),
        patch("backend.api.routes._wf_application._db_upsert", upsert_mock),
        patch("backend.api.routes._runner._run_graph_and_persist", run_mock),
        patch(_NICHE_PATH, new_callable=AsyncMock, return_value=niche_res),
    ):
        yield


def _post_start(payload: dict[str, Any] | None = None):
    graph = _graph()
    run_mock = AsyncMock(return_value={})
    upsert_mock = AsyncMock(return_value=None)
    with _start_env(run_mock, upsert_mock):
        try:
            resp = _client(graph).post(
                "/api/workflow/start",
                json={"account_id": "acc-1", "workflow_mode": "trend", **(payload or {})},
            )
        finally:
            _runner._background_tasks.clear()
    return resp, run_mock


async def test_start_injects_person_and_xhs_channel_binding_into_initial_state() -> None:
    pi_db._reset_memory_store()
    resp, run_mock = _post_start()
    assert resp.status_code == 200, resp.text
    state = run_mock.await_args.args[_GRAPH_INPUT_ARG]

    identity = await pi_db.get_personal_identity_by_owner("user-test")
    assert identity is not None
    bindings = await pi_db.list_channel_bindings(identity.person_id, owner_user_id="user-test")
    assert len(bindings) == 1
    binding = bindings[0]
    assert binding.platform == "xhs"
    assert binding.account_ref == "acc-1"
    assert state["person_id"] == identity.person_id
    assert state["channel_ids"] == [binding.channel_id]

    # Starting again is idempotent: same person + same channel binding id.
    second_resp, second_run = _post_start()
    assert second_resp.status_code == 200, second_resp.text
    second_state = second_run.await_args.args[_GRAPH_INPUT_ARG]
    assert second_state["person_id"] == identity.person_id
    assert second_state["channel_ids"] == [binding.channel_id]
    assert (
        len(await pi_db.list_channel_bindings(identity.person_id, owner_user_id="user-test")) == 1
    )


async def test_start_reuses_existing_xhs_channel_binding() -> None:
    pi_db._reset_memory_store()
    identity = await pi_db.ensure_personal_identity_for_owner("user-test")
    existing = await pi_db.bind_channel(
        identity.person_id,
        "user-test",
        platform="xhs",
        account_ref="acc-1",
        display_name="Main XHS",
    )
    resp, run_mock = _post_start()
    assert resp.status_code == 200, resp.text
    state = run_mock.await_args.args[_GRAPH_INPUT_ARG]
    assert state["person_id"] == identity.person_id
    assert state["channel_ids"] == [existing.channel_id]


async def test_start_falls_back_to_legacy_state_when_subject_resolution_fails() -> None:
    pi_db._reset_memory_store()
    with patch(
        "backend.db.personal_identity.ensure_personal_identity_for_owner",
        new_callable=AsyncMock,
        side_effect=RuntimeError("personal store unavailable"),
    ):
        resp, run_mock = _post_start()
    assert resp.status_code == 200, resp.text
    state = run_mock.await_args.args[_GRAPH_INPUT_ARG]
    assert "person_id" not in state
    assert "channel_ids" not in state
    assert state["phase"] == "scouting"
