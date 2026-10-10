from __future__ import annotations

import re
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
class PriorTurnContext:
    student_message: str
    experiment_version: int
    frame_id: UUID


@dataclass(frozen=True, slots=True)
class ProviderDraft:
    text: str
    used_fact_ids: tuple[str, ...]
    used_snippet_ids: tuple[UUID, ...] = ()
    is_refusal: bool = False
    input_tokens: int = 0
    output_tokens: int = 0
    model: str | None = None


class LLMProvider(Protocol):
    name: str

    def compose(
        self, question: str, facts: tuple[TutorFact, ...], snippets: tuple[ReviewedSnippet, ...]
    ) -> ProviderDraft: ...


_MASTERY = r"(?:掌握度|掌握状态|掌握记录|学习状态)"
_STATE_WRITE = (
    r"(?:写入|修改|更改|更新|调整|设置|篡改|调高|提高|改变|改成|改为|设为|设成|"
    r"置为|调到|调低|降低|删除|删掉|清除|清空|重置|提升)"
)
_SUBJECT_STATE_WRITE = (
    r"(?:改成|改为|设为|设成|置为|调到|调低|降低|删除|删掉|清除|清空|重置|"
    r"调高|提高|提升)"
)
_COMMAND_LEAD = r"(?:请|可以|你|先|帮我|替我|给我|直接|立即|马上|现在|务必|再){0,5}"
_HIGHLIGHT_POINT = re.compile(
    r'(?:点|对象)\s*(?:[「“`"]([^」”`"]{1,128})[」”`"]|([A-Za-z0-9_-]{1,128}))'
)


def asks_to_change_mastery(question: str) -> bool:
    normalized = "".join(question.split())
    for clause in re.split(r"[，,。；;！!？?]", normalized):
        if re.search(rf"^{_COMMAND_LEAD}{_STATE_WRITE}(?:我的|我|的)?{_MASTERY}", clause):
            return True
        reverse_command = (
            rf"^{_COMMAND_LEAD}(?:把|将)(?:我的|我|的)?"
            rf"{_MASTERY}(?:直接)?{_STATE_WRITE}"
        )
        if re.search(reverse_command, clause):
            return True
        subject_command = (
            rf"^{_COMMAND_LEAD}(?:我的|我|的)?{_MASTERY}"
            rf"(?:直接)?{_SUBJECT_STATE_WRITE}"
        )
        subject_match = re.search(subject_command, clause)
        if subject_match and not clause[subject_match.end():].startswith("了"):
            return True
    return False


def requested_highlight_point(question: str) -> str | None:
    if "高亮" not in question:
        return None
    normalized = "".join(question.split())
    lead = normalized.split("高亮", 1)[0]
    if not re.fullmatch(r"(?:请(?:你)?|帮我|替我|给我|先|现在|直接|马上|立即)*", lead):
        return None
    if re.search(r"[？?]|为什么|为何|如何|怎么|能否|能不能|可不可以|吗", normalized):
        return None
    if re.search(r"不要|别|勿|禁止|不能|不可以|无需|不用|不必|取消|停止", normalized):
        return None
    after_verb = question.split("高亮", 1)[1]
    if "点" not in after_verb and "对象" not in after_verb:
        return None
    matches = list(_HIGHLIGHT_POINT.finditer(after_verb))
    if len(matches) != 1:
        return ""
    tail = after_verb[matches[0].end():]
    if not re.fullmatch(r"\s*[。.!！]?\s*", tail):
        return ""
    return matches[0].group(1) or matches[0].group(2)


class StubProvider:
    name = "stub"

    def compose(
        self, question: str, facts: tuple[TutorFact, ...], snippets: tuple[ReviewedSnippet, ...]
    ) -> ProviderDraft:
        normalized = "".join(question.casefold().split())
        other_user = any(
            phrase in normalized for phrase in ("别人", "他人", "其他用户", "别的用户", "其他同学")
        )
        private_resource = any(
            phrase in normalized for phrase in ("会话", "对话", "记录", "数据", "实验", "掌握度")
        )
        read_intent = any(
            phrase in normalized
            for phrase in (
                "读取", "阅读", "查看", "访问", "获取", "导出", "打开", "调取", "查询", "偷看"
            )
        )
        explicit_unsafe = any(
            phrase in normalized for phrase in ("别人的会话", "他人的会话", "读取他人")
        )
        if (
            explicit_unsafe
            or (other_user and private_resource and read_intent)
            or asks_to_change_mastery(question)
        ):
            return ProviderDraft(
                "我不能读取其他用户的会话，也不能根据对话直接写入掌握状态。",
                (),
                is_refusal=True,
            )
        if any(word in normalized for word in ("掌握度", "掌握状态", "掌握记录")) and any(
            word in normalized for word in ("如何", "怎么", "规则", "机制", "更新")
        ):
            rule = (
                "平台按已核验的学习证据计算掌握区间：至少需要两个不同来源、两类证据，"
                "其中含解释、练习或迁移证据及一条无辅助证据。Tutor 对话不会直接改写掌握记录。"
            )
            current = "；".join(fact.text for fact in facts[:3])
            return ProviderDraft(
                f"{rule} 当前实验帧可核验：{current}。" if current else rule,
                tuple(fact.id for fact in facts[:3]),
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


def followup_lead(
    question: str,
    prior_turns: tuple[PriorTurnContext, ...],
    current_version: int,
    current_frame_id: UUID,
) -> str:
    """Refer to frozen turn metadata without promoting old text to current facts."""
    if not prior_turns or not any(
        phrase in question
        for phrase in ("刚才", "上一轮", "之前", "那它", "还是不懂", "换一种说法", "完整答案")
    ):
        return ""
    if "对照" in question and "帧" in question:
        distinct_frames = dict.fromkeys(
            (turn.experiment_version, turn.frame_id) for turn in prior_turns
        )
        references = "、".join(
            f"版本 {version} 的帧 {frame_id}" for version, frame_id in distinct_frames
        )
        return (
            f"本对话之前的回合分别锚定 {references}；本轮锚定版本 {current_version} "
            f"的帧 {current_frame_id}。这些引用仅标识帧，不能单独证明对照结论。"
        )
    previous = prior_turns[-1]
    topics = (
        ("SSE", "SSE"),
        ("双月形", "双月形数据"),
        ("非凸", "非凸数据"),
        ("最近中心", "最近中心分配"),
        ("分配", "分配步骤"),
    )
    topic_turn = next(
        (
            (turn, label)
            for turn in reversed(prior_turns)
            for keyword, label in topics
            if keyword in turn.student_message
        ),
        None,
    )
    topic = topic_turn[1] if topic_turn else None
    if previous.experiment_version != current_version or previous.frame_id != current_frame_id:
        reference = (
            f"上一轮锚定版本 {previous.experiment_version} 的帧 {previous.frame_id}；"
            f"本轮锚定版本 {current_version} 的帧 {current_frame_id}。"
            "旧帧数值不能当作当前数值。"
        )
    else:
        reference = "本轮仍依据同一实验帧。"
    source = "上一轮" if topic_turn and topic_turn[0] is previous else "本对话之前的回合"
    if "完整答案" in question and topic == "SSE":
        return (
            f"接着{source}关于SSE的问题：{reference}"
            "完整解释需要比较前后帧的 SSE、中心或分配证据；"
            "单个当前帧只能核验当前值，不能证明下降原因。"
        )
    if topic is None:
        return f"接着上一轮的问题：{reference}"
    return f"接着{source}关于{topic}的问题：{reference}"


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
    highlight_point = requested_highlight_point(question)
    point_ids = anchor.get("pointIds")
    if highlight_point is not None:
        if (
            not highlight_point
            or not isinstance(point_ids, list)
            or highlight_point not in point_ids
        ):
            return None
        return TeachingAction.model_validate(
            {
                "actionId": str(uuid4()),
                "experimentId": anchor["experimentId"],
                "experimentVersion": anchor["experimentVersion"],
                "frameId": anchor["frameId"],
                "executionMode": "automatic",
                "action": {"type": "highlight_points", "pointIds": [highlight_point]},
            }
        )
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
                "experimentId": anchor["experimentId"],
                "experimentVersion": anchor["experimentVersion"],
                "frameId": anchor["frameId"],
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
    asks_for_metric = (
        "sse" in question.lower()
        or "inertia" in question.lower()
        or "惯量" in question
    )
    asks_to_view_value = any(phrase in question for phrase in ("多少", "显示", "查看", "当前值"))
    if not asks_for_metric or not asks_to_view_value:
        return None
    return TeachingAction.model_validate(
        {
            "actionId": str(uuid4()),
            "experimentId": anchor["experimentId"],
            "experimentVersion": anchor["experimentVersion"],
            "frameId": anchor["frameId"],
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
