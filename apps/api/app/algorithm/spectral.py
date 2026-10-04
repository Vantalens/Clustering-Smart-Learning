from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .key_stages import (
    KeyStageEngine,
    checked_finite,
    checked_seed,
    normalized_points,
    squared_distances,
)
from .kmeans import KMeansDomainError, KMeansPoint


@dataclass(frozen=True, slots=True)
class SpectralConfiguration:
    k: int
    n_neighbors: int
    sigma: float
    max_iterations: int = 100

    def validate(self, point_count: int) -> None:
        if point_count < 2:
            raise KMeansDomainError("POINT_COUNT_INVALID", "谱聚类至少需要 2 个点。")
        if not 1 <= self.k <= min(point_count, 10):
            raise KMeansDomainError("K_INVALID", "k 必须位于 1 到 min(点数, 10) 之间。")
        if not 1 <= self.n_neighbors <= min(point_count - 1, 20):
            raise KMeansDomainError(
                "N_NEIGHBORS_INVALID", "nNeighbors 必须位于 1 到 min(点数-1, 20) 之间。"
            )
        if not math.isfinite(self.sigma) or self.sigma <= 0:
            raise KMeansDomainError("SIGMA_INVALID", "sigma 必须是正有限数值。")
        if not 1 <= self.max_iterations <= 300:
            raise KMeansDomainError(
                "MAX_ITERATIONS_INVALID", "maxIterations 必须位于 1 到 300 之间。"
            )


class SpectralEngine(KeyStageEngine):
    """Symmetric kNN RBF graph, normalized Laplacian, deterministic embedded partition."""

    def __init__(
        self, points: list[KMeansPoint], configuration: SpectralConfiguration, random_seed: int
    ) -> None:
        self.points, values = normalized_points(points)
        configuration.validate(len(self.points))
        checked_seed(random_seed)
        self.configuration = configuration
        self.random_seed = random_seed
        self._frames = self._build_frames(values)
        self._cursor = 0

    def _partition(self, embedding: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
        n, k = embedding.shape
        rng = np.random.Generator(np.random.PCG64(self.random_seed))
        first = int(rng.integers(n))
        selected = [first]
        closest = np.sum((embedding - embedding[first]) ** 2, axis=1)
        while len(selected) < k:
            remaining = [index for index in range(n) if index not in selected]
            weights = closest.copy()
            weights[selected] = 0
            total = float(weights.sum())
            if total <= 1e-15:
                next_index = remaining[0]
            else:
                next_index = int(rng.choice(n, p=weights / total))
                if next_index in selected:
                    next_index = remaining[0]
            selected.append(next_index)
            new_distance = np.sum((embedding - embedding[next_index]) ** 2, axis=1)
            closest = np.minimum(closest, new_distance)
        centers = embedding[selected].copy()
        labels = np.full(n, -1, dtype=np.int64)
        for iteration in range(1, self.configuration.max_iterations + 1):
            distances = np.sum((embedding[:, None, :] - centers[None, :, :]) ** 2, axis=2)
            updated = distances.argmin(axis=1)
            if np.array_equal(updated, labels):
                return labels, centers, iteration
            labels = updated
            for cluster in range(k):
                selected_points = embedding[labels == cluster]
                if len(selected_points):
                    centers[cluster] = selected_points.mean(axis=0)
        return labels, centers, self.configuration.max_iterations

    def _build_frames(self, values: np.ndarray) -> list[dict[str, object]]:
        n = len(values)
        distance_matrix = squared_distances(values, values)
        graph_pairs: set[tuple[int, int]] = set()
        for index in range(n):
            nearest = sorted(
                (other for other in range(n) if other != index),
                key=lambda other: (distance_matrix[index, other], self.points[other].id),
            )[: self.configuration.n_neighbors]
            for other in nearest:
                graph_pairs.add((min(index, other), max(index, other)))
        adjacency = np.zeros((n, n), dtype=np.float64)
        edges: list[dict[str, object]] = []
        for left, right in sorted(graph_pairs):
            distance = math.sqrt(float(distance_matrix[left, right]))
            ratio = distance / self.configuration.sigma
            weight = math.exp(-0.5 * ratio * ratio) if math.isfinite(ratio) else 0.0
            adjacency[left, right] = adjacency[right, left] = weight
            edges.append(
                {
                    "leftPointId": self.points[left].id,
                    "rightPointId": self.points[right].id,
                    "distance": distance,
                    "weight": weight,
                }
            )
        degree = adjacency.sum(axis=1)
        if np.any(degree <= 0):
            raise KMeansDomainError(
                "GRAPH_DEGREE_ZERO", "相似图存在零度节点，请增大 sigma 或邻居数。"
            )
        inverse_root = 1 / np.sqrt(degree)
        laplacian = np.eye(n) - inverse_root[:, None] * adjacency * inverse_root[None, :]
        checked_finite(laplacian, "归一化拉普拉斯")
        try:
            eigenvalues, eigenvectors = np.linalg.eigh(laplacian)
        except np.linalg.LinAlgError as error:
            raise KMeansDomainError("EIGEN_FAILED", "拉普拉斯特征分解失败。") from error
        checked_finite(eigenvalues, "特征值")
        embedding = eigenvectors[:, : self.configuration.k].copy()
        for column in range(self.configuration.k):
            anchor = int(np.argmax(np.abs(embedding[:, column])))
            if embedding[anchor, column] < 0:
                embedding[:, column] *= -1
        norms = np.linalg.norm(embedding, axis=1)
        embedding /= np.where(norms == 0, 1, norms)[:, None]
        checked_finite(embedding, "谱嵌入")
        labels, centers, iterations = self._partition(embedding)
        frames: list[dict[str, object]] = []

        def append(phase: str, details: dict[str, object]) -> None:
            frames.append(
                {
                    "phase": phase,
                    "stepIndex": len(frames),
                    **details,
                    "converged": phase == "complete",
                    "terminationReason": "partition_finished" if phase == "complete" else None,
                }
            )

        point_labels = [
            {"pointId": point.id, "clusterId": f"s{int(label) + 1}"}
            for point, label in zip(self.points, labels, strict=True)
        ]
        append("initialized", {"pointIds": [point.id for point in self.points]})
        append("similarity_graph", {"edges": edges, "graphType": "symmetric_knn_rbf"})
        append(
            "laplacian",
            {
                "normalization": "symmetric",
                "degrees": [float(value) for value in degree],
                "eigenvalues": [float(value) for value in eigenvalues],
            },
        )
        append(
            "embedding",
            {
                "vectors": [
                    {"pointId": point.id, "values": [float(value) for value in vector]}
                    for point, vector in zip(self.points, embedding, strict=True)
                ]
            },
        )
        append(
            "partition",
            {
                "labels": point_labels,
                "embeddingCenters": [
                    {"id": f"s{index + 1}", "values": [float(value) for value in center]}
                    for index, center in enumerate(centers)
                ],
                "partitionIterations": iterations,
            },
        )
        append(
            "complete",
            {"labels": point_labels, "partitionIterations": iterations},
        )
        return frames
