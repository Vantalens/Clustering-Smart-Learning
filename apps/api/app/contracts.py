from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok", "ready"]
    service: str = "api"
    version: str = "0.1.0"
    mode: Literal["memory"] = "memory"
    dependencies: dict[str, str] = Field(default_factory=dict)
    trace_id: str


class ErrorResponse(BaseModel):
    code: str
    message: str
    trace_id: str
    details: dict[str, object] = Field(default_factory=dict)
