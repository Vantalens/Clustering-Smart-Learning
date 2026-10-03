from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class ContractModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        extra="forbid",
        populate_by_name=True,
        validate_assignment=True,
    )


class VersionedContractModel(ContractModel):
    schema_version: Literal[1] = 1


def validate_json_value(value: object, *, path: str = "$") -> object:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} 不能包含 NaN 或无穷值")
        return value
    if isinstance(value, list):
        for index, item in enumerate(value):
            validate_json_value(item, path=f"{path}[{index}]")
        return value
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{path} 的对象键必须是字符串")
            validate_json_value(item, path=f"{path}.{key}")
        return value
    raise ValueError(f"{path} 只能包含 JSON 值")


def ensure_unique(values: list[str], *, field_name: str) -> list[str]:
    if len(values) != len(set(values)):
        raise ValueError(f"{field_name} 不能包含重复值")
    return values


NonEmptyString = str
JsonObject = dict[str, object]
SchemaVersion = Literal[1]
AlgorithmId = Literal[
    "kmeans",
    "dbscan",
    "agglomerative",
    "gmm",
    "spectral",
    "fuzzy_cmeans",
]


class HealthResponse(BaseModel):
    status: Literal["ok", "ready"]
    service: str = "api"
    version: str = "0.1.0"
    mode: Literal["memory", "postgres"] = "memory"
    dependencies: dict[str, str] = Field(default_factory=dict)
    trace_id: str


class ErrorResponse(BaseModel):
    code: str
    message: str
    trace_id: str
    details: dict[str, object] = Field(default_factory=dict)
