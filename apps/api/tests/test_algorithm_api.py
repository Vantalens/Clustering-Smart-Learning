from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from apps.api.app.main import app

client = TestClient(app)


def _request(algorithm: str, configuration: dict[str, object]) -> dict[str, object]:
    return {
        "sessionId": str(uuid4()),
        "dataset": {
            "datasetVersion": "two-clusters-v1",
            "points": [
                {"id": "p3", "x": 10, "y": 0},
                {"id": "p1", "x": 0, "y": 0},
                {"id": "p4", "x": 10.1, "y": 0},
                {"id": "p2", "x": 0.1, "y": 0},
            ],
        },
        "randomSeed": 7,
        "algorithm": algorithm,
        "configuration": configuration,
    }


@pytest.mark.parametrize(
    "algorithm,configuration",
    [
        ("dbscan", {"eps": 0.2, "minSamples": 2}),
        ("agglomerative", {"k": 2, "linkage": "average"}),
        ("gmm", {"k": 2, "regularization": 0.001}),
        ("spectral", {"k": 2, "nNeighbors": 2, "sigma": 1}),
        ("fuzzy_cmeans", {"k": 2, "fuzzifier": 2}),
    ],
)
def test_new_algorithms_initialize_step_run_and_reset(
    algorithm: str, configuration: dict[str, object]
) -> None:
    initial = client.post(
        "/api/v1/experiments/initialize",
        json=_request(algorithm, configuration),
        headers={"Idempotency-Key": f"init-{uuid4()}"},
    )
    assert initial.status_code == 200, initial.text
    snapshot = initial.json()
    assert snapshot["algorithm"] == algorithm
    assert snapshot["frames"][0]["payload"]["phase"] == "initialized"
    experiment_id = snapshot["experimentId"]

    step = client.post(
        "/api/v1/experiments/step",
        json={"experimentId": experiment_id, "expectedVersion": 1},
        headers={"Idempotency-Key": f"step-{uuid4()}"},
    )
    assert step.status_code == 200, step.text
    assert step.json()["frame"]["algorithm"] == algorithm

    run = client.post(
        "/api/v1/experiments/run",
        json={"experimentId": experiment_id, "expectedVersion": 2},
        headers={"Idempotency-Key": f"run-{uuid4()}"},
    )
    assert run.status_code == 200, run.text
    assert run.json()["converged"] is True
    assert run.json()["frames"][-1]["payload"]["phase"] == "complete"
    assert run.json()["frames"][-1]["terminal"] is True

    reset = client.post(
        f"/api/v1/experiments/{experiment_id}/reset",
        json={"experimentId": experiment_id, "expectedVersion": 3},
        headers={"Idempotency-Key": f"reset-{uuid4()}"},
    )
    assert reset.status_code == 200, reset.text
    assert reset.json()["frame"]["payload"]["phase"] == "initialized"


def test_capabilities_disclose_actual_executable_subset() -> None:
    response = client.get("/api/v1/algorithms")
    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 6
    assert [item["id"] for item in items if item["status"] == "available"] == [
        "kmeans", "dbscan", "agglomerative", "gmm", "spectral", "fuzzy_cmeans"
    ]
    assert next(item for item in items if item["id"] == "dbscan")["metricIds"] == []


@pytest.mark.parametrize(
    "algorithm,configuration",
    [
        (
            "gmm",
            {
                "k": 2,
                "maxIterations": 1,
                "tolerance": 0,
                "regularization": 0.001,
            },
        ),
        (
            "fuzzy_cmeans",
            {"k": 2, "fuzzifier": 2, "maxIterations": 1, "tolerance": 0},
        ),
    ],
)
def test_iterative_key_stage_exhaustion_is_terminal_but_not_converged(
    algorithm: str, configuration: dict[str, object]
) -> None:
    initial = client.post(
        "/api/v1/experiments/initialize",
        json=_request(algorithm, configuration),
        headers={"Idempotency-Key": f"exhaustion-init-{uuid4()}"},
    )
    assert initial.status_code == 200, initial.text

    run = client.post(
        "/api/v1/experiments/run",
        json={
            "experimentId": initial.json()["experimentId"],
            "expectedVersion": 1,
        },
        headers={"Idempotency-Key": f"exhaustion-run-{uuid4()}"},
    )
    assert run.status_code == 200, run.text
    final_frame = run.json()["frames"][-1]
    assert final_frame["terminal"] is True
    assert final_frame["payload"]["converged"] is False
    assert final_frame["payload"]["terminationReason"] == "max_iterations"


def test_algorithm_configuration_mismatch_is_rejected() -> None:
    response = client.post(
        "/api/v1/experiments/initialize",
        json=_request("dbscan", {"k": 2, "linkage": "average"}),
        headers={"Idempotency-Key": f"mismatch-{uuid4()}"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_long_dbscan_run_is_bounded_and_resumable() -> None:
    request = _request("dbscan", {"eps": 0.2, "minSamples": 2})
    initial = client.post(
        "/api/v1/experiments/initialize",
        json=request,
        headers={"Idempotency-Key": f"chunk-init-{uuid4()}"},
    )
    assert initial.status_code == 200
    experiment_id = initial.json()["experimentId"]
    version = 1
    seen_steps: list[int] = []
    while True:
        key = f"chunk-{uuid4()}"
        response = client.post(
            "/api/v1/experiments/run",
            json={"experimentId": experiment_id, "expectedVersion": version, "maxFrames": 3},
            headers={"Idempotency-Key": key},
        )
        assert response.status_code == 200
        assert response.json() == client.post(
            "/api/v1/experiments/run",
            json={"experimentId": experiment_id, "expectedVersion": version, "maxFrames": 3},
            headers={"Idempotency-Key": key},
        ).json()
        body = response.json()
        assert 1 <= len(body["frames"]) <= 3
        seen_steps.extend(frame["stepIndex"] for frame in body["frames"])
        version = body["version"]
        if body["converged"]:
            assert body["terminationReason"] == "all_points_visited"
            break
        assert body["terminationReason"] == "frame_limit"
    assert seen_steps == list(range(1, seen_steps[-1] + 1))
