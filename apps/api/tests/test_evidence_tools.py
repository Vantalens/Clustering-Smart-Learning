import copy

import pytest

from scripts.evaluate_innovation import CONDITIONS, LABELS, evaluate
from scripts.evidence_bundle import REQUIRED_REVIEWS, bundle, check_candidate
from scripts.local_tutor import validated_settings


def measured_fixture():
    rows = []
    for index, label in enumerate((*LABELS, None)):
        for condition in CONDITIONS:
            rows.append(
                {
                    "sampleId": f"test-{index}",
                    "condition": condition,
                    "split": "test",
                    "participantId": f"synthetic-{index}",
                    "templateId": f"heldout-{index}",
                    "label": label,
                    "prediction": label,
                    "citationIds": ["frame-1"],
                    "validEvidenceIds": ["frame-1"],
                    "evidenceSufficient": label is not None,
                }
            )
    return {"review": {"status": "synthetic"}, "rows": rows}


def test_ablation_measures_labels_citations_and_refusals_without_learning_claims():
    data = measured_fixture()
    data["rows"][0]["prediction"] = "MC-02"
    data["rows"][0]["citationIds"] = ["foreign-frame"]
    with pytest.raises(ValueError, match="opt-in"):
        evaluate(data)
    result = evaluate(data, allow_synthetic=True)
    partial = result["conditions"]["dialogue"]
    assert partial["macroF1"] == pytest.approx((10 + 2 / 3) / 12)
    assert partial["citationAccuracy"] == pytest.approx(12 / 13)
    assert partial["falsePositiveRate"] == 0
    assert partial["insufficientEvidenceRefusalRate"] == 1
    assert len(partial["failures"]) == 1
    assert result["conditions"]["dialogue_state"]["macroF1"] == 1
    assert not result["learningEffectEstablished"]


def test_ablation_rejects_leakage_mismatched_samples_and_missing_review():
    data = measured_fixture()
    leaked = copy.deepcopy(data["rows"][0])
    leaked.update(sampleId="train-one", split="train")
    data["rows"].append(leaked)
    with pytest.raises(ValueError, match="leakage"):
        evaluate(data, allow_synthetic=True)
    data = measured_fixture()
    data["rows"].pop()
    with pytest.raises(ValueError, match="same held-out"):
        evaluate(data, allow_synthetic=True)
    data = measured_fixture()
    data["review"] = {"status": "pending"}
    with pytest.raises(ValueError, match="Teacher-frozen"):
        evaluate(data)


def test_candidate_needs_matching_signatures_two_runs_and_clean_main(monkeypatch):
    import scripts.evidence_bundle as archive_tools

    # Policy fixture only; actual CLI obtains this identity from Git and source bytes.
    manifest = {"dirty": True, "branch": "agent/task", "sourceCommit": "fixed-sha",
        "sourceTreeDigest": "a" * 64}
    current = dict(manifest)
    monkeypatch.setattr(archive_tools, "repository_identity", lambda: dict(current))
    assert not check_candidate(manifest, {})["eligible"]
    manifest.update(dirty=False, branch="main")
    current.update(dirty=False, branch="main")
    reviews = {
        key: {
            "status": "signed",
            "reviewer": "test-fixture",
            "date": "test-date",
            "sourceCommit": "fixed-sha",
            "runs": 2,
            "maxMinutes": 25,
        }
        for key in REQUIRED_REVIEWS
    }
    for name in (
        "full_e2e",
        "candidate_p95",
        "candidate_restore",
        "observability",
        "security_review",
    ):
        reviews[name] = {"status": "passed", "sourceCommit": "fixed-sha"}
    assert check_candidate(manifest, reviews)["eligible"]
    for field, changed in (("sourceCommit", "old-sha"), ("branch", "agent/changed"),
        ("dirty", True), ("sourceTreeDigest", "b" * 64)):
        original = current[field]
        current[field] = changed
        assert f"current repository identity mismatch: {field}" in (
            check_candidate(manifest, reviews)["blockers"]
        )
        current[field] = original
    reviews["education"]["sourceCommit"] = "old-sha"
    reviews["non_author_reproduction"]["runs"] = 1
    assert len(check_candidate(manifest, reviews)["blockers"]) == 2


def test_candidate_identity_read_failure_is_explicit_and_fails_closed(monkeypatch):
    import scripts.evidence_bundle as archive_tools

    def unavailable(*args, **kwargs):
        raise OSError("fixture Git unavailable")
    monkeypatch.setattr(archive_tools.subprocess, "check_output", unavailable)
    result = check_candidate({"dirty": False, "branch": "main", "sourceCommit": "fixture"}, {})
    assert not result["eligible"]
    assert "cannot verify current repository identity" in result["blockers"]


def test_credential_archive_rejection_leaves_no_partial_zip(tmp_path, monkeypatch):
    import scripts.evidence_bundle as archive_tools

    monkeypatch.setattr(archive_tools, "ROOT", tmp_path)
    private = tmp_path / "local-tutor"
    private.mkdir()
    (private / "runtime.json").write_text('{"synthetic-secret": "fixture-only"}')
    with pytest.raises(ValueError, match="credentials"):
        bundle([private / "runtime.json"], tmp_path)
    assert not (tmp_path / "evidence.zip").exists()


def test_local_settings_cannot_redirect_migration_or_enable_external_provider():
    data = {
        "DATABASE_URL": "postgresql+psycopg://csl:synthetic@127.0.0.1:55432/clustering_synthetic",
        "TUTOR_PROVIDER": "deepseek",
        "APP_ENV": "production",
    }
    assert validated_settings(data)["TUTOR_PROVIDER"] == "stub"
    assert validated_settings(data)["APP_ENV"] == "local"
    assert validated_settings(data)["API_PROXY_TARGET"] == "http://127.0.0.1:8000"
    assert validated_settings({**data, "LOCAL_API_PORT": "18000",
        "API_PROXY_TARGET": "https://external.example.invalid"})["API_PROXY_TARGET"] == (
        "http://127.0.0.1:18000"
    )
    for invalid_port in (True, 0, 65536, "localhost:18000", " 18000"):
        with pytest.raises(ValueError, match="LOCAL_API_PORT"):
            validated_settings({**data, "LOCAL_API_PORT": invalid_port})
    for wrong in (
        "postgresql+psycopg://csl:p@other:55432/clustering_synthetic",
        data["DATABASE_URL"] + "?host=other",
    ):
        with pytest.raises(ValueError, match="isolated"):
            validated_settings({"DATABASE_URL": wrong})
