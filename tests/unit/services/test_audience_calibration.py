"""Unit tests for synthetic-audience calibration (ledger #118)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from backend.services.audience_calibration import (
    AUDIENCE_CALIBRATION_ENV,
    apply_calibration,
    audience_calibration_enabled,
    evaluate_calibration,
)


def _note(rate: float) -> dict[str, int]:
    """One real note whose (likes+collects+comments)/views is ``rate``."""
    return {"views": 100, "likes": int(rate * 100), "collects": 0, "comments": 0}


def test_switch_defaults_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(AUDIENCE_CALIBRATION_ENV, raising=False)

    assert audience_calibration_enabled() is False
    assert evaluate_calibration([_note(0.1)] * 20).checked is False


def test_insufficient_history_is_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AUDIENCE_CALIBRATION_ENV, "1")

    report = evaluate_calibration([_note(0.1)] * 3)

    assert report.checked is True
    assert report.calibrated is False
    assert report.reason == "insufficient_history"
    assert report.sample_count == 3


def test_enough_history_reports_quantiles(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AUDIENCE_CALIBRATION_ENV, "1")
    notes = [
        _note(rate)
        for rate in [
            0.01,
            0.02,
            0.03,
            0.04,
            0.05,
            0.06,
            0.07,
            0.08,
            0.09,
            0.10,
            0.11,
            0.12,
            0.13,
            0.14,
        ]
    ]

    report = evaluate_calibration(notes)

    assert report.calibrated is True
    assert report.reason == "calibrated"
    assert report.sample_count == 14
    assert report.engagement_rate_p25 == pytest.approx(0.0425)
    assert report.engagement_rate_p50 == pytest.approx(0.075)
    assert report.engagement_rate_p75 == pytest.approx(0.1075)


def test_object_notes_and_zero_view_notes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AUDIENCE_CALIBRATION_ENV, "1")
    notes = [
        SimpleNamespace(views=100, likes=10, collects=5, comments=5),
        SimpleNamespace(views=0, likes=0, collects=0, comments=0, engagement_rate=0.0),
    ] + [SimpleNamespace(views=100, likes=10, collects=0, comments=0)] * 13

    report = evaluate_calibration(notes)

    assert report.calibrated is True
    assert report.sample_count == 14, "zero-view notes are not calibration samples"


def test_imported_engagement_rate_is_used_when_views_are_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(AUDIENCE_CALIBRATION_ENV, "1")
    notes = [
        SimpleNamespace(views=0, likes=0, collects=0, comments=0, engagement_rate=0.2)
    ] * 14

    report = evaluate_calibration(notes)

    assert report.calibrated is True
    assert report.engagement_rate_p50 == pytest.approx(0.2)


def test_apply_tags_and_does_not_mutate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AUDIENCE_CALIBRATION_ENV, "1")
    report = evaluate_calibration([_note(0.1)] * 14)
    original = [{"user_id": "mock_1", "nickname": "A"}]

    tagged = apply_calibration(original, report)

    assert tagged[0]["synthetic"] is True
    assert tagged[0]["calibration"] == "mock_calibrated"
    assert "synthetic" not in original[0]
    assert "calibration" not in original[0]


def test_apply_marks_uncalibrated_without_history(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(AUDIENCE_CALIBRATION_ENV, "1")
    report = evaluate_calibration([])

    tagged = apply_calibration([{"user_id": "mock_1"}], report)

    assert tagged[0]["calibration"] == "mock_uncalibrated"


def test_switch_off_report_has_no_sample_claim(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(AUDIENCE_CALIBRATION_ENV, raising=False)

    report = evaluate_calibration([_note(0.1)] * 20)

    assert report.as_dict() == {
        "checked": False,
        "calibrated": False,
        "reason": "switch_off",
        "sample_count": 0,
        "engagement_rate_p25": 0.0,
        "engagement_rate_p50": 0.0,
        "engagement_rate_p75": 0.0,
        "candidates": [],
    }
