"""Print an offline synthetic review manifest; never exposes draft cases over HTTP."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict

from apps.api.app.contrast.cases import CASES
from apps.api.app.contrast.verify import CHECKER_VERSION, verify_catalog


def main() -> None:
    parser = argparse.ArgumentParser(description="重算并输出 24 个待审核的合成对照案例")
    parser.add_argument("--full", action="store_true", help="包含全部输入、量规与逐帧摘要")
    arguments = parser.parse_args()
    verified = verify_catalog()
    if arguments.full:
        entries = [
            {"case": asdict(case), "programVerification": asdict(result)}
            for case, result in zip(CASES, verified, strict=True)
        ]
    else:
        entries = [
            {
                "caseId": result.case_id,
                "misconceptionId": result.misconception_id,
                "contentStatus": result.content_status,
                "changedVariable": result.changed_variable,
                "programCheck": result.program_check,
                "evidence": result.evidence,
            }
            for result in verified
        ]
    payload = {
        "schemaVersion": "contrast-review-v1",
        "checkerVersion": CHECKER_VERSION,
        "caseCount": len(entries),
        "educationReview": "pending",
        "cases": entries,
    }
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
