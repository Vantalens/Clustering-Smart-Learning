"""Safety checks for the disposable CI recovery drill."""

import json

import pytest

from scripts import postgres_recovery_drill as drill
from scripts.postgres_recovery_drill import validated_admin_url, validated_container_id

_BASE_URL = "postgresql+psycopg://clustering_ci:clustering_ci_password@127.0.0.1:5432/postgres"


def test_recovery_url_accepts_only_dedicated_ci_service() -> None:
    url = validated_admin_url(_BASE_URL, ci="true", github_actions="true")
    assert (url.host, url.database, url.username) == ("127.0.0.1", "postgres", "clustering_ci")


@pytest.mark.parametrize(
    ("url", "ci", "github_actions"),
    [
        (_BASE_URL, None, "true"),
        (_BASE_URL, "true", None),
        (_BASE_URL.replace("127.0.0.1", "db.internal"), "true", "true"),
        (_BASE_URL.replace("/postgres", "/clustering_ci"), "true", "true"),
        (_BASE_URL + "?hostaddr=10.0.0.8", "true", "true"),
        (_BASE_URL.replace("clustering_ci_password", "other"), "true", "true"),
    ],
)
def test_recovery_url_rejects_non_ci_or_other_database(
    url: str, ci: str | None, github_actions: str | None
) -> None:
    with pytest.raises(RuntimeError, match="Recovery drill"):
        validated_admin_url(url, ci=ci, github_actions=github_actions)


def test_recovery_container_requires_full_docker_id() -> None:
    valid = "a" * 64
    assert validated_container_id(valid) == valid
    for invalid in (None, "", "postgres", "a" * 63, "g" * 64):
        with pytest.raises(RuntimeError, match="service container ID"):
            validated_container_id(invalid)


@pytest.mark.parametrize(
    "name",
    ["postgres", "clustering_ci", "clustering_recovery_src_existing", 'bad"; DROP DATABASE x'],
)
def test_database_creation_rejects_names_outside_disposable_namespace(name: str) -> None:
    with pytest.raises(RuntimeError, match="disposable namespace"):
        drill._new_database(None, name)


def test_failed_drill_overwrites_stale_success_without_leaking_details(
    monkeypatch: pytest.MonkeyPatch, tmp_path, capsys: pytest.CaptureFixture[str]
) -> None:
    report_path = tmp_path / "drill.json"
    report_path.write_text('{"status":"passed"}', encoding="utf-8")
    monkeypatch.setattr(drill, "REPORT_PATH", report_path)
    monkeypatch.delenv("GITHUB_SHA", raising=False)
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)

    def fail() -> None:
        raise RuntimeError("synthetic secret in an upstream exception")

    monkeypatch.setattr(drill, "run", fail)
    assert drill.main() == 1
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report == {
        "status": "failed",
        "ci_sha": "",
        "ci_run_id": "",
        "error_type": "RuntimeError",
    }
    assert "synthetic secret" not in capsys.readouterr().err
