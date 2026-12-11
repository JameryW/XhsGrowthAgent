"""oCPX boost advisor (#72): data-gated recommendations from creator metrics."""

from __future__ import annotations

import pytest

from backend.services import boost_advisor
from backend.services.boost_advisor import boost_advisor_enabled, evaluate_boost_advisor


def _note(
    note_id: str,
    *,
    ctr: float | None,
    dm_rate: float | None = None,
    dm_count: float | None = None,
    views: int = 1000,
    collects: int = 100,
) -> dict:
    detail: dict[str, float] = {}
    if ctr is not None:
        detail["ctr"] = ctr
    if dm_rate is not None:
        detail["dm_rate"] = dm_rate
    if dm_count is not None:
        detail["dm_count"] = dm_count
    return {
        "note_id": note_id,
        "views": views,
        "collects": collects,
        "detail_metrics": detail,
    }


@pytest.fixture(autouse=True)
def _switch_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(boost_advisor.BOOST_ADVISOR_ENV, raising=False)


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(boost_advisor.BOOST_ADVISOR_ENV, "1")


class TestSwitch:
    def test_defaults_off(self) -> None:
        assert boost_advisor_enabled() is False
        report = evaluate_boost_advisor([_note("n1", ctr=0.1)])
        assert report.checked is False
        assert report.recommendations == ()


class TestAvailability:
    def test_too_few_eligible_notes_is_unavailable(self, switch_on: None) -> None:
        notes = [_note(f"n{i}", ctr=0.05, dm_rate=0.01) for i in range(4)]

        report = evaluate_boost_advisor(notes)

        assert report.checked is True
        assert report.available is False
        assert report.eligible_notes == 4
        assert report.reason == "insufficient_metrics"

    def test_notes_without_ctr_are_skipped(self, switch_on: None) -> None:
        notes = [_note("missing", ctr=None)] + [
            _note(f"n{i}", ctr=0.05, dm_rate=0.01) for i in range(5)
        ]

        report = evaluate_boost_advisor(notes)

        assert report.available is True
        assert report.eligible_notes == 5

    def test_dm_count_is_converted_to_rate(self, switch_on: None) -> None:
        notes = [_note("dm", ctr=0.5, dm_count=50)] + [
            _note(f"n{i}", ctr=0.01, dm_rate=0.01) for i in range(4)
        ]

        report = evaluate_boost_advisor(notes)

        assert report.available is True
        row = next(item for item in report.recommendations if item["note_id"] == "dm")
        assert row["dm_rate"] == 0.05


class TestRecommendations:
    def test_high_signal_note_is_boosted(self, switch_on: None) -> None:
        notes = [
            _note("winner", ctr=0.1, dm_rate=0.2, collects=100),
            _note("n2", ctr=0.02, dm_rate=0.01, collects=50),
            _note("n3", ctr=0.03, dm_rate=0.01, collects=60),
            _note("n4", ctr=0.04, dm_rate=0.01, collects=70),
            _note("n5", ctr=0.03, dm_rate=0.01, collects=80),
        ]

        report = evaluate_boost_advisor(notes)

        assert report.available is True
        winner = next(item for item in report.recommendations if item["note_id"] == "winner")
        assert winner["should_boost"] is True
        assert winner["target"] == "聚光私信开口 oCPC"
        losers = [item for item in report.recommendations if item["note_id"] != "winner"]
        assert all(item["should_boost"] is False for item in losers)

    def test_payload_shape(self, switch_on: None) -> None:
        notes = [_note(f"n{i}", ctr=0.02, dm_rate=0.01) for i in range(5)]
        payload = evaluate_boost_advisor(notes).as_dict()

        assert payload["checked"] is True
        assert payload["available"] is True
        assert payload["eligible_notes"] == 5
        assert len(payload["recommendations"]) == 5
