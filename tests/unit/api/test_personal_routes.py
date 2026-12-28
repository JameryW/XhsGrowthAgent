"""Unit tests for /api/personal routes and owner isolation (M0-1)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes import personal
from backend.db import personal_identity as pi


@pytest.fixture(autouse=True)
def _clean_store() -> None:
    pi._reset_memory_store()


def _make_client(user_id: str) -> TestClient:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    app.include_router(personal.router, prefix="/api/personal")
    app.dependency_overrides[get_current_user] = lambda: {
        "id": user_id,
        "username": user_id,
        "display_name": user_id.title(),
    }
    return TestClient(app)


def test_identity_and_channel_crud_with_cross_owner_404() -> None:
    alice = _make_client("alice")
    bob = _make_client("bob")

    resp = alice.get("/api/personal/identity")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["identity"]["owner_user_id"] == "alice"
    assert data["channels"] == []

    updated = alice.put(
        "/api/personal/identity",
        json={"display_name": "Alice W", "bio": "AI Product Builder", "primary_language": "zh-CN"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["display_name"] == "Alice W"

    created = alice.post(
        "/api/personal/channels",
        json={
            "platform": "own_site",
            "account_ref": "alice-blog",
            "display_name": "Alice Blog",
            "scopes": ["channel:write"],
        },
    )
    assert created.status_code == 200
    channel_id = created.json()["data"]["channel_id"]

    # Bob cannot modify or delete Alice's channel (404, no existence oracle).
    patch_resp = bob.patch(f"/api/personal/channels/{channel_id}", json={"display_name": "X"})
    assert patch_resp.status_code == 404
    assert bob.delete(f"/api/personal/channels/{channel_id}").status_code == 404

    patched = alice.patch(
        f"/api/personal/channels/{channel_id}",
        json={"display_name": "Alice Notes", "is_active": False},
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["display_name"] == "Alice Notes"
    assert patched.json()["data"]["is_active"] is False

    deleted = alice.delete(f"/api/personal/channels/{channel_id}")
    assert deleted.status_code == 200
    assert deleted.json()["data"]["deleted"] is True


def test_channel_config_redacts_secret_material_in_api_response() -> None:
    alice = _make_client("alice")
    created = alice.post(
        "/api/personal/channels",
        json={
            "platform": "x",
            "account_ref": "@alice",
            "display_name": "Alice on X",
            "config": {
                "access_token": "secret-user-token",
                "oauth2_access_token": "another-secret",
                "access_token_env": "X_OAUTH2_ACCESS_TOKEN",
                "export_dir": "/tmp/alice-x",
            },
        },
    )
    assert created.status_code == 200, created.text
    config = created.json()["data"]["config"]
    assert config["access_token"] == "***"
    assert config["oauth2_access_token"] == "***"
    assert config["access_token_env"] == "X_OAUTH2_ACCESS_TOKEN"
    assert config["export_dir"] == "/tmp/alice-x"

    listed = alice.get("/api/personal/channels")
    assert listed.status_code == 200
    assert listed.json()["data"][0]["config"]["access_token"] == "***"
