"""Create a durable, checksummed local evidence bundle and check independent RC gates."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PREFIXES = ("apps/", "packages/", "workers/", "scripts/", "infra/", ".github/", "tests/")
REQUIRED_REVIEWS = (
    "education",
    "research_governance",
    "REV-001",
    "REV-002",
    "non_author_reproduction",
)


def source_manifest():
    files = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
    ).splitlines()
    # Avoid unrelated user material and local configuration; include lock/config identities.
    relevant = [
        name
        for name in files
        if name.startswith(SOURCE_PREFIXES)
        or name
        in (
            "pyproject.toml",
            "uv.lock",
            "package.json",
            "pnpm-lock.yaml",
            "playwright.config.ts",
            "pnpm-workspace.yaml",
            ".dockerignore",
            "alembic.ini",
        )
    ]
    sources = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        for name in sorted(relevant)
        if (ROOT / name).is_file()
    }
    return sources


def repository_identity():
    sources = source_manifest()
    return {
        "sourceCommit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "branch": subprocess.check_output(
            ["git", "branch", "--show-current"], cwd=ROOT, text=True
        ).strip(),
        "dirty": bool(subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=ROOT, text=True
        )),
        "sourceTreeDigest": hashlib.sha256(
            json.dumps(sources, sort_keys=True).encode()
        ).hexdigest(),
        "sources": sources,
    }


def check_candidate(manifest: dict, reviews: dict):
    blockers = []
    try:
        current = repository_identity()
    except (OSError, subprocess.CalledProcessError):
        blockers.append("cannot verify current repository identity")
    else:
        for field in ("sourceCommit", "branch", "dirty", "sourceTreeDigest"):
            if manifest.get(field) != current[field]:
                blockers.append(f"current repository identity mismatch: {field}")
    if manifest["dirty"]:
        blockers.append("uncommitted working tree; no fixed main candidate")
    if manifest.get("branch") != "main":
        blockers.append("candidate must be based on main")
    for key in REQUIRED_REVIEWS:
        record = reviews.get(key, {})
        if record.get("status") != "signed" or not record.get("reviewer") or not record.get("date"):
            blockers.append(f"missing independent record: {key}")
        elif record.get("sourceCommit") != manifest["sourceCommit"]:
            blockers.append(f"review source SHA mismatch: {key}")
        elif key == "non_author_reproduction" and (
            record.get("runs") != 2 or record.get("maxMinutes", 999) > 30
        ):
            blockers.append("non-author reproduction needs two timed runs within 30 minutes")
    for check in (
        "full_e2e",
        "candidate_p95",
        "candidate_restore",
        "observability",
        "security_review",
    ):
        result = reviews.get(check, {})
        if (
            result.get("status") != "passed"
            or result.get("sourceCommit") != manifest["sourceCommit"]
        ):
            blockers.append(f"missing fixed-candidate evidence: {check}")
    return {"eligible": not blockers, "blockers": blockers}


def bundle(inputs: list[Path], destination: Path, *, node: str = "node"):
    destination.mkdir(parents=True, exist_ok=True)
    targets = []
    for file in inputs:
        target = file.resolve()
        if not target.is_relative_to(ROOT.resolve()) or not target.is_file():
            raise ValueError("Evidence input must be a local project artifact")
        if (
            target.name.startswith(".env")
            or target.suffix in (".key", ".pem")
            or "local-tutor" in target.parts
            or "candidate-runtime" in target.parts
        ):
            raise ValueError("Runtime credentials cannot enter an evidence archive")
        targets.append(target)
    identity = repository_identity()
    manifest = {
        "schemaVersion": "evidence-bundle-v1",
        **identity,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "evidenceKind": "local-synthetic",
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "node": subprocess.check_output([node, "--version"], text=True).strip(),
        },
        "files": [],
        "independentReviews": {name: "pending" for name in REQUIRED_REVIEWS},
    }
    archive = destination / "evidence.zip"
    if archive.exists():
        raise ValueError("Evidence archives are immutable; select a new destination")
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as zipped:
        for index, target in enumerate(targets):
            content = target.read_bytes()
            name = f"artifacts/{index:02d}-{target.name}"
            zipped.writestr(name, content)
            manifest["files"].append(
                {"name": name, "sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}
            )
        zipped.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    manifest["archiveSha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
    (destination / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, action="append", default=[])
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--node", default="node")
    parser.add_argument("--check-manifest", type=Path)
    parser.add_argument("--reviews", type=Path)
    args = parser.parse_args()
    if args.check_manifest:
        result = check_candidate(
            json.loads(args.check_manifest.read_text(encoding="utf-8")),
            json.loads(args.reviews.read_text(encoding="utf-8")) if args.reviews else {},
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0 if result["eligible"] else 1)
    if args.destination is None or not args.input:
        parser.error("Bundle creation needs --input files and --destination")
    manifest = bundle(args.input, args.destination, node=args.node)
    print(
        json.dumps(
            {
                "archiveSha256": manifest["archiveSha256"],
                "sourceTreeDigest": manifest["sourceTreeDigest"],
                "independentReviewComplete": False,
            }
        )
    )


if __name__ == "__main__":
    main()
