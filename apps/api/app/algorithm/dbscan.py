from __future__ import annotations

import math
from dataclasses import dataclass

from .kmeans import KMeansDomainError, KMeansPoint


@dataclass(frozen=True, slots=True)
class DBSCANConfiguration:
    eps: float
    min_samples: int

    def validate(self, point_count: int) -> None:
        if not math.isfinite(self.eps) or self.eps <= 0:
            raise KMeansDomainError("EPS_INVALID", "eps 必须是正有限数值。")
        if not 1 <= self.min_samples <= point_count:
            raise KMeansDomainError(
                "MIN_SAMPLES_INVALID", "minSamples 必须位于 1 到点数之间。"
            )


class DBSCANEngine:
    """Deterministic density expansion with inspectable, reversible frames."""

    def __init__(
        self, points: list[KMeansPoint], configuration: DBSCANConfiguration
    ) -> None:
        self.points = tuple(sorted(points, key=lambda point: point.id))
        self._validate_points()
        configuration.validate(len(self.points))
        self.configuration = configuration
        self._frames = self._build_frames()
        self._cursor = 0

    def _validate_points(self) -> None:
        if not 1 <= len(self.points) <= 500:
            raise KMeansDomainError("POINT_COUNT_INVALID", "点数必须位于 1 到 500 之间。")
        identifiers = [point.id for point in self.points]
        if any(not identifier or len(identifier) > 128 for identifier in identifiers):
            raise KMeansDomainError("POINT_ID_INVALID", "点 ID 不能为空且长度不能超过 128。")
        if len(identifiers) != len(set(identifiers)):
            raise KMeansDomainError("POINT_ID_DUPLICATE", "点 ID 不能重复。")
        if any(
            not math.isfinite(coordinate)
            for point in self.points
            for coordinate in (point.x, point.y)
        ):
            raise KMeansDomainError("POINT_COORDINATE_INVALID", "点坐标必须是有限数值。")

    def _neighbors(self) -> list[list[int]]:
        count = len(self.points)
        neighbors = [[index] for index in range(count)]
        for left in range(count):
            for right in range(left + 1, count):
                a, b = self.points[left], self.points[right]
                distance = math.hypot(a.x - b.x, a.y - b.y)
                if not math.isfinite(distance):
                    raise KMeansDomainError(
                        "DISTANCE_OVERFLOW", "点之间的欧氏距离超出 float64 可表示范围。"
                    )
                if distance <= self.configuration.eps:
                    neighbors[left].append(right)
                    neighbors[right].append(left)
        return [sorted(indices) for indices in neighbors]

    def _build_frames(self) -> list[dict[str, object]]:
        neighbors = self._neighbors()
        count = len(self.points)
        visited = [False] * count
        statuses = ["unvisited"] * count
        labels: list[str | None] = [None] * count
        frames: list[dict[str, object]] = []
        cluster_count = 0

        def capture(
            phase: str, active: int | None = None, nearby: list[int] | None = None
        ) -> None:
            frames.append(
                {
                    "phase": phase,
                    "stepIndex": len(frames),
                    "activePointId": self.points[active].id if active is not None else None,
                    "neighborIds": [self.points[index].id for index in nearby or []],
                    "clusterCount": cluster_count,
                    "points": [
                        {
                            "id": point.id,
                            "status": statuses[index],
                            "clusterId": labels[index],
                        }
                        for index, point in enumerate(self.points)
                    ],
                    "converged": phase == "complete",
                    "terminationReason": "all_points_visited" if phase == "complete" else None,
                }
            )

        capture("initialized")
        for index in range(count):
            if visited[index]:
                continue
            capture("neighborhood", index, neighbors[index])
            visited[index] = True
            statuses[index] = "visited"
            capture("visit", index, neighbors[index])
            if len(neighbors[index]) < self.configuration.min_samples:
                statuses[index] = "provisional_noise"
                capture("provisional_noise", index, neighbors[index])
                continue

            cluster_count += 1
            cluster_id = f"d{cluster_count}"
            labels[index] = cluster_id
            statuses[index] = "core"
            capture("cluster_seed", index, neighbors[index])
            pending = [candidate for candidate in neighbors[index] if candidate != index]
            queued = set(pending)
            position = 0
            while position < len(pending):
                candidate = pending[position]
                position += 1
                candidate_neighbors = neighbors[candidate]
                if not visited[candidate]:
                    capture("neighborhood", candidate, candidate_neighbors)
                    visited[candidate] = True
                    statuses[candidate] = "visited"
                    capture("visit", candidate, candidate_neighbors)
                    if len(candidate_neighbors) >= self.configuration.min_samples:
                        for adjacent in candidate_neighbors:
                            if adjacent not in queued:
                                pending.append(adjacent)
                                queued.add(adjacent)
                if labels[candidate] is None:
                    labels[candidate] = cluster_id
                    statuses[candidate] = (
                        "core"
                        if len(candidate_neighbors) >= self.configuration.min_samples
                        else "border"
                    )
                    capture("expand", candidate, candidate_neighbors)

        statuses = ["noise" if status == "provisional_noise" else status for status in statuses]
        capture("complete")
        return frames

    @property
    def terminal(self) -> bool:
        return self._cursor == len(self._frames) - 1

    def current_frame(self) -> dict[str, object]:
        return self._frames[self._cursor]

    def step(self) -> dict[str, object]:
        if self.terminal:
            raise KMeansDomainError("STATE_TRANSITION_CONFLICT", "实验已经终止，不能继续单步。")
        self._cursor += 1
        return self.current_frame()

    def run_until_terminal(self) -> list[dict[str, object]]:
        if self.terminal:
            raise KMeansDomainError("STATE_TRANSITION_CONFLICT", "实验已经终止，不能重复运行。")
        frames = self._frames[self._cursor + 1 :]
        self._cursor = len(self._frames) - 1
        return frames
