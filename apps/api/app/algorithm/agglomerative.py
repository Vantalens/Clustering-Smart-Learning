from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from typing import Literal

from .kmeans import KMeansDomainError, KMeansPoint

Linkage = Literal["single", "complete", "average"]


@dataclass(frozen=True, slots=True)
class AgglomerativeConfiguration:
    k: int
    linkage: Linkage = "average"

    def validate(self, point_count: int) -> None:
        if not 1 <= self.k <= point_count:
            raise KMeansDomainError("K_INVALID", "k 必须位于 1 到点数之间。")
        if self.linkage not in ("single", "complete", "average"):
            raise KMeansDomainError("LINKAGE_INVALID", "不支持的连接准则。")


class AgglomerativeEngine:
    """Full bottom-up merge tree with deterministic tie-breaking and a k cut."""

    def __init__(
        self, points: list[KMeansPoint], configuration: AgglomerativeConfiguration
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

    def _build_frames(self) -> list[dict[str, object]]:
        count = len(self.points)
        members: dict[int, tuple[str, ...]] = {
            index: (point.id,) for index, point in enumerate(self.points)
        }
        sizes = {index: 1 for index in range(count)}
        # The bounded 500-point engine needs at most 999 cluster IDs. A symmetric
        # reference table preserves Python-float arithmetic and avoids allocating
        # hundreds of thousands of short-lived tuple keys during each replay.
        capacity = 2 * count - 1
        distances = [[0.0] * capacity for _ in range(capacity)]
        heap: list[tuple[float, tuple[str, ...], tuple[str, ...], int, int]] = []
        frames: list[dict[str, object]] = []

        def clusters() -> list[dict[str, object]]:
            return [
                {"id": f"h{cluster + 1}", "memberIds": list(ids)}
                for cluster, ids in sorted(members.items(), key=lambda item: item[1])
            ]

        def capture(
            phase: str,
            left: int | None = None,
            right: int | None = None,
            merged: int | None = None,
            distance: float | None = None,
            left_members: tuple[str, ...] = (),
            right_members: tuple[str, ...] = (),
        ) -> None:
            frames.append(
                {
                    "phase": phase,
                    "stepIndex": len(frames),
                    "mergeIndex": max(0, len(frames) - 1),
                    "leftClusterId": f"h{left + 1}" if left is not None else None,
                    "rightClusterId": f"h{right + 1}" if right is not None else None,
                    "leftMemberIds": list(left_members),
                    "rightMemberIds": list(right_members),
                    "newClusterId": f"h{merged + 1}" if merged is not None else None,
                    "mergeDistance": distance,
                    "clusters": clusters(),
                    "converged": phase == "complete",
                    "terminationReason": "full_tree_built" if phase == "complete" else None,
                }
            )

        capture("initialized")
        cut_clusters = clusters() if self.configuration.k == count else None

        def push(left: int, right: int, distance: float) -> None:
            a, b = (left, right) if members[left] <= members[right] else (right, left)
            distances[a][b] = distances[b][a] = distance
            heapq.heappush(heap, (distance, members[a], members[b], a, b))

        for left in range(count):
            for right in range(left + 1, count):
                a, b = self.points[left], self.points[right]
                distance = math.hypot(a.x - b.x, a.y - b.y)
                if not math.isfinite(distance):
                    raise KMeansDomainError(
                        "DISTANCE_OVERFLOW", "点之间的欧氏距离超出 float64 可表示范围。"
                    )
                # Sorted singleton IDs already give the canonical tie-breaking order.
                # Build the initial heap in one pass instead of O(n²) individual pushes.
                distances[left][right] = distances[right][left] = distance
                heap.append((distance, members[left], members[right], left, right))
        heapq.heapify(heap)

        for merge_index in range(count - 1):
            while True:
                distance, _, _, left, right = heapq.heappop(heap)
                if left in members and right in members:
                    break
            left_members, right_members = members[left], members[right]
            left_size, right_size = sizes[left], sizes[right]
            other_ids = [index for index in members if index not in (left, right)]
            updated: list[tuple[int, float]] = []
            for other in other_ids:
                left_distance = distances[left][other]
                right_distance = distances[right][other]
                if self.configuration.linkage == "single":
                    next_distance = min(left_distance, right_distance)
                elif self.configuration.linkage == "complete":
                    next_distance = max(left_distance, right_distance)
                else:
                    total_size = left_size + right_size
                    next_distance = math.fsum(
                        (
                            (left_size / total_size) * left_distance,
                            (right_size / total_size) * right_distance,
                        )
                    )
                updated.append((other, next_distance))
            del members[left], members[right], sizes[left], sizes[right]
            merged = count + merge_index
            members[merged] = tuple(sorted(left_members + right_members))
            sizes[merged] = left_size + right_size
            for other, next_distance in updated:
                push(merged, other, next_distance)
            active_pairs = len(members) * (len(members) - 1) // 2
            if active_pairs and len(heap) > 2 * active_pairs:
                # Removed clusters leave stale pairs; compact only when they dominate the heap.
                heap[:] = [
                    entry for entry in heap if entry[3] in members and entry[4] in members
                ]
                heapq.heapify(heap)
            capture("merge", left, right, merged, distance, left_members, right_members)
            if len(members) == self.configuration.k:
                cut_clusters = clusters()

        frames.append(
            {
                "phase": "complete",
                "stepIndex": len(frames),
                "mergeIndex": count - 1,
                "clusters": clusters(),
                "cutK": self.configuration.k,
                "cutClusters": cut_clusters,
                "converged": True,
                "terminationReason": "full_tree_built",
            }
        )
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
