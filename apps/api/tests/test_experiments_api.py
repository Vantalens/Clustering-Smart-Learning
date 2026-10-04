from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient

from apps.api.app.main import app

client = TestClient(app)


def initialize_payload(*, seed: int = 7) -> dict[str, object]:
    return {
        "sessionId": str(uuid4()),
        "dataset": {
            "datasetVersion": "dataset-test-v1",
            "points": [
                {"id": "p2", "x": 10.0, "y": 10.0},
                {"id": "p1", "x": 0.0, "y": 0.0},
                {"id": "p3", "x": 0.0, "y": 1.0},
                {"id": "p4", "x": 10.0, "y": 11.0},
            ],
        },
        "preprocessVersion": "none-v1",
        "randomSeed": seed,
        "configuration": {
            "k": 2,
            "initialization": "kmeans++",
            "maxIterations": 20,
            "tolerance": 0.0001,
        },
    }


def mutation_headers(prefix: str) -> dict[str, str]:
    return {"Idempotency-Key": f"{prefix}-{uuid4()}"}


def test_initialize_is_idempotent_and_returns_initialized_snapshot() -> None:
    payload = initialize_payload()
    headers = {"Idempotency-Key": f"init-{uuid4()}"}

    first = client.post("/api/v1/experiments/initialize", json=payload, headers=headers)
    replay = client.post("/api/v1/experiments/initialize", json=payload, headers=headers)

    assert first.status_code == 200
    assert replay.status_code == 200
    assert replay.json() == first.json()
    assert first.json()["version"] == 1
    assert first.json()["frames"][0]["payload"]["phase"] == "initialized"
    assert first.json()["frames"][0]["objectIds"][-2:] == ["c1", "c2"]


def test_full_initialize_step_run_reset_step_flow() -> None:
    response = client.post(
        "/api/v1/experiments/initialize",
        json=initialize_payload(),
        headers={"Idempotency-Key": f"flow-{uuid4()}"},
    )
    assert response.status_code == 200
    snapshot = response.json()
    experiment_id = snapshot["experimentId"]

    step = client.post(
        "/api/v1/experiments/step",
        json={"experimentId": experiment_id, "expectedVersion": 1},
        headers=mutation_headers("step"),
    )
    assert step.status_code == 200
    assert step.json()["version"] == 2
    assert step.json()["frame"]["payload"]["phase"] == "assign"

    run = client.post(
        "/api/v1/experiments/run",
        json={"experimentId": experiment_id, "expectedVersion": 2},
        headers=mutation_headers("run"),
    )
    assert run.status_code == 200
    assert run.json()["version"] == 3
    assert run.json()["frames"][-1]["payload"]["phase"] == "converged"

    reset = client.post(
        f"/api/v1/experiments/{experiment_id}/reset",
        json={"experimentId": experiment_id, "expectedVersion": 3},
        headers=mutation_headers("reset"),
    )
    assert reset.status_code == 200
    assert reset.json()["version"] == 4
    assert reset.json()["frame"]["payload"]["phase"] == "idle"

    reinitialize = client.post(
        "/api/v1/experiments/step",
        json={"experimentId": experiment_id, "expectedVersion": 4},
        headers=mutation_headers("reinitialize"),
    )
    assert reinitialize.status_code == 200
    assert reinitialize.json()["frame"]["payload"] == snapshot["frames"][0]["payload"]


def test_snapshot_read_returns_latest_confirmed_frames() -> None:
    created = client.post(
        "/api/v1/experiments/initialize",
        json=initialize_payload(),
        headers=mutation_headers("read-initialize"),
    ).json()
    experiment_id = created["experimentId"]
    client.post(
        "/api/v1/experiments/step",
        json={"experimentId": experiment_id, "expectedVersion": 1},
        headers=mutation_headers("read-step"),
    )

    snapshot = client.get(f"/api/v1/experiments/{experiment_id}")
    assert snapshot.status_code == 200
    assert snapshot.json()["version"] == 2
    assert len(snapshot.json()["frames"]) == 2
    assert client.get(f"/api/v1/experiments/{uuid4()}").status_code == 404


def test_manual_centers_are_deterministic_and_invalid_configuration_is_rejected() -> None:
    payload = initialize_payload()
    payload["configuration"] = {
        "k": 2,
        "initialization": "manual",
        "initialCenters": [
            {"id": "c1", "x": -1, "y": 0},
            {"id": "c2", "x": 11, "y": 10},
        ],
        "maxIterations": 20,
        "tolerance": 0.0001,
    }
    response = client.post(
        "/api/v1/experiments/initialize", json=payload, headers=mutation_headers("manual")
    )
    assert response.status_code == 200
    centers = response.json()["frames"][0]["payload"]["centers"]
    assert [(center["x"], center["y"], center["sourcePointId"]) for center in centers] == [
        (-1, 0, None),
        (11, 10, None),
    ]

    experiment_id = response.json()["experimentId"]
    reset = client.post(
        f"/api/v1/experiments/{experiment_id}/reset",
        json={"experimentId": experiment_id, "expectedVersion": 1},
        headers=mutation_headers("manual-reset"),
    )
    restarted = client.post(
        "/api/v1/experiments/step",
        json={"experimentId": experiment_id, "expectedVersion": 2},
        headers=mutation_headers("manual-restart"),
    )
    assert reset.status_code == 200
    assert restarted.json()["frame"]["payload"]["centers"] == centers

    payload["configuration"]["initialCenters"] = [{"id": "c1", "x": 0, "y": 0}]
    invalid = client.post(
        "/api/v1/experiments/initialize", json=payload, headers=mutation_headers("bad-manual")
    )
    assert invalid.status_code == 422

    payload["configuration"]["initialization"] = "random"
    assert client.post(
        "/api/v1/experiments/initialize", json=payload,
        headers=mutation_headers("nonmanual-centers"),
    ).status_code == 422


def test_idempotency_conflict_and_version_conflict_are_safe() -> None:
    key = f"conflict-{uuid4()}"
    payload = initialize_payload()
    first = client.post(
        "/api/v1/experiments/initialize",
        json=payload,
        headers={"Idempotency-Key": key},
    )
    experiment_id = first.json()["experimentId"]

    changed = initialize_payload(seed=8)
    changed_response = client.post(
        "/api/v1/experiments/initialize", json=changed, headers={"Idempotency-Key": key}
    )
    advanced = client.post(
        "/api/v1/experiments/step",
        json={"experimentId": experiment_id, "expectedVersion": 1},
        headers=mutation_headers("advanced"),
    )
    stale = client.post(
        "/api/v1/experiments/step",
        json={"experimentId": experiment_id, "expectedVersion": 1},
        headers=mutation_headers("stale"),
    )

    assert changed_response.status_code == 409
    assert changed_response.json()["code"] == "IDEMPOTENCY_KEY_CONFLICT"
    assert advanced.status_code == 200
    assert stale.status_code == 409
    assert stale.json()["code"] == "EXPERIMENT_VERSION_CONFLICT"
    assert stale.json()["details"]["currentVersion"] == 2


def test_validation_unknown_experiment_and_missing_idempotency_key() -> None:
    missing_key = client.post("/api/v1/experiments/initialize", json=initialize_payload())
    unknown = client.post(
        "/api/v1/experiments/step",
        json={"experimentId": str(uuid4()), "expectedVersion": 1},
        headers=mutation_headers("unknown"),
    )
    invalid_k = initialize_payload()
    invalid_k["configuration"]["k"] = 5
    invalid = client.post(
        "/api/v1/experiments/initialize",
        json=invalid_k,
        headers={"Idempotency-Key": f"invalid-{uuid4()}"},
    )

    assert missing_key.status_code == 400
    assert missing_key.json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"
    assert unknown.status_code == 404
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "K_EXCEEDS_POINT_COUNT"

    missing_mutation_key = client.post(
        "/api/v1/experiments/step",
        json={"experimentId": str(uuid4()), "expectedVersion": 1},
    )
    assert missing_mutation_key.status_code == 400
    assert missing_mutation_key.json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_same_expected_version_allows_only_one_mutation() -> None:
    response = client.post(
        "/api/v1/experiments/initialize",
        json=initialize_payload(),
        headers={"Idempotency-Key": f"concurrent-{uuid4()}"},
    )
    experiment_id = response.json()["experimentId"]

    def submit() -> int:
        return client.post(
            "/api/v1/experiments/step",
            json={"experimentId": experiment_id, "expectedVersion": 1},
            headers=mutation_headers("concurrent-step"),
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = list(executor.map(lambda _: submit(), range(2)))

    assert sorted(statuses) == [200, 409]


def test_step_run_and_reset_replay_same_idempotency_key() -> None:
    response = client.post(
        "/api/v1/experiments/initialize",
        json=initialize_payload(),
        headers=mutation_headers("replay-init"),
    )
    experiment_id = response.json()["experimentId"]

    step_request = {"experimentId": experiment_id, "expectedVersion": 1}
    first_step = client.post(
        "/api/v1/experiments/step",
        json=step_request,
        headers={"Idempotency-Key": "replay-step"},
    )
    replay_step = client.post(
        "/api/v1/experiments/step",
        json=step_request,
        headers={"Idempotency-Key": "replay-step"},
    )
    assert first_step.status_code == replay_step.status_code == 200
    assert replay_step.json() == first_step.json()

    run_request = {"experimentId": experiment_id, "expectedVersion": 2}
    first_run = client.post(
        "/api/v1/experiments/run",
        json=run_request,
        headers={"Idempotency-Key": "replay-run"},
    )
    replay_run = client.post(
        "/api/v1/experiments/run",
        json=run_request,
        headers={"Idempotency-Key": "replay-run"},
    )
    assert first_run.status_code == replay_run.status_code == 200
    assert replay_run.json() == first_run.json()

    reset_request = {"experimentId": experiment_id, "expectedVersion": 3}
    first_reset = client.post(
        f"/api/v1/experiments/{experiment_id}/reset",
        json=reset_request,
        headers={"Idempotency-Key": "replay-reset"},
    )
    replay_reset = client.post(
        f"/api/v1/experiments/{experiment_id}/reset",
        json=reset_request,
        headers={"Idempotency-Key": "replay-reset"},
    )
    assert first_reset.status_code == replay_reset.status_code == 200
    assert replay_reset.json() == first_reset.json()


def test_point_id_cannot_collide_with_generated_center_id() -> None:
    payload = initialize_payload()
    payload["dataset"]["points"][0]["id"] = "c1"
    response = client.post(
        "/api/v1/experiments/initialize",
        json=payload,
        headers=mutation_headers("center-id-collision"),
    )
    assert response.status_code == 422
