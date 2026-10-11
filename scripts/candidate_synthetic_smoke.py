"""Exercise candidate topology on loopback with synthetic data and explicit TLS trust."""

from __future__ import annotations

import argparse
import json
import secrets
import ssl
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / ".report_work/candidate-runtime"
PROJECT = "clustering-gap-20261010"
ORIGIN = "https://127.0.0.1:8443"
NGINX = (
    "nginx:stable-bookworm@sha256:552e7481ca93ffccd046aa658dbbed22caefbc09c66fa7cd247cbb90b8a5c609"
)


def docker(*args):
    result = subprocess.run(["docker", *args], cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"Docker operation failed: {args[0]} (private output withheld)")
    return result.stdout


def compose(*args):
    return docker(
        "compose",
        "--env-file",
        str(PRIVATE / "candidate.env"),
        "-p",
        PROJECT,
        "-f",
        str(ROOT / "infra/candidate/compose.yaml"),
        *args,
    )


def prepare():
    PRIVATE.mkdir(parents=True, exist_ok=True)
    path = PRIVATE / "settings.json"
    if path.exists():
        settings = json.loads(path.read_text(encoding="utf-8"))
    else:
        # No existing DSN, volume or external host is accepted by this rehearsal.
        settings = {
            "DB_PASSWORD": secrets.token_urlsafe(32),
            "OPERATIONS_TOKEN": secrets.token_urlsafe(32),
        }
        path.write_text(json.dumps(settings), encoding="utf-8")
    settings.update(
        {
            "API_IMAGE": docker(
                "image", "inspect", "clustering-gap-api:local", "--format", "{{.Id}}"
            ).strip(),
            "WEB_IMAGE": docker(
                "image", "inspect", "clustering-gap-web:local", "--format", "{{.Id}}"
            ).strip(),
            "NGINX_IMAGE": NGINX,
            "PUBLIC_SITE_URL": ORIGIN,
            "HTTPS_PORT": "8443",
            "TLS_CERT_FILE": (ROOT / ".report_work/candidate-tls/site.crt").as_posix(),
            "TLS_KEY_FILE": (ROOT / ".report_work/candidate-tls/site.key").as_posix(),
        }
    )
    volume = PROJECT + "_candidate-data"
    result = subprocess.run(["docker", "volume", "inspect", volume], capture_output=True, text=True)
    if result.returncode == 0:
        info = json.loads(result.stdout)[0]
        if info.get("Labels", {}).get("com.docker.compose.project") != PROJECT:
            raise ValueError("Unmanaged candidate volume; refusing to reuse it")
    (PRIVATE / "candidate.env").write_text(
        "".join(f"{key}={value}\n" for key, value in settings.items()), encoding="utf-8"
    )
    compose("config", "--quiet")
    return settings


def wait_ready(client):
    for _ in range(30):
        try:
            response = client.get("/health/ready")
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(1)
    raise RuntimeError("Candidate did not become ready")


def check(settings):
    trust = ssl.create_default_context(cafile=settings["TLS_CERT_FILE"])
    checks = {}
    # Exercise the built Next route directly: ingress /api/v1 normally bypasses Web.
    compose("exec", "-T", "web", "node", "-e", (
        "fetch('http://127.0.0.1:3000/api/v1/algorithms').then(async response => {"
        "if (!response.ok) process.exit(1);"
        "const data = await response.json();"
        "if (!Array.isArray(data.items) || data.items.length !== 6) process.exit(1);"
        "}).catch(() => process.exit(1));"
    ))
    checks["builtWebApiProxy"] = True
    with httpx.Client(
        base_url=ORIGIN, verify=trust, timeout=15, headers={"Origin": ORIGIN}
    ) as client:
        wait_ready(client)
        response = client.get("/learn")
        response.raise_for_status()
        checks["webHttps"] = True
        email, password = (
            f"candidate-{uuid4().hex}@example.invalid",
            secrets.token_urlsafe(20) + "9",
        )
        registration = client.post(
            "/api/v1/auth/register", json={"email": email, "password": password}
        )
        registration.raise_for_status()
        cookies = registration.headers.get_list("set-cookie")
        assert all("Secure" in value and "SameSite=lax" in value for value in cookies)
        assert all(
            "HttpOnly" in value
            for value in cookies
            if value.startswith(("csl_access=", "csl_refresh="))
        )
        checks["secureCookies"] = True
        client.headers["X-CSRF-Token"] = client.cookies.get("csl_csrf")
        original_refresh = client.cookies.get("csl_refresh")
        client.post("/api/v1/auth/refresh").raise_for_status()
        assert client.cookies.get("csl_refresh") != original_refresh
        client.headers["X-CSRF-Token"] = client.cookies.get("csl_csrf")
        checks["credentialRotation"] = True
        body = {"knowledgeNodeId": "kmeans.assignment"}
        assert (
            client.post(
                "/api/v1/sessions", json=body, headers={"Origin": "https://foreign.invalid"}
            ).status_code
            == 403
        )
        assert (
            client.post("/api/v1/sessions", json=body, headers={"X-CSRF-Token": "bad"}).status_code
            == 403
        )
        checks["foreignOriginAndCsrfRejected"] = True
        session = client.post(
            "/api/v1/sessions", json=body, headers={"Idempotency-Key": str(uuid4())}
        )
        session.raise_for_status()
        session_id = session.json()["id"]
        init = client.post(
            "/api/v1/experiments/initialize",
            headers={"Idempotency-Key": str(uuid4())},
            json={
                "sessionId": session_id,
                "algorithm": "kmeans",
                "randomSeed": 7,
                "dataset": {
                    "datasetVersion": "candidate-synthetic-v1",
                    "points": [
                        {"id": "p1", "x": 0, "y": 0},
                        {"id": "p2", "x": 1, "y": 1},
                        {"id": "p3", "x": 8, "y": 8},
                        {"id": "p4", "x": 9, "y": 9},
                    ],
                },
                "configuration": {"k": 2},
            },
        )
        init.raise_for_status()
        conversation = client.post("/api/v1/conversations", json={"sessionId": session_id})
        conversation.raise_for_status()
        turn = client.post(
            "/api/v1/tutor/turns",
            headers={"Idempotency-Key": str(uuid4())},
            json={
                "conversationId": conversation.json()["id"],
                "studentMessage": "当前阶段是什么？",
                "experimentId": init.json()["experimentId"],
                "experimentVersion": 1,
                "frameId": init.json()["frames"][-1]["frameId"],
            },
        )
        turn.raise_for_status()
        stream = client.get(f"/api/v1/tutor/turns/{turn.json()['turnId']}/stream")
        stream.raise_for_status()
        assert (
            "text/event-stream" in stream.headers["content-type"] and '"completed"' in stream.text
        )
        checks["sameOriginTutorSse"] = True
        catalog = client.get("/api/v1/challenges")
        catalog.raise_for_status()
        assert catalog.json()["items"] == []
        checks["unreviewedTeachingClosed"] = True
        assert client.get("/operations/metrics").status_code == 404
        checks["operationsPrivate"] = True
        codes = [
            client.post(
                "/api/v1/auth/login",
                json={"email": "bad@example.invalid", "password": "InvalidPass123"},
            ).status_code
            for _ in range(10)
        ]
        assert 429 in codes
        checks["authRateLimit429"] = True
        db = compose("ps", "-q", "db").strip()
        docker("stop", db)
        try:
            with ThreadPoolExecutor(max_workers=5) as pool:
                failures = list(pool.map(lambda _: client.get("/health/ready"), range(20)))
            assert all(response.status_code == 503 for response in failures)
            assert all(response.headers.get("x-trace-id") for response in failures)
            checks["databaseFailure503Traced"] = True
        finally:
            docker("start", db)
        wait_ready(client)
        checks["databaseRecovery"] = True
    api = compose("ps", "-q", "api").strip()
    code = (
        "import json,os,urllib.request;"
        "r=urllib.request.Request('http://127.0.0.1:8000/operations/metrics',"
        "headers={'Authorization':'Bearer '+os.environ['OPERATIONS_TOKEN']});"
        "print(urllib.request.urlopen(r).read().decode())"
    )
    metrics = json.loads(docker("exec", api, "uv", "run", "--no-dev", "python", "-c", code))
    assert any(alert["code"] == "API_ERROR_RATE" for alert in metrics["alerts"])
    checks["failureAlert"] = True
    return {
        "evidenceKind": "local-synthetic-topology",
        "rcEligible": False,
        "origin": ORIGIN,
        "checks": checks,
        "metrics": metrics,
        "images": {key: settings[key] for key in ("API_IMAGE", "WEB_IMAGE", "NGINX_IMAGE")},
        "tlsTrust": "explicit rehearsal CA; no global trust modification",
        "realProviderTested": False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    settings = prepare()
    try:
        compose("up", "-d", "--wait", "--wait-timeout", "120")
        report = check(settings)
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps({"checks": report["checks"], "rcEligible": False}))
    finally:
        # Stop only this named rehearsal; preserve its volume and all user data.
        compose("stop")


if __name__ == "__main__":
    main()
