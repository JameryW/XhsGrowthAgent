"""Evergreen revival (#47): projection, candidate selection and plans."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from backend.services import evergreen
from backend.services.evergreen import (
    EvergreenReport,
    build_evergreen_rows,
    evaluate_evergreen,
    evergreen_enabled,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _note(
    note_id: str,
    *,
    age_days: float,
    views: int = 1000,
    collects: int = 0,
    title: str = "",
    search_traffic_delta: float = 0.0,
) -> dict:
    return {
        "note_id": note_id,
        "title": title or note_id,
        "views": views,
        "collects": collects,
        "published_at": (NOW - timedelta(days=age_days)).isoformat(),
        "search_traffic_delta": search_traffic_delta,
    }


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(evergreen.EVERGREEN_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(evergreen.EVERGREEN_ENV, "1")


class TestSwitch:
    def test_defaults_off(self) -> None:
        assert evergreen_enabled() is False
        report = evaluate_evergreen([_note("n1", age_days=150, collects=500)])
        assert report.checked is False
        assert report.candidates == ()

    def test_checked_when_on(self, switch_on: None) -> None:
        report = evaluate_evergreen([_note("n1", age_days=150, collects=500)], now=NOW)
        assert report.checked is True


class TestProjection:
    def test_computes_age_and_collect_rate(self) -> None:
        rows = build_evergreen_rows([_note("n1", age_days=150, views=1000, collects=50)], now=NOW)

        assert rows[0]["age_days"] == pytest.approx(150.0)
        assert rows[0]["collect_rate"] == pytest.approx(0.05)

    def test_zero_views_falls_back_to_explicit_rate(self) -> None:
        note = _note("n1", age_days=150, views=0)
        note["collect_rate"] = 0.08

        rows = build_evergreen_rows([note], now=NOW)

        assert rows[0]["collect_rate"] == pytest.approx(0.08)

    def test_missing_published_at_is_skipped(self) -> None:
        rows = build_evergreen_rows([{"note_id": "n1", "views": 10}], now=NOW)
        assert rows == []

    def test_note_object_is_accepted(self) -> None:
        class _ObjNote:
            note_id = "obj-1"
            title = "对象笔记"
            views = 200
            collects = 20
            published_at = (NOW - timedelta(days=150)).isoformat()

        rows = build_evergreen_rows([_ObjNote()], now=NOW)

        assert rows[0]["note_id"] == "obj-1"
        assert rows[0]["collect_rate"] == pytest.approx(0.1)


class TestCandidates:
    def test_top_quartile_note_in_window_is_selected(self, switch_on: None) -> None:
        notes = [
            _note("young", age_days=30, collects=0),
            _note("below", age_days=150, collects=200),
            _note("evergreen", age_days=150, collects=300, title="川西自驾"),
            _note("old", age_days=400, collects=0),
        ]

        report = evaluate_evergreen(notes, now=NOW)

        assert [candidate.note_id for candidate in report.candidates] == ["evergreen"]
        candidate = report.candidates[0]
        assert candidate.age_days == pytest.approx(150.0)
        assert candidate.collect_rate == pytest.approx(0.3)
        assert candidate.title == "川西自驾"

    def test_traffic_drop_outside_window_still_qualifies(self, switch_on: None) -> None:
        notes = [
            _note("young", age_days=30, collects=0),
            _note("below", age_days=150, collects=200),
            _note("evergreen", age_days=150, collects=300),
            _note("falling", age_days=400, collects=300, search_traffic_delta=-0.4),
        ]

        report = evaluate_evergreen(notes, now=NOW)

        assert {candidate.note_id for candidate in report.candidates} == {
            "evergreen",
            "falling",
        }

    def test_no_notes_is_an_empty_checked_report(self, switch_on: None) -> None:
        report = evaluate_evergreen([], now=NOW)

        assert report == EvergreenReport(checked=True, scanned=0)

    def test_plans_match_candidates(self, switch_on: None) -> None:
        report = evaluate_evergreen(
            [
                _note("young", age_days=30, collects=0),
                _note("below", age_days=150, collects=200),
                _note("evergreen", age_days=150, collects=300),
            ],
            now=NOW,
        )

        assert len(report.plans) == len(report.candidates) == 1
        plan = report.plans[0]
        assert plan.note_id == "evergreen"
        assert plan.action == "sister_note_refresh"
        assert plan.estimated_cost_ratio == 0.2
        assert "2026/2027" in plan.title_suffix

    def test_dict_payload(self, switch_on: None) -> None:
        report = evaluate_evergreen(
            [
                _note("young", age_days=30, collects=0),
                _note("below", age_days=150, collects=200),
                _note("evergreen", age_days=150, collects=300),
            ],
            now=NOW,
        )

        payload = report.as_dict()

        assert payload["checked"] is True
        assert payload["scanned"] == 3
        assert payload["candidates"][0]["note_id"] == "evergreen"
        assert payload["plans"][0]["note_id"] == "evergreen"
