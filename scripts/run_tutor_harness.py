"""Export or execute the versioned synthetic Tutor Harness baseline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from apps.api.tests.harness_cases import CASES, HARNESS_VERSION
from apps.api.tests.harness_runner import run_harness


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the evaluated JSON report")
    parser.add_argument("--export-cases", type=Path, help="Write expanded case annotations")
    parser.add_argument("--fail-on-failures", action="store_true")
    args = parser.parse_args()
    if args.export_cases:
        args.export_cases.write_text(
            json.dumps(
                {"version": HARNESS_VERSION, "cases": [case.as_json() for case in CASES]},
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    report = run_harness()
    result = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(result, encoding="utf-8")
    else:
        print(result, end="")
    return 1 if args.fail_on_failures and report["automatedFailed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
