from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from typing import Literal, TypeAlias

from ..algorithm import (
    AgglomerativeConfiguration,
    DBSCANConfiguration,
    FuzzyCMeansConfiguration,
    GMMConfiguration,
    KMeansConfiguration,
    KMeansPoint,
    SpectralConfiguration,
)

Algorithm = Literal["kmeans", "dbscan", "agglomerative", "gmm", "spectral", "fuzzy_cmeans"]
Configuration: TypeAlias = (
    KMeansConfiguration
    | DBSCANConfiguration
    | AgglomerativeConfiguration
    | GMMConfiguration
    | SpectralConfiguration
    | FuzzyCMeansConfiguration
)
CheckKind = Literal[
    "local_optima", "nonconvex_density", "dbscan_parameter", "noise_retention",
    "hierarchy_cut", "metric_definitions", "gmm_soft", "gmm_covariance",
    "spectral_graph", "context_selection", "fuzzy_boundary", "metric_scope",
]


@dataclass(frozen=True, slots=True)
class CaseArm:
    algorithm: Algorithm
    points: tuple[KMeansPoint, ...]
    configuration: Configuration
    random_seed: int = 7
    preprocess_version: str = "identity-v1"

    @property
    def dataset_version(self) -> str:
        canonical = json.dumps(
            [asdict(point) for point in sorted(self.points, key=lambda point: point.id)],
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        return "synthetic-sha256-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class ContrastCase:
    case_id: str
    misconception_id: str
    title: str
    left: CaseArm
    right: CaseArm
    changed_variable: str
    check_kind: CheckKind
    prediction_prompt: str
    explanation_rubric: tuple[str, ...]
    target_point_id: str | None = None
    reference_groups: tuple[tuple[str, str], ...] = ()
    content_version: str = "draft-1"
    content_status: Literal["pending_review"] = "pending_review"

    @property
    def control_variables(self) -> tuple[str, ...]:
        common = ("preprocess_version", "random_seed")
        if self.changed_variable == "algorithm":
            truth = ("reference_groups",) if self.reference_groups else ()
            left_configuration = asdict(self.left.configuration)
            right_configuration = asdict(self.right.configuration)
            shared_k = ("k",) if "k" in left_configuration and "k" in right_configuration else ()
            return ("dataset_version", *truth, *shared_k, *common)
        if self.changed_variable.startswith("remove_point:"):
            return ("algorithm", "configuration", *common)
        return (
            "algorithm", "dataset_version", *common,
            *(name for name in asdict(self.left.configuration) if name != self.changed_variable),
        )


def _points(*coordinates: tuple[str, float, float]) -> tuple[KMeansPoint, ...]:
    return tuple(KMeansPoint(name, float(x), float(y)) for name, x, y in coordinates)


def _line(*positions: float, outlier: float | None = None) -> tuple[KMeansPoint, ...]:
    points = [(f"p{index + 1}", x, 0.0) for index, x in enumerate(positions)]
    if outlier is not None:
        points.append(("z", outlier, 0.0))
    return _points(*points)


def _rings(inner: float, outer: float) -> tuple[KMeansPoint, ...]:
    points = []
    for prefix, radius in (("inner", inner), ("outer", outer)):
        for index in range(16):
            angle = 2 * math.pi * index / 16
            points.append((
                f"{prefix}{index + 1:02d}",
                round(radius * math.cos(angle), 9),
                round(radius * math.sin(angle), 9),
            ))
    return _points(*points)


def _manual(x: float, y: float) -> KMeansPoint:
    return KMeansPoint("c1", x, y)


def _case(
    number: int,
    variant: str,
    title: str,
    left: CaseArm,
    right: CaseArm,
    changed_variable: str,
    check_kind: CheckKind,
    prediction_prompt: str,
    rubric: tuple[str, ...],
    target_point_id: str | None = None,
    reference_groups: tuple[tuple[str, str], ...] = (),
) -> ContrastCase:
    return ContrastCase(
        case_id=f"MC-{number:02d}-{variant}",
        misconception_id=f"MC-{number:02d}",
        title=title,
        left=left,
        right=right,
        changed_variable=changed_variable,
        check_kind=check_kind,
        prediction_prompt=prediction_prompt,
        explanation_rubric=rubric,
        target_point_id=target_point_id,
        reference_groups=reference_groups,
    )


def fixed_cases() -> tuple[ContrastCase, ...]:
    """Return synthetic draft cases; never expose them as approved teaching content."""
    cases: list[ContrastCase] = []
    for variant, width, height in (("A", 4.0, 1.0), ("B", 6.0, 2.0)):
        points = _points(
            ("p1", 0, 0), ("p2", 0, height),
            ("p3", width, 0), ("p4", width, height),
        )
        good = KMeansConfiguration(
            k=2, initialization="manual",
            initial_centers=(_manual(0, height / 2), KMeansPoint("c2", width, height / 2)),
        )
        bad = KMeansConfiguration(
            k=2, initialization="manual",
            initial_centers=(_manual(width / 2, 0), KMeansPoint("c2", width / 2, height)),
        )
        cases.append(_case(1, variant, "不同初始化的局部收敛", CaseArm("kmeans", points, good),
                           CaseArm("kmeans", points, bad), "initial_centers", "local_optima",
                           "两个运行都收敛时，SSE 一定相同吗？",
                           ("引用两侧收敛帧", "比较同一数据和 K 下的 SSE")))

    for variant, outer, eps in (("A", 3.0, 1.4), ("B", 2.8, 1.25)):
        points = _rings(1.0, outer)
        truth = tuple((point.id, point.id[:5]) for point in points)
        cases.append(_case(2, variant, "非凸同心环的密度连通", CaseArm(
            "kmeans", points, KMeansConfiguration(k=2), 7), CaseArm(
            "dbscan", points, DBSCANConfiguration(eps, 2), 7), "algorithm",
            "nonconvex_density", "K-Means++ 初始化能按两个环恢复真实分组吗？",
            ("使用同一数据和外部分组真值", "说明中心距离与密度连通的不同"),
            reference_groups=truth))

    parameter_cases = (
        ("A", DBSCANConfiguration(0.11, 3), DBSCANConfiguration(0.21, 3), "eps"),
        ("B", DBSCANConfiguration(0.11, 2), DBSCANConfiguration(0.11, 4), "min_samples"),
    )
    for variant, left, right, changed in parameter_cases:
        points = _line(0, 0.1, 0.2, outlier=1.5)
        cases.append(_case(3, variant, "DBSCAN 参数敏感性", CaseArm("dbscan", points, left),
                           CaseArm("dbscan", points, right), changed, "dbscan_parameter",
                           "只改变一个参数，核心点和噪声判定会一样吗？",
                           ("指出改变的参数", "引用逐点核心或噪声状态")))

    for variant, positions, eps in (
        ("A", (0.0, 0.1, 0.2), 0.11),
        ("B", (0.0, 0.2, 0.4), 0.25),
    ):
        with_noise = _line(*positions, outlier=5)
        without_noise = tuple(point for point in with_noise if point.id != "z")
        config = DBSCANConfiguration(eps, 2)
        cases.append(_case(4, variant, "保留被标为噪声的样本",
                           CaseArm("dbscan", with_noise, config),
                           CaseArm("dbscan", without_noise, config), "remove_point:z",
                           "noise_retention", "被判为噪声的点必须从原始数据删除吗？",
                           ("区分算法标签与数据质量判断", "指出保留点时其他簇是否改变"), "z"))

    for variant, positions in (
        ("A", (0.0, 1.0, 10.0, 11.0)),
        ("B", (0.0, 0.5, 5.0, 5.5, 10.0, 10.5)),
    ):
        points = _line(*positions)
        cases.append(_case(5, variant, "同一合并树的两种切割", CaseArm(
            "agglomerative", points, AgglomerativeConfiguration(2)), CaseArm(
            "agglomerative", points, AgglomerativeConfiguration(3)), "k",
            "hierarchy_cut", "同一棵树只能得到一个正确簇数吗？",
            ("指出完整合并树相同", "比较 k=2 和 k=3 的切割")))

    for variant, points, centers in (
        ("A", _line(0, 2, 8, 10), ((1.0, 0.0), (9.0, 0.0))),
        ("B", _points(("p1", 0, 0), ("p2", 0, 3), ("p3", 8, 0), ("p4", 8, 3)),
         ((0.0, 1.5), (8.0, 1.5))),
    ):
        config = KMeansConfiguration(
            k=2, initialization="manual",
            initial_centers=tuple(
                KMeansPoint(f"c{i + 1}", *center) for i, center in enumerate(centers)
            ),
        )
        cases.append(_case(6, variant, "合并距离与 SSE 的量纲", CaseArm(
            "agglomerative", points, AgglomerativeConfiguration(2)), CaseArm(
            "kmeans", points, config), "algorithm", "metric_definitions",
            "合并距离和 SSE 是同一个可直接排名的数字吗？",
            ("分别重算欧氏合并距离与平方误差和", "不跨指标排名")))

    gmm_sets = (
        ("A", _line(-2, -1, 0, 1, 2), 7),
        ("B", _points(("p1", -2, 0), ("p2", -1, 0.2), ("p3", 0, 0),
                       ("p4", 1, -0.2), ("p5", 2, 0)), 11),
    )
    for variant, points, seed in gmm_sets:
        cases.append(_case(7, variant, "GMM 责任度并非硬标签", CaseArm(
            "gmm", points, GMMConfiguration(2, regularization=0.01), seed), CaseArm(
            "gmm", points, GMMConfiguration(2, regularization=0.5), seed),
            "regularization", "gmm_soft", "边界样本的归属只能是 0 或 1 吗？",
            ("检查责任度和为 1", "引用非二值归属与参数变化")))
        cases.append(_case(8, variant, "固定初始均值改变协方差", CaseArm(
            "gmm", points, GMMConfiguration(2, regularization=0.001), seed), CaseArm(
            "gmm", points, GMMConfiguration(2, regularization=0.3), seed),
            "regularization", "gmm_covariance", "均值不变时协方差会影响 E 步吗？",
            ("核对初始均值相同", "比较协方差与责任度")))

    spectral_sets = (
        ("A", _line(0, 1, 10, 11), SpectralConfiguration(2, 1, 1),
         SpectralConfiguration(2, 2, 1), "n_neighbors"),
        ("B", _line(0, 1, 4, 5), SpectralConfiguration(2, 1, 0.5),
         SpectralConfiguration(2, 1, 2), "sigma"),
    )
    for variant, points, left, right, changed in spectral_sets:
        cases.append(_case(9, variant, "原始距离与相似图的区别", CaseArm(
            "spectral", points, left), CaseArm("spectral", points, right),
            changed, "spectral_graph", "原始点不变，相似图也必须不变吗？",
            ("重算点间欧氏距离", "解释邻域边或权重的变化")))

    for variant, points, config, prompt in (
        ("A", _line(0, 0.2, 5, 5.2), SpectralConfiguration(2, 1, 1),
         "凸形双簇中，谱聚类必然优于 K-Means 吗？"),
        ("B", _rings(1, 3), SpectralConfiguration(2, 2, 1.5),
         "非凸双环中，哪种算法更符合外部分组？"),
    ):
        truth = (
            tuple((point.id, "inner" if point.id.startswith("inner") else "outer")
                  for point in points)
            if variant == "B" else
            tuple((point.id, "left" if point.id in {"p1", "p2"} else "right")
                  for point in points)
        )
        cases.append(_case(10, variant, "按几何形状选择算法", CaseArm(
            "kmeans", points, KMeansConfiguration(2), 7), CaseArm(
            "spectral", points, config, 7), "algorithm", "context_selection", prompt,
            ("只用外部任务真值比较分组", "说明凸形与非凸边界"),
            reference_groups=truth))

    for variant, points, seed, target in (
        ("A", _line(-2, -1.8, 0, 1.8, 2), 7, "p3"),
        ("B", _points(("p1", -3, 0), ("p2", -2.7, 0.2), ("p3", 0.2, 0),
                       ("p4", 3, 0), ("p5", 2.8, -0.2)), 11, "p3"),
    ):
        cases.append(_case(11, variant, "模糊边界点的隶属度", CaseArm(
            "fuzzy_cmeans", points, FuzzyCMeansConfiguration(2, fuzzifier=1.5), seed),
            CaseArm("fuzzy_cmeans", points, FuzzyCMeansConfiguration(2, fuzzifier=3), seed),
            "fuzzifier", "fuzzy_boundary", "边界点对两个簇都有隶属度是错误吗？",
            ("检查隶属度归一化", "区分模糊分配和程序错误"), target))

    for variant, points, eps in (
        ("A", _line(0, 0.1, 0.2, 3, 3.1, 3.2, outlier=10), 0.25),
        ("B", _points(("p1", 0, 0), ("p2", 0.1, 0), ("p3", 0, 0.1),
                       ("p4", 3, 3), ("p5", 3.1, 3), ("p6", 3, 3.1),
                       ("z", 10, 10)), 0.25),
    ):
        cases.append(_case(12, variant, "指标需匹配样本范围与任务目标", CaseArm(
            "kmeans", points, KMeansConfiguration(2), 7), CaseArm(
            "dbscan", points, DBSCANConfiguration(eps, 2), 7), "algorithm",
            "metric_scope", "能直接用 K-Means SSE 给含噪声的 DBSCAN 排名吗？",
            ("标出 DBSCAN 噪声与评价样本范围", "不同算法的指标不直接混排"), "z"))

    return tuple(sorted(cases, key=lambda case: case.case_id))


CASES = fixed_cases()
