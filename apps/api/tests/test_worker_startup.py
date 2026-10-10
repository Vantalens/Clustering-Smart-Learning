import json

import pytest
from sqlalchemy import create_engine, text

from apps.api.app.persistence.revision import REQUIRED_REVISION
from workers.observer import main as worker


@pytest.mark.parametrize(
    "enabled,mode,reason",
    [
        ("false", "postgres", "feature_flag_disabled"),
        ("true", "memory", "postgres_required"),
    ],
)
def test_main_disabled_paths_do_not_connect(monkeypatch, capsys, enabled, mode, reason):
    monkeypatch.setenv("OBSERVER_ENABLED", enabled)
    monkeypatch.setenv("PERSISTENCE_MODE", mode)
    monkeypatch.setattr(
        worker, "create_engine", lambda *_args, **_kw: pytest.fail("must not connect")
    )
    worker.main()
    assert json.loads(capsys.readouterr().out)["reason"] == reason


@pytest.mark.parametrize(
    "revision,accepted",
    [(REQUIRED_REVISION, True), ("20261003_0004", False), ("future-unknown", False)],
)
def test_actual_main_revision_guard_and_batch_dispatch(monkeypatch, capsys, revision, accepted):
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num varchar(32))"))
        connection.execute(
            text("INSERT INTO alembic_version VALUES (:revision)"), {"revision": revision}
        )
    monkeypatch.setenv("OBSERVER_ENABLED", "true")
    monkeypatch.setenv("PERSISTENCE_MODE", "postgres")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://fixture@127.0.0.1/synthetic")
    monkeypatch.setattr(worker, "create_engine", lambda *_args, **_kw: engine)
    calls = []

    def batch(actual, **kwargs):
        assert actual is engine
        calls.append(kwargs)
        return {"examined": 1, "processed": 1, "candidate_created": 0, "leased": 0}

    monkeypatch.setattr(worker, "run_batch", batch)
    if accepted:
        worker.main()
        assert len(calls) == 1 and calls[0]["limit"] == 50
        assert calls[0]["worker_id"].startswith("observer-")
        assert json.loads(capsys.readouterr().out)["status"] == "ok"
    else:
        with pytest.raises(RuntimeError, match="migration"):
            worker.main()
        assert not calls


@pytest.mark.parametrize(
    "url,limit,message",
    [
        ("sqlite://", "50", "psycopg"),
        ("postgresql+psycopg://fixture@127.0.0.1/synthetic", "not-a-number", "integer"),
    ],
)
def test_main_rejects_invalid_operational_inputs(monkeypatch, url, limit, message):
    monkeypatch.setenv("OBSERVER_ENABLED", "true")
    monkeypatch.setenv("PERSISTENCE_MODE", "postgres")
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("OBS_MAX_SESSIONS", limit)
    with pytest.raises(RuntimeError, match=message):
        worker.main()
