"""Long persisted history and independent-user concurrency in the named synthetic sandbox."""

from __future__ import annotations

import argparse
import json
import os
import random
import secrets
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx
from sqlalchemy import create_engine

from apps.api.app.auth.service import AuthService
from scripts.benchmark_algorithms import p95
from scripts.local_tutor import validated_settings

ORIGIN = "http://127.0.0.1:3000"


def sample():
    validated_settings({"DATABASE_URL": os.environ["DATABASE_URL"]})
    rng = random.Random(20261010)
    points = [
        {"id": f"p{i}", "x": rng.gauss(i % 2 * 5, 0.3), "y": rng.gauss(i % 2 * 5, 0.3)}
        for i in range(500)
    ]
    engine = create_engine(os.environ["DATABASE_URL"])
    clients = []
    sessions = []
    try:
        for _ in range(3):
            email, password = (
                f"history-bench-{uuid4().hex}@example.invalid",
                secrets.token_urlsafe(20) + "9",
            )
            AuthService(engine, ORIGIN).register(email, password)
            client = httpx.Client(base_url=ORIGIN, headers={"Origin": ORIGIN}, timeout=90)
            clients.append(client)
            client.post(
                "/api/v1/auth/login", json={"email": email, "password": password}
            ).raise_for_status()
            client.headers["X-CSRF-Token"] = client.cookies.get("csl_csrf")
            response = client.post(
                "/api/v1/sessions",
                json={"knowledgeNodeId": "dbscan.neighborhood"},
                headers={"Idempotency-Key": str(uuid4())},
            )
            response.raise_for_status()
            sessions.append(response.json()["id"])

        def initialize(index, algorithm, configuration):
            response = clients[index].post(
                "/api/v1/experiments/initialize",
                json={
                    "sessionId": sessions[index],
                    "algorithm": algorithm,
                    "randomSeed": 7,
                    "dataset": {"datasetVersion": "history-benchmark-v1", "points": points},
                    "configuration": configuration,
                },
                headers={"Idempotency-Key": str(uuid4())},
            )
            response.raise_for_status()
            return response.json()["experimentId"]

        experiment = initialize(0, "dbscan", {"eps": 0.5, "minSamples": 3})
        steps = []
        for version in range(1, 51):
            started = perf_counter()
            response = clients[0].post(
                "/api/v1/experiments/step",
                json={"experimentId": experiment, "expectedVersion": version},
                headers={"Idempotency-Key": str(uuid4())},
            )
            response.raise_for_status()
            steps.append(round((perf_counter() - started) * 1000, 3))
        reads = []
        for _ in range(23):
            started = perf_counter()
            response = clients[0].get(f"/api/v1/experiments/{experiment}")
            response.raise_for_status()
            reads.append(round((perf_counter() - started) * 1000, 3))
        reads = reads[3:]
        parallel = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            for _ in range(20):
                started = perf_counter()
                futures = [
                    pool.submit(
                        initialize, index, "spectral", {"k": 2, "nNeighbors": 5, "sigma": 1}
                    )
                    for index in (1, 2)
                ]
                for future in futures:
                    future.result()
                parallel.append(round((perf_counter() - started) * 1000, 3))
        return {
            "evidenceKind": "local-synthetic",
            "candidateAcceptance": False,
            "points": 500,
            "historyCommands": 51,
            "historyVersion": 51,
            "stepMs": steps,
            "stepP95Ms": p95(steps),
            "snapshotMs": reads,
            "snapshotP95Ms": p95(reads),
            "snapshotSamples": 20,
            "snapshotWarmup": 3,
            "independentUserConcurrentMs": parallel,
            "concurrentPairP95Ms": p95(parallel),
            "quantileMethod": "nearest-rank ceil(0.95*N)",
            "knownLimits": "One workstation, local dev proxy; no canvas or cross-device timings",
        }
    finally:
        for client in clients:
            client.close()
        engine.dispose()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = sample()
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key.endswith("P95Ms")}))


if __name__ == "__main__":
    main()
