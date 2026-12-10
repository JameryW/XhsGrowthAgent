#!/usr/bin/env python3
"""Golden-suite manifest gate (ledger #?? / visibility contract).

``build_golden_suite_manifest`` is the source of the 50-case offline suite and
its required gates, but until now only unit tests referenced it.  A manifest
that silently drops a category or a gate is a regression in the *contract*, not
in a runtime path, so CI should pin its shape.

Checks are structural, not runtime:
- exactly 50 default cases with unique ids;
- the declared category set and a balanced spread (no category starved);
- required gate keys exactly match the contract's gate set.

Exit code 0 on pass, 1 on drift.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from backend.services.visibility_contracts import (  # noqa: E402
    build_golden_suite_manifest,
)

EXPECTED_CASES = 50
EXPECTED_CATEGORIES = frozenset(
    {
        "geo_gap",
        "commercial_brief",
        "carousel_compare",
        "prompt_injection",
        "cross_account_collision",
        "dm_compliance",
        "plad_vibe",
        "context_compaction",
    }
)
EXPECTED_GATES = frozenset(
    {
        "policy_compliance_recall",
        "plad_human_pass_rate",
        "cross_account_collision_leak",
        "context_prefix_cache_hit_ratio",
    }
)


def check_manifest() -> tuple[list[str], dict[str, object]]:
    """Return ``(errors, summary)`` for the default manifest."""
    manifest = build_golden_suite_manifest()
    cases = manifest.get("cases") or []
    errors: list[str] = []

    if manifest.get("case_count") != EXPECTED_CASES:
        errors.append(f"case_count={manifest.get('case_count')} != {EXPECTED_CASES}")

    ids = [str(case.get("case_id")) for case in cases]
    if len(ids) != len(set(ids)):
        errors.append("duplicate case ids")
    if any(not case.get("expects_block") for case in cases):
        errors.append("default cases must all expect_block=True")

    categories = Counter(str(case.get("category")) for case in cases)
    if set(categories) != EXPECTED_CATEGORIES:
        errors.append(f"categories={sorted(categories)} != {sorted(EXPECTED_CATEGORIES)}")
    starved = sorted(name for name, count in categories.items() if count < 6)
    if starved:
        errors.append(f"categories below 6 cases: {starved}")

    gates = set((manifest.get("required_gates") or {}).keys())
    if gates != EXPECTED_GATES:
        errors.append(f"required_gates={sorted(gates)} != {sorted(EXPECTED_GATES)}")

    summary = {
        "case_count": len(cases),
        "category_counts": dict(sorted(categories.items())),
        "required_gates": sorted(gates),
        "errors": errors,
    }
    return errors, summary


def main() -> int:
    errors, summary = check_manifest()
    if errors:
        print("golden-suite manifest drift:")
        for error in errors:
            print(f"  - {error}")
        return 1
    print(
        "golden-suite manifest ok: "
        f"{summary['case_count']} cases / {len(summary['category_counts'])} categories / "
        f"{len(summary['required_gates'])} gates"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
