"""Export a pending review pack, or import/retire a versioned reviewed release."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import create_engine

from apps.api.app.content.service import ContentPackage, ContentService, case_digest
from apps.api.app.contrast.cases import CASES

_NODES = {
    "MC-01": "kmeans.update",
    "MC-02": "kmeans.assignment",
    "MC-03": "dbscan.neighborhood",
    "MC-04": "dbscan.expansion",
    "MC-05": "agglomerative.linkage",
    "MC-06": "agglomerative.linkage",
    "MC-07": "gmm.responsibility",
    "MC-08": "gmm.responsibility",
    "MC-09": "spectral.graph",
    "MC-10": "spectral.graph",
    "MC-11": "fcm.membership",
    "MC-12": "distance.basics",
}
_SNIPPETS = (
    (
        "distance.basics",
        "距离与相似性",
        (
            "欧氏距离度量坐标间距离；相似度还取决于表示和定义。"  # 分段保留审核草稿原文。
            "比较算法时要先固定数据、预处理和任务目标。"
        ),
    ),
    (
        "kmeans.assignment",
        "K-Means 分配",
        (
            "给定中心时，每个样本分配给平方欧氏距离最小的中心。"  # 分段保留审核草稿原文。
            "K-Means++ 是初始化方法，不改变基于中心距离的分配目标。"
        ),
    ),
    (
        "kmeans.update",
        "K-Means 更新与收敛",
        (
            "给定分配时，非空簇中心更新为成员坐标均值。"  # 分段保留审核草稿原文。
            "迭代终止不保证得到全局最优；比较 SSE 要固定数据与 K。"
        ),
    ),
    (
        "dbscan.neighborhood",
        "DBSCAN 邻域",
        (
            "eps 和 min_samples 共同定义密度条件。"  # 分段保留审核草稿原文。
            "本实现的邻域包含样本自身；达到最小样本数的点是核心点。"
        ),
    ),
    (
        "dbscan.expansion",
        "密度可达与噪声",
        (
            "核心点通过邻域扩展连接簇，边界点可属于簇但不能继续扩展。"  # 分段保留审核草稿原文。
            "未访问点不能提前视为最终噪声；噪声标签也不是数据质量结论。"
        ),
    ),
    (
        "agglomerative.linkage",
        "层次合并与切割",
        (
            # 保持分段而不改变审核草稿正文。
            "连接准则决定簇间距离。完整合并树可在不同层次切割得到不同簇数；"
            "合并距离与 K-Means 的平方误差和不是同一指标。"
        ),
    ),
    (
        "gmm.responsibility",
        "GMM 概率归属",
        (
            "GMM 的责任度表示模型下样本对各分量的软归属，"  # 分段保留原文。
            "各分量责任度之和为 1。"
            "均值、协方差和混合权重都会影响责任度。"
        ),
    ),
    (
        "spectral.graph",
        "谱聚类相似图",
        (
            "相似图由距离、邻居数量与核函数共同构建。"  # 分段保留审核草稿原文。
            "点坐标不变也可以得到不同的图；谱嵌入的单个向量方向不是唯一的。"
        ),
    ),
    (
        "fcm.membership",
        "模糊隶属度",
        (
            "模糊 C-Means 允许样本同时对多个簇有隶属度，"  # 分段保留原文。
            "并要求隶属度归一化。"
            "模糊系数改变软分配程度；隶属度不是误差或程序故障的概率。"
        ),
    ),
)


def review_pack():
    tasks = []
    for case in CASES:
        prompt = case.prediction_prompt
        if case.case_id == "MC-10-B":
            prompt = "本例非凸双环中，谱聚类更符合两个环的外部分组吗？"
        tasks.append(
            {
                "caseId": case.case_id,
                "contentHash": case_digest(case.case_id),
                "rubricVersion": "program-answer-v1",
                "rubric": list(case.explanation_rubric),
                "nodeId": _NODES[case.misconception_id],
                "predictionPrompt": prompt,
                "expectedConclusion": "yes"
                if case.check_kind == "gmm_covariance" or case.case_id == "MC-10-B"
                else "no",
                "review": None,
            }
        )
    return ContentPackage.model_validate(
        {
            "schemaVersion": "teaching-release-v1",
            "releaseId": "course-2026-10-draft-1",
            "status": "pending_review",
            "catalogVersion": "draft-1",
            "cases": tasks,
            "snippets": [
                {
                    "id": str(uuid5(NAMESPACE_URL, f"clustering:lesson:{node}:1")),
                    "nodeId": node,
                    "version": 1,
                    "title": title,
                    "body": body,
                    "review": None,
                }
                for node, title, body in _SNIPPETS
            ],
        }
    )


def main():
    parser = argparse.ArgumentParser(description="教学内容审核、受控导入和撤回")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--export-review", type=Path)
    group.add_argument("--import-file", type=Path)
    group.add_argument("--retire")
    group.add_argument("--install-synthetic-fixture", action="store_true")
    parser.add_argument("--actor")
    parser.add_argument("--reason")
    parser.add_argument("--synthetic-fixture", action="store_true")
    args = parser.parse_args()
    if args.export_review:
        pack = review_pack()
        payload = pack.model_dump(mode="json", by_alias=True)
        # Expected hashes tell the actual reviewer exactly which material the receipt covers.
        payload["reviewInstructions"] = {
            "snippetHashes": {str(item.id): item.content_hash() for item in pack.snippets},
            "caseAndRubricHashes": {item.case_id: item.reviewed_hash() for item in pack.cases},
            "instruction": (
                "审核后移除此说明字段；逐项填写真实 review，status=approved，使用新的 releaseId。"
            ),
        }
        if args.export_review.exists():
            raise ValueError("Review export will not overwrite an existing file")
        args.export_review.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print("Exported pending review material; no human review recorded")
        return
    if not args.actor:
        parser.error("--actor is required for imports and retirement")
    engine = create_engine(os.environ["DATABASE_URL"])
    try:
        service = ContentService(engine)
        if args.retire:
            if not args.reason:
                parser.error("--reason is required for retirement")
            service.retire(args.retire, actor=args.actor, reason=args.reason)
        else:
            pack = (
                review_pack().model_copy(
                    update={"status": "synthetic", "release_id": "synthetic-course-v1"}
                )
                if args.install_synthetic_fixture
                else ContentPackage.model_validate_json(
                    args.import_file.read_text(encoding="utf-8")
                )
            )
            print(
                json.dumps(
                    service.import_package(
                        pack, actor=args.actor, synthetic=args.synthetic_fixture
                    ),
                    ensure_ascii=False,
                )
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
