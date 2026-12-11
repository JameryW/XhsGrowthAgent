"""Creator-stats note import folds CTR/DM aliases for the boost advisor."""

from __future__ import annotations

from backend.services.creator_stats.normalize import normalize_note


def _raw(**extra: object) -> dict:
    base = {
        "note_id": "n1",
        "title": "川西自驾",
        "view_count": 1000,
        "collect_count": 100,
    }
    base.update(extra)
    return base


class TestBoostMetricExtraction:
    def test_percent_ctr_is_normalised(self) -> None:
        note = normalize_note(_raw(click_rate=8), "acc")

        assert note is not None
        assert note.detail_metrics["ctr"] == 0.08

    def test_fraction_ctr_is_kept(self) -> None:
        note = normalize_note(_raw(click_rate=0.08), "acc")

        assert note is not None
        assert note.detail_metrics["ctr"] == 0.08

    def test_dm_count_alias_is_mapped(self) -> None:
        note = normalize_note(_raw(message_count=20), "acc")

        assert note is not None
        assert note.detail_metrics["dm_count"] == 20.0

    def test_explicit_detail_metrics_win(self) -> None:
        note = normalize_note(
            _raw(click_rate=8, detail_metrics={"ctr": 0.05, "dm_rate": 0.1}),
            "acc",
        )

        assert note is not None
        assert note.detail_metrics["ctr"] == 0.05
        assert note.detail_metrics["dm_rate"] == 0.1

    def test_invalid_or_out_of_range_values_are_ignored(self) -> None:
        note = normalize_note(
            _raw(click_rate=150, message_count=-3, dm_rate="unknown"),
            "acc",
        )

        assert note is not None
        assert "ctr" not in note.detail_metrics
        assert "dm_count" not in note.detail_metrics
        assert "dm_rate" not in note.detail_metrics
