from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, insert, select, update
from sqlalchemy.pool import StaticPool

from apps.api.app.auth.service import AuthService
from apps.api.app.experiments.service import (
    ExperimentServiceError,
    ExperimentStepRequest,
    InitializeExperimentRequest,
    RunExperimentRequest,
)
from apps.api.app.persistence.experiments import PersistentExperimentStore
from apps.api.app.persistence.schema import (
    experiment_commands,
    experiment_frames,
    learning_sessions,
    metadata,
)


@pytest.fixture
def context() -> tuple[PersistentExperimentStore, UUID, UUID, UUID]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    auth = AuthService(engine, "http://127.0.0.1:3000")
    owner = auth.register("owner@example.edu", "LearningPass123").user_id
    outsider = auth.register("other@example.edu", "LearningPass123").user_id
    session_id = uuid4()
    with engine.begin() as connection:
        connection.execute(
            insert(learning_sessions).values(
                id=session_id, user_id=owner, knowledge_node_id="kmeans.basics"
            )
        )
    return PersistentExperimentStore(engine), owner, outsider, session_id


def _request(session_id: UUID, k: int = 2) -> InitializeExperimentRequest:
    return InitializeExperimentRequest.model_validate(
        {
            "sessionId": str(session_id),
            "dataset": {
                "datasetVersion": "persistent-v1",
                "points": [
                    {"id": "p2", "x": 10, "y": 10},
                    {"id": "p1", "x": 0, "y": 0},
                    {"id": "p3", "x": 0, "y": 1},
                    {"id": "p4", "x": 10, "y": 11},
                ],
            },
            "randomSeed": 7,
            "configuration": {"k": k, "initialization": "kmeans++"},
        }
    )


def test_persistent_initialize_step_run_reset_and_restore(context) -> None:
    store, owner, _, session_id = context
    initial = store.initialize(owner, _request(session_id), "persist-init")
    assert store.initialize(owner, _request(session_id), "persist-init") == initial
    experiment_id = initial.experiment_id
    assert store.get_snapshot(owner, experiment_id).frames == initial.frames

    step = store.step(
        owner, ExperimentStepRequest(experiment_id=experiment_id, expected_version=1), "s1"
    )
    assert step.version == 2
    run = store.run(
        owner, ExperimentStepRequest(experiment_id=experiment_id, expected_version=2), "r1"
    )
    assert run.converged is True
    assert run.frames[-1].terminal is True
    assert (
        store.run(
            owner, ExperimentStepRequest(experiment_id=experiment_id, expected_version=2), "r1"
        )
        == run
    )

    restored = store.get_snapshot(owner, experiment_id)
    assert restored.version == 3
    assert len(restored.frames) == 2 + len(run.frames)
    assert restored.frames[-1] == run.frames[-1]

    reset = store.reset(
        owner, ExperimentStepRequest(experiment_id=experiment_id, expected_version=3), "reset1"
    )
    assert reset.frame.payload["phase"] == "idle"
    restarted = store.step(
        owner, ExperimentStepRequest(experiment_id=experiment_id, expected_version=4), "s2"
    )
    assert restarted.frame.payload == initial.frames[0].payload
    with store.engine.connect() as connection:
        assert len(connection.execute(select(experiment_commands)).all()) == 5
        assert len(connection.execute(select(experiment_frames)).all()) == len(restored.frames) + 2


def test_ownership_conflicts_and_invalid_inputs_do_not_mutate(context) -> None:
    store, owner, outsider, session_id = context
    with pytest.raises(ExperimentServiceError) as error:
        store.initialize(outsider, _request(session_id), "out-init")
    assert error.value.status_code == 404
    with pytest.raises(ExperimentServiceError) as error:
        store.initialize(owner, _request(session_id, k=5), "bad-init")
    assert error.value.status_code == 422
    initial = store.initialize(owner, _request(session_id), "valid-init")
    experiment_id = initial.experiment_id
    with pytest.raises(ExperimentServiceError) as error:
        store.get_snapshot(outsider, experiment_id)
    assert error.value.status_code == 404
    with pytest.raises(ExperimentServiceError) as error:
        store.step(
            outsider,
            ExperimentStepRequest(experiment_id=experiment_id, expected_version=1),
            "other",
        )
    assert error.value.status_code == 404
    with pytest.raises(ExperimentServiceError) as error:
        store.step(
            owner, ExperimentStepRequest(experiment_id=experiment_id, expected_version=2), "stale"
        )
    assert error.value.code == "EXPERIMENT_VERSION_CONFLICT"
    assert store.get_snapshot(owner, experiment_id).version == 1


def test_manual_centers_survive_persistent_restore_and_command_replay(context) -> None:
    store, owner, _, session_id = context
    request_data = _request(session_id).model_dump(mode="json", by_alias=True)
    request_data["configuration"] = {
        "k": 2,
        "initialization": "manual",
        "initialCenters": [
            {"id": "c1", "x": -4, "y": 8},
            {"id": "c2", "x": 40, "y": 50},
        ],
    }
    request = InitializeExperimentRequest.model_validate(request_data)
    initial = store.initialize(owner, request, "manual-init")
    assert initial.frames[0].payload["centers"][0]["x"] == -4
    restored = store.get_snapshot(owner, initial.experiment_id)
    assert restored.configuration["initialCenters"][0]["x"] == -4
    step = store.step(
        owner,
        ExperimentStepRequest(experiment_id=initial.experiment_id, expected_version=1),
        "manual-step",
    )
    assert step.frame.payload["phase"] == "assign"


@pytest.mark.parametrize(
    "algorithm,configuration",
    [
        ("dbscan", {"eps": 1.1, "minSamples": 2}),
        ("agglomerative", {"k": 2, "linkage": "average"}),
        ("gmm", {"k": 2, "regularization": 0.001}),
        ("spectral", {"k": 2, "nNeighbors": 2, "sigma": 2}),
        ("fuzzy_cmeans", {"k": 2, "fuzzifier": 2}),
    ],
)
def test_all_added_algorithms_resume_from_persisted_commands(
    context, algorithm: str, configuration: dict[str, object]
) -> None:
    store, owner, _, session_id = context
    request_data = _request(session_id).model_dump(mode="json", by_alias=True)
    request_data["algorithm"] = algorithm
    request_data["configuration"] = configuration
    request = InitializeExperimentRequest.model_validate(request_data)
    initial = store.initialize(owner, request, f"{algorithm}-init")
    experiment_id = initial.experiment_id
    version = 1
    for chunk in range(100):
        store = PersistentExperimentStore(store.engine)
        result = store.run(
            owner,
            RunExperimentRequest(
                experiment_id=experiment_id, expected_version=version, max_frames=2
            ),
            f"{algorithm}-run-{chunk}",
        )
        version = result.version
        assert all(frame.algorithm == algorithm for frame in result.frames)
        if result.converged:
            break
    else:
        pytest.fail("Algorithm did not terminate within 100 persisted chunks")
    restored = PersistentExperimentStore(store.engine).get_snapshot(owner, experiment_id)
    assert restored.algorithm == algorithm
    assert restored.version == version
    assert restored.frames[-1].terminal


def test_transaction_rolls_back_on_command_failure(context, monkeypatch) -> None:
    store, owner, _, session_id = context
    initial = store.initialize(owner, _request(session_id), "rollback-init")

    def fail(*args, **kwargs) -> None:
        raise RuntimeError("injected command write failure")

    monkeypatch.setattr(PersistentExperimentStore, "_save_command", staticmethod(fail))
    with pytest.raises(RuntimeError, match="injected"):
        store.step(
            owner,
            ExperimentStepRequest(experiment_id=initial.experiment_id, expected_version=1),
            "rollback-step",
        )
    restored = store.get_snapshot(owner, initial.experiment_id)
    assert restored.version == 1
    assert len(restored.frames) == 1


def test_large_run_batches_resume_without_losing_program_frames(context) -> None:
    store, owner, _, session_id = context
    data = _request(session_id).model_dump(mode="json", by_alias=True)
    data.update(algorithm="dbscan", configuration={"eps": 0.1, "minSamples": 2})
    data["dataset"]["points"] = [
        {"id": f"p{index}", "x": index, "y": 0} for index in range(200)
    ]
    request = InitializeExperimentRequest.model_validate(data)
    initial = store.initialize(owner, request, "large-batch-init")
    version = 1
    for batch in range(20):
        store = PersistentExperimentStore(store.engine)
        run = RunExperimentRequest(
            experiment_id=initial.experiment_id, expected_version=version, max_frames=100
        )
        result = store.run(owner, run, f"large-batch-{batch}")
        assert result == store.run(owner, run, f"large-batch-{batch}")
        assert 1 <= len(result.frames) <= 80
        version = result.version
        if result.converged:
            break
        assert result.termination_reason == "frame_limit"
    else:
        pytest.fail("Bounded batches failed to finish the deterministic experiment")
    from apps.api.app.experiments.service import _engine

    reference = _engine(request.dataset, request.configuration, request.random_seed)
    expected = [reference.current_frame(), *reference.run_until_terminal()]
    snapshot = store.get_snapshot(owner, initial.experiment_id)
    assert [frame.payload for frame in snapshot.frames] == expected


def test_mutation_rejects_corrupted_last_frame(context) -> None:
    store, owner, _, session_id = context
    initial = store.initialize(owner, _request(session_id), "corruption-init")
    corrupted = initial.frames[0].model_dump(mode="json", by_alias=True)
    corrupted["payload"] = {"phase": "idle", "iteration": 0}
    with store.engine.begin() as connection:
        connection.execute(
            update(experiment_frames)
            .where(experiment_frames.c.experiment_id == initial.experiment_id)
            .values(frame=corrupted)
        )
    with pytest.raises(ExperimentServiceError) as error:
        store.step(
            owner,
            ExperimentStepRequest(experiment_id=initial.experiment_id, expected_version=1),
            "corruption-step",
        )
    assert error.value.code == "STATE_CORRUPT"
    with store.engine.connect() as connection:
        commands = connection.execute(select(experiment_commands)).all()
        assert len(commands) == 1
