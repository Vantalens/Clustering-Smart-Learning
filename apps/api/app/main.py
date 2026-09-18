from __future__ import annotations

from uuid import uuid4

from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .contracts import ErrorResponse, ExperimentSnapshotExport, HealthResponse
from .experiments import (
    ExperimentServiceError,
    ExperimentStepRequest,
    ExperimentStepResponse,
    ExperimentStore,
    InitializeExperimentRequest,
    RunExperimentResponse,
)

app = FastAPI(
    title="Clustering Smart Learning API",
    version="0.1.0",
    description="S0 service and contract baseline.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.middleware("http")
async def trace_id_middleware(request: Request, call_next):
    trace_id = request.headers.get("x-trace-id") or str(uuid4())
    request.state.trace_id = trace_id
    response = await call_next(request)
    response.headers["x-trace-id"] = trace_id
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    body = ErrorResponse(
        code="VALIDATION_ERROR",
        message="请求参数不符合接口要求。",
        trace_id=request.state.trace_id,
        details={"field_count": len(exc.errors())},
    )
    return JSONResponse(status_code=422, content=body.model_dump())


@app.get("/health/live", response_model=HealthResponse, tags=["health"])
async def health_live(request: Request) -> HealthResponse:
    return HealthResponse(
        status="ok",
        dependencies={"persistence": "not_required"},
        trace_id=request.state.trace_id,
    )


@app.get("/health/ready", response_model=HealthResponse, tags=["health"])
async def health_ready(request: Request) -> HealthResponse:
    return HealthResponse(
        status="ready",
        dependencies={"persistence": "memory"},
        trace_id=request.state.trace_id,
    )


@app.get("/api/v1", tags=["meta"])
async def api_metadata():
    return {
        "service": "clustering-smart-learning-api",
        "version": "0.1.0",
        "persistence_mode": "memory",
        "ai_tutor": "disabled",
    }


experiment_store = ExperimentStore()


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
async def initialize_experiment(
    payload: InitializeExperimentRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    return experiment_store.initialize(payload, idempotency_key or "")


@app.post("/api/v1/experiments/step", response_model=ExperimentStepResponse, tags=["experiments"])
async def step_experiment(
    payload: ExperimentStepRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ExperimentStepResponse:
    return experiment_store.step(payload, idempotency_key or "")


@app.post("/api/v1/experiments/run", response_model=RunExperimentResponse, tags=["experiments"])
async def run_experiment(
    payload: ExperimentStepRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> RunExperimentResponse:
    return experiment_store.run(payload, idempotency_key or "")


@app.post(
    "/api/v1/experiments/{experiment_id}/reset",
    response_model=ExperimentStepResponse,
    tags=["experiments"],
)
async def reset_experiment(
    experiment_id: str,
    payload: ExperimentStepRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ExperimentStepResponse:
    if str(payload.experiment_id) != experiment_id:
        raise ExperimentServiceError("INVALID_REQUEST", "路径中的实验 ID 与请求体不一致。", 400)
    return experiment_store.reset(payload, idempotency_key or "")
