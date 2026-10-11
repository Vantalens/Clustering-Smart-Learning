"""Exercise a data-bearing PostgreSQL migration and restore in disposable CI databases."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import MetaData, Table, create_engine, func, insert, inspect, select, text
from sqlalchemy.engine import URL, Engine, make_url

from apps.api.app.auth.service import AuthService
from apps.api.app.contracts import LearningEvent
from apps.api.app.experiments.service import ExperimentStepRequest, InitializeExperimentRequest
from apps.api.app.persistence.experiments import PersistentExperimentStore
from apps.api.app.persistence.revision import CURRENT_DATABASE_REVISION
from apps.api.app.sessions.service import CreateSessionRequest, EventBatchRequest, SessionService
from apps.api.app.tutor.service import CreateConversationRequest, TutorService

BASE_REVISION = "20261003_0004"
HEAD_REVISION = CURRENT_DATABASE_REVISION
POSTGRES_IMAGE = "postgres:17.11-bookworm"
REPORT_PATH = Path("clustering_outputs/recovery/drill.json")
NEW_TABLES = {
    "learning_assessment_attempts",
    "learning_evidence",
    "learner_states",
    "mastery_records",
    "review_schedules",
    "content_releases",
    "content_release_audit",
    "challenge_attempts",
    "provider_budgets",
    "provider_call_audit",
    "deletion_receipts",
    "research_exports",
    "rate_limit_buckets",
}


@dataclass(frozen=True)
class DataManifest:
    revision: str | None
    tables: dict[str, dict[str, Any]]
    columns: dict[str, tuple[str, ...]]
    sha256: str


def validated_admin_url(raw_url: str, *, ci: str | None, github_actions: str | None) -> URL:
    """Reject anything other than the dedicated, local GitHub CI service."""
    if ci != "true" or github_actions != "true":
        raise RuntimeError("Recovery drill runs only in GitHub Actions CI")
    url = make_url(raw_url)
    if url.query or (
        url.drivername,
        url.host,
        url.port,
        url.database,
        url.username,
    ) != ("postgresql+psycopg", "127.0.0.1", 5432, "postgres", "clustering_ci"):
        raise RuntimeError("Recovery drill requires the dedicated loopback CI admin database")
    if url.password != "clustering_ci_password":
        raise RuntimeError("Recovery drill requires the dedicated synthetic CI credential")
    return url


def validated_container_id(raw_id: str | None) -> str:
    if not raw_id or re.fullmatch(r"[0-9a-f]{64}", raw_id) is None:
        raise RuntimeError("Recovery drill requires a GitHub service container ID")
    return raw_id


def verify_container(container_id: str) -> str:
    result = subprocess.run(
        ["docker", "inspect", "--format", "{{.Config.Image}}", container_id],
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    if result.stdout.strip() != POSTGRES_IMAGE:
        raise RuntimeError("Recovery drill container image does not match the CI contract")
    version = subprocess.run(
        ["docker", "exec", container_id, "pg_dump", "--version"],
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    ).stdout.strip()
    if not version.startswith("pg_dump (PostgreSQL) 17."):
        raise RuntimeError("Recovery drill requires PostgreSQL 17 client tools")
    return version


def _new_database(admin_engine: Engine, name: str) -> None:
    if re.fullmatch(r"clustering_recovery_(src|restored)_[0-9a-f]{12}", name) is None:
        raise RuntimeError("Recovery drill database name is outside the disposable namespace")
    with admin_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        exists = connection.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}
        ).first()
        if exists is not None:
            raise RuntimeError("Recovery drill generated a database name that already exists")
        connection.execute(text(f'CREATE DATABASE "{name}" TEMPLATE template0'))


def _assert_empty(engine: Engine) -> None:
    if inspect(engine).get_table_names(schema="public"):
        raise RuntimeError("Recovery drill refuses a nonempty database")


def _migrate(config: Config, database_url: URL, revision: str, *, down: bool = False) -> None:
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = database_url.render_as_string(hide_password=False)
    try:
        if down:
            command.downgrade(config, revision)
        else:
            command.upgrade(config, revision)
    finally:
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous


def _seed(engine: Engine) -> None:
    owner = (
        AuthService(engine, "http://127.0.0.1:3000")
        .register("recovery@example.invalid", "SyntheticPass123")
        .user_id
    )
    sessions = SessionService(engine)
    session = sessions.create(
        owner, CreateSessionRequest(knowledge_node_id="kmeans.basics"), "recovery-session"
    )
    session_id = UUID(session["id"])
    store = PersistentExperimentStore(engine)
    initial = store.initialize(
        owner,
        InitializeExperimentRequest.model_validate(
            {
                "sessionId": str(session_id),
                "dataset": {
                    "datasetVersion": "recovery-synthetic-v1",
                    "points": [
                        {"id": "p1", "x": 0, "y": 0},
                        {"id": "p2", "x": 0, "y": 1},
                        {"id": "p3", "x": 10, "y": 10},
                        {"id": "p4", "x": 10, "y": 11},
                    ],
                },
                "randomSeed": 7,
                "configuration": {"k": 2, "initialization": "kmeans++"},
            }
        ),
        "recovery-initialize",
    )
    stepped = store.step(
        owner,
        ExperimentStepRequest(experiment_id=initial.experiment_id, expected_version=1),
        "recovery-step",
    )
    if stepped.version != 2:
        raise RuntimeError("Synthetic experiment did not reach the expected version")
    event = LearningEvent.model_validate(
        {
            "eventId": str(uuid4()),
            "sessionId": str(session_id),
            "sequence": 1,
            "clientTime": "2026-10-07T00:00:00Z",
            "eventType": "metric.viewed",
            "target": None,
            "payload": {"metric": "sse"},
            "experimentVersion": 2,
            "viewState": {
                "route": f"/lab/{session_id}",
                "visible": True,
                "focusedPanel": None,
                "selectedObjectIds": [],
                "animationState": "idle",
                "typing": False,
            },
            "source": "student",
        }
    )
    ack = sessions.events(owner, session_id, EventBatchRequest(events=[event]))
    if ack["highestContiguousSequence"] != 1:
        raise RuntimeError("Synthetic event was not committed")
    tutor = TutorService(engine)
    conversation = tutor.create_conversation(
        owner, CreateConversationRequest(session_id=session_id)
    )
    # Freeze a legacy row instead of invoking a newer write service on the 0004 baseline.
    legacy_turns = Table("tutor_turns", MetaData(), autoload_with=engine)
    with engine.begin() as connection:
        connection.execute(
            insert(legacy_turns).values(
                id=uuid4(),
                user_id=owner,
                conversation_id=UUID(conversation["id"]),
                student_message="合成恢复演练中的当前帧是什么？",
                experiment_id=initial.experiment_id,
                experiment_version=stepped.version,
                frame_id=stepped.frame.frame_id,
                snapshot_anchor={},
                provider="stub",
            )
        )


def _normalized(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _normalized(item) for key, item in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [_normalized(item) for item in value]
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat(timespec="microseconds")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, bytes):
        return {"bytes_hex": value.hex()}
    if isinstance(value, Decimal):
        return str(value)
    return value


def _json_bytes(value: Any) -> bytes:
    return json.dumps(
        _normalized(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _manifest(
    engine: Engine,
    *,
    only_tables: set[str] | None = None,
    only_columns: dict[str, tuple[str, ...]] | None = None,
) -> DataManifest:
    names = set(inspect(engine).get_table_names(schema="public")) - {"alembic_version"}
    if only_tables is not None and not only_tables <= names:
        raise RuntimeError("Migration removed a previously existing table")
    checked_names = sorted(only_tables if only_tables is not None else names)
    tables: dict[str, dict[str, Any]] = {}
    columns: dict[str, tuple[str, ...]] = {}
    metadata = MetaData()
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        revision = MigrationContext.configure(connection).get_current_revision()
        for name in checked_names:
            table = Table(name, metadata, schema="public", autoload_with=connection)
            available = {column.name for column in table.columns}
            selected = (
                only_columns[name]
                if only_columns is not None
                else tuple(column.name for column in table.columns)
            )
            if not set(selected) <= available:
                raise RuntimeError("Migration removed a previously existing column")
            columns[name] = selected
            rows = sorted(
                _json_bytes(dict(row))
                for row in connection.execute(
                    select(*(table.c[column] for column in selected))
                ).mappings()
            )
            tables[name] = {
                "rows": len(rows),
                "sha256": hashlib.sha256(b"\n".join(rows)).hexdigest(),
            }
    return DataManifest(
        revision=revision,
        tables=tables,
        columns=columns,
        sha256=hashlib.sha256(_json_bytes(tables)).hexdigest(),
    )


def _require_same_data(actual: DataManifest, baseline: DataManifest, revision: str) -> None:
    if actual.revision != revision or actual.tables != baseline.tables:
        raise RuntimeError("Recovery drill data or migration revision changed unexpectedly")


def _require_new_tables_empty(engine: Engine, old_names: set[str]) -> None:
    names = set(inspect(engine).get_table_names(schema="public")) - old_names - {"alembic_version"}
    if names != NEW_TABLES:
        raise RuntimeError("Migration changed the expected set of new tables")
    with engine.connect() as connection:
        for name in sorted(names):
            table = Table(name, MetaData(), schema="public", autoload_with=connection)
            if connection.execute(select(func.count()).select_from(table)).scalar_one() != 0:
                raise RuntimeError("Refusing to downgrade a migration with data in new tables")


def _docker_client(
    container_id: str,
    command: list[str],
    *,
    input_path: Path | None = None,
    output_path: Path | None = None,
) -> bytes:
    args = ["docker", "exec", "-i", container_id, *command]
    with input_path.open("rb") if input_path else open(os.devnull, "rb") as source:
        with output_path.open("wb") if output_path else open(os.devnull, "wb") as target:
            result = subprocess.run(
                args,
                stdin=source,
                stdout=target,
                stderr=subprocess.PIPE,
                check=False,
                timeout=120,
            )
    if result.returncode != 0:
        raise RuntimeError(f"PostgreSQL client failed: {command[0]} (exit {result.returncode})")
    return result.stderr


def run() -> dict[str, Any]:
    admin_url = validated_admin_url(
        os.environ.get("RECOVERY_ADMIN_DATABASE_URL", ""),
        ci=os.environ.get("CI"),
        github_actions=os.environ.get("GITHUB_ACTIONS"),
    )
    container_id = validated_container_id(os.environ.get("RECOVERY_POSTGRES_CONTAINER_ID"))
    client_version = verify_container(container_id)
    config = Config("alembic.ini")
    if ScriptDirectory.from_config(config).get_current_head() != HEAD_REVISION:
        raise RuntimeError("Recovery drill must be reviewed for the current migration head")

    suffix = uuid4().hex[:12]
    source_name = f"clustering_recovery_src_{suffix}"
    restored_name = f"clustering_recovery_restored_{suffix}"
    admin_engine = create_engine(admin_url, pool_pre_ping=True)
    try:
        _new_database(admin_engine, source_name)
        _new_database(admin_engine, restored_name)
    finally:
        admin_engine.dispose()
    source_url = admin_url.set(database=source_name)
    restored_url = admin_url.set(database=restored_name)
    source_engine = create_engine(source_url, pool_pre_ping=True)
    restored_engine = create_engine(restored_url, pool_pre_ping=True)
    try:
        _assert_empty(source_engine)
        _assert_empty(restored_engine)
        _migrate(config, source_url, BASE_REVISION)
        _seed(source_engine)
        baseline = _manifest(source_engine)
        if (
            baseline.revision != BASE_REVISION
            or sum(entry["rows"] for entry in baseline.tables.values()) < 8
        ):
            raise RuntimeError("Recovery drill lacks the expected synthetic data")

        with tempfile.TemporaryDirectory(prefix="clustering-recovery-") as temporary:
            archive = Path(temporary) / "baseline.dump"
            backup_started = perf_counter()
            _docker_client(
                container_id,
                ["pg_dump", "-U", "clustering_ci", "-Fc", "-d", source_name],
                output_path=archive,
            )
            backup_seconds = perf_counter() - backup_started
            archive_bytes = archive.stat().st_size
            if archive_bytes == 0:
                raise RuntimeError("Recovery drill produced an empty backup archive")
            with archive.open("rb") as stream:
                archive_sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
            _docker_client(container_id, ["pg_restore", "--list"], input_path=archive)

            _migrate(config, source_url, HEAD_REVISION)
            upgraded = _manifest(
                source_engine,
                only_tables=set(baseline.tables),
                only_columns=baseline.columns,
            )
            _require_same_data(upgraded, baseline, HEAD_REVISION)
            _require_new_tables_empty(source_engine, set(baseline.tables))
            _migrate(config, source_url, BASE_REVISION, down=True)
            downgraded = _manifest(source_engine)
            _require_same_data(downgraded, baseline, BASE_REVISION)

            restore_started = perf_counter()
            _docker_client(
                container_id,
                [
                    "pg_restore",
                    "--single-transaction",
                    "--no-owner",
                    "--no-acl",
                    "-U",
                    "clustering_ci",
                    "-d",
                    restored_name,
                ],
                input_path=archive,
            )
            restored = _manifest(restored_engine)
            _require_same_data(restored, baseline, BASE_REVISION)
            restore_rto_seconds = perf_counter() - restore_started

        report = {
            "status": "passed",
            "ci_sha": os.environ.get("GITHUB_SHA", ""),
            "ci_run_id": os.environ.get("GITHUB_RUN_ID", ""),
            "postgres_client": client_version,
            "source_revision": BASE_REVISION,
            "migration_head": HEAD_REVISION,
            "restored_revision": restored.revision,
            "tables": baseline.tables,
            "data_sha256": baseline.sha256,
            "archive_sha256": archive_sha256,
            "archive_bytes": archive_bytes,
            "backup_seconds": round(backup_seconds, 6),
            "restore_rto_seconds": round(restore_rto_seconds, 6),
            "synthetic_observed_rpo_seconds": 0.0,
            "synthetic_lost_rows": 0,
            "rpo_condition": "writes paused before backup and through restore",
        }
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return report
    finally:
        source_engine.dispose()
        restored_engine.dispose()


def main() -> int:
    try:
        result = run()
    except Exception as error:
        # The artifact must not retain a stale success result or expose a DSN.
        failure = {
            "status": "failed",
            "ci_sha": os.environ.get("GITHUB_SHA", ""),
            "ci_run_id": os.environ.get("GITHUB_RUN_ID", ""),
            "error_type": type(error).__name__,
        }
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(
            json.dumps(failure, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print("Recovery drill failed; inspect the audit artifact.", file=sys.stderr)
        return 1
    print(
        f"Recovery drill passed: {len(result['tables'])} tables, "
        f"backup {result['backup_seconds']}s, verified restore {result['restore_rto_seconds']}s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
