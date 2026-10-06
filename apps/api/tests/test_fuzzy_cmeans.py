from __future__ import annotations

import numpy as np
import pytest

from apps.api.app.algorithm import (
    FuzzyCMeansConfiguration,
    FuzzyCMeansEngine,
    KMeansDomainError,
    KMeansPoint,
)


def _frames(engine: FuzzyCMeansEngine) -> list[dict[str, object]]:
    return [engine.current_frame(), *engine.run_until_terminal()]


def test_single_cluster_matches_hand_computed_objective() -> None:
    engine = FuzzyCMeansEngine(
        [KMeansPoint("p2", 2, 0), KMeansPoint("p1", 0, 0)],
        FuzzyCMeansConfiguration(k=1),
        7,
    )
    frames = _frames(engine)
    final = frames[-1]
    assert [frame["phase"] for frame in frames] == [
        "initialized", "center_update", "membership_update", "complete"
    ]
    assert final["centers"] == [{"id": "f1", "x": 1.0, "y": 0.0}]
    assert final["objective"] == pytest.approx(2.0)
    assert all(row["values"] == [1.0] for row in final["memberships"])
    assert "sse" not in final


def test_memberships_normalize_and_input_order_does_not_change_frames() -> None:
    points = [
        KMeansPoint("c", 10, 10),
        KMeansPoint("a", 0, 0),
        KMeansPoint("d", 10, 11),
        KMeansPoint("b", 0, 1),
    ]
    configuration = FuzzyCMeansConfiguration(k=2, max_iterations=30)
    first = _frames(FuzzyCMeansEngine(points, configuration, 42))
    reordered = _frames(FuzzyCMeansEngine(list(reversed(points)), configuration, 42))
    assert first == reordered
    final = first[-1]
    assert final["phase"] == "complete"
    assert all(sum(row["values"]) == pytest.approx(1.0) for row in final["memberships"])
    assert final["objective"] >= 0


def test_zero_distance_splits_membership_between_coincident_centers() -> None:
    engine = FuzzyCMeansEngine(
        [KMeansPoint("a", 0, 0), KMeansPoint("b", 0, 0)],
        FuzzyCMeansConfiguration(k=2),
        4,
    )
    memberships = engine._memberships(np.array([[0.0, 0.0], [0.0, 2.0]]))
    assert memberships.tolist() == [[0.5, 0.5], [1.0, 0.0]]


def test_invalid_fuzzifier_and_terminal_transition_rejected() -> None:
    with pytest.raises(KMeansDomainError, match="模糊系数"):
        FuzzyCMeansEngine(
            [KMeansPoint("a", 0, 0)], FuzzyCMeansConfiguration(k=1, fuzzifier=1), 0
        )
    engine = FuzzyCMeansEngine(
        [KMeansPoint("a", 0, 0)], FuzzyCMeansConfiguration(k=1), 0
    )
    engine.run_until_terminal()
    with pytest.raises(KMeansDomainError, match="终止"):
        engine.step()


def test_max_iterations_terminates_without_claiming_convergence() -> None:
    final = _frames(
        FuzzyCMeansEngine(
            [
                KMeansPoint("a", 0, 0),
                KMeansPoint("b", 1, 1),
                KMeansPoint("c", 9, 9),
            ],
            FuzzyCMeansConfiguration(k=2, max_iterations=1, tolerance=0),
            1,
        )
    )[-1]

    assert final["phase"] == "complete"
    assert final["converged"] is False
    assert final["terminationReason"] == "max_iterations"


@pytest.mark.parametrize(
    "configuration",
    [
        FuzzyCMeansConfiguration(k=0),
        FuzzyCMeansConfiguration(k=3),
        FuzzyCMeansConfiguration(k=1, max_iterations=0),
        FuzzyCMeansConfiguration(k=1, max_iterations=301),
        FuzzyCMeansConfiguration(k=1, tolerance=-1),
    ],
)
def test_fuzzy_configuration_boundaries_are_rejected(
    configuration: FuzzyCMeansConfiguration,
) -> None:
    with pytest.raises(KMeansDomainError):
        configuration.validate(2)


def test_fuzzy_invalid_seed_and_numeric_overflow_are_rejected() -> None:
    point = [KMeansPoint("a", 0, 0)]
    with pytest.raises(KMeansDomainError) as seed_error:
        FuzzyCMeansEngine(point, FuzzyCMeansConfiguration(k=1), 2**32)
    assert seed_error.value.code == "SEED_INVALID"

    with pytest.raises(KMeansDomainError) as numeric_error:
        FuzzyCMeansEngine(
            [KMeansPoint("a", -1e308, 0), KMeansPoint("b", 1e308, 0)],
            FuzzyCMeansConfiguration(k=1),
            0,
        )
    assert numeric_error.value.code == "NUMERIC_OVERFLOW"
