from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from time import monotonic, sleep
from uuid import UUID, uuid4

from pydantic import Field
from sqlalchemy import Engine, and_, func, insert, or_, select, update
from sqlalchemy.exc import IntegrityError

from ..challenges.service import require_tutor_allowed
from ..contracts.actions import TeachingAction
from ..contracts.common import ContractModel
from ..contracts.tutor import (
    CitationEvent,
    CompletedEvent,
    TeachingActionEvent,
    TextDeltaEvent,
    UsageEvent,
)
from ..experiments.service import ExperimentServiceError, ExperimentStore
from ..learning.catalog import knowledge_node_for_algorithm
from ..persistence.schema import (
    conversations,
    experiment_commands,
    experiment_frames,
    experiments,
    idempotency_records,
    intervention_candidates,
    knowledge_snippets,
    learning_sessions,
    teaching_actions,
    tutor_stream_events,
    tutor_turns,
    users,
)
from .budget import RESERVED_TOKENS, ProviderBudget
from .deepseek import DeepSeekAdapter, DeepSeekProviderError
from .planner import (
    LLMProvider,
    PriorTurnContext,
    ProviderDraft,
    ReviewedSnippet,
    StubProvider,
    TutorFact,
    followup_lead,
    plan_action,
    plan_facts,
    requested_highlight_point,
    validate_draft,
)

_CLAIM_TIMEOUT = timedelta(seconds=35)
_WAIT_TIMEOUT_SECONDS = 37


@dataclass(frozen=True)
class _PreparedGeneration:
    facts: tuple[TutorFact, ...]
    snippets: tuple[ReviewedSnippet, ...]
    prior_turns: tuple[PriorTurnContext, ...]
    call_provider: bool
    recovered: bool


@dataclass(frozen=True)
class _ProviderOutcome:
    draft: ProviderDraft | None = None
    error: Exception | None = None


class CreateConversationRequest(ContractModel):
    session_id: UUID


class CreateTurnRequest(ContractModel):
    conversation_id: UUID
    student_message: str = Field(min_length=1, max_length=2000)
    experiment_id: UUID
    experiment_version: int = Field(ge=1)
    frame_id: UUID | None = None


class CreateTurnApiRequest(CreateTurnRequest):
    frame_id: UUID


class ConfirmActionRequest(ContractModel):
    expected_experiment_version: int = Field(ge=1)


class DismissActionRequest(ContractModel):
    reason: str = Field(min_length=1, max_length=64)


class TutorService:
    def __init__(self, engine: Engine, provider: LLMProvider | None = None) -> None:
        import os

        self.engine = engine
        self.provider = provider or StubProvider()
        self.budget = None
        if type(self.provider) is DeepSeekAdapter:
            call_limit = int(os.environ.get("DEEPSEEK_TEST_CALL_LIMIT", "1"))
            self.budget = ProviderBudget(
                engine,
                call_limit=call_limit,
                token_limit=int(
                    os.environ.get(
                        "DEEPSEEK_MONTHLY_TOKEN_LIMIT", str(call_limit * RESERVED_TOKENS)
                    )
                ),
            )

    @staticmethod
    def _conversation(connection, user_id: UUID, conversation_id: UUID):
        row = (
            connection.execute(
                select(conversations).where(
                    and_(conversations.c.id == conversation_id, conversations.c.user_id == user_id)
                )
            )
            .mappings()
            .first()
        )
        if row is None:
            raise ExperimentServiceError("RESOURCE_NOT_FOUND", "对话不存在或无权访问。", 404)
        return row

    @staticmethod
    def _turn(connection, user_id: UUID, turn_id: UUID, *, lock: bool = False):
        query = select(tutor_turns).where(
            and_(tutor_turns.c.id == turn_id, tutor_turns.c.user_id == user_id)
        )
        if lock:
            query = query.with_for_update()
        row = connection.execute(query).mappings().first()
        if row is None:
            raise ExperimentServiceError("RESOURCE_NOT_FOUND", "Tutor 回合不存在或无权访问。", 404)
        return row

    def create_conversation(
        self, user_id: UUID, request: CreateConversationRequest
    ) -> dict[str, str]:
        with self.engine.begin() as connection:
            session = connection.execute(
                select(learning_sessions.c.id)
                .where(
                    and_(
                        learning_sessions.c.id == request.session_id,
                        learning_sessions.c.user_id == user_id,
                    )
                )
                .with_for_update()
            ).first()
            if session is None:
                raise ExperimentServiceError(
                    "RESOURCE_NOT_FOUND", "学习会话不存在或无权访问。", 404
                )
            existing = connection.execute(
                select(conversations.c.id)
                .where(
                    and_(
                        conversations.c.user_id == user_id,
                        conversations.c.session_id == request.session_id,
                        conversations.c.status == "active",
                    )
                )
                .order_by(conversations.c.created_at.desc())
                .limit(1)
            ).first()
            if existing is not None:
                return {"id": str(existing.id), "status": "active"}
            conversation_id = uuid4()
            connection.execute(
                insert(conversations).values(
                    id=conversation_id, user_id=user_id, session_id=request.session_id
                )
            )
            return {"id": str(conversation_id), "status": "active"}

    @staticmethod
    def _anchor(connection, user_id: UUID, session_id: UUID, request: CreateTurnRequest):
        query = (
            select(experiments)
            .where(
                and_(
                    experiments.c.user_id == user_id,
                    experiments.c.session_id == session_id,
                )
            )
            .with_for_update()
        )
        query = query.where(experiments.c.id == request.experiment_id)
        row = (
            connection.execute(
                query.order_by(experiments.c.created_at.desc(), experiments.c.id.desc()).limit(1)
            )
            .mappings()
            .first()
        )
        if row is None:
            raise ExperimentServiceError(
                "RESOURCE_NOT_FOUND", "当前学习会话没有可访问的实验。", 404
            )
        if request.experiment_version > row["current_version"]:
            raise ExperimentServiceError(
                "EXPERIMENT_VERSION_CONFLICT",
                "实验版本不存在，请刷新后再提问。",
                409,
                {"currentVersion": row["current_version"]},
            )
        frame_query = select(experiment_frames.c.frame).where(
            and_(
                experiment_frames.c.experiment_id == row["id"],
                experiment_frames.c.experiment_version == request.experiment_version,
            )
        )
        if request.frame_id is not None:
            frame_query = frame_query.where(experiment_frames.c.id == request.frame_id)
        else:
            # Compatibility for trusted in-process callers.
            # The HTTP contract always requires frameId.
            frame_query = frame_query.order_by(experiment_frames.c.frame_order.desc()).limit(1)
        frame = connection.execute(frame_query).scalar_one_or_none()
        if frame is None:
            raise ExperimentServiceError(
                "EXPERIMENT_FRAME_CONFLICT",
                "当前可见帧与实验版本不匹配，请刷新后再提问。",
                409,
                {"currentVersion": row["current_version"]},
            )
        configuration, dataset = row["configuration"], row["dataset"]
        if request.experiment_version < row["current_version"]:
            frozen = connection.execute(select(experiment_commands.c.response).where(
                experiment_commands.c.experiment_id == row["id"],
                experiment_commands.c.version == request.experiment_version,
            )).scalar_one_or_none()
            if frozen is None:
                raise ExperimentServiceError(
                    "EXPERIMENT_FRAME_CONFLICT", "历史帧缺少对应的配置快照。", 409
                )
            # Commands written before metadata persistence (and any corrupt row) lack the
            # frozen snapshot; refuse them instead of failing with a server error.
            configuration, dataset = frozen.get("configuration"), frozen.get("dataset")
            if (
                not isinstance(configuration, dict)
                or not isinstance(dataset, dict)
                or not isinstance(dataset.get("points"), list)
            ):
                raise ExperimentServiceError(
                    "EXPERIMENT_FRAME_CONFLICT", "历史帧缺少对应的配置快照。", 409
                )
        return {
            "experimentId": str(row["id"]),
            "experimentVersion": request.experiment_version,
            "algorithm": row["algorithm"],
            "configuration": configuration,
            "pointCount": len(dataset["points"]),
            "pointIds": [point["id"] for point in dataset["points"]],
            "frameId": frame["frameId"],
            "payload": frame["payload"],
            "knowledgeNodeId": knowledge_node_for_algorithm(row["algorithm"]),
        }

    def create_turn(
        self, user_id: UUID, request: CreateTurnRequest, idempotency_key: str
    ) -> dict[str, str]:
        if not idempotency_key.strip() or len(idempotency_key) > 128:
            raise ExperimentServiceError(
                "IDEMPOTENCY_KEY_REQUIRED", "必须提供 1–128 位 Idempotency-Key。", 400
            )
        digest = bytes.fromhex(ExperimentStore._fingerprint("tutor.turn", request))
        try:
            with self.engine.begin() as connection:
                require_tutor_allowed(connection, user_id)
                cached = connection.execute(
                    select(
                        idempotency_records.c.request_hash, idempotency_records.c.response
                    ).where(
                        and_(
                            idempotency_records.c.user_id == user_id,
                            idempotency_records.c.key == idempotency_key,
                        )
                    )
                ).first()
                if cached is not None:
                    if cached.request_hash != digest:
                        raise ExperimentServiceError(
                            "IDEMPOTENCY_KEY_CONFLICT", "同一幂等键不能复用不同问题。", 409
                        )
                    return cached.response
                conversation = self._conversation(connection, user_id, request.conversation_id)
                if conversation["status"] != "active":
                    raise ExperimentServiceError("CONVERSATION_CLOSED", "对话已结束。", 409)
                anchor = self._anchor(connection, user_id, conversation["session_id"], request)
                context_ids = (
                    connection.execute(
                        select(tutor_turns.c.id)
                        .where(
                            and_(
                                tutor_turns.c.user_id == user_id,
                                tutor_turns.c.conversation_id == request.conversation_id,
                                tutor_turns.c.experiment_id == UUID(anchor["experimentId"]),
                                tutor_turns.c.status == "completed",
                                tutor_turns.c.completed_at.is_not(None),
                            )
                        )
                        .order_by(tutor_turns.c.completed_at.desc(), tutor_turns.c.id.desc())
                        .limit(3)
                    )
                    .scalars()
                    .all()
                )
                anchor["contextTurnIds"] = [str(prior_id) for prior_id in reversed(context_ids)]
                turn_id = uuid4()
                response = {"turnId": str(turn_id), "status": "queued"}
                connection.execute(
                    insert(tutor_turns).values(
                        id=turn_id,
                        user_id=user_id,
                        conversation_id=request.conversation_id,
                        experiment_id=UUID(anchor["experimentId"]),
                        experiment_version=request.experiment_version,
                        frame_id=UUID(anchor["frameId"]),
                        snapshot_anchor=anchor,
                        student_message=request.student_message,
                        provider=self.provider.name,
                    )
                )
                connection.execute(
                    update(intervention_candidates)
                    .where(
                        and_(
                            intervention_candidates.c.user_id == user_id,
                            intervention_candidates.c.session_id == conversation["session_id"],
                            intervention_candidates.c.status == "pending",
                        )
                    )
                    .values(status="cancelled", responded_at=datetime.now(timezone.utc))
                )
                connection.execute(
                    insert(idempotency_records).values(
                        id=uuid4(),
                        user_id=user_id,
                        key=idempotency_key,
                        request_hash=digest,
                        response=response,
                    )
                )
                return response
        except IntegrityError as error:
            with self.engine.connect() as connection:
                cached = connection.execute(
                    select(
                        idempotency_records.c.request_hash, idempotency_records.c.response
                    ).where(
                        and_(
                            idempotency_records.c.user_id == user_id,
                            idempotency_records.c.key == idempotency_key,
                        )
                    )
                ).first()
            if cached is None:
                raise ExperimentServiceError("DATABASE_CONFLICT", "并发写入冲突。", 409) from error
            if cached.request_hash != digest:
                raise ExperimentServiceError(
                    "IDEMPOTENCY_KEY_CONFLICT", "同一幂等键不能复用不同问题。", 409
                ) from error
            return cached.response

    @staticmethod
    def _reviewed_snippets(connection, node_id: str) -> tuple[ReviewedSnippet, ...]:
        rows = (
            connection.execute(
                select(knowledge_snippets)
                .where(
                    and_(
                        knowledge_snippets.c.node_id == node_id,
                        knowledge_snippets.c.status == "approved",
                        knowledge_snippets.c.reviewed_by.is_not(None),
                    )
                )
                .order_by(knowledge_snippets.c.version.desc())
                .limit(3)
            )
            .mappings()
            .all()
        )
        return tuple(
            ReviewedSnippet(row["id"], row["title"], row["body"], row["version"]) for row in rows
        )

    @staticmethod
    def _prior_context(connection, turn) -> tuple[PriorTurnContext, ...]:
        raw_ids = turn["snapshot_anchor"].get("contextTurnIds")
        if not isinstance(raw_ids, list) or len(raw_ids) > 3:
            return ()
        try:
            ids = [UUID(raw_id) for raw_id in raw_ids]
        except (TypeError, ValueError, AttributeError):
            return ()
        if not ids or len(set(ids)) != len(ids):
            return ()
        rows = (
            connection.execute(
                select(
                    tutor_turns.c.id,
                    tutor_turns.c.student_message,
                    tutor_turns.c.experiment_version,
                    tutor_turns.c.frame_id,
                ).where(
                    and_(
                        tutor_turns.c.id.in_(ids),
                        tutor_turns.c.user_id == turn["user_id"],
                        tutor_turns.c.conversation_id == turn["conversation_id"],
                        tutor_turns.c.experiment_id == turn["experiment_id"],
                        tutor_turns.c.status == "completed",
                        tutor_turns.c.completed_at.is_not(None),
                    )
                )
            )
            .mappings()
            .all()
        )
        by_id = {row["id"]: row for row in rows}
        return tuple(
            PriorTurnContext(
                by_id[turn_id]["student_message"],
                by_id[turn_id]["experiment_version"],
                by_id[turn_id]["frame_id"],
            )
            for turn_id in ids
            if turn_id in by_id
        )

    def _prepare_generation(self, connection, turn, *, recovered: bool) -> _PreparedGeneration:
        anchor = turn["snapshot_anchor"]
        facts = plan_facts(anchor)
        snippets = self._reviewed_snippets(connection, anchor["knowledgeNodeId"])
        prior_turns = self._prior_context(connection, turn)
        stub_draft = StubProvider().compose(turn["student_message"], facts, snippets)
        highlight_point = requested_highlight_point(turn["student_message"])
        point_ids = anchor.get("pointIds")
        invalid_highlight = highlight_point is not None and (
            not highlight_point
            or anchor.get("algorithm") != "kmeans"
            or not isinstance(point_ids, list)
            or highlight_point not in point_ids
        )
        allowed = True
        if type(self.provider) is DeepSeekAdapter:
            email = connection.execute(
                select(users.c.email).where(users.c.id == turn["user_id"])
            ).scalar_one()
            allowed = self.provider.allows_user(turn["user_id"], str(email))
        return _PreparedGeneration(
            facts=facts,
            snippets=snippets,
            prior_turns=prior_turns,
            call_provider=not (recovered or invalid_highlight or stub_draft.is_refusal) and allowed,
            recovered=recovered,
        )

    def _provider_outcome(self, turn, prepared: _PreparedGeneration) -> _ProviderOutcome:
        if not prepared.call_provider:
            return _ProviderOutcome()
        if self.budget is not None and not self.budget.reserve(
            turn["id"],
            turn["generation_token"],
            self.provider.model,
        ):
            return _ProviderOutcome(error=DeepSeekProviderError("Shared Tutor budget exhausted"))
        try:
            return _ProviderOutcome(
                draft=self.provider.compose(
                    turn["student_message"], prepared.facts, prepared.snippets
                )
            )
        except Exception as error:
            # Never persist or display the raw provider exception.
            return _ProviderOutcome(error=error)

    def _compose_events(
        self, connection, turn, prepared: _PreparedGeneration, outcome: _ProviderOutcome
    ) -> tuple[list[dict[str, object]], str, str, TeachingAction | None]:
        anchor = turn["snapshot_anchor"]
        facts = prepared.facts
        snippets = self._reviewed_snippets(connection, anchor["knowledgeNodeId"])
        prior_turns = prepared.prior_turns
        evidence_changed = snippets != prepared.snippets
        provider_name = self.provider.name
        usage_model = provider_name
        input_tokens = 0
        output_tokens = 0
        stub_draft = StubProvider().compose(turn["student_message"], facts, snippets)

        def bounded_stub(draft: ProviderDraft) -> ProviderDraft:
            lead = followup_lead(
                turn["student_message"],
                prior_turns,
                turn["experiment_version"],
                turn["frame_id"],
            )
            if lead and not draft.is_refusal:
                draft = replace(draft, text=f"{lead} {draft.text}")
            return validate_draft(draft, facts, snippets)

        highlight_point = requested_highlight_point(turn["student_message"])
        point_ids = anchor.get("pointIds")
        invalid_highlight = highlight_point is not None and (
            not highlight_point
            or anchor.get("algorithm") != "kmeans"
            or not isinstance(point_ids, list)
            or highlight_point not in point_ids
        )
        if invalid_highlight:
            provider_name = "stub"
            usage_model = "stub"
            draft = ProviderDraft(
                "当前实验无法核验你指定的点，因此不能创建高亮动作。", (), is_refusal=True
            )
        elif stub_draft.is_refusal:
            provider_name = "stub"
            usage_model = "stub"
            draft = bounded_stub(stub_draft)
        elif prepared.recovered or evidence_changed:
            provider_name = "stub-fallback"
            usage_model = provider_name
            draft = bounded_stub(stub_draft)
        elif type(self.provider) is DeepSeekAdapter and not self.provider.allows_user(
            turn["user_id"],
            str(
                connection.execute(
                    select(users.c.email).where(users.c.id == turn["user_id"])
                ).scalar_one()
            ),
        ):
            # Only operator-allowlisted local test accounts may call the provider.
            provider_name = "stub"
            usage_model = "stub"
            draft = bounded_stub(stub_draft)
        else:
            try:
                if outcome.error is not None:
                    raise outcome.error
                if outcome.draft is None:
                    raise RuntimeError("Provider result unavailable")
                provider_draft = outcome.draft
                if type(self.provider) is StubProvider:
                    draft = bounded_stub(provider_draft)
                elif type(self.provider) is DeepSeekAdapter:
                    if provider_draft.model is None:
                        provider_name = "stub"
                        usage_model = "stub"
                        draft = bounded_stub(stub_draft)
                    else:
                        input_tokens = provider_draft.input_tokens
                        output_tokens = provider_draft.output_tokens
                        usage_model = provider_draft.model
                        checked = validate_draft(provider_draft, facts, snippets)
                        draft = bounded_stub(checked) if checked is provider_draft else checked
                        if draft.model is None:
                            provider_name = "stub-fallback"
                else:
                    draft = validate_draft(provider_draft, facts, snippets)
                if (
                    type(self.provider) is not StubProvider
                    and type(self.provider) is not DeepSeekAdapter
                ):
                    # Future providers need independent claim checks before display.
                    provider_name = "stub-fallback"
                    usage_model = provider_name
                    draft = ProviderDraft(
                        "当前回答未通过事实核对。请先查看实验帧或继续运行后重试。", ()
                    )
            except DeepSeekProviderError as error:
                provider_name = "stub-fallback"
                input_tokens = error.input_tokens
                output_tokens = error.output_tokens
                usage_model = error.model or provider_name
                draft = bounded_stub(stub_draft)
            except Exception:
                # A provider failure must not expose a traceback or leave a queued turn forever.
                provider_name = "stub-fallback"
                usage_model = provider_name
                draft = bounded_stub(stub_draft)
        if type(self.provider) is DeepSeekAdapter:
            metered = outcome.draft
            if isinstance(outcome.error, DeepSeekProviderError):
                metered = outcome.error
            if metered is not None and metered.model is not None:
                # Downgrading the answer does not erase usage already reported by the provider.
                input_tokens = metered.input_tokens
                output_tokens = metered.output_tokens
                usage_model = metered.model
        action = (
            plan_action(anchor, facts, turn["student_message"]) if draft.used_fact_ids else None
        )
        if action is not None:
            action = action.model_copy(
                update={
                    "experiment_id": turn["experiment_id"],
                    "frame_id": turn["frame_id"],
                }
            )
            current_version = connection.execute(
                select(experiments.c.current_version)
                .where(
                    and_(
                        experiments.c.id == turn["experiment_id"],
                        experiments.c.user_id == turn["user_id"],
                    )
                )
                .with_for_update()
            ).scalar_one_or_none()
            if current_version is not None and current_version != turn["experiment_version"]:
                action = None
        assistant_text = draft.text
        if action is not None and action.action.type == "highlight_points":
            assistant_text += f" 已在当前实验数据集中核验点 {highlight_point}，画布将标示该点。"
        if action is not None and action.execution_mode == "confirmation_required":
            assistant_text += " 你可以确认建议，再决定是否把它应用到实验参数草稿。"
        emitted: list[dict[str, object]] = []
        version = turn["experiment_version"]
        turn_id = turn["id"]

        def add(model) -> None:
            emitted.append(model.model_dump(mode="json", by_alias=True))

        for offset in range(0, len(assistant_text), 80):
            add(
                TextDeltaEvent(
                    event_id=uuid4(),
                    turn_id=turn_id,
                    sequence=len(emitted) + 1,
                    experiment_version=version,
                    type="text_delta",
                    data={"text": assistant_text[offset : offset + 80]},
                )
            )
        if draft.used_snippet_ids:
            for snippet in snippets:
                if snippet.id not in draft.used_snippet_ids:
                    continue
                add(
                    CitationEvent(
                        event_id=uuid4(),
                        turn_id=turn_id,
                        sequence=len(emitted) + 1,
                        experiment_version=version,
                        type="citation",
                        data={
                            "citationId": f"snippet:{snippet.id}:v{snippet.version}",
                            "sourceId": str(snippet.id),
                            "title": snippet.title,
                            "url": None,
                        },
                    )
                )
        if action is not None:
            add(
                TeachingActionEvent(
                    event_id=uuid4(),
                    turn_id=turn_id,
                    sequence=len(emitted) + 1,
                    experiment_version=version,
                    type="teaching_action",
                    data={"action": action},
                )
            )
        add(
            UsageEvent(
                event_id=uuid4(),
                turn_id=turn_id,
                sequence=len(emitted) + 1,
                experiment_version=version,
                type="usage",
                data={
                    "inputTokens": input_tokens,
                    "outputTokens": output_tokens,
                    "model": usage_model,
                },
            )
        )
        add(
            CompletedEvent(
                event_id=uuid4(),
                turn_id=turn_id,
                sequence=len(emitted) + 1,
                experiment_version=version,
                type="completed",
                data={"finishReason": "stop", "messageId": str(uuid4())},
            )
        )
        return emitted, assistant_text, provider_name, action

    @staticmethod
    def _claim_expired(turn, now: datetime) -> bool:
        started = turn["generation_started_at"]
        if started is None:
            return True
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        return now - started >= _CLAIM_TIMEOUT

    @staticmethod
    def _stream_rows(connection, turn_id: UUID, after_sequence: int) -> list[dict[str, object]]:
        anchor = connection.execute(
            select(
                tutor_turns.c.experiment_id,
                tutor_turns.c.experiment_version,
                tutor_turns.c.frame_id,
            ).where(tutor_turns.c.id == turn_id)
        ).mappings().one()
        rows = list(
            connection.execute(
                select(tutor_stream_events.c.event)
                .where(
                    and_(
                        tutor_stream_events.c.turn_id == turn_id,
                        tutor_stream_events.c.sequence > after_sequence,
                    )
                )
                .order_by(tutor_stream_events.c.sequence)
            )
            .scalars()
            .all()
        )
        enriched = []
        for stored in rows:
            event = dict(stored)
            if event.get("type") == "teaching_action" and isinstance(event.get("data"), dict):
                data = dict(event["data"])
                if isinstance(data.get("action"), dict):
                    action = dict(data["action"])
                    action.setdefault("experimentId", str(anchor["experiment_id"]))
                    action.setdefault("experimentVersion", anchor["experiment_version"])
                    action.setdefault("frameId", str(anchor["frame_id"]))
                    data["action"] = action
                    event["data"] = data
            enriched.append(event)
        return enriched

    def stream_events(
        self, user_id: UUID, turn_id: UUID, after_sequence: int = 0
    ) -> list[dict[str, object]]:
        if after_sequence < 0:
            raise ExperimentServiceError("LAST_EVENT_ID_INVALID", "续传序号无效。", 422)
        deadline = monotonic() + _WAIT_TIMEOUT_SECONDS
        while True:
            claim_token = None
            with self.engine.begin() as connection:
                require_tutor_allowed(connection, user_id)
                turn = self._turn(connection, user_id, turn_id, lock=True)
                status = turn["status"]
                database_now = connection.execute(select(func.now())).scalar_one()
                if status == "queued" or (
                    status == "processing" and self._claim_expired(turn, database_now)
                ):
                    recovered = status == "processing"
                    if recovered and self.budget is not None:
                        from ..persistence.schema import provider_call_audit

                        connection.execute(
                            update(provider_call_audit)
                            .where(
                                provider_call_audit.c.turn_id == turn_id,
                                provider_call_audit.c.status == "reserved",
                            )
                            .values(status="unknown", disposition="expired_claim")
                        )
                    prepared = self._prepare_generation(connection, turn, recovered=recovered)
                    claimed_turn = dict(turn)
                    claim_token = uuid4()
                    claimed_turn["generation_token"] = claim_token
                    connection.execute(
                        update(tutor_turns)
                        .where(tutor_turns.c.id == turn_id)
                        .values(
                            status="processing",
                            generation_token=claim_token,
                            generation_started_at=database_now,
                        )
                    )
                elif status != "processing":
                    return self._stream_rows(connection, turn_id, after_sequence)
            if claim_token is None:
                if monotonic() >= deadline:
                    raise ExperimentServiceError(
                        "TURN_IN_PROGRESS", "回答仍在生成，请保留回合后重试。", 409
                    )
                sleep(0.05)
                continue

            # No database transaction or row lock is held during this call.
            outcome = self._provider_outcome(claimed_turn, prepared)
            with self.engine.begin() as connection:
                # Assessment entry uses the same owner lock and has already revoked the claim.
                connection.execute(
                    select(users.c.id)
                    .where(
                        users.c.id == user_id,
                    )
                    .with_for_update()
                ).first()
                turn = self._turn(connection, user_id, turn_id, lock=True)
                if self.budget is not None:
                    # The receipt and the decision to publish share the same owner/turn locks.
                    disposition = (
                        "completed"
                        if (turn["status"] == "processing"
                            and turn["generation_token"] == claim_token)
                        else "stopped" if turn["status"] == "stopped" else "late_claim"
                    )
                    self.budget.settle(
                        turn_id, claim_token, outcome,
                        disposition=disposition, connection=connection,
                    )
                if turn["status"] == "processing" and turn["generation_token"] == claim_token:
                    events, assistant_text, provider_name, action = self._compose_events(
                        connection, turn, prepared, outcome
                    )
                    if action is not None:
                        connection.execute(
                            insert(teaching_actions).values(
                                id=action.action_id,
                                user_id=user_id,
                                turn_id=turn_id,
                                experiment_id=turn["experiment_id"],
                                experiment_version=turn["experiment_version"],
                                action=action.model_dump(mode="json", by_alias=True),
                                status=(
                                    "pending"
                                    if action.execution_mode == "confirmation_required"
                                    else "confirmed"
                                ),
                                decided_at=(
                                    None
                                    if action.execution_mode == "confirmation_required"
                                    else datetime.now(timezone.utc)
                                ),
                            )
                        )
                    for event in events:
                        connection.execute(
                            insert(tutor_stream_events).values(
                                id=UUID(event["eventId"]),
                                turn_id=turn_id,
                                sequence=event["sequence"],
                                event=event,
                            )
                        )
                    connection.execute(
                        update(tutor_turns)
                        .where(tutor_turns.c.id == turn_id)
                        .values(
                            status="completed",
                            generation_token=None,
                            generation_started_at=None,
                            assistant_text=assistant_text,
                            provider=provider_name,
                            completed_at=datetime.now(timezone.utc),
                        )
                    )
                    return self._stream_rows(connection, turn_id, after_sequence)
                if turn["status"] != "processing":
                    # A stop or another completed claim wins over the late provider result.
                    return self._stream_rows(connection, turn_id, after_sequence)
            if monotonic() >= deadline:
                raise ExperimentServiceError(
                    "TURN_IN_PROGRESS", "回答仍在生成，请保留回合后重试。", 409
                )

    def confirm_action(
        self, user_id: UUID, action_id: UUID, request: ConfirmActionRequest
    ) -> dict[str, object]:
        with self.engine.begin() as connection:
            require_tutor_allowed(connection, user_id)
            row = (
                connection.execute(
                    select(teaching_actions)
                    .where(
                        and_(
                            teaching_actions.c.id == action_id,
                            teaching_actions.c.user_id == user_id,
                        )
                    )
                    .with_for_update()
                )
                .mappings()
                .first()
            )
            if row is None:
                raise ExperimentServiceError(
                    "RESOURCE_NOT_FOUND", "教学动作不存在或无权访问。", 404
                )
            frame_id = connection.execute(
                select(tutor_turns.c.frame_id).where(tutor_turns.c.id == row["turn_id"])
            ).scalar_one()
            action_payload = dict(row["action"])
            action_payload.setdefault("experimentId", str(row["experiment_id"]))
            action_payload.setdefault("experimentVersion", row["experiment_version"])
            action_payload.setdefault("frameId", str(frame_id))
            action = TeachingAction.model_validate(action_payload)
            if (
                action.experiment_id != row["experiment_id"]
                or action.experiment_version != row["experiment_version"]
                or action.frame_id != frame_id
            ):
                raise ExperimentServiceError("ACTION_INVALID", "教学动作锚点无效。", 409)
            if row["status"] == "confirmed":
                return {
                    "status": "confirmed",
                    "action": action.model_dump(mode="json", by_alias=True),
                }
            if row["status"] != "pending":
                raise ExperimentServiceError("ACTION_ALREADY_DECIDED", "教学动作已被处理。", 409)
            if request.expected_experiment_version != row["experiment_version"]:
                raise ExperimentServiceError(
                    "EXPERIMENT_VERSION_CONFLICT", "建议绑定的版本不匹配。", 409
                )
            experiment = connection.execute(
                select(experiments.c.current_version)
                .where(
                    and_(experiments.c.id == row["experiment_id"], experiments.c.user_id == user_id)
                )
                .with_for_update()
            ).first()
            if experiment is None:
                raise ExperimentServiceError("RESOURCE_NOT_FOUND", "实验不存在或无权访问。", 404)
            if experiment.current_version != request.expected_experiment_version:
                raise ExperimentServiceError(
                    "EXPERIMENT_VERSION_CONFLICT",
                    "实验已变化，请重新获取建议。",
                    409,
                    {"currentVersion": experiment.current_version},
                )
            if action.execution_mode != "confirmation_required":
                raise ExperimentServiceError("ACTION_INVALID", "动作无需确认。", 409)
            connection.execute(
                update(teaching_actions)
                .where(teaching_actions.c.id == action_id)
                .values(
                    action=action.model_dump(mode="json", by_alias=True),
                    status="confirmed",
                    decided_at=datetime.now(timezone.utc),
                )
            )
            return {"status": "confirmed", "action": action.model_dump(mode="json", by_alias=True)}

    def dismiss_action(
        self, user_id: UUID, action_id: UUID, request: DismissActionRequest
    ) -> dict[str, str]:
        with self.engine.begin() as connection:
            row = (
                connection.execute(
                    select(teaching_actions)
                    .where(
                        and_(
                            teaching_actions.c.id == action_id,
                            teaching_actions.c.user_id == user_id,
                        )
                    )
                    .with_for_update()
                )
                .mappings()
                .first()
            )
            if row is None:
                raise ExperimentServiceError(
                    "RESOURCE_NOT_FOUND", "教学动作不存在或无权访问。", 404
                )
            if row["status"] == "rejected":
                return {"status": "rejected"}
            if row["status"] != "pending":
                raise ExperimentServiceError("ACTION_ALREADY_DECIDED", "教学动作已被处理。", 409)
            connection.execute(
                update(teaching_actions)
                .where(teaching_actions.c.id == action_id)
                .values(
                    status="rejected",
                    decision_reason=request.reason,
                    decided_at=datetime.now(timezone.utc),
                )
            )
            return {"status": "rejected"}

    def stop(self, user_id: UUID, turn_id: UUID) -> dict[str, str]:
        with self.engine.begin() as connection:
            turn = self._turn(connection, user_id, turn_id, lock=True)
            if turn["status"] not in ("queued", "processing"):
                return {"status": turn["status"]}
            event = CompletedEvent(
                event_id=uuid4(),
                turn_id=turn_id,
                sequence=1,
                experiment_version=turn["experiment_version"],
                type="completed",
                data={"finishReason": "cancelled", "messageId": None},
            ).model_dump(mode="json", by_alias=True)
            connection.execute(
                insert(tutor_stream_events).values(
                    id=UUID(event["eventId"]), turn_id=turn_id, sequence=1, event=event
                )
            )
            connection.execute(
                update(tutor_turns)
                .where(tutor_turns.c.id == turn_id)
                .values(
                    status="stopped",
                    generation_token=None,
                    generation_started_at=None,
                    completed_at=datetime.now(timezone.utc),
                )
            )
            return {"status": "stopped"}

    def regenerate(self, user_id: UUID, turn_id: UUID) -> dict[str, str]:
        with self.engine.begin() as connection:
            require_tutor_allowed(connection, user_id)
            original = self._turn(connection, user_id, turn_id)
            if original["status"] in ("queued", "processing"):
                raise ExperimentServiceError("TURN_NOT_READY", "原回答仍在等待生成。", 409)
            new_id = uuid4()
            connection.execute(
                insert(tutor_turns).values(
                    id=new_id,
                    user_id=user_id,
                    conversation_id=original["conversation_id"],
                    experiment_id=original["experiment_id"],
                    experiment_version=original["experiment_version"],
                    frame_id=original["frame_id"],
                    snapshot_anchor=original["snapshot_anchor"],
                    student_message=original["student_message"],
                    provider=self.provider.name,
                    based_on_turn_id=turn_id,
                )
            )
            return {"turnId": str(new_id), "basedOn": str(turn_id), "status": "queued"}

    def messages(
        self, user_id: UUID, conversation_id: UUID, cursor: UUID | None = None, limit: int = 30
    ) -> dict[str, object]:
        if not 1 <= limit <= 50:
            raise ExperimentServiceError("LIMIT_INVALID", "limit 必须位于 1 到 50。", 422)
        with self.engine.begin() as connection:
            require_tutor_allowed(connection, user_id)
            self._conversation(connection, user_id, conversation_id)
            query = select(tutor_turns).where(
                and_(
                    tutor_turns.c.user_id == user_id,
                    tutor_turns.c.conversation_id == conversation_id,
                )
            )
            if cursor is not None:
                cursor_row = self._turn(connection, user_id, cursor)
                if cursor_row["conversation_id"] != conversation_id:
                    raise ExperimentServiceError("CURSOR_INVALID", "对话游标无效。", 422)
                query = query.where(
                    or_(
                        tutor_turns.c.created_at > cursor_row["created_at"],
                        and_(
                            tutor_turns.c.created_at == cursor_row["created_at"],
                            tutor_turns.c.id > cursor_row["id"],
                        ),
                    )
                )
            rows = (
                connection.execute(
                    query.order_by(tutor_turns.c.created_at, tutor_turns.c.id).limit(limit + 1)
                )
                .mappings()
                .all()
            )
        page = rows[:limit]
        items = []
        for row in page:
            items.append(
                {
                    "turnId": str(row["id"]),
                    "role": "student",
                    "content": row["student_message"],
                    "experimentVersion": row["experiment_version"],
                }
            )
            if row["assistant_text"]:
                items.append(
                    {
                        "turnId": str(row["id"]),
                        "role": "assistant",
                        "content": row["assistant_text"],
                        "experimentVersion": row["experiment_version"],
                    }
                )
        return {
            "items": items,
            "nextCursor": str(page[-1]["id"]) if len(rows) > limit else None,
        }
