from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .key_stages import (
    KeyStageEngine,
    checked_finite,
    checked_iterations,
    checked_seed,
    normalized_points,
)
from .kmeans import KMeansDomainError, KMeansEngine, KMeansPoint


@dataclass(frozen=True, slots=True)
class FuzzyCMeansConfiguration:
    k: int
    fuzzifier: float = 2.0
    max_iterations: int = 100
    tolerance: float = 1e-5

    def validate(self, point_count: int) -> None:
        if not 1 <= self.k <= min(point_count, 10):
            raise KMeansDomainError("K_INVALID", "k 必须位于 1 到 min(点数, 10) 之间。")
        if not math.isfinite(self.fuzzifier) or not 1 < self.fuzzifier <= 5:
            raise KMeansDomainError("FUZZIFIER_INVALID", "模糊系数必须位于 (1, 5]。")
        checked_iterations(self.max_iterations, self.tolerance)


class FuzzyCMeansEngine(KeyStageEngine):
    """Seeded FCM with first/last E-M-style teaching stages, not probability claims."""

    def __init__(
        self,
        points: list[KMeansPoint],
        configuration: FuzzyCMeansConfiguration,
        random_seed: int,
    ) -> None:
        self.points, values = normalized_points(points)
        configuration.validate(len(self.points))
        checked_seed(random_seed)
        self.configuration = configuration
        self.random_seed = random_seed
        self._frames = self._build_frames(values)
        self._cursor = 0

    def _memberships(self, squared_distances: np.ndarray) -> np.ndarray:
        count, k = squared_distances.shape
        memberships = np.empty((count, k), dtype=np.float64)
        for index, distances in enumerate(squared_distances):
            zeros = np.flatnonzero(distances == 0)
            if len(zeros):
                memberships[index] = 0
                memberships[index, zeros] = 1 / len(zeros)
            else:
                logits = -np.log(distances) / (self.configuration.fuzzifier - 1)
                weights = np.exp(logits - logits.max())
                memberships[index] = weights / weights.sum()
        checked_finite(memberships, "隶属度")
        return memberships

    def _centers(self, values: np.ndarray, memberships: np.ndarray) -> np.ndarray:
        weights = memberships**self.configuration.fuzzifier
        totals = weights.sum(axis=0)
        if np.any(totals <= 0):
            raise KMeansDomainError("EMPTY_CLUSTER", "簇隶属度不足，无法计算中心。")
        centers = (weights.T @ values) / totals[:, None]
        checked_finite(centers, "中心")
        return centers

    def _build_frames(self, values: np.ndarray) -> list[dict[str, object]]:
        rng = np.random.Generator(np.random.PCG64(self.random_seed))
        memberships = rng.random((len(values), self.configuration.k))
        memberships /= memberships.sum(axis=1)[:, None]
        frames: list[dict[str, object]] = []

        def membership_rows(matrix: np.ndarray) -> list[dict[str, object]]:
            return [
                {"pointId": point.id, "values": [float(value) for value in row]}
                for point, row in zip(self.points, matrix, strict=True)
            ]

        def center_rows(matrix: np.ndarray) -> list[dict[str, object]]:
            return [
                {"id": f"f{index + 1}", "x": float(center[0]), "y": float(center[1])}
                for index, center in enumerate(matrix)
            ]

        frames.append(
            {
                "phase": "initialized",
                "stepIndex": 0,
                "iteration": 0,
                "memberships": membership_rows(memberships),
                "converged": False,
                "terminationReason": None,
            }
        )
        first: tuple[np.ndarray, np.ndarray, float] | None = None
        last: tuple[np.ndarray, np.ndarray, float] | None = None
        reason = "max_iterations"
        iteration = 0
        for iteration in range(1, self.configuration.max_iterations + 1):
            centers = self._centers(values, memberships)
            distances = KMeansEngine._squared_distances(values, centers)
            updated = self._memberships(distances)
            objective = float(np.sum((updated**self.configuration.fuzzifier) * distances))
            checked_finite(objective, "模糊目标函数")
            state = (centers.copy(), updated.copy(), objective)
            if first is None:
                first = state
            last = state
            shift = float(np.max(np.abs(updated - memberships)))
            memberships = updated
            if shift <= self.configuration.tolerance:
                reason = "tolerance"
                break

        assert first is not None and last is not None

        def append_stages(
            number: int, state: tuple[np.ndarray, np.ndarray, float]
        ) -> None:
            centers, updated, objective = state
            frames.append(
                {
                    "phase": "center_update",
                    "stepIndex": len(frames),
                    "iteration": number,
                    "centers": center_rows(centers),
                    "converged": False,
                    "terminationReason": None,
                }
            )
            frames.append(
                {
                    "phase": "membership_update",
                    "stepIndex": len(frames),
                    "iteration": number,
                    "centers": center_rows(centers),
                    "memberships": membership_rows(updated),
                    "objective": objective,
                    "converged": False,
                    "terminationReason": None,
                }
            )

        append_stages(1, first)
        if iteration > 1:
            append_stages(iteration, last)
        final_centers = self._centers(values, memberships)
        final_distances = KMeansEngine._squared_distances(values, final_centers)
        final_objective = float(
            np.sum((memberships**self.configuration.fuzzifier) * final_distances)
        )
        checked_finite(final_objective, "模糊目标函数")
        frames.append(
            {
                "phase": "complete",
                "stepIndex": len(frames),
                "iteration": iteration,
                "centers": center_rows(final_centers),
                "memberships": membership_rows(memberships),
                "objective": final_objective,
                "converged": reason == "tolerance",
                "terminationReason": reason,
            }
        )
        return frames
