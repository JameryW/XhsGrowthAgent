"""Ledger maturity scorecard (#102): honest landed map + unmeasured gates."""

from __future__ import annotations

import ast
from pathlib import Path

from backend.services.maturity import LANDED_SEAMS, build_maturity_report, landed_by_layer
from backend.services.supervision_contracts import LAYER_SCHEMES

_ROOT = Path(__file__).resolve().parents[3]


def _production_refs() -> set[str]:
    """Modules referenced by any production import (``tests`` excluded by root)."""
    refs: set[str] = set()
    for path in (_ROOT / "backend").rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                refs.add(node.module)
                refs.update(f"{node.module}.{alias.name}" for alias in node.names)
            elif isinstance(node, ast.Import):
                refs.update(alias.name for alias in node.names)
    return refs


class TestRegistry:
    def test_every_landed_scheme_is_in_its_layer(self) -> None:
        for seam in LANDED_SEAMS:
            assert seam.scheme in LAYER_SCHEMES[seam.layer]

    def test_every_module_exists(self) -> None:
        report = build_maturity_report()
        assert report["missing_modules"] == []

    def test_every_seam_module_is_imported_by_production_code(self) -> None:
        """A row is a claim about production, so point at a module production uses."""
        refs = _production_refs()
        unreferenced = [
            seam.module
            for seam in LANDED_SEAMS
            if not any(ref == seam.module or ref.startswith(seam.module + ".") for ref in refs)
        ]

        assert not unreferenced, f"landed seams point at unused modules: {unreferenced}"

    def test_landed_by_layer_groups_in_order(self) -> None:
        grouped = landed_by_layer()
        assert grouped["layer1"] == ("#41", "#53", "#19", "#83")
        assert grouped["layer2"] == ("#10", "#49", "#99")
        assert grouped["layer3"] == ("#46", "#81", "#30", "#82")
        assert grouped["layer4"] == ("#32",)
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

        assert report["landed_count"] == 19
        assert report["planned_count"] == 33
        assert report["scorecard"]["overall_ratio"] == round(19 / 33, 4)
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
        assert "layer2:#85" in report["scheme_gaps"]
        gates = [gate for layer in report["scorecard"]["layers"] for gate in layer["gates"]]
        assert gates and all(gate["measured"] is False for gate in gates)
        assert report["measured_gates"] == []
        assert report["gates_total"] == 9

    def test_supplied_metrics_mark_a_gate_measured(self) -> None:
        """Only supplied numbers count; the other gate stays unmeasured."""
        report = build_maturity_report(metrics={"layer5": {"human_minutes": 12.0}})

        assert report["gates_measured"] is False  # aoi_trend is still unmeasured
        assert report["measured_gates"] == [
            {"layer": "layer5", "metric": "human_minutes", "value": 12.0, "passed": True}
        ]
        gates = {gate["metric"]: gate for gate in report["scorecard"]["layers"][4]["gates"]}
        assert gates["human_minutes"]["measured"] is True
        assert gates["human_minutes"]["value"] == 12.0
        assert gates["aoi_trend"]["measured"] is False

    def test_failing_measured_gate_is_distinguishable(self) -> None:
        report = build_maturity_report(metrics={"layer5": {"human_minutes": 90.0}})

        assert report["measured_gates"][0]["passed"] is False
        assert report["scorecard"]["gates_passed"] is False

    def test_landed_rows_are_serializable(self) -> None:
        report = build_maturity_report()

        assert all(set(row) == {"layer", "scheme", "module"} for row in report["landed"])


def test_seam_modules_match_their_ledger_item() -> None:
    """A scheme registered against the wrong module is a false landed claim."""
    modules = {seam.scheme: seam.module for seam in LANDED_SEAMS}

    assert modules["#43"] == "backend.api.local_guard"
    assert modules["#98"] == "backend.services.amortized_questions"
