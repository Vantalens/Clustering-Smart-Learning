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
