from __future__ import annotations

import math

import pytest

from apps.api.app.algorithm import (
    KMeansDomainError,
    KMeansPoint,
    SpectralConfiguration,
    SpectralEngine,
)


def _frames(engine: SpectralEngine) -> list[dict[str, object]]:
    return [engine.current_frame(), *engine.run_until_terminal()]


def test_two_disconnected_pairs_have_expected_graph_and_partition() -> None:
    points = [
        KMeansPoint("p4", 11, 0),
        KMeansPoint("p1", 0, 0),
        KMeansPoint("p3", 10, 0),
        KMeansPoint("p2", 1, 0),
    ]
    configuration = SpectralConfiguration(k=2, n_neighbors=1, sigma=1)
    frames = _frames(SpectralEngine(points, configuration, 4))
    assert frames == _frames(SpectralEngine(list(reversed(points)), configuration, 4))
    assert [frame["phase"] for frame in frames] == [
        "initialized", "similarity_graph", "laplacian", "embedding", "partition", "complete"
    ]
    edges = frames[1]["edges"]
    assert [(edge["leftPointId"], edge["rightPointId"]) for edge in edges] == [
        ("p1", "p2"), ("p3", "p4")
    ]
    assert all(edge["weight"] == pytest.approx(math.exp(-0.5)) for edge in edges)
    assert frames[2]["eigenvalues"][0] == pytest.approx(0, abs=1e-12)
    assert frames[2]["eigenvalues"][1] == pytest.approx(0, abs=1e-12)
    labels = {row["pointId"]: row["clusterId"] for row in frames[-1]["labels"]}
    assert labels["p1"] == labels["p2"]
    assert labels["p3"] == labels["p4"]
    assert labels["p1"] != labels["p3"]
    assert "sse" not in frames[-1]


def test_invalid_graph_parameters_and_zero_weight_graph_are_rejected() -> None:
    points = [KMeansPoint("a", 0, 0), KMeansPoint("b", 100, 0)]
    with pytest.raises(KMeansDomainError, match="nNeighbors"):
        SpectralEngine(points, SpectralConfiguration(k=1, n_neighbors=2, sigma=1), 0)
    with pytest.raises(KMeansDomainError, match="sigma"):
        SpectralEngine(points, SpectralConfiguration(k=1, n_neighbors=1, sigma=0), 0)
    with pytest.raises(KMeansDomainError) as error:
        SpectralEngine(points, SpectralConfiguration(k=1, n_neighbors=1, sigma=1e-20), 0)
    assert error.value.code == "GRAPH_DEGREE_ZERO"


def test_spectral_terminal_guard() -> None:
    engine = SpectralEngine(
        [KMeansPoint("a", 0, 0), KMeansPoint("b", 1, 0)],
        SpectralConfiguration(k=1, n_neighbors=1, sigma=1),
        0,
    )
    engine.run_until_terminal()
    with pytest.raises(KMeansDomainError, match="终止"):
        engine.step()


@pytest.mark.parametrize(
    "configuration",
    [
        SpectralConfiguration(k=0, n_neighbors=1, sigma=1),
        SpectralConfiguration(k=3, n_neighbors=1, sigma=1),
        SpectralConfiguration(k=1, n_neighbors=1, sigma=1, max_iterations=0),
        SpectralConfiguration(k=1, n_neighbors=1, sigma=1, max_iterations=301),
    ],
)
def test_spectral_configuration_boundaries_are_rejected(
    configuration: SpectralConfiguration,
) -> None:
    with pytest.raises(KMeansDomainError):
        configuration.validate(2)


def test_spectral_invalid_seed_and_numeric_overflow_are_rejected() -> None:
    points = [KMeansPoint("a", 0, 0), KMeansPoint("b", 1, 0)]
    with pytest.raises(KMeansDomainError) as seed_error:
        SpectralEngine(
            points,
            SpectralConfiguration(k=1, n_neighbors=1, sigma=1),
            2**32,
        )
    assert seed_error.value.code == "SEED_INVALID"

    with pytest.raises(KMeansDomainError) as numeric_error:
        SpectralEngine(
            [KMeansPoint("a", -1e308, 0), KMeansPoint("b", 1e308, 0)],
            SpectralConfiguration(k=1, n_neighbors=1, sigma=1),
            0,
        )
    assert numeric_error.value.code == "NUMERIC_OVERFLOW"
