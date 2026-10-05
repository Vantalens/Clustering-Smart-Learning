from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from apps.api.app.algorithm import (
    AgglomerativeConfiguration,
    AgglomerativeEngine,
    DBSCANConfiguration,
    DBSCANEngine,
    KMeansDomainError,
    KMeansPoint,
)


def _frames(engine: DBSCANEngine | AgglomerativeEngine) -> list[dict[str, object]]:
    return [engine.current_frame(), *engine.run_until_terminal()]


def test_dbscan_provisional_noise_can_become_border_and_reordering_is_stable() -> None:
    points = [
        KMeansPoint("p3", 0.2, 0),
        KMeansPoint("p1", 0, 0),
        KMeansPoint("p4", 5, 5),
        KMeansPoint("p2", 0.1, 0),
    ]
    configuration = DBSCANConfiguration(eps=0.11, min_samples=3)
    frames = _frames(DBSCANEngine(points, configuration))
    assert frames == _frames(DBSCANEngine(list(reversed(points)), configuration))
    assert any(
        frame["phase"] == "provisional_noise" and frame["activePointId"] == "p1"
        for frame in frames
    )
    final = frames[-1]
    assert final["phase"] == "complete"
    assert [(point["id"], point["status"], point["clusterId"]) for point in final["points"]] == [
        ("p1", "border", "d1"),
        ("p2", "core", "d1"),
        ("p3", "border", "d1"),
        ("p4", "noise", None),
    ]
    assert "sse" not in final


def test_dbscan_duplicate_coordinates_and_terminal_guard() -> None:
    engine = DBSCANEngine(
        [KMeansPoint("b", 0, 0), KMeansPoint("a", 0, 0)],
        DBSCANConfiguration(eps=0.01, min_samples=2),
    )
    assert all(point["status"] == "core" for point in _frames(engine)[-1]["points"])
    with pytest.raises(KMeansDomainError, match="终止"):
        engine.step()


@pytest.mark.parametrize(
    "linkage,final_distance", [("single", 9), ("average", 10), ("complete", 11)]
)
def test_agglomerative_full_tree_and_cut(linkage: str, final_distance: int) -> None:
    points = [
        KMeansPoint("p4", 11, 0),
        KMeansPoint("p2", 1, 0),
        KMeansPoint("p3", 10, 0),
        KMeansPoint("p1", 0, 0),
    ]
    configuration = AgglomerativeConfiguration(k=2, linkage=linkage)
    frames = _frames(AgglomerativeEngine(points, configuration))
    assert frames == _frames(AgglomerativeEngine(list(reversed(points)), configuration))
    merges = [frame for frame in frames if frame["phase"] == "merge"]
    assert len(merges) == 3
    assert merges[0]["leftMemberIds"] == ["p1"]
    assert merges[0]["rightMemberIds"] == ["p2"]
    assert merges[-1]["mergeDistance"] == final_distance
    assert [cluster["memberIds"] for cluster in frames[-1]["cutClusters"]] == [
        ["p1", "p2"],
        ["p3", "p4"],
    ]
    assert "sse" not in frames[-1]


def test_agglomerative_single_point_has_full_tree_and_cut() -> None:
    engine = AgglomerativeEngine(
        [KMeansPoint("only", 2, 3)], AgglomerativeConfiguration(k=1)
    )
    assert [frame["phase"] for frame in _frames(engine)] == ["initialized", "complete"]


def test_agglomerative_tie_heavy_tree_keeps_every_point_and_stable_cut() -> None:
    points = [
        KMeansPoint(f"p{index:02}", float(index % 10), float(index // 10))
        for index in range(50)
    ]
    configuration = AgglomerativeConfiguration(k=3, linkage="average")
    frames = _frames(AgglomerativeEngine(points, configuration))
    assert frames == _frames(AgglomerativeEngine(list(reversed(points)), configuration))
    assert len(frames) == 51
    expected_ids = sorted(point.id for point in points)
    for frame in frames:
        members = [member for cluster in frame["clusters"] for member in cluster["memberIds"]]
        assert sorted(members) == expected_ids
        assert len(members) == len(set(members))
    distances = [frame["mergeDistance"] for frame in frames if frame["phase"] == "merge"]
    assert all(left <= right + 1e-12 for left, right in zip(distances, distances[1:]))
    assert len(frames[-1]["cutClusters"]) == 3


@pytest.mark.parametrize(
    "engine",
    [
        lambda points: DBSCANEngine(points, DBSCANConfiguration(eps=1, min_samples=1)),
        lambda points: AgglomerativeEngine(points, AgglomerativeConfiguration(k=1)),
    ],
)
def test_new_engines_reject_coordinate_overflow(engine) -> None:
    with pytest.raises(KMeansDomainError) as error:
        engine([KMeansPoint("a", -1e308, 0), KMeansPoint("b", 1e308, 0)])
    assert error.value.code == "DISTANCE_OVERFLOW"


def test_new_engines_reject_invalid_parameters_and_nonfinite_coordinates() -> None:
    point = [KMeansPoint("a", 0, 0)]
    with pytest.raises(KMeansDomainError, match="eps"):
        DBSCANEngine(point, DBSCANConfiguration(eps=0, min_samples=1))
    with pytest.raises(KMeansDomainError, match="minSamples"):
        DBSCANEngine(point, DBSCANConfiguration(eps=1, min_samples=2))
    with pytest.raises(KMeansDomainError, match="k"):
        AgglomerativeEngine(point, AgglomerativeConfiguration(k=2))
    with pytest.raises(KMeansDomainError, match="坐标"):
        AgglomerativeEngine(
            [KMeansPoint("a", math.nan, 0)], AgglomerativeConfiguration(k=1)
        )


def test_algorithm_golden_frames_match_shared_fixture() -> None:
    fixture_path = (
        Path(__file__).resolve().parents[3]
        / "packages/contracts/fixtures/algorithm-frames.json"
    )
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    points = [KMeansPoint("p2", 0.1, 0), KMeansPoint("p1", 0, 0)]
    assert _frames(DBSCANEngine(points, DBSCANConfiguration(0.2, 2)))[-1] == fixture["dbscan"]
    assert _frames(AgglomerativeEngine(points, AgglomerativeConfiguration(1)))[-1] == fixture[
        "agglomerative"
    ]
