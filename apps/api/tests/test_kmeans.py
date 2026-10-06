from __future__ import annotations

import math
from typing import Literal, cast

import pytest

from apps.api.app.algorithm import KMeansConfiguration, KMeansDomainError, KMeansEngine, KMeansPoint


def points() -> list[KMeansPoint]:
    return [
        KMeansPoint("p2", 10.0, 10.0),
        KMeansPoint("p1", 0.0, 0.0),
        KMeansPoint("p3", 0.0, 1.0),
        KMeansPoint("p4", 10.0, 11.0),
    ]


def semantic_frames(engine: KMeansEngine) -> list[dict[str, object]]:
    frames = [engine._frame()]
    frames.extend(engine.run_until_terminal())
    return frames


def test_same_seed_and_reordered_input_produce_same_semantic_frames() -> None:
    configuration = KMeansConfiguration(k=2, initialization="kmeans++", max_iterations=20)
    first = KMeansEngine(points(), configuration, 7)
    reordered = KMeansEngine(list(reversed(points())), configuration, 7)

    assert semantic_frames(first) == semantic_frames(reordered)


def test_random_initialization_is_reproducible_and_has_stable_center_ids() -> None:
    configuration = KMeansConfiguration(k=3, initialization="random")
    first = KMeansEngine(points(), configuration, 42)
    second = KMeansEngine(points(), configuration, 42)

    assert first._frame() == second._frame()
    assert [center["id"] for center in first._frame()["centers"]] == ["c1", "c2", "c3"]
    assert first.phase == "initialized"


def test_kmeans_plus_plus_zero_weight_fallback_and_point_boundaries() -> None:
    same_points = [KMeansPoint("p1", 0.0, 0.0), KMeansPoint("p2", 0.0, 0.0)]
    engine = KMeansEngine(same_points, KMeansConfiguration(k=2), 3)
    assert len(engine._frame()["centers"]) == 2

    with pytest.raises(KMeansDomainError, match="点数"):
        KMeansEngine([], KMeansConfiguration(k=1), 1)
    with pytest.raises(KMeansDomainError, match="点数"):
        KMeansEngine(
            [KMeansPoint(str(index), 0.0, 0.0) for index in range(501)],
            KMeansConfiguration(k=1),
            1,
        )
    with pytest.raises(KMeansDomainError, match="点 ID"):
        KMeansEngine([KMeansPoint("", 0.0, 0.0)], KMeansConfiguration(k=1), 1)


def test_invalid_initialization_and_terminal_operations_are_rejected() -> None:
    configuration = KMeansConfiguration(
        k=1,
        initialization=cast(Literal["random", "kmeans++"], "bad"),
    )
    with pytest.raises(KMeansDomainError, match="初始化"):
        KMeansEngine([KMeansPoint("p1", 0.0, 0.0)], configuration, 1)

    engine = KMeansEngine([KMeansPoint("p1", 0.0, 0.0)], KMeansConfiguration(k=1), 1)
    engine.run_until_terminal()
    with pytest.raises(KMeansDomainError, match="终止"):
        engine.step()
    with pytest.raises(KMeansDomainError, match="终止"):
        engine.run_until_terminal()


def test_assign_contains_all_distances_and_smallest_center_wins_ties() -> None:
    engine = KMeansEngine(
        [KMeansPoint("p1", 1.0, 0.0), KMeansPoint("p2", 0.0, 0.0)],
        KMeansConfiguration(
            k=2,
            initialization="manual",
            initial_centers=(
                KMeansPoint("c1", 0.0, 0.0),
                KMeansPoint("c2", 2.0, 0.0),
            ),
        ),
        1,
    )
    assign = engine.step()

    assert assign["phase"] == "assign"
    assert all(len(item["distances"]) == 2 for item in assign["assignments"])
    tied = next(item for item in assign["assignments"] if item["pointId"] == "p1")
    assert tied["selectedCenterId"] == "c1"
    assert assign["sse"] >= 0


@pytest.mark.parametrize(
    ("configuration", "message"),
    [
        (KMeansConfiguration(k=0), "k"),
        (KMeansConfiguration(k=11), "k"),
        (KMeansConfiguration(k=1, tolerance=-1), "tolerance"),
        (KMeansConfiguration(k=1, max_iterations=1001), "maxIterations"),
    ],
)
def test_configuration_boundaries_are_rejected(
    configuration: KMeansConfiguration, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        configuration.validate(4)


def test_invalid_points_and_seed_are_rejected_without_partial_state() -> None:
    with pytest.raises(KMeansDomainError, match="有限"):
        KMeansEngine([KMeansPoint("p1", math.inf, 0.0)], KMeansConfiguration(k=1), 1)
    with pytest.raises(KMeansDomainError, match="重复"):
        KMeansEngine(
            [KMeansPoint("p1", 0.0, 0.0), KMeansPoint("p1", 1.0, 1.0)],
            KMeansConfiguration(k=1),
            1,
        )
    with pytest.raises(KMeansDomainError, match="seed|Seed|randomSeed"):
        KMeansEngine([KMeansPoint("p1", 0.0, 0.0)], KMeansConfiguration(k=1), 2**32)


def test_distance_overflow_is_rejected_before_initialization() -> None:
    with pytest.raises(KMeansDomainError, match="超出"):
        KMeansEngine(
            [KMeansPoint("p1", -1e308, 0.0), KMeansPoint("p2", 1e308, 0.0)],
            KMeansConfiguration(k=1, initialization="random"),
            1,
        )


def test_empty_cluster_reseed_is_deterministic_and_recorded() -> None:
    engine = KMeansEngine(
        [KMeansPoint("p1", 0.0, 0.0), KMeansPoint("p2", 0.0, 0.0)],
        KMeansConfiguration(k=2, initialization="random", max_iterations=2),
        5,
    )
    engine.step()
    update = engine.step()

    assert update["phase"] == "update"
    assert isinstance(update["emptyClusterReseeds"], list)
    assert all(item["reason"] == "farthest_point" for item in update["emptyClusterReseeds"])


def test_max_iterations_terminates_without_claiming_convergence() -> None:
    engine = KMeansEngine(
        points(),
        KMeansConfiguration(k=2, max_iterations=1, tolerance=0),
        9,
    )
    frames = semantic_frames(engine)

    assert frames[-1]["phase"] == "converged"
    assert frames[-1]["converged"] is False
    assert frames[-1]["terminationReason"] == "max_iterations"
