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
from .kmeans import KMeansDomainError, KMeansPoint


@dataclass(frozen=True, slots=True)
class GMMConfiguration:
    k: int
    max_iterations: int = 100
    tolerance: float = 1e-5
    regularization: float = 1e-6

    def validate(self, point_count: int) -> None:
        if not 1 <= self.k <= min(point_count, 10):
            raise KMeansDomainError("K_INVALID", "k 必须位于 1 到 min(点数, 10) 之间。")
        checked_iterations(self.max_iterations, self.tolerance)
        if not math.isfinite(self.regularization) or not 1e-12 <= self.regularization <= 1:
            raise KMeansDomainError(
                "REGULARIZATION_INVALID", "regularization 必须位于 [1e-12, 1]。"
            )


class GMMEngine(KeyStageEngine):
    """Seeded 2D full-covariance Gaussian mixture with stable log responsibilities."""

    def __init__(
        self, points: list[KMeansPoint], configuration: GMMConfiguration, random_seed: int
    ) -> None:
        self.points, values = normalized_points(points)
        configuration.validate(len(self.points))
        checked_seed(random_seed)
        self.configuration = configuration
        self.random_seed = random_seed
        self._frames = self._build_frames(values)
        self._cursor = 0

    def _expectation(
        self, values: np.ndarray, means: np.ndarray, covariances: np.ndarray, weights: np.ndarray
    ) -> tuple[np.ndarray, float]:
        n = len(values)
        log_joint = np.empty((n, self.configuration.k), dtype=np.float64)
        for index in range(self.configuration.k):
            sign, logdet = np.linalg.slogdet(covariances[index])
            if sign <= 0 or not math.isfinite(logdet):
                raise KMeansDomainError("COVARIANCE_INVALID", "协方差矩阵不是正定矩阵。")
            try:
                inverse = np.linalg.inv(covariances[index])
            except np.linalg.LinAlgError as error:
                raise KMeansDomainError("COVARIANCE_INVALID", "协方差矩阵不可逆。") from error
            differences = values - means[index]
            with np.errstate(over="ignore", invalid="ignore"):
                mahalanobis = np.einsum("ni,ij,nj->n", differences, inverse, differences)
            checked_finite(mahalanobis, "马氏距离")
            log_joint[:, index] = (
                math.log(float(weights[index]))
                - 0.5 * (2 * math.log(2 * math.pi) + logdet + mahalanobis)
            )
        checked_finite(log_joint, "高斯对数密度")
        maximum = log_joint.max(axis=1)
        exponentials = np.exp(log_joint - maximum[:, None])
        normalization = exponentials.sum(axis=1)
        responsibilities = exponentials / normalization[:, None]
        log_likelihood = float(np.sum(maximum + np.log(normalization)))
        checked_finite(responsibilities, "责任度")
        checked_finite(log_likelihood, "对数似然")
        return responsibilities, log_likelihood

    def _maximization(
        self,
        values: np.ndarray,
        responsibilities: np.ndarray,
        previous_means: np.ndarray,
        fallback_covariance: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str]]:
        n, k = responsibilities.shape
        totals = responsibilities.sum(axis=0)
        means = np.empty((k, 2), dtype=np.float64)
        covariances = np.empty((k, 2, 2), dtype=np.float64)
        weights = np.maximum(totals / n, 1 / (n * 1e6))
        reseeded: list[str] = []
        for index in range(k):
            if totals[index] < 1e-8:
                distances = np.sum((values[:, None, :] - previous_means[None, :, :]) ** 2, axis=2)
                farthest = int(np.argmax(distances.min(axis=1)))
                means[index] = values[farthest]
                covariances[index] = fallback_covariance
                weights[index] = 1 / n
                reseeded.append(f"g{index + 1}")
                continue
            means[index] = (responsibilities[:, index] @ values) / totals[index]
            differences = values - means[index]
            with np.errstate(over="ignore", invalid="ignore"):
                covariances[index] = (
                    (differences * responsibilities[:, index, None]).T @ differences
                ) / totals[index]
            covariances[index].flat[::3] += self.configuration.regularization
        weights /= weights.sum()
        checked_finite(means, "均值")
        checked_finite(covariances, "协方差")
        checked_finite(weights, "混合权重")
        return means, covariances, weights, reseeded

    def _build_frames(self, values: np.ndarray) -> list[dict[str, object]]:
        rng = np.random.Generator(np.random.PCG64(self.random_seed))
        selected = rng.choice(len(values), size=self.configuration.k, replace=False)
        means = values[selected].copy()
        centered = values - values.mean(axis=0)
        with np.errstate(over="ignore", invalid="ignore"):
            fallback_covariance = centered.T @ centered / len(values)
        fallback_covariance.flat[::3] += self.configuration.regularization
        checked_finite(fallback_covariance, "初始协方差")
        covariances = np.repeat(fallback_covariance[None, :, :], self.configuration.k, axis=0)
        weights = np.full(self.configuration.k, 1 / self.configuration.k)
        frames: list[dict[str, object]] = []

        def parameters(
            state: tuple[np.ndarray, np.ndarray, np.ndarray]
        ) -> dict[str, object]:
            state_means, state_covariances, state_weights = state
            return {
                "components": [
                    {
                        "id": f"g{index + 1}",
                        "mean": [float(value) for value in state_means[index]],
                        "covariance": [
                            [float(value) for value in row]
                            for row in state_covariances[index]
                        ],
                        "weight": float(state_weights[index]),
                    }
                    for index in range(self.configuration.k)
                ]
            }

        def probability_rows(responsibilities: np.ndarray) -> list[dict[str, object]]:
            return [
                {"pointId": point.id, "values": [float(value) for value in row]}
                for point, row in zip(self.points, responsibilities, strict=True)
            ]

        frames.append(
            {
                "phase": "initialized",
                "stepIndex": 0,
                "iteration": 0,
                **parameters((means, covariances, weights)),
                "converged": False,
                "terminationReason": None,
            }
        )
        first = None
        last = None
        previous_likelihood: float | None = None
        reason = "max_iterations"
        iteration = 0
        for iteration in range(1, self.configuration.max_iterations + 1):
            before = (means.copy(), covariances.copy(), weights.copy())
            responsibilities, likelihood = self._expectation(values, means, covariances, weights)
            means, covariances, weights, reseeded = self._maximization(
                values, responsibilities, means, fallback_covariance
            )
            state = (
                before,
                responsibilities.copy(),
                likelihood,
                (means.copy(), covariances.copy(), weights.copy()),
                reseeded,
            )
            if first is None:
                first = state
            last = state
            if (
                previous_likelihood is not None
                and abs(likelihood - previous_likelihood) <= self.configuration.tolerance
            ):
                reason = "tolerance"
                break
            previous_likelihood = likelihood

        assert first is not None and last is not None

        def append_stages(number: int, state) -> None:
            before, responsibilities, likelihood, after, reseeded = state
            frames.append(
                {
                    "phase": "expectation",
                    "stepIndex": len(frames),
                    "iteration": number,
                    **parameters(before),
                    "responsibilities": probability_rows(responsibilities),
                    "logLikelihood": likelihood,
                    "converged": False,
                    "terminationReason": None,
                }
            )
            frames.append(
                {
                    "phase": "maximization",
                    "stepIndex": len(frames),
                    "iteration": number,
                    **parameters(after),
                    "reseededComponentIds": reseeded,
                    "converged": False,
                    "terminationReason": None,
                }
            )

        append_stages(1, first)
        if iteration > 1:
            append_stages(iteration, last)
        final_responsibilities, final_likelihood = self._expectation(
            values, means, covariances, weights
        )
        frames.append(
            {
                "phase": "complete",
                "stepIndex": len(frames),
                "iteration": iteration,
                **parameters((means, covariances, weights)),
                "responsibilities": probability_rows(final_responsibilities),
                "logLikelihood": final_likelihood,
                "converged": reason == "tolerance",
                "terminationReason": reason,
            }
        )
        return frames
