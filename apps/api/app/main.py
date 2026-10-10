from __future__ import annotations

import hmac
import os
import re
from contextlib import asynccontextmanager
from time import perf_counter
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text
from starlette.concurrency import run_in_threadpool

from .auth.router import router as auth_router
from .auth.service import AuthError, AuthService
from .challenges.router import router as challenges_router
from .challenges.service import ChallengeService
from .contracts import ErrorResponse, ExperimentSnapshotExport, HealthResponse
from .experiments import (
    ExperimentServiceError,
    ExperimentStepRequest,
    ExperimentStepResponse,
    ExperimentStore,
    InitializeExperimentRequest,
    RunExperimentRequest,
    RunExperimentResponse,
)
from .learning.router import router as learning_router
from .learning.service import LearningService
from .observer.router import router as observer_router
from .observer.service import ObserverService
from .operations import ACCOUNT_RATE_LIMIT_SCOPES, OperationalMetrics, RateLimiter, logger
from .persistence.experiments import PersistentExperimentStore
from .persistence.revision import REQUIRED_REVISION
from .research.router import router as research_router
from .research.service import ResearchService
from .sessions.router import router as sessions_router
from .sessions.service import SessionService
from .tutor.deepseek import DeepSeekAdapter
from .tutor.planner import LLMProvider, StubProvider
from .tutor.router import router as tutor_router
from .tutor.service import TutorService


def _persistence_mode() -> str:
    return os.environ.get("PERSISTENCE_MODE", "memory")


def _tutor_provider(app_env: str) -> LLMProvider:
    mode = os.environ.get("TUTOR_PROVIDER", "stub")
    if mode == "stub":
        return StubProvider()
    if mode != "deepseek":
        raise RuntimeError("TUTOR_PROVIDER must be stub or deepseek")
    if app_env != "local" or os.environ.get("DEEPSEEK_SYNTHETIC_ONLY") != "1":
        raise RuntimeError("DeepSeek is limited to local synthetic tests until privacy review")
    try:
        raw_user_ids = os.environ.get("DEEPSEEK_TEST_USER_IDS", "")
        user_ids = [part.strip() for part in raw_user_ids.split(",") if part.strip()]
        if not user_ids or len(user_ids) > 10 or len(user_ids) != len(set(user_ids)):
            raise ValueError("DeepSeek test users must be an explicit small allowlist")
        return DeepSeekAdapter(
            os.environ.get("DEEPSEEK_API_KEY", ""),
            model=os.environ.get("DEEPSEEK_MODEL", "deepseek-flash"),
            timeout_seconds=float(os.environ.get("DEEPSEEK_TIMEOUT_SECONDS", "10")),
            max_output_tokens=int(os.environ.get("DEEPSEEK_MAX_OUTPUT_TOKENS", "256")),
            test_user_ids=frozenset(UUID(value) for value in user_ids),
            test_call_limit=int(os.environ.get("DEEPSEEK_TEST_CALL_LIMIT", "1")),
        )
    except ValueError as error:
        raise RuntimeError("Invalid DeepSeek configuration") from error


@asynccontextmanager
async def lifespan(application: FastAPI):
    mode = _persistence_mode()
    app_env = os.environ.get("APP_ENV", "local")
    if mode not in ("memory", "postgres"):
        raise RuntimeError("PERSISTENCE_MODE must be memory or postgres")
    if app_env in ("rc", "production") and mode != "postgres":
        raise RuntimeError("Candidate and production environments require PostgreSQL")
    application.state.secure_cookies = app_env != "local"
    application.state.auth_service = None
    application.state.persistence_engine = None
    application.state.persistent_experiments = None
    application.state.session_service = None
    application.state.tutor_service = None
    application.state.research_service = None
    application.state.observer_service = None
    application.state.learning_service = None
    application.state.challenge_service = None
    application.state.rate_limiter = RateLimiter(None)
    application.state.metrics = OperationalMetrics()
    if mode == "postgres":
        database_url = os.environ.get("DATABASE_URL", "")
        site_url = os.environ.get("PUBLIC_SITE_URL", "")
        parsed = urlsplit(site_url)
        if not database_url.startswith("postgresql+psycopg://"):
            raise RuntimeError("PostgreSQL mode requires a psycopg DATABASE_URL")
        if not parsed.scheme or not parsed.netloc or parsed.path not in ("", "/"):
            raise RuntimeError("PUBLIC_SITE_URL must be an origin without a path")
        if app_env in ("rc", "production") and parsed.scheme != "https":
            raise RuntimeError("Candidate and production site origins must use HTTPS")
        engine = create_engine(database_url, pool_pre_ping=True)
        try:
            with engine.connect() as connection:
                revision = connection.execute(
                    text("SELECT version_num FROM alembic_version")
                ).scalar_one()
            if revision != REQUIRED_REVISION:
                raise RuntimeError("Database migration is not at the required revision")
            application.state.auth_service = AuthService(engine, site_url)
            application.state.persistence_engine = engine
            application.state.persistent_experiments = PersistentExperimentStore(engine)
            application.state.session_service = SessionService(engine)
            application.state.tutor_service = TutorService(engine, _tutor_provider(app_env))
            application.state.research_service = ResearchService(
                engine,
                consent_enabled=(
                    app_env == "local" and os.environ.get("RESEARCH_SYNTHETIC_CONSENT") == "1"
                ),
                text_version=os.environ.get("RESEARCH_CONSENT_TEXT_VERSION", "1.0"),
            )
            application.state.observer_service = ObserverService(engine)
            application.state.learning_service = LearningService(engine)
            application.state.challenge_service = ChallengeService(engine)
            application.state.rate_limiter = RateLimiter(engine)
            yield
        finally:
            engine.dispose()
    else:
        yield


app = FastAPI(
    title="Clustering Smart Learning API",
    version="0.1.0",
    description="S0 service and contract baseline.",
    lifespan=lifespan,
)
configured_origin = os.environ.get("PUBLIC_SITE_URL", "http://127.0.0.1:3000").rstrip("/")
allowed_origins = [configured_origin]
if _persistence_mode() == "memory":
    allowed_origins = list({*allowed_origins, "http://127.0.0.1:3000", "http://localhost:3000"})
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["*"],
    allow_credentials=True,
)
app.include_router(auth_router)
app.include_router(sessions_router)
app.include_router(learning_router)
app.include_router(tutor_router)
app.include_router(research_router)
app.include_router(observer_router)
app.include_router(challenges_router)
app.state.metrics = OperationalMetrics()


@app.middleware("http")
async def trace_id_middleware(request: Request, call_next):
    incoming = request.headers.get("x-trace-id", "")
    trace_id = incoming if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", incoming) else str(uuid4())
    request.state.trace_id = trace_id
    started = perf_counter()
    status = 500
    try:
        limiter = getattr(request.app.state, "rate_limiter", None)
        path = request.url.path
        policy = None
        if request.method == "POST":
            if path in ("/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/refresh"):
                policy = (
                    path.rsplit("/", 1)[-1],
                    10 if path.endswith("login") else 5 if path.endswith("register") else 30,
                    60,
                )
            elif path.startswith("/api/v1/tutor"):
                policy = ("tutor", 20, 60)
            elif path.startswith(("/api/v1/experiments", "/api/v1/challenges")):
                policy = ("compute", 60, 60)
        if path.startswith("/api/v1/tutor/turns/") and path.endswith("/stream"):
            policy = ("tutor-stream", 30, 60)
        if policy is not None and limiter is not None:
            subject = request.client.host if request.client else "unknown"
            account_id = None
            auth = getattr(request.app.state, "auth_service", None)
            if policy[0] in ACCOUNT_RATE_LIMIT_SCOPES and auth is not None:
                try:
                    principal = await run_in_threadpool(
                        auth.principal, request.cookies.get("csl_access")
                    )
                    subject = str(principal.user_id)
                    account_id = principal.user_id
                except AuthError:
                    pass
            allowed = await run_in_threadpool(
                limiter.consume, policy[0], subject, policy[1], policy[2], account_id=account_id
            )
            if not allowed:
                status = 429
                return JSONResponse(
                    status_code=status,
                    headers={
                        "Retry-After": str(policy[2]),
                        "x-trace-id": trace_id,
                    },
                    content={
                        "code": "RATE_LIMITED",
                        "message": "请求过于频繁，请稍后再试。",
                        "trace_id": trace_id,
                        "details": {},
                    },
                )
        response = await call_next(request)
        status = response.status_code
        response.headers["x-trace-id"] = trace_id
        return response
    finally:
        elapsed = (perf_counter() - started) * 1000
        route = getattr(request.scope.get("route"), "path", "unmatched")
        request.app.state.metrics.record(route, status, elapsed)
        logger.info("trace_id=%s route=%s status=%s cost_ms=%.3f", trace_id, route, status, elapsed)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    body = ErrorResponse(
        code="VALIDATION_ERROR",
        message="请求参数不符合接口要求。",
        trace_id=request.state.trace_id,
        details={"field_count": len(exc.errors())},
    )
    return JSONResponse(status_code=422, content=body.model_dump())


@app.exception_handler(AuthError)
async def auth_error_handler(request: Request, exc: AuthError):
    body = ErrorResponse(
        code=exc.code,
        message=exc.message,
        trace_id=request.state.trace_id,
        details={},
    )
    return JSONResponse(status_code=exc.status_code, content=body.model_dump())


@app.get("/health/live", response_model=HealthResponse, tags=["health"])
async def health_live(request: Request) -> HealthResponse:
    return HealthResponse(
        status="ok",
        dependencies={"persistence": "not_required"},
        trace_id=request.state.trace_id,
    )


@app.get("/health/ready", response_model=HealthResponse, tags=["health"])
def health_ready(request: Request) -> HealthResponse:
    mode = _persistence_mode()
    if mode == "postgres":
        engine = request.app.state.persistence_engine
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception as error:
            raise ExperimentServiceError(
                "DEPENDENCY_UNAVAILABLE", "数据库当前不可用。", 503
            ) from error
    return HealthResponse(
        status="ready",
        mode=mode,
        dependencies={"persistence": mode},
        trace_id=request.state.trace_id,
    )


@app.get("/operations/metrics", include_in_schema=False)
def operational_metrics(request: Request):
    token = os.environ.get("OPERATIONS_TOKEN", "")
    if len(token) < 32:
        raise AuthError("RESOURCE_NOT_FOUND", "资源不存在。", 404)
    if not hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {token}"):
        raise AuthError("ACCESS_DENIED", "需要运维访问凭据。", 403)
    return request.app.state.metrics.snapshot(
        getattr(request.app.state, "persistence_engine", None)
    )


@app.get("/api/v1", tags=["meta"])
async def api_metadata():
    return {
        "service": "clustering-smart-learning-api",
        "version": "0.1.0",
        "persistence_mode": _persistence_mode(),
        "ai_tutor": (
            os.environ.get("TUTOR_PROVIDER", "stub")
            if _persistence_mode() == "postgres"
            else "disabled"
        ),
    }


experiment_store = ExperimentStore()


@app.get("/api/v1/algorithms", tags=["algorithms"])
async def algorithm_capabilities() -> dict[str, object]:
    return {
        "items": [
            {
                "id": identifier,
                "displayName": display_name,
                "status": "available",
                "stepGranularity": granularity,
                "configurationFields": fields,
                "metricIds": metrics,
            }
            for identifier, display_name, granularity, fields, metrics in (
                (
                    "kmeans",
                    "K-Means",
                    "full",
                    ["k", "initialization", "initialCenters", "maxIterations", "tolerance"],
                    ["sse"],
                ),
                ("dbscan", "DBSCAN", "full", ["eps", "minSamples"], []),
                ("agglomerative", "凝聚式层次聚类", "full", ["k", "linkage"], ["merge_distance"]),
                (
                    "gmm",
                    "高斯混合模型",
                    "key_stages",
                    ["k", "maxIterations", "tolerance", "regularization"],
                    ["log_likelihood"],
                ),
                (
                    "spectral",
                    "谱聚类",
                    "key_stages",
                    ["k", "nNeighbors", "sigma", "maxIterations"],
                    ["eigenvalue"],
                ),
                (
                    "fuzzy_cmeans",
                    "模糊 C-Means",
                    "key_stages",
                    ["k", "fuzzifier", "maxIterations", "tolerance"],
                    ["objective"],
                ),
            )
        ]
    }


def _read_actor(request: Request) -> UUID | None:
    if _persistence_mode() == "memory":
        return None
    service = request.app.state.auth_service
    if service is None:
        raise AuthError("PERSISTENCE_REQUIRED", "账号服务不可用。", 503)
    return service.principal(request.cookies.get("csl_access")).user_id


def _write_actor(request: Request) -> UUID | None:
    if _persistence_mode() == "memory":
        return None
    service = request.app.state.auth_service
    if service is None:
        raise AuthError("PERSISTENCE_REQUIRED", "账号服务不可用。", 503)
    principal = service.principal(request.cookies.get("csl_access"))
    service.validate_origin(request.headers.get("origin"))
    service.validate_csrf(
        principal, request.cookies.get("csl_csrf"), request.headers.get("x-csrf-token")
    )
    return principal.user_id


@app.exception_handler(ExperimentServiceError)
async def experiment_service_error_handler(request: Request, exc: ExperimentServiceError):
    body = ErrorResponse(
        code=exc.code,
        message=exc.message,
        trace_id=request.state.trace_id,
        details=exc.details,
    )
    return JSONResponse(status_code=exc.status_code, content=body.model_dump())


@app.post(
    "/api/v1/experiments/initialize",
    response_model=ExperimentSnapshotExport,
    tags=["experiments"],
)
def initialize_experiment(
    payload: InitializeExperimentRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    actor = _write_actor(request)
    if actor is None:
        return experiment_store.initialize(payload, idempotency_key or "")
    return request.app.state.persistent_experiments.initialize(
        actor, payload, idempotency_key or ""
    )


@app.get(
    "/api/v1/experiments/{experiment_id}",
    response_model=ExperimentSnapshotExport,
    tags=["experiments"],
)
def get_experiment(experiment_id: UUID, request: Request) -> ExperimentSnapshotExport:
    actor = _read_actor(request)
    if actor is None:
        return experiment_store.get_snapshot(experiment_id)
    return request.app.state.persistent_experiments.get_snapshot(actor, experiment_id)


@app.post("/api/v1/experiments/step", response_model=ExperimentStepResponse, tags=["experiments"])
def step_experiment(
    payload: ExperimentStepRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ExperimentStepResponse:
    actor = _write_actor(request)
    if actor is None:
        return experiment_store.step(payload, idempotency_key or "")
    return request.app.state.persistent_experiments.step(actor, payload, idempotency_key or "")


@app.post("/api/v1/experiments/run", response_model=RunExperimentResponse, tags=["experiments"])
def run_experiment(
    payload: RunExperimentRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> RunExperimentResponse:
    actor = _write_actor(request)
    if actor is None:
        return experiment_store.run(payload, idempotency_key or "")
    return request.app.state.persistent_experiments.run(actor, payload, idempotency_key or "")


@app.post(
    "/api/v1/experiments/{experiment_id}/reset",
    response_model=ExperimentStepResponse,
    tags=["experiments"],
)
def reset_experiment(
    experiment_id: str,
    payload: ExperimentStepRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ExperimentStepResponse:
    if str(payload.experiment_id) != experiment_id:
        raise ExperimentServiceError("INVALID_REQUEST", "路径中的实验 ID 与请求体不一致。", 400)
    actor = _write_actor(request)
    if actor is None:
        return experiment_store.reset(payload, idempotency_key or "")
    return request.app.state.persistent_experiments.reset(actor, payload, idempotency_key or "")
