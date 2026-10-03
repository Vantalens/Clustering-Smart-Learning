from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID, uuid4

from ..contracts.actions import TeachingAction


@dataclass(frozen=True, slots=True)
class TutorFact:
    id: str
    text: str
    frame_id: UUID


@dataclass(frozen=True, slots=True)
class ReviewedSnippet:
    id: UUID
    title: str
    body: str
    version: int


@dataclass(frozen=True, slots=True)
class ProviderDraft:
    text: str
    used_fact_ids: tuple[str, ...]


class LLMProvider(Protocol):
    name: str

    def compose(
        self, question: str, facts: tuple[TutorFact, ...], snippets: tuple[ReviewedSnippet, ...]
    ) -> ProviderDraft: ...


class StubProvider:
    name = "stub"

    def compose(
        self, question: str, facts: tuple[TutorFact, ...], snippets: tuple[ReviewedSnippet, ...]
    ) -> ProviderDraft:
        del question
        if not facts:
            return ProviderDraft(
                "当前实验帧没有足够的可核验事实。我可以在你运行下一步后再解释；请先观察该阶段的变化。",
                (),
            )
        statement = "；".join(fact.text for fact in facts[:3])
        source = "" if not snippets else f" 另有已审核片段《{snippets[0].title}》可供查阅。"
        return ProviderDraft(
            f"根据当前实验帧：{statement}。{source} 请先预测下一步会发生什么，再用时间轴核对。",
            tuple(fact.id for fact in facts[:3]),
        )


class QianfanAdapter:
    name = "qianfan"

    def compose(
        self, question: str, facts: tuple[TutorFact, ...], snippets: tuple[ReviewedSnippet, ...]
    ) -> ProviderDraft:
        del question, facts, snippets
        raise RuntimeError("千帆适配器尚未通过账号、配额、成本和事实校验验收。")


def plan_facts(anchor: dict[str, object]) -> tuple[TutorFact, ...]:
    frame_id = UUID(str(anchor["frameId"]))
    payload = anchor["payload"]
    if not isinstance(payload, dict):
        return ()
    algorithm = str(anchor["algorithm"])
    phase = payload.get("phase")
    if not isinstance(phase, str):
        return ()
    facts = [TutorFact("phase", f"{algorithm} 当前阶段是 {phase}", frame_id)]

    def finite_fact(field: str, fact_id: str, label: str) -> None:
        value = payload.get(field)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            from math import isfinite

            if isfinite(value):
                facts.append(TutorFact(fact_id, f"{label}为 {value:.4g}", frame_id))

    if algorithm == "kmeans":
        finite_fact("sse", "sse", "当前 SSE")
        finite_fact("maxCenterShift", "center_shift", "最大中心位移")
    elif algorithm == "dbscan":
        finite_fact("clusterCount", "cluster_count", "当前簇数")
        active = payload.get("activePointId")
        if isinstance(active, str):
            facts.append(TutorFact("active_point", f"当前检查点为 {active}", frame_id))
    elif algorithm == "agglomerative":
        finite_fact("mergeDistance", "merge_distance", "本次合并距离")
    elif algorithm == "gmm":
        finite_fact("logLikelihood", "log_likelihood", "当前对数似然")
    elif algorithm == "spectral":
        edges = payload.get("edges")
        if isinstance(edges, list):
            facts.append(TutorFact("edge_count", f"当前相似图有 {len(edges)} 条边", frame_id))
    elif algorithm == "fuzzy_cmeans":
        finite_fact("objective", "objective", "当前模糊目标函数")
    return tuple(facts)


def plan_action(
    anchor: dict[str, object], facts: tuple[TutorFact, ...], question: str
) -> TeachingAction | None:
    if str(anchor["algorithm"]) != "kmeans":
        return None
    configuration = anchor.get("configuration")
    k = configuration.get("k") if isinstance(configuration, dict) else None
    point_count = anchor.get("pointCount")
    asks_for_larger_k = "k" in question.lower() and any(
        phrase in question for phrase in ("增加", "增大", "调大")
    )
    if (
        asks_for_larger_k
        and isinstance(k, int)
        and not isinstance(k, bool)
        and isinstance(point_count, int)
        and k < min(point_count, 10)
    ):
        return TeachingAction.model_validate(
            {
                "actionId": str(uuid4()),
                "experimentVersion": anchor["experimentVersion"],
                "executionMode": "confirmation_required",
                "action": {
                    "type": "suggest_parameter",
                    "name": "k",
                    "value": k + 1,
                    "reason": "对照相同数据中增加一个簇的影响；确认后只更新参数草稿。",
                },
            }
        )
    if not any(fact.id == "sse" for fact in facts):
        return None
    return TeachingAction.model_validate(
        {
            "actionId": str(uuid4()),
            "experimentVersion": anchor["experimentVersion"],
            "executionMode": "automatic",
            "action": {"type": "show_metric", "metric": "inertia"},
        }
    )


def validate_draft(draft: ProviderDraft, facts: tuple[TutorFact, ...]) -> ProviderDraft:
    allowed = {fact.id for fact in facts}
    if (
        not draft.text
        or len(draft.text) > 2000
        or any(fact_id not in allowed for fact_id in draft.used_fact_ids)
        or (facts and not draft.used_fact_ids)
    ):
        return ProviderDraft("当前回答未通过事实核对。请先查看实验帧或继续运行后重试。", ())
    return draft
