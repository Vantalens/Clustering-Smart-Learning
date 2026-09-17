from __future__ import annotations

from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .contracts import ErrorResponse, HealthResponse

app = FastAPI(
    title="Clustering Smart Learning API",
    version="0.1.0",
    description="S0 service and contract baseline.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_methods=["GET"],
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
