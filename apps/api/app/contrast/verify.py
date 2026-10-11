from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import asdict, dataclass
from itertools import combinations

from ..algorithm import (
    AgglomerativeEngine,
    DBSCANEngine,
    FuzzyCMeansEngine,
    GMMEngine,
    KMeansEngine,
    SpectralEngine,
)
from .cases import CASES, CaseArm, ContrastCase

CHECKER_VERSION = "contrast-check-v3"


class CaseVerificationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class VerifiedCase:
    case_id: str
    misconception_id: str
    content_status: str
    content_version: str
    left_dataset_version: str
    right_dataset_version: str
    left_configuration_digest: str
    right_configuration_digest: str
    changed_variable: str
    control_variables: tuple[str, ...]
    checker_version: str
    program_check: str
    left_frame_digests: tuple[str, ...]
    right_frame_digests: tuple[str, ...]
    evidence: dict[str, float | int | str]


def _require(case: ContrastCase, condition: bool, reason: str) -> None:
    if not condition:
        raise CaseVerificationError(f"{case.case_id}: {reason}")


_SPECTRAL_FRAME_FIELDS = {
    "initialized": {"pointIds"},
    "similarity_graph": {"edges", "graphType"},
    "laplacian": {"normalization", "degrees", "eigenvalues"},
    "embedding": {"vectors"},
    "partition": {"labels", "embeddingCenters", "partitionIterations"},
    "complete": {"labels", "partitionIterations"},
}
_BASE_FRAME_FIELDS = {"phase", "stepIndex", "converged", "terminationReason"}


def _stable_number(value: float) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise CaseVerificationError("案例帧含非有限数值")
    rounded = round(number, 10)
    return 0.0 if rounded == 0 else rounded


def _canonical_frame_numbers(value: object) -> object:
    if isinstance(value, float):
        return _stable_number(value)
    if isinstance(value, dict):
        return {key: _canonical_frame_numbers(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical_frame_numbers(item) for item in value]
    return value


def _spectral_groups(frame: dict[str, object]) -> list[list[str]]:
    labels = frame["labels"]
    by_cluster: dict[str, list[str]] = {}
    point_ids: set[str] = set()
    for row in labels:
        point_id = row["pointId"]
        if point_id in point_ids:
            raise CaseVerificationError("谱聚类分组存在重复点")
        point_ids.add(point_id)
        by_cluster.setdefault(row["clusterId"], []).append(point_id)
    return sorted(sorted(members) for members in by_cluster.values())


def _require_spectral_rows(value: object, fields: set[str], name: str) -> list[dict[str, object]]:
    if not isinstance(value, list) or any(
        not isinstance(row, dict) or set(row) != fields for row in value
    ):
        raise CaseVerificationError(f"谱聚类帧 {name} 行字段不符合摘要契约")
    return value


def _spectral_frame_evidence(frame: dict[str, object]) -> dict[str, object]:
    phase = frame["phase"]
    expected = _SPECTRAL_FRAME_FIELDS.get(phase)
    if expected is None or set(frame) != _BASE_FRAME_FIELDS | expected:
        raise CaseVerificationError(f"谱聚类帧字段不符合摘要契约：{phase}")
    evidence = {key: frame[key] for key in _BASE_FRAME_FIELDS}
    if phase == "initialized":
        evidence["pointIds"] = sorted(frame["pointIds"])
    elif phase == "similarity_graph":
        evidence["graphType"] = frame["graphType"]
        edges = _require_spectral_rows(
            frame["edges"], {"leftPointId", "rightPointId", "distance", "weight"}, "edges"
        )
        evidence["edges"] = sorted(
            (row["leftPointId"], row["rightPointId"],
             _stable_number(row["distance"]),
             _stable_number(row["weight"]))
            for row in edges
        )
    elif phase == "laplacian":
        evidence["normalization"] = frame["normalization"]
        evidence["degrees"] = [_stable_number(value) for value in frame["degrees"]]
        evidence["eigenvalues"] = [
            _stable_number(value) for value in frame["eigenvalues"]
        ]
    elif phase == "embedding":
        vectors = _require_spectral_rows(frame["vectors"], {"pointId", "values"}, "vectors")
        rows = {row["pointId"]: row["values"] for row in vectors}
        if len(rows) != len(vectors):
            raise CaseVerificationError("谱嵌入存在重复点")
        point_ids = sorted(rows)
        evidence["pointIds"] = point_ids
        evidence["rowGram"] = [
            [_stable_number(math.fsum(a * b for a, b in zip(
                rows[left], rows[right], strict=True
            ))) for right in point_ids]
            for left in point_ids
        ]
    elif phase in ("partition", "complete"):
        _require_spectral_rows(frame["labels"], {"pointId", "clusterId"}, "labels")
        evidence["groups"] = _spectral_groups(frame)
    return evidence


def _frame_digest(frame: dict[str, object], algorithm: str) -> str:
    evidence = _spectral_frame_evidence(frame) if algorithm == "spectral" else frame
    canonical = json.dumps(
        _canonical_frame_numbers(evidence), ensure_ascii=False, sort_keys=True, allow_nan=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def frame_digest(algorithm: str, frame: dict[str, object]) -> str:
    """Public read-only verifier for a persisted algorithm frame payload."""
    return _frame_digest(frame, algorithm)


def _configuration_digest(arm: CaseArm) -> str:
    canonical = json.dumps(asdict(arm.configuration), sort_keys=True, allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _validate_control(case: ContrastCase) -> None:
    _require(case, bool(re.fullmatch(r"MC-(0[1-9]|1[0-2])-[AB]", case.case_id)), "编号无效")
    _require(case, case.case_id.startswith(case.misconception_id + "-"), "误概念映射无效")
    _require(case, case.content_status == "pending_review", "未审核案例不能标记为已审核")
    _require(case, bool(case.prediction_prompt and case.explanation_rubric), "缺少教学草稿")
    _require(case, case.left.preprocess_version == case.right.preprocess_version, "预处理不同")
    _require(case, case.left.random_seed == case.right.random_seed, "种子不同")
    left_points = {point.id: (point.x, point.y) for point in case.left.points}
    right_points = {point.id: (point.x, point.y) for point in case.right.points}
    _require(case, len(left_points) == len(case.left.points), "左侧点 ID 重复")
    _require(case, len(right_points) == len(case.right.points), "右侧点 ID 重复")
    if case.changed_variable == "algorithm":
        _require(case, case.left.algorithm != case.right.algorithm, "算法未改变")
        _require(case, left_points == right_points, "跨算法比较的数据不同")
        left_configuration = asdict(case.left.configuration)
        right_configuration = asdict(case.right.configuration)
        if "k" in left_configuration and "k" in right_configuration:
            _require(case, left_configuration["k"] == right_configuration["k"],
                     "跨算法比较的共享 k 不同")
    elif case.changed_variable.startswith("remove_point:"):
        removed = case.changed_variable.split(":", 1)[1]
        _require(case, case.left.algorithm == case.right.algorithm, "删除点时算法改变")
        _require(case, case.left.configuration == case.right.configuration, "删除点时配置改变")
        _require(case, removed in left_points, "待删除点不存在")
        _require(case, right_points == {
            identifier: value for identifier, value in left_points.items() if identifier != removed
        }, "删除点以外的数据也改变")
    else:
        _require(case, case.left.algorithm == case.right.algorithm, "参数案例的算法改变")
        _require(case, left_points == right_points, "参数案例的数据改变")
        left_config = asdict(case.left.configuration)
        right_config = asdict(case.right.configuration)
        _require(case, left_config.keys() == right_config.keys(), "配置字段不同")
        changed = {key for key in left_config if left_config[key] != right_config[key]}
        _require(case, changed == {case.changed_variable}, "并非只改变声明的一个参数")


def _run(arm: CaseArm) -> list[dict[str, object]]:
    points = list(arm.points)
    configuration = arm.configuration
    if arm.algorithm == "kmeans":
        engine = KMeansEngine(points, configuration, arm.random_seed)
    elif arm.algorithm == "dbscan":
        engine = DBSCANEngine(points, configuration)
    elif arm.algorithm == "agglomerative":
        engine = AgglomerativeEngine(points, configuration)
    elif arm.algorithm == "gmm":
        engine = GMMEngine(points, configuration, arm.random_seed)
    elif arm.algorithm == "spectral":
        engine = SpectralEngine(points, configuration, arm.random_seed)
    elif arm.algorithm == "fuzzy_cmeans":
        engine = FuzzyCMeansEngine(points, configuration, arm.random_seed)
    else:
        raise CaseVerificationError(f"未知算法：{arm.algorithm}")
    return [engine.current_frame(), *engine.run_until_terminal()]


def _expected_spectral_edges(arm: CaseArm) -> set[tuple[str, str]]:
    points = sorted(arm.points, key=lambda point: point.id)
    pairs: set[tuple[str, str]] = set()
    for point in points:
        nearest = sorted(
            (other for other in points if other.id != point.id),
            key=lambda other: (
                (point.x - other.x) ** 2 + (point.y - other.y) ** 2, other.id
            ),
        )[: arm.configuration.n_neighbors]
        pairs.update(tuple(sorted((point.id, other.id))) for other in nearest)
    return pairs


def _point_rows(frame: dict[str, object]) -> dict[str, dict[str, object]]:
    return {row["id"]: row for row in frame["points"]}


def _vector_rows(frame: dict[str, object], field: str) -> dict[str, tuple[float, ...]]:
    return {row["pointId"]: tuple(row["values"]) for row in frame[field]}


def _pairwise_agreement(
    predicted: dict[str, str | None], truth: dict[str, str]
) -> float:
    pairs = list(combinations(sorted(truth), 2))
    return sum(
        (predicted[left] is not None and predicted[left] == predicted[right])
        == (truth[left] == truth[right])
        for left, right in pairs
    ) / len(pairs)


def _truth(case: ContrastCase) -> dict[str, str]:
    truth = dict(case.reference_groups)
    _require(case, len(truth) == len(case.reference_groups), "外部分组真值存在重复点")
    _require(case, set(truth) == {point.id for point in case.left.points}, "外部分组真值不完整")
    _require(case, len(set(truth.values())) == 2, "外部分组应有两类")
    return truth


def _labels(frame: dict[str, object], algorithm: str) -> dict[str, str | None]:
    if algorithm == "dbscan":
        return {identifier: row["clusterId"] for identifier, row in _point_rows(frame).items()}
    if algorithm == "spectral":
        return {row["pointId"]: row["clusterId"] for row in frame["labels"]}
    return {row["pointId"]: row["selectedCenterId"] for row in frame["assignments"]}


def _check(
    case: ContrastCase,
    left: list[dict[str, object]],
    right: list[dict[str, object]],
) -> dict[str, float | int | str]:
    left_final, right_final = left[-1], right[-1]
    kind = case.check_kind
    if kind == "local_optima":
        first, second = float(left_final["sse"]), float(right_final["sse"])
        _require(case, left_final["phase"] == right_final["phase"] == "converged", "未收敛")
        _require(case, second > first + 1, "初始化未产生可区分的局部结果")
        return {"lowerSse": first, "higherSse": second}

    if kind in ("nonconvex_density", "context_selection"):
        truth = _truth(case)
        first = _pairwise_agreement(_labels(left_final, case.left.algorithm), truth)
        second = _pairwise_agreement(_labels(right_final, case.right.algorithm), truth)
        if kind == "nonconvex_density":
            _require(case, second == 1 and first < 0.9, "密度连通未优于中心分配")
        elif case.case_id.endswith("-A"):
            _require(case, first == 1 and first >= second, "凸形案例未支持选型结论")
        else:
            _require(case, second > first + 0.1, "非凸案例未支持选型结论")
        return {"leftPairAgreement": first, "rightPairAgreement": second}

    if kind == "dbscan_parameter":
        first, second = _point_rows(left_final), _point_rows(right_final)
        status_changes = sum(first[key]["status"] != second[key]["status"] for key in first)
        _require(case, status_changes > 0, "参数变化未改变核心、边界或噪声状态")
        return {"changedPointStatuses": status_changes}

    if kind == "noise_retention":
        first, second = _point_rows(left_final), _point_rows(right_final)
        target = case.target_point_id
        _require(case, target in first and first[target]["status"] == "noise", "保留点非噪声")
        _require(case, all(
            first[key]["status"] == row["status"]
            and first[key]["clusterId"] == row["clusterId"]
            for key, row in second.items()
        ), "删除噪声影响了其他点的聚类")
        return {"retainedNoisePoints": 1, "otherPointsUnchanged": len(second)}

    if kind == "hierarchy_cut":
        def tree(frames: list[dict[str, object]]) -> list[tuple[object, object, object]]:
            return [
                (frame["leftMemberIds"], frame["rightMemberIds"], frame["mergeDistance"])
                for frame in frames if frame["phase"] == "merge"
            ]
        first, second = left_final["cutClusters"], right_final["cutClusters"]
        _require(case, tree(left) == tree(right), "完整合并树不相同")
        _require(case, len(first) == 2 and len(second) == 3 and first != second, "切割未区分")
        return {"sameMerges": len(tree(left)), "leftCutK": len(first), "rightCutK": len(second)}

    if kind == "metric_definitions":
        first_merge = next(frame for frame in left if frame["phase"] == "merge")
        points = {point.id: point for point in case.left.points}
        left_point = points[first_merge["leftMemberIds"][0]]
        right_point = points[first_merge["rightMemberIds"][0]]
        independent_distance = math.dist((left_point.x, left_point.y),
                                         (right_point.x, right_point.y))
        centers = {center["id"]: center for center in right_final["centers"]}
        independent_sse = math.fsum(
            (points[row["pointId"]].x - centers[row["selectedCenterId"]]["x"]) ** 2
            + (points[row["pointId"]].y - centers[row["selectedCenterId"]]["y"]) ** 2
            for row in right_final["assignments"]
        )
        distance = float(first_merge["mergeDistance"])
        sse = float(right_final["sse"])
        _require(case, math.isclose(distance, independent_distance, abs_tol=1e-9),
                 "合并距离重算失败")
        _require(case, math.isclose(sse, independent_sse, abs_tol=1e-9), "SSE 重算失败")
        _require(case, not math.isclose(distance, sse, abs_tol=1e-9), "指标未区分")
        return {"mergeDistance": distance, "kmeansSse": sse}

    if kind in ("gmm_soft", "gmm_covariance"):
        first_frame, second_frame = (
            (left[1], right[1]) if kind == "gmm_covariance" else (left_final, right_final)
        )
        first = _vector_rows(first_frame, "responsibilities")
        second = _vector_rows(second_frame, "responsibilities")
        _require(case, all(math.isclose(sum(row), 1, abs_tol=1e-9)
                           for row in (*first.values(), *second.values())), "责任度未归一化")
        max_change = max(abs(first[key][index] - second[key][index])
                         for key in first for index in range(len(first[key])))
        if kind == "gmm_soft":
            _require(case, any(0.05 < value < 0.95 for row in first.values() for value in row),
                     "缺少可观察的非二值归属")
            _require(case, max_change > 1e-4, "参数变化未改变归属")
        else:
            _require(case, [row["mean"] for row in left[0]["components"]]
                     == [row["mean"] for row in right[0]["components"]], "初始均值改变")
            _require(case, [row["covariance"] for row in left[0]["components"]]
                     != [row["covariance"] for row in right[0]["components"]], "协方差未改变")
            _require(case, max_change > 1e-4, "协方差变化未改变归属")
        return {"largestResponsibilityChange": max_change}

    if kind == "spectral_graph":
        first = {(row["leftPointId"], row["rightPointId"]): row for row in left[1]["edges"]}
        second = {(row["leftPointId"], row["rightPointId"]): row for row in right[1]["edges"]}
        points = {point.id: point for point in case.left.points}
        for edges, arm, frame in ((first, case.left, left[1]), (second, case.right, right[1])):
            _require(case, len(edges) == len(frame["edges"]), "相似图存在重复边")
            _require(case, set(edges) == _expected_spectral_edges(arm),
                     "相似图边集与输入 kNN 重算不一致")
            for (a, b), row in edges.items():
                distance = math.dist((points[a].x, points[a].y), (points[b].x, points[b].y))
                weight = math.exp(-0.5 * (distance / arm.configuration.sigma) ** 2)
                _require(case, math.isclose(row["distance"], distance, abs_tol=1e-9)
                         and math.isclose(row["weight"], weight, abs_tol=1e-9),
                         "边权与原始距离公式不一致")
        _require(case, first != second, "图参数变化未改变邻接边或权重")
        return {"leftEdgeCount": len(first), "rightEdgeCount": len(second)}

    if kind == "fuzzy_boundary":
        first = _vector_rows(left_final, "memberships")
        second = _vector_rows(right_final, "memberships")
        _require(case, all(math.isclose(sum(row), 1, abs_tol=1e-9)
                           for row in (*first.values(), *second.values())), "隶属度未归一化")
        target = case.target_point_id
        _require(case, target in first and max(first[target]) < 0.95
                 and max(second[target]) < 0.95, "边界点不是模糊归属")
        change = max(abs(first[key][index] - second[key][index])
                     for key in first for index in range(len(first[key])))
        _require(case, change > 1e-4, "模糊系数变化未产生可观察差异")
        return {"leftBoundaryMaximum": max(first[target]),
                "rightBoundaryMaximum": max(second[target]),
                "largestMembershipChange": change}

    if kind == "metric_scope":
        dbscan = _point_rows(right_final)
        noise = [identifier for identifier, row in dbscan.items() if row["status"] == "noise"]
        clusters = {row["clusterId"] for row in dbscan.values() if row["clusterId"]}
        _require(case, case.target_point_id in noise and len(clusters) == 2,
                 "噪声或两个密度簇未验证")
        _require(case, "sse" in left_final and "sse" not in right_final,
                 "异构指标范围检查失败")
        _require(case, len(left_final["assignments"]) == len(case.left.points),
                 "K-Means 没有覆盖全部输入点")
        return {"kmeansSse": float(left_final["sse"]), "dbscanNoiseCount": len(noise),
                "dbscanClusterCount": len(clusters)}

    raise CaseVerificationError(f"{case.case_id}: 未知程序检查 {kind}")


def verify_case(case: ContrastCase) -> VerifiedCase:
    _validate_control(case)
    left, right = _run(case.left), _run(case.right)
    _require(case, bool(left and right), "缺少双侧运行帧")
    _require(case, left[-1].get("converged") is True
             and right[-1].get("converged") is True, "运行没有完成")
    evidence = _check(case, left, right)
    return VerifiedCase(
        case_id=case.case_id,
        misconception_id=case.misconception_id,
        content_status=case.content_status,
        content_version=case.content_version,
        left_dataset_version=case.left.dataset_version,
        right_dataset_version=case.right.dataset_version,
        left_configuration_digest=_configuration_digest(case.left),
        right_configuration_digest=_configuration_digest(case.right),
        changed_variable=case.changed_variable,
        control_variables=case.control_variables,
        checker_version=CHECKER_VERSION,
        program_check=case.check_kind,
        left_frame_digests=tuple(_frame_digest(frame, case.left.algorithm) for frame in left),
        right_frame_digests=tuple(_frame_digest(frame, case.right.algorithm) for frame in right),
        evidence=evidence,
    )


def verify_catalog() -> tuple[VerifiedCase, ...]:
    ids = [case.case_id for case in CASES]
    if len(ids) != 24 or len(set(ids)) != 24:
        raise CaseVerificationError("首批案例必须是唯一的 24 个编号")
    expected = {f"MC-{number:02d}-{side}" for number in range(1, 13) for side in "AB"}
    if set(ids) != expected:
        raise CaseVerificationError("每类误概念必须恰有 A/B 两个案例")
    expected_checks = (
        "local_optima", "nonconvex_density", "dbscan_parameter", "noise_retention",
        "hierarchy_cut", "metric_definitions", "gmm_soft", "gmm_covariance",
        "spectral_graph", "context_selection", "fuzzy_boundary", "metric_scope",
    )
    for number, kind in enumerate(expected_checks, 1):
        pair = [case for case in CASES if case.misconception_id == f"MC-{number:02d}"]
        if any(case.check_kind != kind for case in pair):
            raise CaseVerificationError(f"MC-{number:02d}: 程序检查类型与误概念不一致")
        inputs = [(
            case.left.dataset_version, case.right.dataset_version,
            _configuration_digest(case.left), _configuration_digest(case.right),
        ) for case in pair]
        if inputs[0] == inputs[1]:
            raise CaseVerificationError(f"MC-{number:02d}: A/B 案例输入重复")
    return tuple(verify_case(case) for case in CASES)
