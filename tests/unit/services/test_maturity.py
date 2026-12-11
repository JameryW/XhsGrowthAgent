"""Ledger maturity scorecard (#102): honest landed map + unmeasured gates."""

from __future__ import annotations

from backend.services.maturity import LANDED_SEAMS, build_maturity_report, landed_by_layer
from backend.services.supervision_contracts import LAYER_SCHEMES


class TestRegistry:
    def test_every_landed_scheme_is_in_its_layer(self) -> None:
        for seam in LANDED_SEAMS:
            assert seam.scheme in LAYER_SCHEMES[seam.layer]

    def test_every_module_exists(self) -> None:
        report = build_maturity_report()
        assert report["missing_modules"] == []

    def test_landed_by_layer_groups_in_order(self) -> None:
        grouped = landed_by_layer()
        assert grouped["layer1"] == ("#41", "#53")
        assert grouped["layer2"] == ("#49", "#99")
        assert grouped["layer3"] == ("#46", "#81")
        assert grouped["layer5"] == (
            "#39",
            "#43",
            "#55",
            "#56",
            "#62",
            "#97",
            "#98",
        )


class TestReport:
    def test_counts_and_scorecard(self) -> None:
        report = build_maturity_report()

        assert report["landed_count"] == 13
        assert report["planned_count"] == 33
        assert report["scorecard"]["overall_ratio"] == round(13 / 33, 4)
        assert len(report["scorecard"]["layers"]) == 5
        assert report["scorecard"]["layers"][4]["landed"] == [
            "#39",
            "#43",
            "#55",
            "#56",
            "#62",
            "#97",
            "#98",
        ]

    def test_gates_are_reported_as_unmeasured(self) -> None:
        report = build_maturity_report()

        assert report["gates_measured"] is False
        assert "未测量" in report["note"]
        assert report["scorecard"]["gates_passed"] is False
        assert all(":metric:" not in gap for gap in report["scheme_gaps"])
        assert "layer2:#10" in report["scheme_gaps"]

    def test_landed_rows_are_serializable(self) -> None:
        report = build_maturity_report()

        assert all(set(row) == {"layer", "scheme", "module"} for row in report["landed"])
