"""GET /api/workflow/artifacts/{thread_id} — raw artifact drill-down (ledger #107)."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.store.memory import InMemoryStore

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes.workflow import router
from backend.db.accounts import AccountRow
from backend.db.workflows import WorkflowRow
from backend.state.artifacts import put_artifact

_OWNERSHIP = (
    patch(
        "backend.db.workflows.get_workflow",
        AsyncMock(return_value=WorkflowRow(thread_id="t1", account_id="acc1")),
    ),
    patch(
        "backend.api.account_scope.get_account",
        AsyncMock(
            return_value=AccountRow(id="acc1", name="acc1", is_active=True, owner_user_id="u1")
        ),
    ),
)


def _client(store: InMemoryStore) -> TestClient:
    graph = AsyncMock()
    graph.store = store
    app = FastAPI()
    app.include_router(router, prefix="/api/workflow")
    app.state.graph = graph
    app.middleware("http")(error_handler_middleware)

    async def _user() -> dict[str, str]:
        return {"id": "u1", "username": "tester"}

    app.dependency_overrides[get_current_user] = _user
    return TestClient(app)


def test_returns_the_artifact_body() -> None:
    store = InMemoryStore()
    ref = asyncio.run(put_artifact(store, "t1", "copy_content", {"title": "标题"}))
    assert ref is not None

    with _OWNERSHIP[0], _OWNERSHIP[1]:
        response = _client(store).get("/api/workflow/artifacts/t1", params={"ref": ref["ref"]})

    assert response.status_code == 200
    assert response.json()["data"]["body"] == {"title": "标题"}
    assert response.json()["data"]["ref"] == ref["ref"]


def test_malformed_ref_is_rejected() -> None:
    with _OWNERSHIP[0], _OWNERSHIP[1]:
        response = _client(InMemoryStore()).get(
            "/api/workflow/artifacts/t1", params={"ref": "not-a-ref"}
        )

    assert response.status_code in (400, 422)


def test_missing_artifact_is_not_found() -> None:
    with _OWNERSHIP[0], _OWNERSHIP[1]:
        response = _client(InMemoryStore()).get(
            "/api/workflow/artifacts/t1", params={"ref": "artifact://copy_content/missing"}
        )

    assert response.status_code == 404
