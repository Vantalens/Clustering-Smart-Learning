from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from uuid import UUID

from sqlalchemy import create_engine, select

from apps.api.app.persistence.schema import deletion_receipts
from apps.api.app.research.deletion import SyntheticDeletionExecutor

ROOT = Path(__file__).resolve().parents[1]
EXPORT_ROOT = ROOT / ".report_work" / "research-exports"


def clean_managed_exports(digests: set[str], directory: Path = EXPORT_ROOT) -> list[str]:
    if not directory.exists():
        return []
    root = directory.resolve()
    if root != EXPORT_ROOT.resolve() or not root.is_relative_to(ROOT.resolve()):
        raise ValueError("Export cleanup is restricted to the project managed-export directory")
    cleaned = []
    for file in root.iterdir():
        if not re.fullmatch(r"export-[0-9a-f]{32}\.json", file.name) or not file.is_file():
            continue
        if file.resolve().parent != root or file.is_symlink():
            raise ValueError("Managed export cannot point outside its directory")
        checksum = hashlib.sha256(file.read_bytes()).hexdigest()
        if checksum in digests:
            file.unlink()
            cleaned.append(checksum)
    return cleaned


def main():
    parser = argparse.ArgumentParser(description="只执行明确白名单内合成账号的数据删除请求")
    parser.add_argument("--request-id", type=UUID)
    parser.add_argument("--allow-user-ids", required=True)
    parser.add_argument("--confirm-synthetic", action="store_true", required=True)
    parser.add_argument("--restore-exclusions", type=Path)
    parser.add_argument("--apply-restore-exclusions", type=Path)
    parser.add_argument("--retention-days", type=int)
    args = parser.parse_args()
    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        executor = SyntheticDeletionExecutor(
            engine,
            salt=os.environ["DELETION_AUDIT_SALT"].encode(),
            allowed_users=frozenset(UUID(value) for value in args.allow_user_ids.split(",")),
        )
        automatic = []
        if args.apply_restore_exclusions:
            manifest = json.loads(args.apply_restore_exclusions.read_text(encoding="utf-8"))
            if manifest.get("schemaVersion") != "restore-exclusions-v1":
                raise ValueError("Unknown restore exclusion schema")
            automatic.extend(
                executor.exclude_restored({row["subject_digest"] for row in manifest["subjects"]})
            )
        if args.retention_days is not None:
            automatic.extend(executor.purge_expired(retention_days=args.retention_days))
        if automatic:
            for proof in automatic:
                clean_managed_exports(set(proof["invalidatedExportDigests"]))
            print(json.dumps({"syntheticProofs": automatic}, ensure_ascii=False, indent=2))
        if args.request_id:
            proof = executor.execute(args.request_id)
            proof = {
                **proof,
                "managedExportsRemoved": clean_managed_exports(
                    set(proof["invalidatedExportDigests"])
                ),
            }
            print(json.dumps(proof, ensure_ascii=False, indent=2))
        if args.restore_exclusions:
            with engine.connect() as connection:
                rows = (
                    connection.execute(
                        select(
                            deletion_receipts.c.subject_digest, deletion_receipts.c.policy_version
                        )
                    )
                    .mappings()
                    .all()
                )
            args.restore_exclusions.write_text(
                json.dumps(
                    {
                        "schemaVersion": "restore-exclusions-v1",
                        "subjects": [dict(row) for row in rows],
                        "rule": "Exclude tombstoned users before activating a restored database",
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
