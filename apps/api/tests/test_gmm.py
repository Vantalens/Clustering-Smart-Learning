from __future__ import annotations

import math

import pytest

from apps.api.app.algorithm import (
    GMMConfiguration,
    GMMEngine,
    KMeansDomainError,
    KMeansPoint,
)


def _frames(engine: GMMEngine) -> list[dict[str, object]]:
    return [engine.current_frame(), *engine.run_until_terminal()]


def test_single_gaussian_reference_likelihood_and_responsibilities() -> None:
    configuration = GMMConfiguration(k=1, regularization=1e-3)
    final = _frames(
        GMMEngine(
            [KMeansPoint("p2", 2, 0), KMeansPoint("p1", 0, 0)], configuration, 7
        )
    )[-1]
    assert final["phase"] == "complete"
    assert final["components"][0]["mean"] == pytest.approx([1.0, 0.0])
    assert final["components"][0]["covariance"][0] == pytest.approx([1.001, 0.0])
    assert final["components"][0]["covariance"][1] == pytest.approx([0.0, 0.001])
    assert all(row["values"] == [1.0] for row in final["responsibilities"])
    expected = -math.log(2 * math.pi) - 0.5 * math.log(1.001 * 0.001) - 0.5 / 1.001
    assert final["logLikelihood"] == pytest.approx(2 * expected)
    assert "sse" not in final


def test_two_component_gmm_has_stable_reordered_frames() -> None:
    points = [
        KMeansPoint("d", 10, 11),
        KMeansPoint("b", 0, 1),
        KMeansPoint("a", 0, 0),
        KMeansPoint("c", 10, 10),
    ]
    configuration = GMMConfiguration(k=2, max_iterations=20)
    first = _frames(GMMEngine(points, configuration, 4))
    reordered = _frames(GMMEngine(list(reversed(points)), configuration, 4))
    assert first == reordered
    assert [frame["phase"] for frame in first[:3]] == [
        "initialized", "expectation", "maximization"
    ]
    assert all(
        sum(row["values"]) == pytest.approx(1.0)
        for row in first[-1]["responsibilities"]
    )
    assert sum(component["weight"] for component in first[-1]["components"]) == pytest.approx(1.0)


def test_duplicate_points_are_regularized_and_invalid_regularization_rejected() -> None:
    points = [KMeansPoint("a", 1, 1), KMeansPoint("b", 1, 1)]
    final = _frames(GMMEngine(points, GMMConfiguration(k=2), 2))[-1]
    assert math.isfinite(final["logLikelihood"])
    with pytest.raises(KMeansDomainError, match="regularization"):
        GMMEngine(points, GMMConfiguration(k=2, regularization=0), 2)


def test_max_iterations_terminates_without_claiming_convergence() -> None:
    final = _frames(
        GMMEngine(
            [
                KMeansPoint("a", 0, 0),
                KMeansPoint("b", 1, 1),
                KMeansPoint("c", 9, 9),
            ],
            GMMConfiguration(k=2, max_iterations=1, tolerance=0),
            1,
        )
    )[-1]

    assert final["phase"] == "complete"
    assert final["converged"] is False
    assert final["terminationReason"] == "max_iterations"


@pytest.mark.parametrize(
    "configuration",
    [
        GMMConfiguration(k=0),
        GMMConfiguration(k=3),
        GMMConfiguration(k=1, max_iterations=0),
        GMMConfiguration(k=1, max_iterations=301),
        GMMConfiguration(k=1, tolerance=-1),
    ],
)
def test_configuration_boundaries_are_rejected(configuration: GMMConfiguration) -> None:
    with pytest.raises(KMeansDomainError):
        configuration.validate(2)


def test_invalid_seed_and_numeric_overflow_are_rejected() -> None:
    point = [KMeansPoint("a", 0, 0)]
    with pytest.raises(KMeansDomainError) as seed_error:
        GMMEngine(point, GMMConfiguration(k=1), 2**32)
    assert seed_error.value.code == "SEED_INVALID"

    with pytest.raises(KMeansDomainError) as numeric_error:
        GMMEngine(
            [KMeansPoint("a", -1e308, 0), KMeansPoint("b", 1e308, 0)],
            GMMConfiguration(k=1),
            0,
        )
    assert numeric_error.value.code == "NUMERIC_OVERFLOW"
