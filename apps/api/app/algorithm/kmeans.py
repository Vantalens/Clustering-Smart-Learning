from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np

Initialization = Literal["random", "kmeans++", "manual"]


class KMeansDomainError(ValueError):
    """A deterministic, client-actionable algorithm error."""

    def __init__(
        self, code: str, message: str, *, details: dict[str, object] | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


@dataclass(frozen=True, slots=True)
class KMeansPoint:
    id: str
    x: float
    y: float


@dataclass(frozen=True, slots=True)
class KMeansConfiguration:
    k: int
    initialization: Initialization = "kmeans++"
    max_iterations: int = 300
    tolerance: float = 1e-4
    initial_centers: tuple[KMeansPoint, ...] | None = None

    def validate(self, point_count: int) -> None:
        if not 1 <= self.k <= 10:
            raise KMeansDomainError("K_INVALID", "k 必须位于 1 到 10 之间。")
        if self.k > point_count:
            raise KMeansDomainError(
                "K_EXCEEDS_POINT_COUNT",
                "k 不能大于有效点数。",
                details={"k": self.k, "pointCount": point_count},
            )
        if self.initialization not in ("random", "kmeans++", "manual"):
            raise KMeansDomainError("INITIALIZATION_INVALID", "不支持的初始化策略。")
        if self.initialization == "manual":
            if self.initial_centers is None or len(self.initial_centers) != self.k:
                raise KMeansDomainError("MANUAL_CENTERS_INVALID", "手动中心数量必须等于 k。")
            invalid_ids = [center.id for center in self.initial_centers] != [
                f"c{index}" for index in range(1, self.k + 1)
            ]
            invalid_coordinates = any(
                not np.isfinite(value)
                for center in self.initial_centers
                for value in (center.x, center.y)
            )
            if invalid_ids or invalid_coordinates:
                raise KMeansDomainError("MANUAL_CENTERS_INVALID", "手动中心 ID 或坐标无效。")
        elif self.initial_centers is not None:
            raise KMeansDomainError("MANUAL_CENTERS_INVALID", "非手动初始化不能提供中心坐标。")
        if not 1 <= self.max_iterations <= 1000:
            raise KMeansDomainError(
                "MAX_ITERATIONS_INVALID", "maxIterations 必须位于 1 到 1000 之间。"
            )
        if not np.isfinite(self.tolerance) or self.tolerance < 0:
            raise KMeansDomainError("TOLERANCE_INVALID", "tolerance 必须是非负有限数值。")


class KMeansEngine:
    """Pure deterministic K-Means state machine used by the experiments service."""

    def __init__(
        self,
        points: list[KMeansPoint],
        configuration: KMeansConfiguration,
        random_seed: int,
        *,
        auto_initialize: bool = True,
    ) -> None:
        self.points = self._normalize_points(points)
        if not 0 <= random_seed <= 2**32 - 1:
            raise KMeansDomainError("SEED_INVALID", "randomSeed 必须位于 0 到 2^32-1 之间。")
        configuration.validate(len(self.points))
        self.configuration = configuration
        self.random_seed = random_seed
        self._rng = np.random.Generator(np.random.PCG64(random_seed))
        self._values = np.asarray([(point.x, point.y) for point in self.points], dtype=np.float64)
        # If |coordinate| <= 1e150, every 2D squared distance is <= 8e300,
        # safely below float64 max. Avoid an unused O(n²) matrix on normal datasets.
        # Extreme inputs retain the exact scalar overflow checks and error semantics.
        if np.max(np.abs(self._values)) > 1e150:
            self._squared_distances(self._values, self._values)
        if configuration.initial_centers is not None:
            self._squared_distances(
                self._values,
                np.asarray([(center.x, center.y) for center in configuration.initial_centers]),
            )
        self._centers = np.empty((configuration.k, 2), dtype=np.float64)
        self._center_source_ids: list[str | None] = [None] * configuration.k
        self._labels: np.ndarray | None = None
        self._assigned_distances: np.ndarray | None = None
        self._iteration = 0
        self._phase = "idle"
        self._should_terminate = False
        self._termination_reason: str | None = None
        self._last_sse = 0.0
        self._last_center_shifts = np.zeros(configuration.k, dtype=np.float64)
        self._last_labels_changed: bool | None = None
        self._last_reseeds: list[dict[str, object]] = []
        if auto_initialize:
            self._initialize()

    @staticmethod
    def _normalize_points(points: list[KMeansPoint]) -> tuple[KMeansPoint, ...]:
        if not 1 <= len(points) <= 500:
            raise KMeansDomainError("POINT_COUNT_INVALID", "点数必须位于 1 到 500 之间。")
        ids = [point.id for point in points]
        if any(not point.id or len(point.id) > 128 for point in points):
            raise KMeansDomainError("POINT_ID_INVALID", "点 ID 不能为空且长度不能超过 128。")
        if len(ids) != len(set(ids)):
            raise KMeansDomainError("POINT_ID_DUPLICATE", "点 ID 不能重复。")
        for point in points:
            if not all(np.isfinite(value) for value in (point.x, point.y)):
                raise KMeansDomainError("POINT_COORDINATE_INVALID", "点坐标必须是有限数值。")
        return tuple(sorted(points, key=lambda point: point.id))

    @property
    def phase(self) -> str:
        return self._phase

    @property
    def terminal(self) -> bool:
        return self._phase == "converged"

    def current_frame(self) -> dict[str, object]:
        """Return the current semantic frame without transport identifiers."""
        if self._phase == "converged":
            return self._converged_frame()
        return self._frame()

    def idle_frame(self) -> dict[str, object]:
        return {"phase": "idle", "iteration": 0}

    def step(self) -> dict[str, object]:
        if self.terminal:
            raise KMeansDomainError("STATE_TRANSITION_CONFLICT", "实验已经终止，不能继续单步。")
        if self._phase == "idle":
            self._initialize()
        elif self._phase == "initialized" or self._phase == "update":
            if self._phase == "update" and self._should_terminate:
                self._phase = "converged"
                return self._converged_frame()
            self._assign()
        elif self._phase == "assign":
            self._update()
        else:  # pragma: no cover - defensive guard for future phases
            raise KMeansDomainError("STATE_TRANSITION_CONFLICT", "实验状态不支持当前操作。")
        return self._frame()

    def run_until_terminal(self) -> list[dict[str, object]]:
        if self.terminal:
            raise KMeansDomainError("STATE_TRANSITION_CONFLICT", "实验已经终止，不能重复运行。")
        frames: list[dict[str, object]] = []
        while not self.terminal:
            frames.append(self.step())
        return frames

    def _initialize(self) -> None:
        if self.configuration.initialization == "manual":
            assert self.configuration.initial_centers is not None
            self._centers = np.asarray(
                [(center.x, center.y) for center in self.configuration.initial_centers],
                dtype=np.float64,
            )
            self._center_source_ids = [None] * self.configuration.k
        else:
            indices = self._initial_indices()
            self._centers = self._values[indices].copy()
            self._center_source_ids = [self.points[index].id for index in indices]
        self._labels = None
        self._assigned_distances = None
        self._iteration = 0
        self._phase = "initialized"
        self._should_terminate = False
        self._termination_reason = None
        self._last_labels_changed = None
        self._last_reseeds = []

    def _initial_indices(self) -> list[int]:
        if self.configuration.initialization == "random":
            return [
                int(index)
                for index in self._rng.choice(
                    len(self.points), self.configuration.k, replace=False
                )
            ]

        selected: list[int] = [int(self._rng.integers(len(self.points)))]
        closest_squared = self._squared_distances(self._values, self._values[selected]).min(axis=1)
        while len(selected) < self.configuration.k:
            total = float(closest_squared.sum())
            remaining = [index for index in range(len(self.points)) if index not in selected]
            if total <= 1e-15:
                next_index = int(self._rng.choice(remaining))
            else:
                probabilities = closest_squared / total
                probabilities[selected] = 0.0
                probabilities = probabilities / probabilities.sum()
                next_index = int(self._rng.choice(len(self.points), p=probabilities))
                if next_index in selected:
                    next_index = int(self._rng.choice(remaining))
            selected.append(next_index)
            newest = self._squared_distances(self._values, self._values[[next_index]])[:, 0]
            closest_squared = np.minimum(closest_squared, newest)
        return selected

    @staticmethod
    def _squared_distances(values: np.ndarray, centers: np.ndarray) -> np.ndarray:
        distances = np.empty((len(values), len(centers)), dtype=np.float64)
        for value_index, value in enumerate(values):
            for center_index, center in enumerate(centers):
                distances[value_index, center_index] = KMeansEngine._squared_distance(
                    value, center
                )
        return distances

    @staticmethod
    def _squared_distance(value: np.ndarray, center: np.ndarray) -> float:
        differences = [
            KMeansEngine._difference_magnitude(float(value[axis]), float(center[axis]))
            for axis in range(2)
        ]
        scale = max(differences)
        if scale == 0.0:
            return 0.0
        normalized_sum = sum((difference / scale) ** 2 for difference in differences)
        if scale > math.sqrt(np.finfo(np.float64).max / normalized_sum):
            raise KMeansDomainError(
                "DISTANCE_OVERFLOW",
                "点之间的平方欧氏距离超出 float64 可表示范围。",
            )
        squared = scale * scale * normalized_sum
        if not math.isfinite(squared):
            raise KMeansDomainError(
                "DISTANCE_OVERFLOW",
                "点之间的平方欧氏距离超出 float64 可表示范围。",
            )
        return float(squared)

    @staticmethod
    def _difference_magnitude(left: float, right: float) -> float:
        if (left >= 0) == (right >= 0):
            difference = abs(left - right)
        else:
            scale = max(abs(left), abs(right))
            if scale == 0.0:
                return 0.0
            difference = scale * (abs(left) / scale + abs(right) / scale)
        if not math.isfinite(difference):
            raise KMeansDomainError(
                "DISTANCE_OVERFLOW",
                "点之间的坐标差超出 float64 可表示范围。",
            )
        return difference

    def _assign(self) -> None:
        distances = self._squared_distances(self._values, self._centers)
        labels = distances.argmin(axis=1).astype(np.int64)
        sse = math.fsum(
            float(value) for value in distances[np.arange(len(labels)), labels]
        )
        if not math.isfinite(sse):
            raise KMeansDomainError("SSE_OVERFLOW", "SSE 超出 float64 可表示范围。")
        labels_changed = (
            None if self._labels is None else not np.array_equal(labels, self._labels)
        )
        self._labels = labels
        self._assigned_distances = distances
        self._last_labels_changed = labels_changed
        self._last_sse = sse
        self._iteration += 1
        self._phase = "assign"

    def _update(self) -> None:
        if self._labels is None or self._assigned_distances is None:
            raise KMeansDomainError("STATE_TRANSITION_CONFLICT", "update 前必须完成 assign。")
        previous_centers = self._centers.copy()
        new_centers = previous_centers.copy()
        used_reseed_indices: set[int] = set()
        reseeds: list[dict[str, object]] = []
        nearest_squared = self._assigned_distances[
            np.arange(len(self._labels)), self._labels
        ].copy()
        for cluster_index in range(self.configuration.k):
            members = self._values[self._labels == cluster_index]
            if len(members):
                new_centers[cluster_index] = members.mean(axis=0, dtype=np.float64)
                continue
            candidates = sorted(
                (index for index in range(len(self.points)) if index not in used_reseed_indices),
                key=lambda index: (-float(nearest_squared[index]), self.points[index].id),
            )
            reseed_index = candidates[0]
            used_reseed_indices.add(reseed_index)
            new_centers[cluster_index] = self._values[reseed_index]
            reseeds.append(
                {
                    "centerId": f"c{cluster_index + 1}",
                    "pointId": self.points[reseed_index].id,
                    "reason": "farthest_point",
                }
            )
        updated_distances = self._squared_distances(self._values, new_centers)
        center_shift_squared = np.diag(
            self._squared_distances(previous_centers, new_centers)
        )
        center_shifts = np.sqrt(center_shift_squared)
        updated_sse = math.fsum(
            float(value)
            for value in updated_distances[np.arange(len(self._labels)), self._labels]
        )
        if not all(math.isfinite(float(value)) for value in center_shifts) or not math.isfinite(
            updated_sse
        ):
            raise KMeansDomainError(
                "DISTANCE_OVERFLOW",
                "更新后的距离或 SSE 超出 float64 可表示范围。",
            )
        self._centers = new_centers
        self._last_center_shifts = center_shifts
        self._last_sse = updated_sse
        self._assigned_distances = updated_distances
        self._last_reseeds = reseeds
        self._should_terminate = bool(
            (self._last_labels_changed is False)
            or (float(self._last_center_shifts.max(initial=0.0)) <= self.configuration.tolerance)
            or (self._iteration >= self.configuration.max_iterations)
        )
        self._termination_reason = (
            "labels_stable"
            if self._last_labels_changed is False
            else "tolerance"
            if float(self._last_center_shifts.max(initial=0.0)) <= self.configuration.tolerance
            else "max_iterations"
            if self._iteration >= self.configuration.max_iterations
            else None
        )
        self._phase = "update"

    def _centers_payload(self) -> list[dict[str, object]]:
        return [
            {
                "id": f"c{index + 1}",
                "x": float(center[0]),
                "y": float(center[1]),
                "sourcePointId": self._center_source_ids[index],
            }
            for index, center in enumerate(self._centers)
        ]

    def _assignments_payload(self) -> list[dict[str, object]]:
        if self._labels is None or self._assigned_distances is None:
            return []
        return [
            {
                "pointId": point.id,
                "selectedCenterId": f"c{int(self._labels[index]) + 1}",
                "distances": [
                    {"centerId": f"c{center_index + 1}", "squaredDistance": float(value)}
                    for center_index, value in enumerate(self._assigned_distances[index])
                ],
            }
            for index, point in enumerate(self.points)
        ]

    def _frame(self) -> dict[str, object]:
        base: dict[str, object] = {"phase": self._phase, "iteration": self._iteration}
        if self._phase == "initialized":
            base["centers"] = self._centers_payload()
        elif self._phase == "assign":
            base.update(
                {
                    "centers": self._centers_payload(),
                    "assignments": self._assignments_payload(),
                    "sse": self._last_sse,
                    "labelsChanged": self._last_labels_changed,
                }
            )
        elif self._phase == "update":
            base.update(
                {
                    "centers": self._centers_payload(),
                    "assignments": self._assignments_payload(),
                    "sse": self._last_sse,
                    "labelsChanged": self._last_labels_changed,
                    "centerShifts": [float(value) for value in self._last_center_shifts],
                    "maxCenterShift": float(self._last_center_shifts.max(initial=0.0)),
                    "emptyClusterReseeds": self._last_reseeds,
                }
            )
        return base

    def _converged_frame(self) -> dict[str, object]:
        return {
            "phase": "converged",
            "iteration": self._iteration,
            "centers": self._centers_payload(),
            "assignments": self._assignments_payload(),
            "sse": self._last_sse,
            "converged": self._termination_reason != "max_iterations",
            "terminationReason": self._termination_reason,
        }
