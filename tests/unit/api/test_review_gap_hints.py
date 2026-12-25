"""GET /api/review/pending — optional ledger #101 gap hints."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.store.memory import InMemoryStore

from backend.api.deps import get_current_user
from backend.api.middleware import error_handler_middleware
from backend.api.routes.review import router
from backend.db.accounts import AccountRow
from backend.db.workflows import WorkflowRow

_OWNERSHIP_PATCHES = (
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


def _client(values: dict, store: InMemoryStore | None = None) -> TestClient:
    graph = MagicMock()
    graph.store = store if store is not None else InMemoryStore()
    snapshot = MagicMock()
    snapshot.values = values
    snapshot.next = ("review_gate",)
    snapshot.tasks = ()
    snapshot.config = {"configurable": {"checkpoint_ns": "ns0"}}
    graph.aget_state = AsyncMock(return_value=snapshot)

    app = FastAPI()
    app.include_router(router, prefix="/api/review")
    app.state.graph = graph
    app.middleware("http")(error_handler_middleware)

    async def _user() -> dict[str, str]:
        return {"id": "u1", "username": "tester"}

    app.dependency_overrides[get_current_user] = _user
    return TestClient(app)


def _values(body: str = "路线和装备都整理好了。") -> dict:
    return {
        "thread_id": "t1",
        "session_id": "s1",
        "account_id": "acc1",
        "phase": "reviewing",
        "copy_content": {"selected_title": "川西自驾", "body_text": body, "hashtags": []},
        "brief_content": {"required_keywords": ["轻量"], "raw_text": "售价 500 元"},
    }


def test_gap_hints_are_absent_when_switch_is_off(monkeypatch) -> None:
    monkeypatch.delenv("XHS_GAP_HINTS", raising=False)
    client = _client(_values())

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    assert response.status_code == 200
    assert "gap_hints" not in response.json()["data"]


def test_gap_hints_report_missing_keyword_and_supported_metric(monkeypatch) -> None:
    monkeypatch.setenv("XHS_GAP_HINTS", "1")
    client = _client(_values(body="这套装备只要 500 元。"))

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    assert response.status_code == 200
    hints = response.json()["data"]["gap_hints"]
    assert hints["checked"] is True
    assert [gap["span"] for gap in hints["gaps"]] == ["轻量"]
    assert "500 元" in hints["supported_metrics"]


def test_long_article_plan_is_attached_when_enabled(monkeypatch) -> None:
    monkeypatch.setenv("XHS_LONG_ARTICLE", "1")
    client = _client(_values(body="x" * 900))

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    plan = response.json()["data"]["long_article_plan"]
    assert plan["checked"] is True
    assert plan["mode"] == "long_article"
    assert plan["render_pages"] == 3


def test_surface_print_is_absent_when_switch_is_off(monkeypatch) -> None:
    monkeypatch.delenv("XHS_SURFACE_PRINT", raising=False)
    client = _client(_values(body="**重点**——装备清单"))

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    assert response.status_code == 200
    assert "surface_print" not in response.json()["data"]


def test_surface_print_is_attached_when_enabled(monkeypatch) -> None:
    monkeypatch.setenv("XHS_SURFACE_PRINT", "1")
    client = _client(_values(body="**重点**——装备清单"))

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    report = response.json()["data"]["surface_print"]
    assert report["checked"] is True
    assert report["markdown"]["bold"] == 1
    assert report["punctuation"]["em_dash_runs"] == 1


def test_memory_interventions_are_absent_when_switch_is_off(monkeypatch) -> None:
    monkeypatch.delenv("XHS_PULSE_MEMORY", raising=False)
    client = _client(_values(body="这次用了荧光绿封面"))

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    assert response.status_code == 200
    assert "memory_interventions" not in response.json()["data"]


def test_memory_interventions_are_attached_when_enabled(monkeypatch) -> None:
    from backend.services.memory_chain import FactRecord

    monkeypatch.setenv("XHS_PULSE_MEMORY", "1")
    client = _client(_values(body="这次用了荧光绿封面"))
    facts = [FactRecord("rule:1", "禁止使用荧光绿封面")]

    with (
        _OWNERSHIP_PATCHES[0],
        _OWNERSHIP_PATCHES[1],
        patch(
            "backend.services.memory_chain.load_fact_records",
            AsyncMock(return_value=facts),
        ),
    ):
        response = client.get("/api/review/pending/t1")

    interventions = response.json()["data"]["memory_interventions"]["interventions"]
    assert [item["matched"] for item in interventions] == ["荧光绿封面"]


def test_memory_interventions_are_omitted_when_no_conflict(monkeypatch) -> None:
    from backend.services.memory_chain import FactRecord

    monkeypatch.setenv("XHS_PULSE_MEMORY", "1")
    client = _client(_values(body="这次用了米白封面"))
    facts = [FactRecord("rule:1", "禁止使用荧光绿封面")]

    with (
        _OWNERSHIP_PATCHES[0],
        _OWNERSHIP_PATCHES[1],
        patch(
            "backend.services.memory_chain.load_fact_records",
            AsyncMock(return_value=facts),
        ),
    ):
        response = client.get("/api/review/pending/t1")

    assert "memory_interventions" not in response.json()["data"]


def test_conflicting_claims_are_absent_without_trend_data() -> None:
    client = _client(_values())

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    assert "conflicting_claims" not in response.json()["data"]


def test_conflicting_claims_are_forwarded_to_the_reviewer() -> None:
    values = _values()
    values["trend_data"] = {
        "conflicting_claims": [
            {
                "keyword": "押金",
                "claims": [
                    {"source": "web:a", "value": "300", "unit": "元", "snippet": ""},
                    {"source": "web:b", "value": "500", "unit": "元", "snippet": ""},
                ],
                "reason": "押金不同",
            }
        ]
    }
    client = _client(values)

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    conflicts = response.json()["data"]["conflicting_claims"]
    assert conflicts[0]["keyword"] == "押金"
    assert {claim["value"] for claim in conflicts[0]["claims"]} == {"300", "500"}


def test_workspace_snapshot_is_attached_to_pending_review() -> None:
    values = _values()
    values["evaluation_result"] = {"revision_hints": ["保持一致的语气"]}
    values["pending_obligations"] = {"items": [{"label": "评论区置顶福利", "due_at": "2026-12-20"}]}
    client = _client(values)

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    snapshot = response.json()["data"]["workspace_snapshot"]
    assert "保持一致的语气" in snapshot["state"]
    assert "评论区置顶福利" in snapshot["state"]
    assert snapshot["counts"]["constraints"] == 1
    assert snapshot["counts"]["todos"] == 1


def test_tool_evidence_is_forwarded_to_the_reviewer() -> None:
    values = _values()
    values["trend_data"] = {
        "tool_evidence": {
            "xhs.trending": {
                "source": "xhs.trending",
                "status": "ok",
                "delivered_count": 5,
                "total_exact_or_lower_bound": 5,
                "is_complete": False,
                "snapshot_ts_utc": "2026-12-22T00:00:00Z",
                "reason": "",
            }
        }
    }
    client = _client(values)

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    evidence = response.json()["data"]["tool_evidence"]
    assert evidence["xhs.trending"]["is_complete"] is False
    assert evidence["xhs.trending"]["delivered_count"] == 5


def test_matrix_collision_preview_is_absent_when_switch_is_off(monkeypatch) -> None:
    monkeypatch.delenv("XHS_MATRIX_COLLISION", raising=False)
    client = _client(_values())

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    assert "matrix_collision" not in response.json()["data"]


def test_matrix_collision_preview_reports_a_finding(monkeypatch) -> None:
    monkeypatch.setenv("XHS_MATRIX_COLLISION", "1")
    store = InMemoryStore()
    asyncio.run(
        store.aput(
            ("accounts", "acc2", "content_history"),
            "n-old",
            {
                "title": "川西自驾",
                "body_excerpt": "路线和装备都整理好了。",
                "visual_template": "",
                "hashtags": [],
                "published_at": datetime.now(UTC).isoformat(),
            },
        )
    )
    client = _client(_values(), store=store)

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    report = response.json()["data"]["matrix_collision"]
    assert report["checked"] is True
    assert report["blocked"] is True
    assert report["findings"][0]["other_account_id"] == "acc2"
    assert "topic_similarity" in report["findings"][0]["reasons"]


def test_matrix_collision_preview_is_empty_without_ledger(monkeypatch) -> None:
    monkeypatch.setenv("XHS_MATRIX_COLLISION", "1")
    client = _client(_values())

    with _OWNERSHIP_PATCHES[0], _OWNERSHIP_PATCHES[1]:
        response = client.get("/api/review/pending/t1")

    report = response.json()["data"]["matrix_collision"]
    assert report["checked"] is True
    assert report["findings"] == []
