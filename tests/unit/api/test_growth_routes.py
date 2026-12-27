"""API route tests for /api/growth endpoints (M4)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.personal_growth_wiring import register_personal_growth_routes
from backend.db import canonical_assets as ca_db
from backend.db import captures as cap_db
from backend.db import channel_metrics as cm_db
from backend.db import growth_scorecard as gs_db
from backend.db import personal_identity as pi_db
from backend.scheduler import store as sched_store


def _make_client(user_id: str) -> TestClient:
    app = FastAPI()
    app.middleware("http")(error_handler_middleware)
    register_personal_growth_routes(app)
    app.dependency_overrides[get_current_user] = lambda: {"id": user_id, "username": user_id}
    return TestClient(app)


def test_growth_routes_lifecycle() -> None:
    pi_db._reset_memory_store()
    cap_db._reset_memory_store()
    ca_db._reset_memory_store()
    sched_store._reset_memory_store()
    gs_db._reset_memory_store()
    cm_db._reset_memory_store()

    alice = _make_client("alice")

    sc = alice.get("/api/growth/scorecard?period_days=7")
    assert sc.status_code == 200
    assert sc.json()["data"]["composite_score"] is None
    assert sc.json()["data"]["has_any_data"] is False

    snap = alice.post("/api/growth/scorecard/snapshot", json={"period_days": 7})
    assert snap.status_code == 200
    assert snap.json()["data"]["snapshot_id"].startswith("snap_")

    rev = alice.post("/api/growth/reviews/generate", json={"period_days": 7})
    assert rev.status_code == 200
    assert "Growth Review (7d)" in rev.json()["data"]["markdown_brief"]

    revs = alice.get("/api/growth/reviews")
    assert revs.status_code == 200
    assert len(revs.json()["data"]) == 1

    gate = alice.get("/api/growth/eval-gate")
    assert gate.status_code == 200
    assert gate.json()["data"]["all_passed"] is True
