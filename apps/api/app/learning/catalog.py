from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CatalogNode:
    id: str
    label: str
    prerequisite_ids: tuple[str, ...]


CATALOG_VERSION = "draft-1"
CATALOG = (
    CatalogNode("distance.basics", "距离与相似性", ()),
    CatalogNode("kmeans.assignment", "K-Means 分配", ("distance.basics",)),
    CatalogNode("kmeans.update", "K-Means 更新与收敛", ("kmeans.assignment",)),
    CatalogNode("dbscan.neighborhood", "DBSCAN 邻域", ("distance.basics",)),
    CatalogNode("dbscan.expansion", "密度可达与噪声", ("dbscan.neighborhood",)),
    CatalogNode("agglomerative.linkage", "层次合并与切割", ("distance.basics",)),
    CatalogNode("gmm.responsibility", "GMM 概率归属", ("kmeans.update",)),
    CatalogNode("spectral.graph", "谱聚类相似图", ("distance.basics",)),
    CatalogNode("fcm.membership", "模糊隶属度", ("kmeans.update",)),
)
CATALOG_IDS = frozenset(node.id for node in CATALOG)

ALGORITHM_NODES = {
    "kmeans": "kmeans.assignment", "dbscan": "dbscan.neighborhood",
    "agglomerative": "agglomerative.linkage", "gmm": "gmm.responsibility",
    "spectral": "spectral.graph", "fuzzy_cmeans": "fcm.membership",
}
