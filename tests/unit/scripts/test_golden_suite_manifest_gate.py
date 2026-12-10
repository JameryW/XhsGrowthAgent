"""Golden-suite manifest gate: default shape + drift detection."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "gates" / "golden_suite_manifest.py"


def _module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("golden_suite_gate", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_default_manifest_has_no_drift() -> None:
    errors, summary = _module().check_manifest()

    assert errors == []
    assert summary["case_count"] == 50
    assert len(summary["category_counts"]) == 8
    assert summary["required_gates"] == [
        "context_prefix_cache_hit_ratio",
        "cross_account_collision_leak",
        "plad_human_pass_rate",
        "policy_compliance_recall",
    ]


def test_missing_gate_is_drift(monkeypatch) -> None:
    module = _module()
    original = module.build_golden_suite_manifest

    def broken() -> dict:
        manifest = original()
        manifest["required_gates"].pop("context_prefix_cache_hit_ratio", None)
        return manifest

    monkeypatch.setattr(module, "build_golden_suite_manifest", broken)
    errors, _summary = module.check_manifest()

    assert any("required_gates" in error for error in errors)


def test_starved_category_is_drift(monkeypatch) -> None:
    module = _module()
    original = module.build_golden_suite_manifest

    def broken() -> dict:
        manifest = original()
        manifest["cases"] = [
            case for case in manifest["cases"] if case["category"] != "dm_compliance"
        ]
        manifest["case_count"] = len(manifest["cases"])
        return manifest

    monkeypatch.setattr(module, "build_golden_suite_manifest", broken)
    errors, _summary = module.check_manifest()

    assert any("categories" in error for error in errors)
    assert any("case_count" in error for error in errors)


def test_duplicate_ids_are_drift(monkeypatch) -> None:
    module = _module()
    original = module.build_golden_suite_manifest

    def broken() -> dict:
        manifest = original()
        manifest["cases"][1]["case_id"] = manifest["cases"][0]["case_id"]
        return manifest

    monkeypatch.setattr(module, "build_golden_suite_manifest", broken)
    errors, _summary = module.check_manifest()

    assert any("duplicate" in error for error in errors)
