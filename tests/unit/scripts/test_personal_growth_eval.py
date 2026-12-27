"""Unit tests for the offline 4-gate Personal Growth Evaluation Suite (M4-3)."""

from __future__ import annotations

import json
import subprocess
import sys

from backend.services.personal_growth_eval import run_personal_growth_eval


async def test_personal_growth_eval_all_four_gates_pass() -> None:
    report = await run_personal_growth_eval()
    assert report["all_passed"] is True
    assert report["adaptive_harness_eligible"] is True
    assert set(report["gates"].keys()) == {
        "voice_fidelity",
        "grounding_rate",
        "native_fit",
        "compliance_zero_leak",
    }
    for gate in report["gates"].values():
        assert gate["passed"] is True


def test_personal_growth_eval_cli_json() -> None:
    proc = subprocess.run(
        [sys.executable, "scripts/benchmarks/personal_growth_eval.py", "--json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["all_passed"] is True
    assert payload["adaptive_harness_eligible"] is True
