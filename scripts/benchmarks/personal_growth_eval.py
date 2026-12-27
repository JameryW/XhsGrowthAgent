"""CLI runner for the deterministic offline Personal Growth Evaluation Suite (M4-3)."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from backend.services.personal_growth_eval import run_personal_growth_eval  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Personal Growth Engine offline 4-gate eval")
    parser.add_argument("--json", action="store_true", help="Emit JSON report only")
    args = parser.parse_args(argv)

    result = asyncio.run(run_personal_growth_eval())
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("Personal Growth Engine — Offline 4-Gate Eval")
        print("-" * 56)
        for name, gate in result["gates"].items():
            status = "PASS" if gate["passed"] else "FAIL"
            print(
                f"{status:4s}  {name:<22s}  "
                f"{gate['score']:.2f} (threshold {gate['threshold']:.2f}, "
                f"{gate['checks_passed']}/{gate['checks_total']})"
            )
        print("-" * 56)
        print(f"all_passed={result['all_passed']}")
        print(f"adaptive_harness_eligible={result['adaptive_harness_eligible']}")
    return 0 if result["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
