from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from apps.api.app.contracts import (
    ExperimentFrame,
    ExperimentSnapshotExport,
    LearningEvent,
    TeachingAction,
    TutorStreamEvent,
)

FIXTURE_DIR = Path(__file__).parents[3] / "packages" / "contracts" / "fixtures"


def load_json(name: str) -> Any:
    return json.loads((FIXTURE_DIR / name).read_text(encoding="utf-8"))


VALID = load_json("valid-public-contracts.json")
INVALID = load_json("invalid-public-contracts.json")
TUTOR_EVENT_ADAPTER = TypeAdapter(TutorStreamEvent)


def dump_contract(model: Any) -> dict[str, Any]:
    return model.model_dump(mode="json", by_alias=True)


def test_shared_golden_payloads_validate_and_serialize_with_camel_case() -> None:
    frame = ExperimentFrame.model_validate(VALID["experimentFrame"])
    snapshot = ExperimentSnapshotExport.model_validate(VALID["experimentSnapshot"])
    learning_event = LearningEvent.model_validate(VALID["learningEvent"])
    teaching_actions = [TeachingAction.model_validate(item) for item in VALID["teachingActions"]]
    tutor_events = [
        TUTOR_EVENT_ADAPTER.validate_python(item) for item in VALID["tutorStreamEvents"]
    ]

    assert dump_contract(frame) == VALID["experimentFrame"]
    assert dump_contract(snapshot) == VALID["experimentSnapshot"]
    assert dump_contract(learning_event) == VALID["learningEvent"]
    assert [dump_contract(item) for item in teaching_actions] == VALID["teachingActions"]
    assert [dump_contract(item) for item in tutor_events] == VALID["tutorStreamEvents"]


@pytest.mark.parametrize("case", INVALID, ids=lambda case: case["reason"])
def test_shared_invalid_payloads_are_rejected(case: dict[str, Any]) -> None:
    adapters = {
        "experimentFrame": TypeAdapter(ExperimentFrame),
        "learningEvent": TypeAdapter(LearningEvent),
        "teachingAction": TypeAdapter(TeachingAction),
        "tutorStreamEvent": TUTOR_EVENT_ADAPTER,
    }

    with pytest.raises(ValidationError):
        adapters[case["contract"]].validate_python(case["payload"])


@pytest.mark.parametrize("invalid_number", [math.nan, math.inf, -math.inf])
def test_non_finite_numbers_are_rejected(invalid_number: float) -> None:
    frame_payload = copy.deepcopy(VALID["experimentFrame"])
    frame_payload["payload"] = {"score": invalid_number}
    with pytest.raises(ValidationError):
        ExperimentFrame.model_validate(frame_payload)

    snapshot_payload = copy.deepcopy(VALID["experimentSnapshot"])
    snapshot_payload["dataset"]["points"][0]["x"] = invalid_number
    with pytest.raises(ValidationError):
        ExperimentSnapshotExport.model_validate(snapshot_payload)


def test_snapshot_rejects_frames_from_another_experiment_or_version() -> None:
    payload = copy.deepcopy(VALID["experimentSnapshot"])
    payload["frames"][0]["experimentId"] = "20000000-0000-4000-8000-000000000002"

    with pytest.raises(ValidationError, match="experimentId"):
        ExperimentSnapshotExport.model_validate(payload)

    payload = copy.deepcopy(VALID["experimentSnapshot"])
    payload["frames"][0]["experimentVersion"] = 2
    with pytest.raises(ValidationError, match="不能高于"):
        ExperimentSnapshotExport.model_validate(payload)


def test_action_discriminator_and_permission_matrix_cover_all_variants() -> None:
    automatic_actions = [
        {"type": "highlight_points", "pointIds": ["p1"]},
        {"type": "highlight_centroids", "centroidIds": ["c1"]},
        {"type": "show_distance_lines", "pointIds": ["p1"]},
        {"type": "focus_iteration", "iteration": 0},
        {"type": "show_metric", "metric": "inertia"},
        {"type": "pause_animation"},
        {"type": "create_prediction_prompt", "prompt": "先预测中心移动方向"},
    ]
    confirmation_actions = [
        {"type": "suggest_parameter", "name": "k", "value": 3, "reason": "比较不同 K"},
        {"type": "suggest_scenario", "scenarioId": "outlier-v1", "reason": "观察异常值"},
    ]

    for index, action in enumerate(automatic_actions + confirmation_actions, start=1):
        mode = "automatic" if index <= len(automatic_actions) else "confirmation_required"
        validated = TeachingAction.model_validate(
            {
                "schemaVersion": 1,
                "actionId": f"90000000-0000-4000-8000-{index:012d}",
                "experimentId": "20000000-0000-4000-8000-000000000001",
                "experimentVersion": 1,
                "frameId": "10000000-0000-4000-8000-000000000001",
                "executionMode": mode,
                "action": action,
            }
        )
        assert validated.action.type == action["type"]


def test_teaching_action_requires_complete_experiment_and_frame_anchor() -> None:
    payload = copy.deepcopy(VALID["teachingActions"][0])
    payload.pop("experimentId")
    with pytest.raises(ValidationError):
        TeachingAction.model_validate(payload)

    payload = copy.deepcopy(VALID["teachingActions"][0])
    payload.pop("frameId")
    with pytest.raises(ValidationError):
        TeachingAction.model_validate(payload)
