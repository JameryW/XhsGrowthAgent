"""API route tests for MCP gateway, archive export, and graded erasure (M3)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.personal_growth_wiring import register_personal_growth_routes
from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import personal_identity as pi_db
from backend.scheduler import store as sched_store


def _build_client(user_id: str) -> TestClient:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    register_personal_growth_routes(app)
    app.dependency_overrides[get_current_user] = lambda: {"id": user_id, "username": user_id}
    return TestClient(app)


def test_mcp_and_archive_erasure_routes_with_owner_isolation() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()
    sched_store._reset_memory_store()

    alice = _build_client("alice")
    bob = _build_client("bob")

    tools = alice.get("/api/mcp/tools")
    assert tools.status_code == 200
    assert len(tools.json()["data"]) == 6

    audit = alice.get("/api/mcp/audit")
    assert audit.status_code == 200
    assert audit.json()["data"]["server"]["passed"] is True

    rpc = alice.post(
        "/api/mcp/rpc",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "submit_capture", "arguments": {"content": "RPC capture note"}},
        },
    )
    assert rpc.status_code == 200
    assert rpc.json()["data"]["result"]["data"]["trust_class"] == "external_document"

    ident = alice.get("/api/personal/identity").json()["data"]["identity"]
    ch = alice.post(
        "/api/personal/channels",
        json={"platform": "own_site", "account_ref": "blog", "display_name": "Blog"},
    ).json()["data"]

    exported = alice.post("/api/personal/archive/export")
    assert exported.status_code == 200
    assert exported.json()["data"]["verification"]["valid"] is True

    # Cross-owner channel erase returns 404.
    assert bob.delete(f"/api/personal/channels/{ch['channel_id']}/erase").status_code == 404
    assert alice.delete(f"/api/personal/channels/{ch['channel_id']}/erase").status_code == 200

    # Wrong confirmation person_id returns 400.
    bad_erase = alice.request("DELETE", "/api/personal/erase", json={"confirm_person_id": "nope"})
    assert bad_erase.status_code == 400

    good_erase = alice.request(
        "DELETE", "/api/personal/erase", json={"confirm_person_id": ident["person_id"]}
    )
    assert good_erase.status_code == 200
    assert good_erase.json()["data"]["complete"] is True
