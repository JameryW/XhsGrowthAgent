"""GET /api/memory/facts/{account_id} — read-only fact chain (ledger #100/#107)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.store.memory import InMemoryStore

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes.memory import router
from backend.services.memory_chain import FactRecord, save_fact_records

_OWNERSHIP = patch(
    "backend.api.routes.memory.require_owned_account",
    new_callable=AsyncMock,
)


def _client(store: InMemoryStore) -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api/memory")
    app.middleware("http")(error_handler_middleware)
    app.state.graph = SimpleNamespace(store=store)

    async def _user() -> dict[str, str]:
        return {"id": "u1", "username": "tester"}

    app.dependency_overrides[get_current_user] = _user
    return TestClient(app)


def _seed() -> InMemoryStore:
    store = InMemoryStore()
    facts = [
        FactRecord(
            "fact:old",
            "押金 300",
            raw_artifact_ref="artifact://copy_content/old",
            raw_artifact_thread_id="thread-1",
        ),
        FactRecord(
            "fact:new",
            "押金 500",
            supersedes="fact:old",
            raw_artifact_ref="artifact://copy_content/new",
            raw_artifact_thread_id="thread-1",
        ),
    ]
    import asyncio

    asyncio.run(save_fact_records(store, "acct", facts))
    return store


def test_returns_current_facts_reasoning_and_ownership() -> None:
    with _OWNERSHIP as own:
        response = _client(_seed()).get("/api/memory/facts/acct")

    assert response.status_code == 200
    data = response.json()["data"]
    assert [fact["fact_id"] for fact in data["facts"]] == ["fact:new"]
    assert data["facts"][0]["raw_artifact_ref"] == "artifact://copy_content/new"
    assert data["facts"][0]["raw_artifact_thread_id"] == "thread-1"
    assert data["reasoning"]["activated"] == ["fact:new"]
    assert data["reasoning"]["masked"] == ["fact:old"]
    assert "history" not in data
    own.assert_awaited_once_with("u1", "acct")


def test_history_is_opt_in() -> None:
    with _OWNERSHIP:
        response = _client(_seed()).get("/api/memory/facts/acct", params={"include_history": "1"})

    history = response.json()["data"]["history"]
    assert {item["fact_id"] for item in history} == {"fact:old", "fact:new"}


def test_empty_store_returns_empty_chain() -> None:
    with _OWNERSHIP:
        response = _client(InMemoryStore()).get("/api/memory/facts/acct")

    data = response.json()["data"]
    assert data["facts"] == []
    assert data["fact_count"] == 0
    assert data["reasoning"]["activated"] == []
    assert data["reasoning"]["masked"] == []
