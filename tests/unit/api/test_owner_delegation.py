"""Tests for trusted service-token owner delegation (M15)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api import deps
from backend.api.auth import generate_token
from backend.api.errors import TokenInvalidError
from backend.api.middleware import error_handler_middleware
from backend.api.routes import captures as captures_routes
from backend.db import captures as cap_db
from backend.db import personal_identity as pi_db


def _auth(token: str) -> str:
    return f"Bearer {token}"


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XHS_SERVICE_TOKEN", "mesh-secret")
    cap_db._reset_memory_store()
    pi_db._reset_memory_store()


async def test_service_token_without_header_keeps_legacy_identity() -> None:
    user = await deps.get_current_user(_auth("mesh-secret"))
    assert user == {"id": "service:omp", "username": "omp-service", "service": True}
    assert deps.is_service_identity(user)


async def test_service_token_delegates_to_explicit_owner() -> None:
    user = await deps.get_current_user(_auth("mesh-secret"), "alice")
    assert user == {
        "id": "alice",
        "username": "alice",
        "service": True,
        "delegated_by": "service:omp",
    }
    # Delegated callers are scoped by normal ownership checks, not the service bypass.
    assert not deps.is_service_identity(user)
    optional = await deps.get_optional_user(_auth("mesh-secret"), "alice")
    assert optional == user


async def test_console_jwt_ignores_delegation_header() -> None:
    issued = generate_token("bob", "bob")
    user = await deps.get_current_user(_auth(issued.token), "alice")
    assert user == {"id": "bob", "username": "bob"}
    assert await deps.get_optional_user(_auth(issued.token), "alice") == user


@pytest.mark.parametrize(
    "bad_owner",
    ["service:omp", "service:other", "bad name", "line\nbreak", "x" * 129],
)
async def test_invalid_delegation_header_is_rejected(bad_owner: str) -> None:
    with pytest.raises(TokenInvalidError):
        await deps.get_current_user(_auth("mesh-secret"), bad_owner)
    with pytest.raises(TokenInvalidError):
        await deps.get_optional_user(_auth("mesh-secret"), bad_owner)


async def test_delegated_service_token_scopes_capture_routes_to_owner() -> None:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(captures_routes.router, prefix="/api/captures")
    client = TestClient(app)
    service_headers = {
        "Authorization": "Bearer mesh-secret",
        "X-XHS-Owner-User-Id": "alice",
    }

    created = client.post(
        "/api/captures",
        json={"content": "Captured via delegated omp TUI."},
        headers=service_headers,
    )
    assert created.status_code == 200
    data = created.json()["data"]
    assert data["owner_user_id"] == "alice"
    capture_id = data["capture_id"]

    # The capture is visible in Alice's inbox via normal owner-scoped reads.
    items = await cap_db.list_capture_items("alice", limit=10)
    assert [item.capture_id for item in items] == [capture_id]
    assert await cap_db.list_capture_items("service:omp", limit=10) == []

    # Delegating to Bob cannot see Alice's capture (404), while Bob's own capture
    # is stored under Bob's owner scope.
    bob_headers = {"Authorization": "Bearer mesh-secret", "X-XHS-Owner-User-Id": "bob"}
    assert client.get(f"/api/captures/{capture_id}", headers=bob_headers).status_code == 404
    bob_created = client.post(
        "/api/captures",
        json={"content": "Bob delegated capture."},
        headers=bob_headers,
    )
    assert bob_created.status_code == 200
    assert bob_created.json()["data"]["owner_user_id"] == "bob"

    # Without the delegation header the legacy service identity still applies.
    legacy = client.post(
        "/api/captures",
        json={"content": "Legacy service capture."},
        headers={"Authorization": "Bearer mesh-secret"},
    )
    assert legacy.status_code == 200
    assert legacy.json()["data"]["owner_user_id"] == "service:omp"
