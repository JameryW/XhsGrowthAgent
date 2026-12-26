#!/usr/bin/env python3
"""Run the ledger #117 non-root container preflight inside a candidate image.

Placeholder verification only: this script does not change the Dockerfile.
Exit code 0 means every runtime assumption reported true; 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import sys

from backend.services.container_preflight import run_preflight


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    args = parser.parse_args(argv)
    report = run_preflight()
    if args.json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    else:
        for check in report.checks:
            state = "PASS" if check.ok else "FAIL"
            print(f"[{state}] {check.name}: {check.detail}")
        print(f"overall: {'PASS' if report.ok else 'FAIL'} (uid={report.uid})")
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
