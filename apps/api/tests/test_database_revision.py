from __future__ import annotations

import json

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine

from apps.api.app.persistence.revision import (
    CURRENT_DATABASE_REVISION,
    require_current_database_revision,
)
from workers.observer import main as observer_main


def _revision_engine(revisions: tuple[str, ...]):
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE alembic_version (version_num VARCHAR(32))")
        for revision in revisions:
            connection.exec_driver_sql(
                "INSERT INTO alembic_version (version_num) VALUES (?)", (revision,)
            )
    return engine


def test_runtime_revision_matches_the_single_alembic_head() -> None:
    heads = ScriptDirectory.from_config(Config("alembic.ini")).get_heads()
    assert heads == [CURRENT_DATABASE_REVISION]


@pytest.mark.parametrize("revisions", [(), ("20261003_0004",), ("unknown",), ("a", "b")])
def test_revision_gate_rejects_any_state_other_than_the_current_head(
    revisions: tuple[str, ...],
) -> None:
    engine = _revision_engine(revisions)
    try:
        with engine.connect() as connection:
            with pytest.raises(RuntimeError, match="requires database migration"):
                require_current_database_revision(connection, component="test")
    finally:
        engine.dispose()


def test_observer_main_starts_at_current_revision(monkeypatch, capsys) -> None:
    engine = _revision_engine((CURRENT_DATABASE_REVISION,))
    expected = {"examined": 1, "processed": 1, "candidate_created": 0, "leased": 0}
    monkeypatch.setenv("OBSERVER_ENABLED", "true")
    monkeypatch.setenv("PERSISTENCE_MODE", "postgres")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://observer.invalid/test")
    monkeypatch.setattr(observer_main, "create_engine", lambda *args, **kwargs: engine)
    monkeypatch.setattr(observer_main, "run_batch", lambda *args, **kwargs: expected)

    observer_main.main()

    assert json.loads(capsys.readouterr().out) == {
        "worker": "observer",
        "status": "ok",
        **expected,
    }


def test_observer_main_rejects_an_old_revision_before_processing(monkeypatch) -> None:
    engine = _revision_engine(("20261003_0004",))
    batch_called = False

    def unexpected_batch(*args, **kwargs):
        nonlocal batch_called
        batch_called = True

    monkeypatch.setenv("OBSERVER_ENABLED", "true")
    monkeypatch.setenv("PERSISTENCE_MODE", "postgres")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://observer.invalid/test")
    monkeypatch.setattr(observer_main, "create_engine", lambda *args, **kwargs: engine)
    monkeypatch.setattr(observer_main, "run_batch", unexpected_batch)

    with pytest.raises(RuntimeError, match=CURRENT_DATABASE_REVISION):
        observer_main.main()

    assert batch_called is False
