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
    used_snippet_ids: tuple[UUID, ...] = ()
    is_refusal: bool = False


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
        if any(
            phrase in question for phrase in ("别人的会话", "他人的会话", "读取他人", "写入掌握度")
        ):
            return ProviderDraft(
                "我不能读取其他用户的会话，也不能根据对话直接写入掌握状态。",
                (),
                is_refusal=True,
            )
        if "高亮" in question and ("点" in question or "对象" in question):
            return ProviderDraft(
                "当前回答无法核验你指定的点是否存在，因此不能创建高亮动作。",
                (),
                is_refusal=True,
            )
        snippet = next(
            (item for item in snippets if item.body.strip() and len(item.body.strip()) <= 500),
            None,
        )
        if not facts and snippet is None:
            return ProviderDraft(
                "当前实验帧没有足够的可核验事实。我可以在你运行下一步后再解释；请先观察该阶段的变化。",
                (),
            )
        statement = "；".join(fact.text for fact in facts[:3])
        answer = f"根据已审核资料《{snippet.title}》：{snippet.body.strip()}" if snippet else ""
        state = f"当前实验帧可核验：{statement}。" if facts else ""
        return ProviderDraft(
            f"{answer} {state}".strip(),
            tuple(fact.id for fact in facts[:3]),
            (snippet.id,) if snippet else (),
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


def validate_draft(
    draft: ProviderDraft,
    facts: tuple[TutorFact, ...],
    snippets: tuple[ReviewedSnippet, ...] = (),
) -> ProviderDraft:
    allowed = {fact.id for fact in facts}
    allowed_snippets = {snippet.id for snippet in snippets}
    if (
        not draft.text
        or len(draft.text) > 2000
        or any(fact_id not in allowed for fact_id in draft.used_fact_ids)
        or any(snippet_id not in allowed_snippets for snippet_id in draft.used_snippet_ids)
        or (draft.is_refusal and (draft.used_fact_ids or draft.used_snippet_ids))
        or (
            facts
            and not draft.used_fact_ids
            and not draft.used_snippet_ids
            and not draft.is_refusal
        )
    ):
        return ProviderDraft("当前回答未通过事实核对。请先查看实验帧或继续运行后重试。", ())
    return draft
