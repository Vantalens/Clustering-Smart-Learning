"""聚类算法系统教程配套源码。

依赖（验证版本）：
    numpy==2.3.5
    scipy==1.16.3
    scikit-learn==1.7.2
    matplotlib==3.10.6
    pandas==2.3.3

安装：python -m pip install numpy scipy scikit-learn matplotlib pandas

运行示例：
    python clustering_algorithms.py --demo
    python clustering_algorithms.py --figures clustering_outputs
    python clustering_algorithms.py --all clustering_outputs

核心算法仅依赖 NumPy；对照实验和图表生成还需要 SciPy、scikit-learn、
Matplotlib 与 pandas。所有实验固定随机种子，便于复现。
"""

from __future__ import annotations

import argparse
import math
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray


FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


def _as_2d_float(X: ArrayLike, *, min_samples: int = 1) -> FloatArray:
    """将输入转换成有限的二维浮点数组。"""
    arr = np.asarray(X, dtype=float)
    if arr.ndim != 2:
        raise ValueError("X 必须是形状为 (n_samples, n_features) 的二维数组")
    if arr.shape[0] < min_samples or arr.shape[1] == 0:
        raise ValueError(f"X 至少需要 {min_samples} 个样本和 1 个特征")
    if not np.isfinite(arr).all():
        raise ValueError("X 不能包含 NaN 或无穷值")
    return arr


def standardize(
    X: ArrayLike,
    *,
    mean: ArrayLike | None = None,
    scale: ArrayLike | None = None,
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Z-score 标准化，并返回标准化数据、均值和尺度。

    常数列的尺度按 1 处理，因此该列变成 0，不会产生除零错误。
    """
    arr = _as_2d_float(X)
    center = arr.mean(axis=0) if mean is None else np.asarray(mean, dtype=float)
    spread = arr.std(axis=0) if scale is None else np.asarray(scale, dtype=float)
    if center.shape != (arr.shape[1],) or spread.shape != (arr.shape[1],):
        raise ValueError("mean 和 scale 的长度必须等于特征数")
    safe_spread = np.where(np.abs(spread) < 1e-12, 1.0, spread)
    return (arr - center) / safe_spread, center.copy(), safe_spread.copy()


def pairwise_distance(
    X: ArrayLike,
    Y: ArrayLike | None = None,
    metric: Literal["euclidean", "sqeuclidean", "manhattan", "cosine"] = "euclidean",
) -> FloatArray:
    """计算样本两两距离矩阵。"""
    x = _as_2d_float(X)
    y = x if Y is None else _as_2d_float(Y)
    if x.shape[1] != y.shape[1]:
        raise ValueError("X 与 Y 的特征数必须一致")
    diff = x[:, None, :] - y[None, :, :]
    if metric == "sqeuclidean":
        return np.einsum("ijk,ijk->ij", diff, diff)
    if metric == "euclidean":
        return np.sqrt(np.maximum(np.einsum("ijk,ijk->ij", diff, diff), 0.0))
    if metric == "manhattan":
        return np.abs(diff).sum(axis=2)
    if metric == "cosine":
        xn = np.linalg.norm(x, axis=1)
        yn = np.linalg.norm(y, axis=1)
        denom = np.outer(xn, yn)
        sim = np.divide(x @ y.T, denom, out=np.zeros_like(denom), where=denom > 1e-15)
        return 1.0 - np.clip(sim, -1.0, 1.0)
    raise ValueError(f"不支持的距离度量：{metric}")


@dataclass
class KMeansScratch:
    """NumPy 从零实现的 K Means，支持随机与 K Means++ 初始化。"""

    n_clusters: int = 3
    init: Literal["random", "k-means++"] = "k-means++"
    n_init: int = 10
    max_iter: int = 300
    tol: float = 1e-4
    random_state: int | None = 42

    def _validate(self, X: FloatArray) -> None:
        if not 1 <= self.n_clusters <= X.shape[0]:
            raise ValueError("n_clusters 必须位于 1 到样本数之间")
        if self.init not in {"random", "k-means++"}:
            raise ValueError("init 只能是 random 或 k-means++")
        if self.n_init < 1 or self.max_iter < 1 or self.tol < 0:
            raise ValueError("n_init、max_iter 必须为正数，tol 不能为负")

    def _initialize(self, X: FloatArray, rng: np.random.Generator) -> FloatArray:
        if self.init == "random":
            idx = rng.choice(X.shape[0], size=self.n_clusters, replace=False)
            return X[idx].copy()
        centers = [X[int(rng.integers(X.shape[0]))]]
        closest_sq = pairwise_distance(X, np.asarray(centers), "sqeuclidean").min(axis=1)
        for _ in range(1, self.n_clusters):
            total = float(closest_sq.sum())
            if total <= 1e-15:
                unused = [i for i in range(X.shape[0]) if not any(np.array_equal(X[i], c) for c in centers)]
                idx = int(rng.choice(unused)) if unused else int(rng.integers(X.shape[0]))
            else:
                idx = int(rng.choice(X.shape[0], p=closest_sq / total))
            centers.append(X[idx])
            newest = pairwise_distance(X, X[[idx]], "sqeuclidean")[:, 0]
            closest_sq = np.minimum(closest_sq, newest)
        return np.asarray(centers, dtype=float)

    def fit(self, X: ArrayLike) -> "KMeansScratch":
        arr = _as_2d_float(X)
        self._validate(arr)
        master = np.random.default_rng(self.random_state)
        best: tuple[float, FloatArray, IntArray, list[float], int] | None = None
        for _ in range(self.n_init):
            rng = np.random.default_rng(int(master.integers(0, 2**32 - 1)))
            centers = self._initialize(arr, rng)
            history: list[float] = []
            labels = np.zeros(arr.shape[0], dtype=np.int64)
            for iteration in range(1, self.max_iter + 1):
                sq = pairwise_distance(arr, centers, "sqeuclidean")
                labels = sq.argmin(axis=1).astype(np.int64)
                history.append(float(sq[np.arange(arr.shape[0]), labels].sum()))
                new_centers = centers.copy()
                nearest_sq = sq[np.arange(arr.shape[0]), labels]
                for k in range(self.n_clusters):
                    members = arr[labels == k]
                    if len(members):
                        new_centers[k] = members.mean(axis=0)
                    else:
                        farthest = int(np.argmax(nearest_sq))
                        new_centers[k] = arr[farthest]
                        nearest_sq[farthest] = -np.inf
                shift = float(np.linalg.norm(new_centers - centers))
                centers = new_centers
                if shift <= self.tol:
                    break
            final_sq = pairwise_distance(arr, centers, "sqeuclidean")
            labels = final_sq.argmin(axis=1).astype(np.int64)
            inertia = float(final_sq[np.arange(arr.shape[0]), labels].sum())
            if best is None or inertia < best[0]:
                best = (inertia, centers.copy(), labels.copy(), history, iteration)
        assert best is not None
        self.inertia_, self.cluster_centers_, self.labels_, self.inertia_history_, self.n_iter_ = best
        return self

    def predict(self, X: ArrayLike) -> IntArray:
        if not hasattr(self, "cluster_centers_"):
            raise RuntimeError("请先调用 fit")
        arr = _as_2d_float(X)
        if arr.shape[1] != self.cluster_centers_.shape[1]:
            raise ValueError("特征数与训练数据不一致")
        return pairwise_distance(arr, self.cluster_centers_, "sqeuclidean").argmin(axis=1).astype(np.int64)

    def fit_predict(self, X: ArrayLike) -> IntArray:
        return self.fit(X).labels_


@dataclass
class AgglomerativeScratch:
    """教学用途的凝聚式层次聚类，时间复杂度约为 O(n^3)。"""

    n_clusters: int = 2
    linkage: Literal["single", "complete", "average", "ward"] = "average"

    def _cluster_distance(self, X: FloatArray, a: list[int], b: list[int]) -> float:
        if self.linkage == "ward":
            ma, mb = X[a].mean(axis=0), X[b].mean(axis=0)
            return float(math.sqrt(2 * len(a) * len(b) / (len(a) + len(b))) * np.linalg.norm(ma - mb))
        distances = pairwise_distance(X[a], X[b])
        if self.linkage == "single":
            return float(distances.min())
        if self.linkage == "complete":
            return float(distances.max())
        return float(distances.mean())

    def fit(self, X: ArrayLike) -> "AgglomerativeScratch":
        arr = _as_2d_float(X)
        if not 1 <= self.n_clusters <= arr.shape[0]:
            raise ValueError("n_clusters 必须位于 1 到样本数之间")
        if self.linkage not in {"single", "complete", "average", "ward"}:
            raise ValueError("linkage 必须是 single、complete、average 或 ward")
        clusters: dict[int, list[int]] = {i: [i] for i in range(arr.shape[0])}
        next_id = arr.shape[0]
        linkage_rows: list[list[float]] = []
        snapshot: dict[int, list[int]] | None = None
        while len(clusters) > 1:
            ids = sorted(clusters)
            best_pair: tuple[int, int] | None = None
            best_distance = np.inf
            for pos, i in enumerate(ids[:-1]):
                for j in ids[pos + 1 :]:
                    distance = self._cluster_distance(arr, clusters[i], clusters[j])
                    if distance < best_distance:
                        best_distance, best_pair = distance, (i, j)
            assert best_pair is not None
            i, j = best_pair
            merged = clusters.pop(i) + clusters.pop(j)
            linkage_rows.append([float(i), float(j), float(best_distance), float(len(merged))])
            clusters[next_id] = merged
            next_id += 1
            if len(clusters) == self.n_clusters:
                snapshot = {key: value.copy() for key, value in clusters.items()}
        if snapshot is None:
            snapshot = {0: list(range(arr.shape[0]))}
        labels = np.empty(arr.shape[0], dtype=np.int64)
        for label, members in enumerate(snapshot.values()):
            labels[members] = label
        self.labels_ = labels
        self.linkage_matrix_ = np.asarray(linkage_rows, dtype=float)
        return self

    def fit_predict(self, X: ArrayLike) -> IntArray:
        return self.fit(X).labels_


@dataclass
class DBSCANScratch:
    """NumPy 从零实现的 DBSCAN，min_samples 包含样本自身。"""

    eps: float = 0.5
    min_samples: int = 5
    metric: Literal["euclidean", "manhattan"] = "euclidean"

    def fit(self, X: ArrayLike) -> "DBSCANScratch":
        arr = _as_2d_float(X)
        if self.eps <= 0 or self.min_samples < 1:
            raise ValueError("eps 必须为正，min_samples 至少为 1")
        distances = pairwise_distance(arr, metric=self.metric)
        neighborhoods = [np.flatnonzero(distances[i] <= self.eps) for i in range(arr.shape[0])]
        core = np.array([len(n) >= self.min_samples for n in neighborhoods], dtype=bool)
        labels = np.full(arr.shape[0], -1, dtype=np.int64)
        visited = np.zeros(arr.shape[0], dtype=bool)
        cluster_id = 0
        for seed in range(arr.shape[0]):
            if visited[seed]:
                continue
            visited[seed] = True
            if not core[seed]:
                continue
            labels[seed] = cluster_id
            queue: deque[int] = deque(int(x) for x in neighborhoods[seed] if x != seed)
            queued = set(queue)
            while queue:
                point = queue.popleft()
                if not visited[point]:
                    visited[point] = True
                    if core[point]:
                        for neighbor in neighborhoods[point]:
                            neighbor_i = int(neighbor)
                            if neighbor_i not in queued:
                                queue.append(neighbor_i)
                                queued.add(neighbor_i)
                if labels[point] == -1:
                    labels[point] = cluster_id
            cluster_id += 1
        self.labels_ = labels
        self.core_sample_indices_ = np.flatnonzero(core).astype(np.int64)
        self.n_clusters_ = cluster_id
        return self

    def fit_predict(self, X: ArrayLike) -> IntArray:
        return self.fit(X).labels_


def _logsumexp(values: FloatArray, axis: int) -> FloatArray:
    maximum = np.max(values, axis=axis, keepdims=True)
    result = maximum + np.log(np.exp(values - maximum).sum(axis=axis, keepdims=True))
    return np.squeeze(result, axis=axis)


@dataclass
class GaussianMixtureScratch:
    """具有完整协方差矩阵的高斯混合模型 EM 实现。"""

    n_components: int = 2
    max_iter: int = 200
    tol: float = 1e-4
    reg_covar: float = 1e-6
    random_state: int | None = 42

    def _estimate_log_gaussian(self, X: FloatArray) -> FloatArray:
        n, d = X.shape
        result = np.empty((n, self.n_components), dtype=float)
        for k in range(self.n_components):
            cov = self.covariances_[k]
            sign, log_det = np.linalg.slogdet(cov)
            if sign <= 0:
                raise np.linalg.LinAlgError("协方差矩阵不是正定矩阵")
            delta = X - self.means_[k]
            mahalanobis = np.einsum("ij,ij->i", delta @ np.linalg.inv(cov), delta)
            result[:, k] = -0.5 * (d * np.log(2 * np.pi) + log_det + mahalanobis)
        return result

    def fit(self, X: ArrayLike) -> "GaussianMixtureScratch":
        arr = _as_2d_float(X, min_samples=2)
        n, d = arr.shape
        if not 1 <= self.n_components <= n:
            raise ValueError("n_components 必须位于 1 到样本数之间")
        if self.max_iter < 1 or self.tol < 0 or self.reg_covar <= 0:
            raise ValueError("max_iter、reg_covar 必须为正，tol 不能为负")
        km = KMeansScratch(self.n_components, n_init=3, random_state=self.random_state).fit(arr)
        self.means_ = km.cluster_centers_.copy()
        self.weights_ = np.bincount(km.labels_, minlength=self.n_components).astype(float)
        self.weights_ = np.maximum(self.weights_, 1.0) / np.maximum(self.weights_.sum(), 1.0)
        global_cov = np.atleast_2d(np.cov(arr, rowvar=False)) + self.reg_covar * np.eye(d)
        self.covariances_ = np.repeat(global_cov[None, :, :], self.n_components, axis=0)
        self.lower_bound_history_: list[float] = []
        previous = -np.inf
        for iteration in range(1, self.max_iter + 1):
            weighted_log_prob = self._estimate_log_gaussian(arr) + np.log(self.weights_ + 1e-300)
            log_norm = _logsumexp(weighted_log_prob, axis=1)
            responsibilities = np.exp(weighted_log_prob - log_norm[:, None])
            nk = responsibilities.sum(axis=0) + 10 * np.finfo(float).eps
            self.weights_ = nk / n
            self.means_ = (responsibilities.T @ arr) / nk[:, None]
            covariances = np.empty((self.n_components, d, d), dtype=float)
            for k in range(self.n_components):
                delta = arr - self.means_[k]
                covariances[k] = (responsibilities[:, k, None] * delta).T @ delta / nk[k]
                covariances[k].flat[:: d + 1] += self.reg_covar
            self.covariances_ = covariances
            lower_bound = float(log_norm.mean())
            self.lower_bound_history_.append(lower_bound)
            if abs(lower_bound - previous) <= self.tol:
                break
            previous = lower_bound
        self.n_iter_ = iteration
        self.lower_bound_ = self.lower_bound_history_[-1]
        self.responsibilities_ = self.predict_proba(arr)
        self.labels_ = self.responsibilities_.argmax(axis=1).astype(np.int64)
        return self

    def predict_proba(self, X: ArrayLike) -> FloatArray:
        if not hasattr(self, "means_"):
            raise RuntimeError("请先调用 fit")
        arr = _as_2d_float(X)
        weighted = self._estimate_log_gaussian(arr) + np.log(self.weights_ + 1e-300)
        return np.exp(weighted - _logsumexp(weighted, axis=1)[:, None])

    def predict(self, X: ArrayLike) -> IntArray:
        return self.predict_proba(X).argmax(axis=1).astype(np.int64)

    def fit_predict(self, X: ArrayLike) -> IntArray:
        return self.fit(X).labels_


@dataclass
class SpectralClusteringScratch:
    """对称归一化图拉普拉斯谱聚类。"""

    n_clusters: int = 2
    affinity: Literal["rbf", "nearest_neighbors"] = "rbf"
    gamma: float = 1.0
    n_neighbors: int = 10
    random_state: int | None = 42

    def _affinity_matrix(self, X: FloatArray) -> FloatArray:
        sq = pairwise_distance(X, metric="sqeuclidean")
        if self.affinity == "rbf":
            W = np.exp(-self.gamma * sq)
            np.fill_diagonal(W, 0.0)
            return W
        if self.n_neighbors < 1 or self.n_neighbors >= X.shape[0]:
            raise ValueError("n_neighbors 必须位于 1 到 n_samples - 1 之间")
        W = np.zeros_like(sq)
        for i in range(X.shape[0]):
            neighbors = np.argsort(sq[i])[1 : self.n_neighbors + 1]
            W[i, neighbors] = np.exp(-self.gamma * sq[i, neighbors])
        return np.maximum(W, W.T)

    def fit(self, X: ArrayLike) -> "SpectralClusteringScratch":
        arr = _as_2d_float(X, min_samples=2)
        if not 1 <= self.n_clusters < arr.shape[0]:
            raise ValueError("n_clusters 必须位于 1 到 n_samples - 1 之间")
        if self.affinity not in {"rbf", "nearest_neighbors"} or self.gamma <= 0:
            raise ValueError("affinity 无效或 gamma 不是正数")
        W = self._affinity_matrix(arr)
        degree = W.sum(axis=1)
        if np.any(degree <= 1e-15):
            raise ValueError("相似图包含孤立点，请增大 gamma 或 n_neighbors")
        inv_sqrt = 1.0 / np.sqrt(degree)
        laplacian = np.eye(arr.shape[0]) - inv_sqrt[:, None] * W * inv_sqrt[None, :]
        eigenvalues, eigenvectors = np.linalg.eigh(laplacian)
        embedding = eigenvectors[:, : self.n_clusters]
        norms = np.linalg.norm(embedding, axis=1, keepdims=True)
        embedding = np.divide(embedding, norms, out=np.zeros_like(embedding), where=norms > 1e-15)
        km = KMeansScratch(self.n_clusters, n_init=10, random_state=self.random_state).fit(embedding)
        self.affinity_matrix_ = W
        self.laplacian_ = laplacian
        self.eigenvalues_ = eigenvalues
        self.embedding_ = embedding
        self.labels_ = km.labels_
        return self

    def fit_predict(self, X: ArrayLike) -> IntArray:
        return self.fit(X).labels_


@dataclass
class FuzzyCMeansScratch:
    """模糊 C Means，实现软隶属度与质心迭代。"""

    n_clusters: int = 3
    m: float = 2.0
    max_iter: int = 300
    tol: float = 1e-5
    random_state: int | None = 42

    def fit(self, X: ArrayLike) -> "FuzzyCMeansScratch":
        arr = _as_2d_float(X)
        n = arr.shape[0]
        if not 1 <= self.n_clusters <= n:
            raise ValueError("n_clusters 必须位于 1 到样本数之间")
        if self.m <= 1 or self.max_iter < 1 or self.tol < 0:
            raise ValueError("m 必须大于 1，max_iter 必须为正，tol 不能为负")
        rng = np.random.default_rng(self.random_state)
        membership = rng.random((n, self.n_clusters))
        membership /= membership.sum(axis=1, keepdims=True)
        self.objective_history_: list[float] = []
        power = 2.0 / (self.m - 1.0)
        for iteration in range(1, self.max_iter + 1):
            weights = membership**self.m
            centers = (weights.T @ arr) / weights.sum(axis=0)[:, None]
            distances = pairwise_distance(arr, centers)
            new_membership = np.zeros_like(membership)
            for i in range(n):
                zero = np.flatnonzero(distances[i] <= 1e-15)
                if len(zero):
                    new_membership[i, zero] = 1.0 / len(zero)
                else:
                    ratios = (distances[i, :, None] / distances[i, None, :]) ** power
                    new_membership[i] = 1.0 / ratios.sum(axis=1)
            objective = float(((new_membership**self.m) * distances**2).sum())
            self.objective_history_.append(objective)
            change = float(np.max(np.abs(new_membership - membership)))
            membership = new_membership
            if change <= self.tol:
                break
        self.n_iter_ = iteration
        self.cluster_centers_ = centers
        self.membership_ = membership
        self.labels_ = membership.argmax(axis=1).astype(np.int64)
        return self

    def predict_proba(self, X: ArrayLike) -> FloatArray:
        if not hasattr(self, "cluster_centers_"):
            raise RuntimeError("请先调用 fit")
        arr = _as_2d_float(X)
        distances = pairwise_distance(arr, self.cluster_centers_)
        power = 2.0 / (self.m - 1.0)
        result = np.zeros_like(distances)
        for i in range(arr.shape[0]):
            zero = np.flatnonzero(distances[i] <= 1e-15)
            if len(zero):
                result[i, zero] = 1.0 / len(zero)
            else:
                result[i] = 1.0 / ((distances[i, :, None] / distances[i, None, :]) ** power).sum(axis=1)
        return result

    def fit_predict(self, X: ArrayLike) -> IntArray:
        return self.fit(X).labels_


def evaluate_clustering(
    X: ArrayLike,
    labels: ArrayLike,
    y_true: ArrayLike | None = None,
) -> dict[str, float]:
    """计算常用内部指标；提供真值时再计算 ARI 与 NMI。"""
    from sklearn.metrics import (
        adjusted_rand_score,
        calinski_harabasz_score,
        davies_bouldin_score,
        normalized_mutual_info_score,
        silhouette_score,
    )

    arr = _as_2d_float(X)
    lab = np.asarray(labels)
    if lab.shape != (arr.shape[0],):
        raise ValueError("labels 长度必须等于样本数")
    mask = lab != -1
    unique = np.unique(lab[mask])
    result: dict[str, float] = {"n_clusters": float(len(unique)), "noise_ratio": float((~mask).mean())}
    if mask.sum() >= 2 and 2 <= len(unique) < mask.sum():
        result.update(
            silhouette=float(silhouette_score(arr[mask], lab[mask])),
            calinski_harabasz=float(calinski_harabasz_score(arr[mask], lab[mask])),
            davies_bouldin=float(davies_bouldin_score(arr[mask], lab[mask])),
        )
    else:
        result.update(silhouette=float("nan"), calinski_harabasz=float("nan"), davies_bouldin=float("nan"))
    if y_true is not None:
        truth = np.asarray(y_true)
        if truth.shape != lab.shape:
            raise ValueError("y_true 长度必须等于样本数")
        result["ari"] = float(adjusted_rand_score(truth, lab))
        result["nmi"] = float(normalized_mutual_info_score(truth, lab))
    return result


def run_sklearn_comparison(random_state: int = 42):
    """在多种二维数据上运行代表算法，返回指标 DataFrame。"""
    import pandas as pd
    from sklearn.cluster import (
        AffinityPropagation,
        AgglomerativeClustering,
        Birch,
        DBSCAN,
        HDBSCAN,
        KMeans,
        MeanShift,
        MiniBatchKMeans,
        OPTICS,
        SpectralClustering,
        estimate_bandwidth,
    )
    from sklearn.datasets import make_blobs, make_circles, make_moons
    from sklearn.mixture import GaussianMixture
    from sklearn.preprocessing import StandardScaler

    blob_X, blob_y = make_blobs(n_samples=450, centers=3, cluster_std=0.65, random_state=random_state)
    moon_X, moon_y = make_moons(n_samples=450, noise=0.06, random_state=random_state)
    circle_X, circle_y = make_circles(n_samples=450, noise=0.045, factor=0.45, random_state=random_state)
    rng = np.random.default_rng(random_state)
    dense = rng.normal((-1.5, 0), (0.25, 0.5), size=(220, 2))
    sparse = rng.normal((1.5, 0), (0.8, 0.8), size=(230, 2))
    density_X = np.vstack([dense, sparse])
    density_y = np.r_[np.zeros(len(dense), dtype=int), np.ones(len(sparse), dtype=int)]
    datasets = {"球形簇": (blob_X, blob_y), "双月形": (moon_X, moon_y), "同心圆": (circle_X, circle_y), "不同密度": (density_X, density_y)}
    records: list[dict[str, Any]] = []
    for dataset_name, (X, y) in datasets.items():
        Z = StandardScaler().fit_transform(X)
        bandwidth = max(float(estimate_bandwidth(Z, quantile=0.2, n_samples=300)), 0.2)
        algorithms: dict[str, Any] = {
            "KMeans": KMeans(n_clusters=len(np.unique(y)), n_init=10, random_state=random_state),
            "MiniBatchKMeans": MiniBatchKMeans(n_clusters=len(np.unique(y)), n_init=5, random_state=random_state),
            "层次聚类": AgglomerativeClustering(n_clusters=len(np.unique(y)), linkage="ward"),
            "DBSCAN": DBSCAN(eps=0.28 if dataset_name != "不同密度" else 0.22, min_samples=6),
            "OPTICS": OPTICS(min_samples=8, xi=0.05, min_cluster_size=0.08),
            "HDBSCAN": HDBSCAN(min_cluster_size=20, min_samples=8),
            "谱聚类": SpectralClustering(n_clusters=len(np.unique(y)), affinity="nearest_neighbors", n_neighbors=12, assign_labels="kmeans", random_state=random_state),
            "MeanShift": MeanShift(bandwidth=bandwidth, bin_seeding=True),
            "BIRCH": Birch(n_clusters=len(np.unique(y)), threshold=0.35),
            "AffinityPropagation": AffinityPropagation(damping=0.85, random_state=random_state),
            "GMM": GaussianMixture(n_components=len(np.unique(y)), reg_covar=1e-6, random_state=random_state),
        }
        for name, model in algorithms.items():
            labels = model.fit_predict(Z)
            metrics = evaluate_clustering(Z, labels, y)
            records.append({"dataset": dataset_name, "algorithm": name, **metrics})
    return pd.DataFrame.from_records(records)


def _configure_matplotlib() -> None:
    import matplotlib as mpl

    mpl.rcParams["font.sans-serif"] = ["Noto Sans SC", "Microsoft YaHei", "SimHei", "DejaVu Sans"]
    mpl.rcParams["axes.unicode_minus"] = False
    mpl.rcParams["figure.dpi"] = 140
    mpl.rcParams["savefig.dpi"] = 220
    mpl.rcParams["axes.titleweight"] = "bold"
    mpl.rcParams["axes.edgecolor"] = "#667085"


def _save_figure(fig: Any, path: Path) -> None:
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    import matplotlib.pyplot as plt

    plt.close(fig)


def generate_all_figures(output_dir: str | Path = "clustering_outputs", random_state: int = 42) -> list[Path]:
    """生成教程中的原创图示，返回 PNG 路径列表。"""
    _configure_matplotlib()
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from scipy.cluster.hierarchy import dendrogram, linkage
    from sklearn.cluster import (
        AffinityPropagation,
        Birch,
        DBSCAN,
        HDBSCAN,
        KMeans,
        MeanShift,
        OPTICS,
        SpectralClustering,
        estimate_bandwidth,
    )
    from sklearn.datasets import load_iris, make_blobs, make_circles, make_moons
    from sklearn.decomposition import PCA
    from sklearn.metrics import adjusted_rand_score, silhouette_score
    from sklearn.mixture import GaussianMixture
    from sklearn.neighbors import NearestNeighbors
    from sklearn.preprocessing import StandardScaler

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    colors = ["#2F75B5", "#E07A5F", "#2E8B57", "#7A5AA6", "#D4A72C", "#6B7280"]
    cmap = ListedColormap(colors)
    rng = np.random.default_rng(random_state)

    def finish(fig: Any, stem: str) -> None:
        path = out / f"{stem}.png"
        _save_figure(fig, path)
        paths.append(path)

    # 1 算法谱系
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    ax.axis("off")
    families = [
        ("划分式", "K Means\nK Medoids", 0.08, 0.7), ("层次式", "凝聚式\n分裂式", 0.29, 0.7),
        ("密度式", "DBSCAN\nOPTICS HDBSCAN", 0.50, 0.7), ("模型式", "GMM\n贝叶斯混合", 0.75, 0.7),
        ("图方法", "谱聚类\nAffinity Propagation", 0.12, 0.25), ("模态搜索", "Mean Shift", 0.38, 0.25),
        ("大规模", "BIRCH\nMiniBatch", 0.61, 0.25), ("软聚类", "模糊 C Means", 0.83, 0.25),
    ]
    ax.text(0.5, 0.95, "聚类算法知识地图", ha="center", va="center", fontsize=19, fontweight="bold")
    for idx, (family, examples, x, y) in enumerate(families):
        ax.text(x, y, f"{family}\n{examples}", ha="center", va="center", fontsize=12,
                bbox=dict(boxstyle="round,pad=0.55", fc="#EEF4FA" if idx % 2 == 0 else "#F7F3EC", ec=colors[idx % len(colors)], lw=1.5))
    ax.annotate("选择依据  簇形状  噪声  规模  是否已知簇数  是否需要软分配", (0.5, 0.06), ha="center", fontsize=11, color="#344054")
    finish(fig, "01_taxonomy")

    # 2 距离几何
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.5))
    grid = np.linspace(-1.2, 1.2, 400)
    xx, yy = np.meshgrid(grid, grid)
    fields = [(np.sqrt(xx**2 + yy**2), "欧氏距离 L2"), (np.abs(xx) + np.abs(yy), "曼哈顿距离 L1"), (np.maximum(np.abs(xx), np.abs(yy)), "切比雪夫距离 L∞")]
    for ax, (field, title) in zip(axes, fields):
        ax.contour(xx, yy, field, levels=[0.45, 0.85, 1.15], colors=colors[:3], linewidths=2)
        ax.axhline(0, color="#D0D5DD", lw=0.8); ax.axvline(0, color="#D0D5DD", lw=0.8)
        ax.set_aspect("equal"); ax.set_title(title); ax.set_xlabel("特征 1"); ax.set_ylabel("特征 2")
    fig.suptitle("不同距离度量具有不同的等距线", fontsize=16, fontweight="bold")
    finish(fig, "02_distance_geometry")

    # 3 标准化影响
    raw = np.c_[rng.normal(50, 10, 220), rng.normal(5000, 1200, 220)]
    scaled = StandardScaler().fit_transform(raw)
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.1))
    axes[0].scatter(raw[:, 0], raw[:, 1], s=18, alpha=.7, color=colors[0]); axes[0].set_title("原始量纲")
    axes[1].scatter(scaled[:, 0], scaled[:, 1], s=18, alpha=.7, color=colors[1]); axes[1].set_title("Z score 标准化后")
    for ax in axes: ax.set_xlabel("特征 1"); ax.set_ylabel("特征 2")
    fig.suptitle("量纲会改变距离与聚类结果", fontsize=16, fontweight="bold")
    finish(fig, "03_scaling")

    # 数据集基准
    blob_X, blob_y = make_blobs(n_samples=420, centers=[(-2, -1), (0.3, 2), (2.3, -0.5)], cluster_std=[.55, .65, .5], random_state=random_state)
    moon_X, moon_y = make_moons(n_samples=420, noise=.06, random_state=random_state)
    circle_X, circle_y = make_circles(n_samples=420, noise=.045, factor=.42, random_state=random_state)

    # 4 K Means 迭代
    km = KMeansScratch(3, n_init=1, max_iter=20, random_state=random_state).fit(blob_X)
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.5))
    centers0 = KMeansScratch(3, n_init=1, max_iter=1, random_state=random_state).fit(blob_X).cluster_centers_
    for ax, title, labels, centers in [
        (axes[0], "初始化", np.zeros(len(blob_X), dtype=int), centers0),
        (axes[1], "分配到最近中心", pairwise_distance(blob_X, centers0).argmin(1), centers0),
        (axes[2], "更新直至收敛", km.labels_, km.cluster_centers_),
    ]:
        ax.scatter(blob_X[:, 0], blob_X[:, 1], c=labels, cmap=cmap, s=13, alpha=.75)
        ax.scatter(centers[:, 0], centers[:, 1], marker="X", s=170, c="#111827", edgecolor="white", lw=1.4)
        ax.set_title(title); ax.set_xticks([]); ax.set_yticks([])
    fig.suptitle("K Means 的分配与更新", fontsize=16, fontweight="bold")
    finish(fig, "04_kmeans_iterations")

    # 5 肘部与轮廓
    ks = range(2, 9); inertias=[]; silhouettes=[]
    Z = StandardScaler().fit_transform(blob_X)
    for k in ks:
        model = KMeans(n_clusters=k, n_init=10, random_state=random_state).fit(Z)
        inertias.append(model.inertia_); silhouettes.append(silhouette_score(Z, model.labels_))
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.8))
    axes[0].plot(list(ks), inertias, "o-", color=colors[0]); axes[0].set_title("肘部法"); axes[0].set_xlabel("K"); axes[0].set_ylabel("Inertia")
    axes[1].plot(list(ks), silhouettes, "o-", color=colors[1]); axes[1].set_title("平均轮廓系数"); axes[1].set_xlabel("K"); axes[1].set_ylabel("Silhouette")
    fig.suptitle("簇数选择需要结合多种证据", fontsize=16, fontweight="bold")
    finish(fig, "05_k_selection")

    # 6 树状图
    sample = blob_X[rng.choice(len(blob_X), 36, replace=False)]
    fig, ax = plt.subplots(figsize=(10.5, 4.5))
    dendrogram(linkage(sample, method="ward"), ax=ax, color_threshold=7.5, above_threshold_color="#667085")
    ax.set_title("凝聚式层次聚类树状图"); ax.set_xlabel("样本或子簇"); ax.set_ylabel("合并距离")
    finish(fig, "06_dendrogram")

    # 7 DBSCAN 点类型
    Zm = StandardScaler().fit_transform(moon_X)
    Zdb = np.vstack([Zm, rng.uniform([-2.0, -2.0], [2.0, 2.0], size=(18, 2))])
    db = DBSCAN(eps=.23, min_samples=7).fit(Zdb)
    core_mask = np.zeros(len(Zdb), dtype=bool); core_mask[db.core_sample_indices_] = True
    border = (db.labels_ != -1) & ~core_mask; noise = db.labels_ == -1
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    ax.scatter(Zdb[core_mask,0], Zdb[core_mask,1], c=db.labels_[core_mask], cmap=cmap, s=34, label="核心点")
    ax.scatter(Zdb[border,0], Zdb[border,1], c=db.labels_[border], cmap=cmap, s=36, marker="s", edgecolor="black", lw=.5, label="边界点")
    ax.scatter(Zdb[noise,0], Zdb[noise,1], c="#111827", s=38, marker="x", label="噪声")
    ax.set_title("DBSCAN 用密度可达关系形成任意形状的簇"); ax.legend(ncol=3, loc="upper center"); ax.set_xlabel("标准化特征 1"); ax.set_ylabel("标准化特征 2")
    finish(fig, "07_dbscan_types")

    # 8 k 距离图
    nn = NearestNeighbors(n_neighbors=7).fit(Zm)
    distances, _ = nn.kneighbors(Zm)
    kth = np.sort(distances[:, -1])
    fig, ax = plt.subplots(figsize=(9.5, 4.2)); ax.plot(kth, color=colors[0], lw=2)
    ax.axhline(.23, color=colors[1], ls="--", label="候选 eps")
    ax.set_title("k 距离图辅助选择 DBSCAN 的 eps"); ax.set_xlabel("排序后的样本"); ax.set_ylabel("第 k 近邻距离"); ax.legend()
    finish(fig, "08_k_distance")

    # 9 OPTICS 可达图
    optics = OPTICS(min_samples=8, xi=.05, min_cluster_size=.05).fit(Zm)
    order = optics.ordering_; reach = optics.reachability_[order]; labels_o = optics.labels_[order]
    finite = np.isfinite(reach); cap = np.quantile(reach[finite], .98) if finite.any() else 1.0
    fig, ax = plt.subplots(figsize=(10.5, 4.2))
    for label in np.unique(labels_o):
        mask = labels_o == label
        ax.bar(np.flatnonzero(mask), np.minimum(reach[mask], cap), width=1.0, color="#98A2B3" if label == -1 else colors[int(label)%len(colors)])
    ax.set_title("OPTICS 可达距离图中的谷对应候选簇"); ax.set_xlabel("OPTICS 排序"); ax.set_ylabel("可达距离")
    finish(fig, "09_optics_reachability")

    # 10 HDBSCAN 层次稳定性
    hdb = HDBSCAN(min_cluster_size=25, min_samples=8).fit(Zm)
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.1))
    axes[0].scatter(Zm[:,0], Zm[:,1], c=hdb.labels_, cmap=cmap, s=17); axes[0].set_title("稳定簇与噪声")
    lambdas = np.linspace(0, 1, 120)
    for i, (start, end, height) in enumerate([(0.05,.48,.83),(.52,.94,.72),(.17,.36,.43),(.62,.84,.34)]):
        axes[1].fill_between([start,end], 0, height, color=colors[i], alpha=.7)
    axes[1].set_xlim(0,1); axes[1].set_ylim(0,1); axes[1].set_title("凝聚树与簇稳定性示意"); axes[1].set_xlabel("样本质量比例"); axes[1].set_ylabel("密度层级 λ")
    fig.suptitle("HDBSCAN 从多尺度密度层次中提取稳定簇", fontsize=16, fontweight="bold")
    finish(fig, "10_hdbscan_hierarchy")

    # 11 GMM 椭圆与软概率
    gmm = GaussianMixture(n_components=3, random_state=random_state).fit(blob_X)
    labels_g = gmm.predict(blob_X); probs = gmm.predict_proba(blob_X).max(axis=1)
    fig, ax = plt.subplots(figsize=(8.5, 4.8)); sc=ax.scatter(blob_X[:,0],blob_X[:,1],c=labels_g,cmap=cmap,s=22,alpha=np.clip(probs,.25,1))
    theta=np.linspace(0,2*np.pi,160)
    for mean,cov,color in zip(gmm.means_,gmm.covariances_,colors):
        vals,vecs=np.linalg.eigh(cov); ellipse=mean[:,None]+vecs@np.diag(np.sqrt(vals)*2)@np.vstack([np.cos(theta),np.sin(theta)])
        ax.plot(ellipse[0],ellipse[1],color=color,lw=2)
    ax.set_title("GMM 用概率分布描述簇并给出软分配"); ax.set_xlabel("特征 1"); ax.set_ylabel("特征 2")
    finish(fig, "11_gmm_soft")

    # 12 谱图构造
    small = moon_X[::28]
    nbrs = NearestNeighbors(n_neighbors=3).fit(small); _, idxs=nbrs.kneighbors(small)
    fig, ax = plt.subplots(figsize=(8.5, 4.8)); ax.scatter(small[:,0],small[:,1],c=moon_y[::28],cmap=cmap,s=70,zorder=3)
    for i,row in enumerate(idxs):
        for j in row[1:]: ax.plot(small[[i,j],0],small[[i,j],1],color="#98A2B3",lw=1,zorder=1)
    ax.set_title("谱聚类先把样本变成相似图"); ax.set_xlabel("特征 1"); ax.set_ylabel("特征 2")
    finish(fig, "12_spectral_graph")

    # 13 谱嵌入
    spec_s = SpectralClusteringScratch(2, affinity="nearest_neighbors", gamma=4, n_neighbors=12, random_state=random_state).fit(Zm)
    fig, axes = plt.subplots(1,2,figsize=(10.5,4.1))
    axes[0].scatter(Zm[:,0],Zm[:,1],c=spec_s.labels_,cmap=cmap,s=16); axes[0].set_title("原空间中的非凸簇")
    jitter = rng.normal(0.0, 0.018, size=len(Zm))
    axes[1].scatter(spec_s.embedding_[:,1],jitter,c=spec_s.labels_,cmap=cmap,s=16); axes[1].set_title("Fiedler 向量上的一维分离")
    axes[1].set_xlabel("第二小特征值对应的特征向量"); axes[1].set_yticks([])
    fig.suptitle("谱嵌入把图连通结构转换成可分的坐标",fontsize=16,fontweight="bold")
    finish(fig,"13_spectral_embedding")

    # 14 Mean Shift
    Zb=StandardScaler().fit_transform(blob_X); bw=estimate_bandwidth(Zb,quantile=.2,n_samples=300); ms=MeanShift(bandwidth=bw,bin_seeding=True).fit(Zb)
    fig,ax=plt.subplots(figsize=(8.5,4.8)); ax.scatter(Zb[:,0],Zb[:,1],c=ms.labels_,cmap=cmap,s=16,alpha=.7); ax.scatter(ms.cluster_centers_[:,0],ms.cluster_centers_[:,1],marker="*",s=240,c="#111827")
    for point in Zb[::35]:
        nearest=ms.cluster_centers_[np.argmin(np.linalg.norm(ms.cluster_centers_-point,axis=1))]; delta=(nearest-point)*.45
        ax.arrow(point[0],point[1],delta[0],delta[1],head_width=.035,color="#667085",alpha=.65,length_includes_head=True)
    ax.set_title("Mean Shift 沿核密度梯度移动到模态"); ax.set_xlabel("特征 1"); ax.set_ylabel("特征 2")
    finish(fig,"14_mean_shift")

    # 15 模糊隶属度
    fcm=FuzzyCMeansScratch(3,random_state=random_state).fit(Zb)
    order=np.argsort(fcm.labels_); fig,axes=plt.subplots(1,2,figsize=(10.5,4.2))
    axes[0].scatter(Zb[:,0],Zb[:,1],c=fcm.membership_.max(1),cmap="viridis",s=18); axes[0].set_title("最大隶属度")
    im=axes[1].imshow(fcm.membership_[order].T,aspect="auto",cmap="Blues",vmin=0,vmax=1); axes[1].set_title("样本对各簇的隶属度"); axes[1].set_xlabel("按硬标签排序的样本"); axes[1].set_ylabel("簇"); fig.colorbar(im,ax=axes[1],fraction=.046)
    finish(fig,"15_fuzzy_membership")

    # 16 BIRCH CF 树示意
    fig,ax=plt.subplots(figsize=(10.5,5)); ax.axis("off")
    nodes=[("根 CF",.5,.88),("子簇 A",.22,.58),("子簇 B",.5,.58),("子簇 C",.78,.58),("叶 1",.12,.25),("叶 2",.31,.25),("叶 3",.45,.25),("叶 4",.61,.25),("叶 5",.79,.25)]
    edges=[(0,1),(0,2),(0,3),(1,4),(1,5),(2,6),(2,7),(3,8)]
    for a,b in edges: ax.plot([nodes[a][1],nodes[b][1]],[nodes[a][2],nodes[b][2]],color="#98A2B3",lw=2)
    for i,(label,x,y) in enumerate(nodes): ax.text(x,y,label,ha="center",va="center",fontsize=12,bbox=dict(boxstyle="round,pad=.45",fc="#EEF4FA" if i<4 else "#F8F9FB",ec=colors[i%len(colors)]))
    ax.text(.5,.04,"CF = 样本数 N  线性和 LS  平方和 SS",ha="center",fontsize=12,color="#344054"); ax.set_title("BIRCH 用 CF 树压缩大规模数据",fontsize=16,fontweight="bold")
    finish(fig,"16_birch_cf_tree")

    # 17 Affinity Propagation 消息
    sample=blob_X[::10][:35]; similarity=-pairwise_distance(sample,metric="sqeuclidean"); ap=AffinityPropagation(damping=.85,affinity="precomputed",random_state=random_state).fit(similarity)
    fig,axes=plt.subplots(1,2,figsize=(10.5,4.2)); axes[0].imshow(similarity,cmap="coolwarm",aspect="auto"); axes[0].set_title("输入相似度矩阵")
    axes[1].scatter(sample[:,0],sample[:,1],c=ap.labels_,cmap=cmap,s=35); exemplars=sample[ap.cluster_centers_indices_]; axes[1].scatter(exemplars[:,0],exemplars[:,1],marker="*",s=220,c="#111827"); axes[1].set_title("消息传递选出的代表样本")
    finish(fig,"17_affinity_propagation")

    # 18 多数据集算法对比
    datasets=[("球形簇",StandardScaler().fit_transform(blob_X),blob_y,3),("双月形",Zm,moon_y,2),("同心圆",StandardScaler().fit_transform(circle_X),circle_y,2)]
    methods=[("K Means",lambda k:KMeans(k,n_init=10,random_state=random_state)),("DBSCAN",lambda k:DBSCAN(eps=.23,min_samples=7)),("谱聚类",lambda k:SpectralClustering(k,affinity="nearest_neighbors",n_neighbors=12,random_state=random_state))]
    fig,axes=plt.subplots(len(datasets),len(methods),figsize=(10.5,9))
    for i,(dname,X,y,k) in enumerate(datasets):
        for j,(mname,factory) in enumerate(methods):
            lab=factory(k).fit_predict(X); axes[i,j].scatter(X[:,0],X[:,1],c=lab,cmap=cmap,s=8); axes[i,j].set_xticks([]); axes[i,j].set_yticks([]); axes[i,j].set_title(f"{dname}  {mname}\nARI {adjusted_rand_score(y,lab):.2f}",fontsize=10)
    fig.suptitle("簇结构决定算法表现",fontsize=17,fontweight="bold")
    finish(fig,"18_algorithm_comparison")

    # 19 指标含义示意
    fig,axes=plt.subplots(1,3,figsize=(10.5,3.7))
    km3=KMeans(3,n_init=10,random_state=random_state).fit(Zb)
    for ax in axes: ax.scatter(Zb[:,0],Zb[:,1],c=km3.labels_,cmap=cmap,s=12,alpha=.7)
    axes[0].scatter(km3.cluster_centers_[:,0],km3.cluster_centers_[:,1],marker="X",s=140,c="#111827"); axes[0].set_title("Inertia  簇内紧致")
    p=Zb[0]; same=Zb[km3.labels_==km3.labels_[0]].mean(0); other=Zb[km3.labels_!=km3.labels_[0]].mean(0); axes[1].plot([p[0],same[0]],[p[1],same[1]],color=colors[0],lw=3); axes[1].plot([p[0],other[0]],[p[1],other[1]],color=colors[1],lw=3); axes[1].set_title("Silhouette  内聚与分离")
    axes[2].text(.5,.55,"ARI 与 NMI\n需要外部真值标签",transform=axes[2].transAxes,ha="center",va="center",fontsize=14,bbox=dict(boxstyle="round",fc="#EEF4FA",ec=colors[0])); axes[2].set_title("外部评价")
    for ax in axes: ax.set_xticks([]); ax.set_yticks([])
    finish(fig,"19_metrics")

    # 20 选型流程
    fig,ax=plt.subplots(figsize=(10.5,6)); ax.axis("off")
    decision_nodes=[("是否需要概率或软分配",.5,.9),("GMM 或模糊 C Means",.18,.68),("簇是否明显非凸或含噪声",.68,.68),("DBSCAN OPTICS HDBSCAN",.48,.44),("是否可构造可信相似图",.82,.44),("谱聚类",.68,.20),("K Means 层次聚类 BIRCH",.91,.20)]
    for text,x,y in decision_nodes: ax.text(x,y,text,ha="center",va="center",fontsize=11,bbox=dict(boxstyle="round,pad=.45",fc="#EEF4FA",ec=colors[int(x*10)%len(colors)]))
    arrows=[((.5,.86),(.22,.72),"是"),((.55,.86),(.66,.72),"否"),((.65,.64),(.5,.48),"是"),((.72,.64),(.81,.48),"否"),((.8,.40),(.7,.24),"是"),((.85,.40),(.9,.24),"否")]
    for start,end,label in arrows: ax.annotate(label,xy=end,xytext=start,ha="center",arrowprops=dict(arrowstyle="->",color="#667085",lw=1.5))
    ax.set_title("聚类算法选型流程",fontsize=17,fontweight="bold")
    finish(fig,"20_selection_flow")

    # 21 Iris 案例
    iris=load_iris(); Xi=StandardScaler().fit_transform(iris.data); proj=PCA(2,random_state=random_state).fit_transform(Xi); labs=KMeans(3,n_init=20,random_state=random_state).fit_predict(Xi)
    fig,axes=plt.subplots(1,2,figsize=(10.5,4.1)); axes[0].scatter(proj[:,0],proj[:,1],c=iris.target,cmap=cmap,s=24); axes[0].set_title("真实物种标签 仅用于评价"); axes[1].scatter(proj[:,0],proj[:,1],c=labs,cmap=cmap,s=24); axes[1].set_title(f"K Means 聚类 ARI {adjusted_rand_score(iris.target,labs):.2f}")
    for ax in axes: ax.set_xlabel("主成分 1"); ax.set_ylabel("主成分 2")
    finish(fig,"21_iris_case")

    # 22 客户分群案例
    customers=np.c_[rng.normal(35,10,360).clip(18,70),rng.lognormal(10.7,.45,360),rng.beta(2,5,360)*100,rng.poisson(8,360)]
    Zc=StandardScaler().fit_transform(customers); lc=KMeans(4,n_init=20,random_state=random_state).fit_predict(Zc); pc=PCA(2,random_state=random_state).fit_transform(Zc)
    fig,axes=plt.subplots(1,2,figsize=(10.5,4.1)); axes[0].scatter(customers[:,1],customers[:,2],c=lc,cmap=cmap,s=18,alpha=.75); axes[0].set_xlabel("收入"); axes[0].set_ylabel("折扣敏感度"); axes[0].set_title("原始业务特征")
    axes[1].scatter(pc[:,0],pc[:,1],c=lc,cmap=cmap,s=18,alpha=.75); axes[1].set_xlabel("主成分 1"); axes[1].set_ylabel("主成分 2"); axes[1].set_title("标准化后聚类的二维投影")
    finish(fig,"22_customer_case")

    # 23 图像颜色分割案例
    yy,xx=np.mgrid[0:140,0:220]; image=np.zeros((140,220,3),float); image[:]=[.84,.9,.98]; image[(xx-65)**2+(yy-72)**2<42**2]=[.92,.39,.29]; image[(xx-155)**2+(yy-72)**2<46**2]=[.18,.55,.36]; image+=rng.normal(0,.035,image.shape); image=np.clip(image,0,1)
    pixels=image.reshape(-1,3); q=KMeans(4,n_init=5,random_state=random_state).fit(pixels); quant=q.cluster_centers_[q.labels_].reshape(image.shape)
    fig,axes=plt.subplots(1,2,figsize=(10.5,3.7)); axes[0].imshow(image); axes[0].set_title("原图"); axes[1].imshow(quant); axes[1].set_title("K Means 四色分割"); [ax.axis("off") for ax in axes]
    finish(fig,"23_image_segmentation")
    return paths


def run_self_checks() -> dict[str, Any]:
    """运行数值与边界检查；失败时直接抛出 AssertionError。"""
    from sklearn.datasets import make_blobs, make_moons
    from sklearn.metrics import adjusted_rand_score
    from sklearn.preprocessing import StandardScaler

    X, y = make_blobs(n_samples=180, centers=3, cluster_std=.45, random_state=42)
    km = KMeansScratch(3, n_init=4, random_state=42).fit(X)
    assert km.labels_.shape == (len(X),)
    assert km.cluster_centers_.shape == (3, 2)
    assert all(b <= a + 1e-8 for a, b in zip(km.inertia_history_, km.inertia_history_[1:]))
    assert adjusted_rand_score(y, km.labels_) > .95

    ag = AgglomerativeScratch(3, linkage="average").fit(X[:30])
    assert len(np.unique(ag.labels_)) == 3 and ag.linkage_matrix_.shape == (29, 4)

    moons, moon_y = make_moons(n_samples=240, noise=.045, random_state=42)
    Z, _, _ = standardize(moons)
    db = DBSCANScratch(eps=.25, min_samples=5).fit(Z)
    assert db.labels_.shape == (len(Z),) and db.n_clusters_ >= 2

    gmm = GaussianMixtureScratch(3, random_state=42).fit(X)
    assert np.allclose(gmm.responsibilities_.sum(axis=1), 1.0, atol=1e-8)
    assert np.isfinite(gmm.lower_bound_history_).all()

    spec = SpectralClusteringScratch(2, affinity="nearest_neighbors", gamma=4, n_neighbors=10, random_state=42).fit(Z)
    assert adjusted_rand_score(moon_y, spec.labels_) > .85

    fcm = FuzzyCMeansScratch(3, random_state=42).fit(X)
    assert np.allclose(fcm.membership_.sum(axis=1), 1.0, atol=1e-8)

    repeated = np.repeat([[1.0, 2.0]], 4, axis=0)
    km_repeat = KMeansScratch(2, n_init=1, random_state=42).fit(repeated)
    assert np.isfinite(km_repeat.cluster_centers_).all()

    for bad in [np.array([1, 2, 3]), np.array([[1.0, np.nan]])]:
        try:
            _as_2d_float(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("非法输入未被拒绝")

    return {
        "kmeans_ari": adjusted_rand_score(y, km.labels_),
        "dbscan_clusters": db.n_clusters_,
        "spectral_ari": adjusted_rand_score(moon_y, spec.labels_),
        "gmm_iterations": gmm.n_iter_,
        "fcm_iterations": fcm.n_iter_,
    }


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="聚类算法系统教程配套源码")
    parser.add_argument("--demo", action="store_true", help="运行数值自检和 sklearn 对照实验")
    parser.add_argument("--figures", metavar="DIR", help="生成全部教程图示")
    parser.add_argument("--all", metavar="DIR", help="运行自检、对照实验并生成图示")
    args = parser.parse_args(list(argv) if argv is not None else None)
    if not (args.demo or args.figures or args.all):
        parser.print_help()
        return 0
    if args.demo or args.all:
        checks = run_self_checks()
        print("数值自检通过：", checks)
        comparison = run_sklearn_comparison()
        print("\n对照实验摘要：")
        print(comparison.groupby("algorithm")[["ari", "silhouette"]].mean().round(3).sort_values("ari", ascending=False))
    target = args.all or args.figures
    if target:
        paths = generate_all_figures(target)
        print(f"\n已生成 {len(paths)} 幅图：{Path(target).resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
