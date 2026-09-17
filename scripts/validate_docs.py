"""Validate the project plan identifiers and S0 document boundaries."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN_DIR = ROOT / "docs" / "开发计划"
EXPECTED = {"REQ": 15, "FLOW": 11, "TASK": 48, "TEST": 31}
CANONICAL_FILES = {
    "REQ": "01_产品需求_PRD.md",
    "FLOW": "02_流程与路由_APP_FLOW.md",
    "TASK": "06_实施计划_IMPLEMENTATION_PLAN.md",
    "TEST": "07_测试验收_TEST_PLAN.md",
    "REL": "08_发布回滚_RELEASE_PLAN.md",
    "RISK": "11_风险登记_RISK_REGISTER.md",
    "REV": "14_评审签署_REVIEW_RECORDS.md",
}
ID_RE = re.compile(r"\b(REQ|FLOW|TASK|TEST|REL|RISK|REV)-(\d{3})\b")
DEFINITION_RE = re.compile(
    r"^(?:\|\s*|#{2,4}\s*)(REQ|FLOW|TASK|TEST|REL|RISK|REV)-\d{3}\b"
)


def main() -> int:
    files = sorted(PLAN_DIR.glob("*.md"))
    if not files:
        raise SystemExit("no plan documents found")

    definitions: dict[str, list[str]] = {}
    references: dict[str, set[str]] = {key: set() for key in EXPECTED}
    for path in files:
        canonical_kinds = [
            kind for kind, filename in CANONICAL_FILES.items() if path.name == filename
        ]
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for kind, number in ID_RE.findall(line):
                references.setdefault(kind, set()).add(f"{kind}-{number}")
            match = DEFINITION_RE.match(line)
            if match and canonical_kinds:
                identifier = ID_RE.search(line).group(0)
                identifier_kind = identifier.split("-", 1)[0]
                if identifier_kind == "REV" and not line.lstrip().startswith("|"):
                    continue
                if identifier_kind in canonical_kinds:
                    definitions.setdefault(identifier, []).append(f"{path.name}:{line_number}")

    duplicate_definitions = {key: value for key, value in definitions.items() if len(value) > 1}
    if duplicate_definitions:
        raise SystemExit(f"duplicate definitions: {duplicate_definitions}")

    for kind, expected_count in EXPECTED.items():
        found = sorted(
            identifier for identifier in definitions if identifier.startswith(f"{kind}-")
        )
        expected = {f"{kind}-{number:03d}" for number in range(1, expected_count + 1)}
        if set(found) != expected:
            missing = sorted(expected - set(found))
            extra = sorted(set(found) - expected)
            raise SystemExit(f"{kind} definitions mismatch; missing={missing}, extra={extra}")

    prohibited = ("dev/test/release", "origin/dev", "ae98834", "45a61c7")
    scoped_files = [ROOT / "AGENTS.md", *files]
    stale = [
        f"{path}:{token}"
        for path in scoped_files
        for token in prohibited
        if token in path.read_text(encoding="utf-8")
    ]
    if stale:
        raise SystemExit(f"stale project context: {stale}")

    counts = {kind: len(values) for kind, values in references.items()}
    print(f"文档编号检查通过: {counts}; 定义唯一且计划范围一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
