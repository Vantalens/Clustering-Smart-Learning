"""Prepare a named, isolated local PostgreSQL/Stub sandbox; never uses an existing DSN."""

from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from apps.api.app.content.service import ContentService
from scripts.teaching_content import review_pack

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".report_work" / "local-tutor"
CONTAINER = "clustering-local-tutor-20261010"
IMAGE = (
    "postgres:17.11-bookworm@sha256:"
    "3645570cccdfa447589da9f57dd740faa29b30938e861289a5574b6ca6b03826"
)


def run_docker(*args):
    result = subprocess.run(["docker", *args], cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        # Do not echo docker commands, credentials or subprocess environments.
        raise RuntimeError(f"Docker operation failed: {args[0]}")
    return result.stdout


def validated_settings(settings: dict) -> dict:
    url = make_url(settings["DATABASE_URL"])
    if (
        (url.drivername, url.username, url.host, url.port, url.database)
        != ("postgresql+psycopg", "csl", "127.0.0.1", 55432, "clustering_synthetic")
        or url.query
        or not url.password
    ):
        raise ValueError("Local Tutor can only use its isolated synthetic database")
    raw_port = settings.get("LOCAL_API_PORT", "8000")
    if isinstance(raw_port, bool) or not isinstance(raw_port, (int, str)):
        raise ValueError("LOCAL_API_PORT must be an unprivileged loopback port")
    try:
        api_port = int(raw_port)
    except ValueError:
        raise ValueError("LOCAL_API_PORT must be an unprivileged loopback port") from None
    if str(api_port) != str(raw_port) or not 1024 <= api_port <= 65535:
        raise ValueError("LOCAL_API_PORT must be an unprivileged loopback port")
    fixed = {
        "APP_ENV": "local",
        "PERSISTENCE_MODE": "postgres",
        "TUTOR_PROVIDER": "stub",
        "PUBLIC_SITE_URL": "http://127.0.0.1:3000",
        "NEXT_PUBLIC_API_BASE_URL": "",
        "LOCAL_API_PORT": str(api_port),
        "API_PROXY_TARGET": f"http://127.0.0.1:{api_port}",
        "OBSERVER_ENABLED": "false",
        "CONTENT_SYNTHETIC_PREVIEW": "1",
        "RESEARCH_SYNTHETIC_CONSENT": "0",
    }
    return {**settings, **fixed}


def prepare():
    RUNTIME.mkdir(parents=True, exist_ok=True)
    config_file = RUNTIME / "runtime.json"
    if config_file.exists():
        settings = json.loads(config_file.read_text(encoding="utf-8"))
    else:
        password = secrets.token_urlsafe(32)
        settings = {
            "APP_ENV": "local",
            "PERSISTENCE_MODE": "postgres",
            "TUTOR_PROVIDER": "stub",
            "PUBLIC_SITE_URL": "http://127.0.0.1:3000",
            "NEXT_PUBLIC_API_BASE_URL": "",
            "API_PROXY_TARGET": "http://127.0.0.1:8000",
            "OBSERVER_ENABLED": "false",
            "CONTENT_SYNTHETIC_PREVIEW": "1",
            "RESEARCH_SYNTHETIC_CONSENT": "0",
            "DATABASE_URL": f"postgresql+psycopg://csl:{password}@127.0.0.1:55432/clustering_synthetic",
            "OPERATIONS_TOKEN": secrets.token_urlsafe(32),
            "DELETION_AUDIT_SALT": secrets.token_urlsafe(32),
        }
        config_file.write_text(json.dumps(settings, indent=2), encoding="utf-8")
        (RUNTIME / "postgres.env").write_text(
            f"POSTGRES_USER=csl\nPOSTGRES_PASSWORD={password}\nPOSTGRES_DB=clustering_synthetic\n",
            encoding="utf-8",
        )
    settings = validated_settings(settings)
    existing = subprocess.run(["docker", "inspect", CONTAINER], capture_output=True, text=True)
    if existing.returncode == 0:
        info = json.loads(existing.stdout)[0]
        if (info["Config"]["Labels"] or {}).get("clustering.purpose") != "local-tutor-synthetic":
            raise RuntimeError("Container name is occupied by an unmanaged resource")
        run_docker("start", CONTAINER)
    else:
        run_docker(
            "run",
            "-d",
            "--name",
            CONTAINER,
            "--label",
            "clustering.purpose=local-tutor-synthetic",
            "--env-file",
            str(RUNTIME / "postgres.env"),
            "-p",
            "127.0.0.1:55432:5432",
            IMAGE,
        )
    for _ in range(30):
        result = subprocess.run(
            ["docker", "exec", CONTAINER, "pg_isready", "-U", "csl", "-d", "clustering_synthetic"],
            capture_output=True,
        )
        if result.returncode == 0:
            break
        time.sleep(1)
    else:
        raise RuntimeError("Synthetic database did not become ready")
    os.environ.update(settings)
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    pack = review_pack().model_copy(
        update={"status": "synthetic", "release_id": "synthetic-course-v1"}
    )
    engine = create_engine(settings["DATABASE_URL"])
    try:
        ContentService(engine).import_package(pack, actor="local-synthetic-fixture", synthetic=True)
    finally:
        engine.dispose()
    print("Local PostgreSQL + Stub ready. Synthetic review fixtures remain separate from approval.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "api", "web"])
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare()
        return
    settings = validated_settings(
        json.loads((RUNTIME / "runtime.json").read_text(encoding="utf-8"))
    )
    os.environ.update(settings)
    if args.mode == "api":
        import uvicorn

        uvicorn.run("apps.api.app.main:app", host="127.0.0.1", port=int(settings["LOCAL_API_PORT"]))
    else:
        node = settings.get("NODE_EXECUTABLE", "node")
        version = subprocess.check_output([node, "--version"], text=True).strip()
        if version != "v26.4.0":
            raise RuntimeError("Set NODE_EXECUTABLE in the private runtime.json to Node 26.4.0")
        subprocess.run(
            [
                node,
                str(ROOT / "apps/web/node_modules/next/dist/bin/next"),
                "dev",
                "--hostname",
                "127.0.0.1",
            ],
            cwd=ROOT / "apps/web",
            check=True,
        )


if __name__ == "__main__":
    main()
