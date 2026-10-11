"""Fixed synthetic local HTTP sampling; raw observations never imply RC acceptance."""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import random
import secrets
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from time import perf_counter
from uuid import uuid4

import httpx
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from apps.api.app.auth.service import AuthService

CONFIGURATIONS = {
    "kmeans": {"k": 2, "maxIterations": 20},
    "dbscan": {"eps": 0.5, "minSamples": 3},
    "agglomerative": {"k": 2, "linkage": "average"},
    "gmm": {"k": 2, "maxIterations": 20, "regularization": 0.001},
    "spectral": {"k": 2, "nNeighbors": 5, "sigma": 1},
    "fuzzy_cmeans": {"k": 2, "fuzzifier": 2, "maxIterations": 20},
}


def p95(samples):
    return sorted(samples)[math.ceil(0.95 * len(samples)) - 1]


def benchmark(origin: str, *, samples: int, warmup: int, points: int):
    if origin != "http://127.0.0.1:3000":
        raise ValueError("This sampler only targets the documented local synthetic sandbox")
    url = make_url(os.environ["DATABASE_URL"])
    if (url.host, url.port, url.database) != (
        "127.0.0.1",
        55432,
        "clustering_synthetic",
    ) or url.query:
        raise ValueError(
            "Benchmark may only create fixtures in the task's local synthetic database"
        )
    if not 5 <= samples <= 25 or not 1 <= warmup <= 5 or not 2 <= points <= 500:
        raise ValueError("Sampling bounds exceeded")
    rng = random.Random(20261010)
    dataset = [
        {"id": f"p{i}", "x": rng.gauss((i % 2) * 5, 0.3), "y": rng.gauss((i % 2) * 5, 0.3)}
        for i in range(points)
    ]
    engine = create_engine(os.environ["DATABASE_URL"])
    report = {
        "evidenceKind": "local-synthetic",
        "candidateAcceptance": False,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor(),
            "cpuCount": os.cpu_count(),
        },
        "points": points,
        "samplesPerAlgorithm": samples,
        "warmup": warmup,
        "quantileMethod": "nearest-rank ceil(0.95*N), no interpolation",
        "datasetSeed": 20261010,
        "runFrameLimit": 100,
        "samplingScope": "init plus all bounded batches until terminal; full run separately",
        "items": {},
        "healthDuringComputeMs": [],
    }
    active, stopped = Event(), Event()

    def sample_health():
        # Reuse one connection; do not include client construction in HTTP latency.
        with httpx.Client(base_url="http://127.0.0.1:8000", timeout=10) as health_client:
            health_client.get("/health/live").raise_for_status()
            while not stopped.wait(0.2):
                if not active.is_set():
                    continue
                started = perf_counter()
                response = health_client.get("/health/live")
                response.raise_for_status()
                report["healthDuringComputeMs"].append(round((perf_counter() - started) * 1000, 3))

    pool = ThreadPoolExecutor(max_workers=1)
    health_future = pool.submit(sample_health)
    try:
        for algorithm, configuration in CONFIGURATIONS.items():
            with httpx.Client(base_url=origin, headers={"Origin": origin}, timeout=90) as client:
                timings = {
                    "initializeMs": [],
                    "runMs": [],
                    "fullRunMs": [],
                    "statusCodes": [],
                    "batchesPerRun": [],
                    "terminalReasons": [],
                }
                for index in range(warmup + samples):
                    # Untimed operator fixture creation; HTTP still uses normal Cookie/CSRF checks.
                    # Per-sample fixtures keep complete multi-batch runs within owner rate limits.
                    issued = AuthService(engine, origin).register(
                        f"benchmark-{uuid4().hex}@example.invalid", secrets.token_urlsafe(20) + "9"
                    )
                    client.cookies.clear()
                    client.cookies.set("csl_access", issued.access_token)
                    client.cookies.set("csl_csrf", issued.csrf_token)
                    client.headers["X-CSRF-Token"] = issued.csrf_token
                    session = client.post(
                        "/api/v1/sessions",
                        json={"knowledgeNodeId": "distance.basics"},
                        headers={"Idempotency-Key": str(uuid4())},
                    )
                    session.raise_for_status()
                    active.set()
                    started = perf_counter()
                    initialized = client.post(
                        "/api/v1/experiments/initialize",
                        json={
                            "sessionId": session.json()["id"],
                            "algorithm": algorithm,
                            "randomSeed": 7,
                            "dataset": {"datasetVersion": "benchmark-fixed-v1", "points": dataset},
                            "configuration": configuration,
                        },
                        headers={"Idempotency-Key": str(uuid4())},
                    )
                    init_ms = (perf_counter() - started) * 1000
                    initialized.raise_for_status()
                    full_started = perf_counter()
                    batch_ms, codes = [], [initialized.status_code]
                    version = 1
                    for batch in range(50):
                        started = perf_counter()
                        run = client.post(
                            "/api/v1/experiments/run",
                            json={
                                "experimentId": initialized.json()["experimentId"],
                                "expectedVersion": version,
                                "maxFrames": 100,
                            },
                            headers={"Idempotency-Key": str(uuid4())},
                        )
                        elapsed = (perf_counter() - started) * 1000
                        run.raise_for_status()
                        batch_ms.append(round(elapsed, 3))
                        codes.append(run.status_code)
                        payload = run.json()
                        version = payload["version"]
                        if payload["terminationReason"] != "frame_limit":
                            break
                    else:
                        raise RuntimeError("Full run exceeded the bounded benchmark limit")
                    full_ms = (perf_counter() - full_started) * 1000
                    active.clear()
                    if index >= warmup:
                        timings["initializeMs"].append(round(init_ms, 3))
                        timings["runMs"].extend(batch_ms)
                        timings["fullRunMs"].append(round(full_ms, 3))
                        timings["statusCodes"].append(codes)
                        timings["batchesPerRun"].append(len(batch_ms))
                        timings["terminalReasons"].append(payload["terminationReason"])
                timings["configuration"] = configuration
                timings["initializeP95Ms"] = p95(timings["initializeMs"])
                timings["runP95Ms"] = p95(timings["runMs"])
                timings["fullRunP95Ms"] = p95(timings["fullRunMs"])
                report["items"][algorithm] = timings
                print(
                    f"Measured {algorithm}: init P95 {timings['initializeP95Ms']:.1f}ms, "
                    f"bounded batch P95 {timings['runP95Ms']:.1f}ms, "
                    f"full run P95 {timings['fullRunP95Ms']:.1f}ms",
                    flush=True,
                )

        stopped.set()
        health_future.result(timeout=15)
        report["healthDuringComputeSamples"] = len(report["healthDuringComputeMs"])
        report["healthDuringComputeP95Ms"] = (
            p95(report["healthDuringComputeMs"]) if report["healthDuringComputeMs"] else None
        )
        report["target500MsMet"] = all(
            item["initializeP95Ms"] <= 500 and item["runP95Ms"] <= 500
            for item in report["items"].values()
        )
        return report
    finally:
        stopped.set()
        pool.shutdown(wait=True)
        engine.dispose()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--points", type=int, default=500)
    args = parser.parse_args()
    result = benchmark(
        "http://127.0.0.1:3000", samples=args.samples, warmup=args.warmup, points=args.points
    )
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
