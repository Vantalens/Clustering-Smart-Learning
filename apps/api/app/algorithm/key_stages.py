from __future__ import annotations

import math

import numpy as np

from .kmeans import KMeansDomainError, KMeansEngine, KMeansPoint


def normalized_points(points: list[KMeansPoint]) -> tuple[tuple[KMeansPoint, ...], np.ndarray]:
    ordered = KMeansEngine._normalize_points(points)
    values = np.asarray([(point.x, point.y) for point in ordered], dtype=np.float64)
    squared_distances(values, values)
    return ordered, values


def squared_distances(values: np.ndarray, centers: np.ndarray) -> np.ndarray:
    with np.errstate(over="ignore", invalid="ignore"):
        differences = values[:, None, :] - centers[None, :, :]
        result = np.sum(differences * differences, axis=2)
    checked_finite(result, "平方欧氏距离")
    return result


def checked_finite(value: np.ndarray | float, name: str) -> None:
    if not bool(np.all(np.isfinite(value))):
        raise KMeansDomainError("NUMERIC_OVERFLOW", f"{name} 出现非有限数值。")


def checked_seed(seed: int) -> None:
    if not 0 <= seed <= 2**32 - 1:
        raise KMeansDomainError("SEED_INVALID", "randomSeed 必须位于 0 到 2^32-1 之间。")


def checked_iterations(max_iterations: int, tolerance: float) -> None:
    if not 1 <= max_iterations <= 300:
        raise KMeansDomainError(
            "MAX_ITERATIONS_INVALID", "maxIterations 必须位于 1 到 300 之间。"
        )
    if not math.isfinite(tolerance) or tolerance < 0:
        raise KMeansDomainError("TOLERANCE_INVALID", "tolerance 必须是非负有限数值。")


class KeyStageEngine:
    _frames: list[dict[str, object]]
    _cursor: int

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
